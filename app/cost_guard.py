import datetime
import redis
from fastapi import HTTPException, status, Depends
from .config import settings
from .auth import verify_api_key

r = redis.from_url(settings.REDIS_URL, decode_responses=True)

def check_budget(user_id: str = Depends(verify_api_key)):
    """
    Check monthly spending. Max $10 per month per user.
    """
    now = datetime.datetime.now()
    month_key = f"{now.year}-{now.month:02d}"
    key = f"cost:{user_id}:{month_key}"
    
    current_cost_str = r.get(key)
    current_cost = float(current_cost_str) if current_cost_str else 0.0
    
    if current_cost > settings.MONTHLY_BUDGET_USD:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail=f"Monthly budget exceeded. Limit is ${settings.MONTHLY_BUDGET_USD}."
        )

def add_cost(user_id: str, cost: float):
    """
    Add cost to user's monthly budget.
    """
    now = datetime.datetime.now()
    month_key = f"{now.year}-{now.month:02d}"
    key = f"cost:{user_id}:{month_key}"
    
    r.incrbyfloat(key, cost)
    # Set expiration to somewhat longer than a month (e.g., 40 days) just in case
    r.expire(key, 40 * 24 * 60 * 60)
