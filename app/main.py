import json
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, Depends, HTTPException, status
from pydantic import BaseModel
from openai import OpenAI

from .config import settings
from .auth import verify_api_key
from .rate_limiter import check_rate_limit, r as redis_client
from .cost_guard import check_budget, add_cost

# Setup structured JSON logging
from pythonjsonlogger import jsonlogger

logger = logging.getLogger("agent")
logger.setLevel(settings.LOG_LEVEL)
logHandler = logging.StreamHandler()
formatter = jsonlogger.JsonFormatter('%(asctime)s %(levelname)s %(name)s %(message)s')
logHandler.setFormatter(formatter)
logger.addHandler(logHandler)
# Avoid double logging
logger.propagate = False

# OpenAI client setup
client = OpenAI(api_key=settings.OPENAI_API_KEY) if settings.OPENAI_API_KEY else None

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    logger.info("Starting up production agent")
    yield
    # Shutdown (handles SIGTERM)
    logger.info("Shutting down production agent gracefully")

app = FastAPI(lifespan=lifespan)

@app.get("/health")
def health():
    return {"status": "ok"}

@app.get("/ready")
def ready():
    try:
        redis_client.ping()
        return {"status": "ready"}
    except Exception as e:
        logger.error(f"Redis connection failed: {e}")
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Service not ready")

class AskRequest(BaseModel):
    question: str
    user_id: str

@app.post("/ask")
def ask(
    request: AskRequest,
    auth_user_id: str = Depends(verify_api_key),
    _rate_limit: None = Depends(check_rate_limit),
    _budget: None = Depends(check_budget)
):
    user_id = request.user_id
    question = request.question
    
    # We will use the user_id provided in the payload or the authenticated user.
    # For now, let's use the payload user_id for history tracking.
    
    # 1. Get conversation history from Redis
    history_key = f"history:{user_id}"
    history_strs = redis_client.lrange(history_key, 0, -1)
    
    messages = []
    for h_str in history_strs:
        messages.append(json.loads(h_str))
        
    messages.append({"role": "user", "content": question})
    
    # 2. Call LLM
    if not client:
        # Mock LLM for testing without API key
        response_content = f"Mock response to: {question}"
        cost = 0.001
        logger.warning("OPENAI_API_KEY not set. Using mock response.")
    else:
        try:
            response = client.chat.completions.create(
                model="gpt-3.5-turbo",
                messages=messages
            )
            response_content = response.choices[0].message.content
            # Calculate cost (simplified: gpt-3.5-turbo is $0.50/1M input, $1.50/1M output tokens)
            # Just rough approximation
            prompt_tokens = response.usage.prompt_tokens
            completion_tokens = response.usage.completion_tokens
            cost = (prompt_tokens / 1000000 * 0.50) + (completion_tokens / 1000000 * 1.50)
        except Exception as e:
            logger.error(f"LLM API call failed: {e}")
            raise HTTPException(status_code=500, detail="Error communicating with LLM")

    # 3. Save to Redis
    messages.append({"role": "assistant", "content": response_content})
    
    # Save the new user message and assistant message to redis
    redis_client.rpush(history_key, json.dumps({"role": "user", "content": question}))
    redis_client.rpush(history_key, json.dumps({"role": "assistant", "content": response_content}))
    # Optional: Keep only last 20 messages
    redis_client.ltrim(history_key, -20, -1)
    
    # Update cost
    if cost > 0:
        add_cost(user_id, cost)
    
    logger.info("Processed request successfully", extra={"user_id": user_id, "cost": cost})

    # 4. Return response
    return {"response": response_content, "cost": cost}
