"""Authentication REST routes (Sign Up, Sign In, Current User, Sign Out)."""

from __future__ import annotations

from fastapi import APIRouter, Header, status

from travelpilot.api.schemas import LoginRequest, ProfileUpdateRequest, RegisterRequest
from travelpilot.services.auth import (
    AuthenticationError,
    get_user_from_token,
    login_user,
    register_user,
    revoke_token,
    update_user_profile,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


def extract_bearer_token(authorization: str | None) -> str | None:
    """Parse `Bearer <token>` from an Authorization header if present."""
    if not authorization:
        return None
    parts = authorization.strip().split(" ", 1)
    if len(parts) == 2 and parts[0].lower() == "bearer" and parts[1].strip():
        return parts[1].strip()
    return None


@router.post("/register", status_code=status.HTTP_201_CREATED, summary="Create a TravelPilot account")
def register_endpoint(payload: RegisterRequest) -> dict[str, object]:
    """Register a new user in MongoDB Atlas and return a session token."""
    result = register_user(
        name=payload.name,
        email=payload.email,
        password=payload.password,
        gender=payload.gender,
    )
    return {"status": "ok", **result}


@router.post("/login", summary="Sign in with email/user ID and password")
def login_endpoint(payload: LoginRequest) -> dict[str, object]:
    """Authenticate an existing user and issue a session token."""
    result = login_user(
        identifier=payload.email,
        password=payload.password,
    )
    return {"status": "ok", **result}


@router.get("/me", summary="Get currently authenticated user profile")
def me_endpoint(authorization: str | None = Header(default=None)) -> dict[str, object]:
    """Verify Bearer token and return the signed-in user profile."""
    token = extract_bearer_token(authorization)
    if not token:
        raise AuthenticationError("Authentication required. Please sign in.")
    user = get_user_from_token(token)
    return {"status": "ok", "user": user}


@router.patch("/profile", summary="Update authenticated user profile or AI guide persona")
def update_profile_endpoint(
    payload: ProfileUpdateRequest,
    authorization: str | None = Header(default=None),
) -> dict[str, object]:
    """Update the signed-in user's name or AI guide gender persona."""
    token = extract_bearer_token(authorization)
    if not token:
        raise AuthenticationError("Authentication required. Please sign in.")
    user = get_user_from_token(token)
    updated = update_user_profile(
        str(user["user_id"]),
        name=payload.name,
        gender=payload.gender,
    )
    return {"status": "ok", "user": updated}


@router.post("/logout", summary="Sign out and revoke the active session token")
def logout_endpoint(authorization: str | None = Header(default=None)) -> dict[str, object]:
    """Revoke the current session token."""
    token = extract_bearer_token(authorization)
    if token:
        revoke_token(token)
    return {"status": "ok", "message": "Signed out."}
