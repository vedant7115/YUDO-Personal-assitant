"""
Request rate limits (slowapi, in-memory). These sit on top of the daily plan
caps in services/limits.py: plan caps stop a user spending too much per day,
rate limits stop bursts and scripted abuse per minute.

  - every route:  DEFAULT_PER_IP requests per minute per client IP
  - chat:         CHAT_PER_USER per minute per signed-in user
  - upload:       UPLOAD_PER_USER per minute per signed-in user

"Per user" is keyed on a hash of the bearer token, so we never store tokens and
one user cannot use up another user's allowance by faking an id.
Limits are kept in process memory: fine for one instance; a second instance
would need a shared store (Redis), which we deliberately do not run.
Behind Render's proxy, uvicorn must run with --proxy-headers so the real
client IP is used.
"""
import hashlib
import os

from slowapi import Limiter
from slowapi.util import get_remote_address

DEFAULT_PER_IP = "120/minute"
CHAT_PER_USER = "10/minute"
UPLOAD_PER_USER = "5/minute"


def user_or_ip(request) -> str:
    """Rate-limit key: the hashed bearer token if present, else the client IP."""
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer ") and len(auth) > 20:
        return "user:" + hashlib.sha256(auth[7:].encode()).hexdigest()[:24]
    return "ip:" + get_remote_address(request)


limiter = Limiter(
    key_func=get_remote_address,
    default_limits=[DEFAULT_PER_IP],
    enabled=os.getenv("RATE_LIMITS_ENABLED", "1") != "0",
)
