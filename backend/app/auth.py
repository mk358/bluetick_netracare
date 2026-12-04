"""Logins are not real security (classroom project). Role checks happen here
and in the handlers, on every request."""
from typing import Optional

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

SESSIONS: dict[str, dict] = {}  # token -> {"role", "id", "name"}
bearer = HTTPBearer(auto_error=False, description="Paste the token from POST /login")


def current_user(creds: Optional[HTTPAuthorizationCredentials] = Depends(bearer)) -> dict:
    user = SESSIONS.get(creds.credentials) if creds else None
    if not user:
        raise HTTPException(401, "Please log in.")
    return user
