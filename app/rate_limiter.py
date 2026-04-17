import time
import redis
from fastapi import HTTPException, status, Depends
from .config import settings
from .auth import verify_api_key

r = redis.from_url(settings.REDIS_URL, decode_responses=True)

def check_rate_limit(user_id: str = Depends(verify_api_key)):
    """
    Implement sliding window rate limiting
    Max 10 requests per minute per user
    """
    key = f"rate_limit:{user_id}"
    now = int(time.time() * 1000) # Current time in ms
    window_size = 60 * 1000 # 1 minute in ms
    
    pipeline = r.pipeline()
    # Remove older requests
    pipeline.zremrangebyscore(key, 0, now - window_size)
    # Add current request
    pipeline.zadd(key, {str(now): now})
    # Count requests in window
    pipeline.zcard(key)
    # Set expiry to clean up
    pipeline.expire(key, 60)
    
    results = pipeline.execute()
    request_count = results[2]
    
    if request_count > settings.RATE_LIMIT_PER_MINUTE:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Maximum 10 requests per minute."
        )
