from fastapi import Header, HTTPException
from ..db import get_user_by_key

def current_user(authorization: str | None = Header(default=None)):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Provide a user API key using Authorization: Bearer <key>.")
    key = authorization[7:].strip()
    if not key:
        raise HTTPException(status_code=401, detail="User API key is missing.")
    user = get_user_by_key(key)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid user API key.")
    return user
