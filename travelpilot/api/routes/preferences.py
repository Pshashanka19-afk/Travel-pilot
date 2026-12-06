"""User travel preferences REST routes."""

from __future__ import annotations

from fastapi import APIRouter

from travelpilot.db.connection import RecordNotFoundError
from travelpilot.db.operations import get_user_preferences, save_user_preferences
from travelpilot.models import UserPreferencesInput

router = APIRouter(prefix="/api/preferences", tags=["Preferences"])


@router.put("", summary="Save or update a user's travel preferences")
@router.post("", summary="Save or update a user's travel preferences")
def upsert_preferences(payload: UserPreferencesInput) -> dict[str, object]:
    """Validate and upsert travel preferences in MongoDB."""
    saved = save_user_preferences(
        user_id=payload.user_id,
        preferred_location=payload.preferred_location,
        preferred_hotel_rating=payload.preferred_hotel_rating,
        budget_per_night=payload.budget_per_night,
        preferred_hotel_type=str(payload.preferred_hotel_type),
    )
    return {"status": "ok", "preferences": saved}


@router.get("/{user_id}", summary="Get saved travel preferences for a user")
def read_preferences(user_id: str) -> dict[str, object]:
    """Retrieve stored travel preferences for `user_id`."""
    prefs = get_user_preferences(user_id=user_id)
    if prefs is None:
        raise RecordNotFoundError(f"No saved preferences found for user '{user_id.strip()}'.")
    return {"status": "ok", "preferences": prefs}
