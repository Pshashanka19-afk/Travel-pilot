"""Hotel recommendation logic driven by MongoDB preferences and search history."""

from __future__ import annotations

from typing import Any

from pymongo.database import Database

from travelpilot.db.operations import get_search_history, get_user_preferences
from travelpilot.models import HotelRecommendation, HotelResult
from travelpilot.services.hotel_search import get_catalog_hotels


def score_hotel(
    hotel: HotelResult,
    *,
    preferred_location: str | None = None,
    preferred_rating: float = 3.5,
    budget_per_night: float | None = None,
    preferred_hotel_type: str = "any",
    recent_locations: set[str] | None = None,
) -> HotelRecommendation:
    """Compute an explainable 0-100 suitability score for a hotel."""
    score = 0.0
    reasons: list[str] = []

    if preferred_location and preferred_location.lower() in hotel.location.lower():
        score += 35.0
        reasons.append(f"Matches preferred location '{preferred_location}'.")
    elif recent_locations and any(loc in hotel.location.lower() for loc in recent_locations):
        score += 20.0
        reasons.append("Matches a location from your recent search history.")

    if hotel.rating is not None:
        if hotel.rating >= preferred_rating:
            rating_bonus = min(30.0, 20.0 + (hotel.rating - preferred_rating) * 10.0)
            score += rating_bonus
            reasons.append(f"Meets rating target ({hotel.rating:.1f} >= {preferred_rating:.1f}).")
        else:
            score += max(0.0, 15.0 - (preferred_rating - hotel.rating) * 10.0)
    else:
        score += 12.0
        reasons.append("Live venue match (star rating not listed by provider).")

    if budget_per_night is not None and budget_per_night > 0:
        if hotel.price_per_night is not None:
            if hotel.price_per_night <= budget_per_night:
                savings_ratio = (budget_per_night - hotel.price_per_night) / budget_per_night
                score += 20.0 + min(5.0, savings_ratio * 10.0)
                reasons.append(
                    f"Within nightly budget (${hotel.price_per_night:.0f} <= ${budget_per_night:.0f})."
                )
            elif hotel.price_per_night <= budget_per_night * 1.15:
                score += 8.0
                reasons.append("Slightly above nightly budget (within 15%).")
        else:
            score += 10.0

    pref_type = preferred_hotel_type.strip().lower()
    if pref_type == "any" or hotel.hotel_type.lower() == pref_type:
        score += 10.0
        if pref_type != "any":
            reasons.append(f"Matches preferred hotel type '{pref_type}'.")

    bounded_score = round(min(100.0, max(0.0, score)), 2)
    return HotelRecommendation(hotel=hotel, score=bounded_score, reasons=reasons)


def recommend_hotels_for_user(
    user_id: str,
    *,
    location_override: str | None = None,
    max_results: int = 5,
    extra_candidates: list[HotelResult] | None = None,
    db: Database[Any] | None = None,
) -> dict[str, Any]:
    """Generate personalized hotel recommendations using stored preferences and search history."""
    if not user_id or not user_id.strip():
        raise ValueError("user_id must be a non-empty string.")
    if max_results < 1 or max_results > 20:
        raise ValueError("max_results must be between 1 and 20.")

    clean_user_id = user_id.strip()
    preferences = get_user_preferences(clean_user_id, db=db)
    history = get_search_history(user_id=clean_user_id, limit=5, db=db)

    recent_locations = {
        str(item.get("location", "")).strip().lower()
        for item in history
        if item.get("location")
    }

    target_location = (
        location_override.strip()
        if location_override and location_override.strip()
        else (preferences.get("preferred_location") if preferences else None)
    )
    target_rating = (
        float(preferences["preferred_hotel_rating"]) if preferences else 4.0
    )
    target_budget = (
        float(preferences["budget_per_night"]) if preferences else None
    )
    target_type = (
        str(preferences.get("preferred_hotel_type", "any")) if preferences else "any"
    )

    candidates = list(extra_candidates) if extra_candidates else []
    if not candidates:
        # Also gather hotels saved in recent search history for this destination
        seen_ids: set[str] = set()
        for entry in history:
            for raw in entry.get("search_results", []):
                if isinstance(raw, dict) and raw.get("hotel_id") not in seen_ids:
                    try:
                        candidates.append(HotelResult(**raw))
                        seen_ids.add(str(raw["hotel_id"]))
                    except Exception:
                        pass
        for cat in get_catalog_hotels():
            if cat.hotel_id not in seen_ids:
                candidates.append(cat)

    if target_location:
        filtered = [
            hotel
            for hotel in candidates
            if target_location.lower() in hotel.location.lower()
        ]
        if filtered:
            candidates = filtered

    scored = [
        score_hotel(
            hotel,
            preferred_location=target_location,
            preferred_rating=target_rating,
            budget_per_night=target_budget,
            preferred_hotel_type=target_type,
            recent_locations=recent_locations,
        )
        for hotel in candidates
    ]
    scored.sort(
        key=lambda rec: (
            -rec.score,
            -(rec.hotel.rating or 0.0),
            rec.hotel.price_per_night or float("inf"),
        )
    )

    top_recommendations = [rec.model_dump() for rec in scored[:max_results]]
    return {
        "user_id": clean_user_id,
        "used_saved_preferences": preferences is not None,
        "recent_search_count": len(history),
        "recommendations": top_recommendations,
    }
