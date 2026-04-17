# Deployment Information

## Public URL
https://wholesome-vitality-production-d340.up.railway.app/

## Platform
Railway

## Test Commands

```bash
# 1. Health check   
curl https://wholesome-vitality-production-d340.up.railway.app/health

{"status": "ok"}

# 2. Authentication required
curl https://wholesome-vitality-production-d340.up.railway.app/ask

{"detail":"Method Not Allowed"}

# 3. With API key works
curl -H "X-API-Key: secret" \
  -H "Content-Type: application/json" \
  https://wholesome-vitality-production-d340.up.railway.app/ask \
  -X POST -d '{"user_id":"test","question":"Hello"}'

{"response":"Hello! How can I assist you today?","cost":1.75e-05}

# 4. Rate limiting
for i in {1..15}; do 
  curl -H "X-API-Key: secret" https://wholesome-vitality-production-d340.up.railway.app/ask \
    -X POST -d '{"user_id":"test","question":"test"}'; 
done

{"detail":"Rate limit exceeded. Maximum 10 requests per minute."}