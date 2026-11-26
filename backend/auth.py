"""
Authentication primitives: password hashing, JWT issuing/verification, and the
FastAPI dependencies that resolve a request to a logged-in user.

How the flow works:
  1. POST /auth/signup or /auth/login validates the password, then issues a
     signed JWT containing the user's id.
  2. The frontend stores that token and sends it as `Authorization: Bearer
     <token>` on every subsequent request.
  3. `get_current_user` (used via `Depends`) decodes the token, loads the
     user from the database, and hands the route a real `User` object.

Why a JWT instead of a server-side session: the frontend is a separate SPA
served from a different origin (Vite on :5173, FastAPI on :8000). A bearer
token keeps the two stateless — no session store, no cookie/CORS/CSRF
subtleties — while still giving us a stable user identity to hang
per-user data (like the stored resume) on.
"""

from datetime import datetime, timedelta, timezone
from typing import Annotated

import bcrypt
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from config import ACCESS_TOKEN_EXPIRE_DAYS, JWT_ALGORITHM, JWT_SECRET_KEY
from backend.database import get_db
from backend.models import User

# auto_error=False lets us write our own "optional auth" dependency — the
# bearer scheme is parsed but a missing header doesn't raise immediately.
bearer_scheme = HTTPBearer(auto_error=False)

# bcrypt silently truncates at 72 bytes, and newer versions raise instead.
# We truncate explicitly so the behaviour is intentional and consistent.
_BCRYPT_MAX_BYTES = 72


def _encode_password(password: str) -> bytes:
    return password.encode("utf-8")[:_BCRYPT_MAX_BYTES]


def hash_password(password: str) -> str:
    """
    Hashes a plaintext password with bcrypt and returns it as a string.

    A fresh random salt is embedded in the hash on every call, so two users
    with the same password get different hashes.
    """
    return bcrypt.hashpw(_encode_password(password), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, hashed_password: str) -> bool:
    """
    Checks a plaintext password against a stored bcrypt hash.

    Returns False (rather than raising) on a malformed hash so a corrupted
    row can never crash the login endpoint.
    """
    try:
        return bcrypt.checkpw(
            _encode_password(password),
            hashed_password.encode("utf-8"),
        )
    except (ValueError, TypeError):
        return False


def create_access_token(user: User) -> str:
    """
    Issues a signed JWT for the given user.

    The payload carries the user id as `sub` (the standard subject claim) and
    an absolute expiry. `iat`/`exp` are UTC-aware.
    """
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user.id),
        "email": user.email,
        "iat": now,
        "exp": now + timedelta(days=ACCESS_TOKEN_EXPIRE_DAYS),
    }
    return jwt.encode(payload, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)


def decode_access_token(token: str) -> dict:
    """
    Decodes and verifies a JWT, raising 401 if it's invalid or expired.

    Separated from the dependency so the failure path is a single place.
    """
    try:
        return jwt.decode(token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired. Please log in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
            headers={"WWW-Authenticate": "Bearer"},
        )


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    db: Annotated[Session, Depends(get_db)],
) -> User:
    """
    FastAPI dependency: resolves the request's bearer token to a User.

    Use it on any route that should only be reachable by a logged-in user:
        def my_route(user: Annotated[User, Depends(get_current_user)]): ...
    """
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated. Please log in.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    payload = decode_access_token(credentials.credentials)
    user_id = payload.get("sub")

    if user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = db.get(User, int(user_id))

    if user is None:
        # The token is well-formed but points at a user that no longer
        # exists (deleted account) — treat it as unauthenticated.
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User no longer exists.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return user


def get_current_user_optional(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    db: Annotated[Session, Depends(get_db)],
) -> User | None:
    """
    Like `get_current_user`, but returns None instead of raising when there's
    no valid token.

    Used by routes that are useful to everyone but can personalise their
    output when a user happens to be logged in (e.g. job search enriched with
    the caller's skills).
    """
    if credentials is None or not credentials.credentials:
        return None

    try:
        payload = decode_access_token(credentials.credentials)
    except HTTPException:
        return None

    user_id = payload.get("sub")
    if user_id is None:
        return None

    return db.get(User, int(user_id))
