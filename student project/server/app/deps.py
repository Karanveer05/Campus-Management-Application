"""Auth dependencies. Authorization is always derived from the DB user, never from client input."""
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .database import get_db
from .models import RevokedSession, User
from .security import decode_token

_bearer = HTTPBearer(auto_error=False)


def current_user(creds: HTTPAuthorizationCredentials | None = Depends(_bearer), db: Session = Depends(get_db)) -> User:
    if not creds:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    try:
        payload = decode_token(creds.credentials)
    except jwt.PyJWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired session")
    user = db.get(User, int(payload["sub"]))
    if not user or not user.is_active or user.token_version != payload.get("tv") or (payload.get("sid") and db.get(RevokedSession, payload["sid"])):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session is no longer valid")
    return user


def require_role(role: str):
    def dep(user: User = Depends(current_user)) -> User:
        if user.role != role:
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"This action requires a {role} account")
        return user
    return dep


require_teacher = require_role("teacher")
require_owner = require_role("owner")


def require_admin(user: User = Depends(current_user)) -> User:
    """A teacher marked as admin (ADMIN_EMAILS, scripts.make_admin, or another admin)."""
    if user.role != "teacher" or not user.is_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only an admin can do this")
    return user
require_student = require_role("student")
