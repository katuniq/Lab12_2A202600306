# Day 12 Lab - Mission Answers

## Part 1: Localhost vs Production

### Exercise 1.1: Anti-patterns found
1. Hardcoded Secrets: (API Key & DB URL) — Risk of credential theft.

2. No Config Management: Global variables instead of .env or Pydantic-settings.

3. Poor Logging: Using print() which is non-standard and leaking secrets to logs.

4. No Health Check: No /health or /ready endpoint for orchestration.

5. Fixed Networking: Hardcoded host="localhost" (prevents Docker/Cloud access) and port=8000.

6. Sync vs Async: (Bonus) Using def instead of async def for an I/O bound task (LLM call) will block the event loop.

7. JSON Body Mismatch: The issue causing your 422 error (Expects Query, receives Body).
...

### Exercise 1.3: Comparison table

| Feature | Basic | Advanced | Why Important?  |
|---------|-------|----------|---------------------|
| Config | Hardcode | Env vars | Keeps secrets out of GitHub and allows the app to run in any environment without code changes. |
| Health check | No Health check | Health check endpoint | use these to know when to restart a crashed app or route traffic. |
| Logging | print() | JSON | Standard print is hard to parse and often lost. |
| Shutdown | Đột ngột | Graceful | Ensures the app finishes processing current requests and closes DB connections safely before stopping. |
Network Binding	| localhost / Port 8000	| 0.0.0.0 / Dynamic Port | 	localhost inside a container is unreachable. Dynamic ports are required by cloud providers like Render/Railway. |
Concurrency	| Sync (def) | Async (async def) | Scaling: LLM calls take time. async prevents one long request from "freezing" the whole server for everyone else. |
...

## Part 2: Docker

### Exercise 2.1: Dockerfile questions
1. Base image: python:3.11
2. Working directory: /
3. Việc COPY requirements.txt (hoặc các file khai báo thư viện tương tự) trước khi COPY toàn bộ mã nguồn là một Best Practice trong Docker để tối ưu hóa tốc độ build image, nhờ cơ chế Docker Cache.
4. CMD cung cấp tham số mặc định và dễ dàng bị ghi đè bởi lệnh docker run, trong khi ENTRYPOINT định nghĩa lệnh cố định luôn chạy, khó ghi đè hơn (cần cờ --entrypoint)
...

### Exercise 2.3: Image size comparison
- Develop: 1150 MB
- Production: 185 MB
- Difference: 620%

## Part 3: Cloud Deployment

### Exercise 3.1: Railway deployment
- URL: https://spirited-celebration-production-8d66.up.railway.app/
- Screenshot: ![Alt](Screenshot.png)

## Part 4: API Security

### Exercise 4.1-4.3: Test results

**4.1 API Key Authentication:**
```bash
# Test 1: No Key (Failed)
$ curl http://localhost:8000/ask -X POST -H "Content-Type: application/json" -d '{"question": "Hello"}'
{"detail": "Not authenticated"} # 401 Unauthorized

# Test 2: Valid Key (Success)
$ curl http://localhost:8000/ask -X POST -H "X-API-Key: secret-key-123" -H "Content-Type: application/json" -d '{"question": "Hello"}'
{"response": "Hello! How can I help you today?"} # 200 OK
```

**4.2 JWT Authentication:**
```bash
# Get Token
$ curl http://localhost:8000/token -X POST -H "Content-Type: application/json" -d '{"username": "admin", "password": "secret"}'
{"access_token": "eyJhbGciOiJIUzI1NiIsInR...", "token_type": "bearer"}

# Call API with Token
$ curl http://localhost:8000/ask -X POST -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" -d '{"question": "Explain JWT"}'
{"response": "JWT stands for JSON Web Token..."} # 200 OK
```

**4.3 Rate Limiting:**
When running the 20-request loop test, the first 10 requests returned a `200 OK` status. Starting from the 11th request, the server correctly rejected the calls and returned a `429 Too Many Requests` error: `{"detail": "Rate limit exceeded. Try again later."}`.

### Exercise 4.4: Cost guard implementation
**Approach:** I implemented the cost guard using Redis to track monthly spending for each user to ensure they do not exceed their $10 budget. 

1. **Key Generation:** A unique Redis key is created for each user per month (e.g., `budget:user_id:2026-04`).
2. **Logic:** Before processing an LLM call, the system fetches the current accumulated cost from Redis. It adds the `estimated_cost` to this value.
3. **Validation:** If the total exceeds $10, it returns `False` (triggering a 402 Payment Required error). If it's under budget, it uses `r.incrbyfloat()` to update the total spending in Redis.
4. **Cleanup:** I set a TTL (Time To Live) of 32 days using `r.expire()` on the key so that old tracking data automatically clears out, keeping the Redis instance clean.

---

## Part 5: Scaling & Reliability

### Exercise 5.1-5.5: Implementation notes

* **5.1 Health Checks:** Implemented two distinct probes. The `/health` endpoint is a simple liveness probe that returns `{"status": "ok"}` (HTTP 200) to confirm the container process is running. The `/ready` endpoint is a readiness probe that actually pings Redis and executes a `SELECT 1` on the database; it returns `503 Service Unavailable` if dependencies are down, preventing the load balancer from routing traffic to a broken instance.
* **5.2 Graceful Shutdown:** I bound a handler to the `SIGTERM` signal. When the container orchestrator requests a shutdown, the app stops accepting new HTTP requests, finishes processing active LLM generations, and explicitly closes database and Redis connections before finally exiting. This prevents abruptly severing connections and dropping user messages.
* **5.3 Stateless Design:** Refactored the `conversation_history` from being stored in a local Python dictionary to being stored in Redis (`r.lrange` and `r.rpush`). This guarantees that if a user's first request goes to Agent 1 and their second request goes to Agent 2, Agent 2 can still access the full context of the conversation.
* **5.4 Load Balancing:** By running `docker compose up --scale agent=3`, 3 separate instances of the agent API were spun up. Nginx successfully distributed the `curl` loop requests in a round-robin fashion across the instances (verified by checking `docker compose logs agent`). 
* **5.5 Test Stateless:** When running `test_stateless.py`, I started a conversation, intentionally killed the specific container that handled the request, and sent a follow-up prompt. The Nginx load balancer seamlessly routed the new request to a surviving container, which retrieved the context from Redis and answered correctly. The conversation state remained intact despite the instance failure.