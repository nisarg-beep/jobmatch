"""
Authentication endpoints: signup, login, and "who am I".

These are the entry points for the user profile system. Everything else in
the app (resume upload, chat, fit-check) hangs off the identity these
routes establish.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.auth import (
    create_access_token,
    get_current_user,
    hash_password,
    verify_password,
)
from backend.database import get_db
from backend.models import User
from backend.schemas import TokenResponse, UserCreate, UserLogin, UserResponse
from config import ACCESS_TOKEN_EXPIRE_DAYS

router = APIRouter(tags=["auth"])


def _to_user_response(user: User) -> UserResponse:
    """Builds the public representation of a user (no password hash)."""
    return UserResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        created_at=user.created_at.isoformat() if user.created_at else None,
        has_resume=user.resume_profile is not None,
    )


def _issue_token(user: User) -> TokenResponse:
    """Creates a token response for a freshly authenticated user."""
    return TokenResponse(
        access_token=create_access_token(user),
        token_type="bearer",
        expires_in=ACCESS_TOKEN_EXPIRE_DAYS * 24 * 60 * 60,
        user=_to_user_response(user),
    )


@router.post("/signup", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def signup(payload: UserCreate, db: Annotated[Session, Depends(get_db)]) -> TokenResponse:
    """
    Creates a new account and immediately logs the user in.

    Emails are stored lower-cased so that signups are case-insensitive and
    unique — without this, "Jane@x.com" and "jane@x.com" would be two
    different accounts.
    """
    email = payload.email.lower()

    existing = db.scalar(select(User).where(User.email == email))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with that email already exists. Try logging in.",
        )

    user = User(
        email=email,
        full_name=payload.full_name,
        hashed_password=hash_password(payload.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    return _issue_token(user)


@router.post("/login", response_model=TokenResponse)
def login(payload: UserLogin, db: Annotated[Session, Depends(get_db)]) -> TokenResponse:
    """
    Exchanges an email + password for an access token.

    The same "Invalid email or password" error is returned whether the email
    doesn't exist or the password is wrong — telling the caller which one was
    wrong would let someone enumerate which emails have accounts.
    """
    email = payload.email.lower()
    user = db.scalar(select(User).where(User.email == email))

    if user is None or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    return _issue_token(user)


@router.get("/me", response_model=UserResponse)
def read_current_user(
    user: Annotated[User, Depends(get_current_user)],
) -> UserResponse:
    """
    Returns the currently authenticated user.

    The frontend calls this on app start to check whether a stored token is
    still valid, and to restore the user's name and resume state.
    """
    return _to_user_response(user)
