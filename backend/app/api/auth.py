
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from ..db import get_user_by_key

bearer_scheme = HTTPBearer(auto_error=False)


def current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme)
):
    if not credentials:
        raise HTTPException(
            status_code=401,
            detail="Provide a user API key using Authorization: Bearer <key>."
        )

    key = credentials.credentials.strip()

    if not key:
        raise HTTPException(
            status_code=401,
            detail="User API key is missing."
        )

    user = get_user_by_key(key)

    if not user:
        raise HTTPException(
            status_code=401,
            detail="Invalid user API key."
        )

    return user
