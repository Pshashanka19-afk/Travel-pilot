"""Smart trip itinerary builder combining real hotels, places, restaurants, and weather."""

from __future__ import annotations

import asyncio
import logging
from datetime import date, timedelta
from typing import Any

from pymongo.database import Database

from travelpilot.db.connection import RecordNotFoundError
from travelpilot.db.operations import get_trip, get_user_preferences, save_trip_itinerary
from travelpilot.models import ItineraryItem
from travelpilot.services.hotel_search import search_hotels_service
from travelpilot.services.places import search_restaurants_service, search_visiting_places_service
from travelpilot.services.weather import get_weather_forecast_service

logger = logging.getLogger(__name__)


def _clip_text(value: Any, max_len: int) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    return text if len(text) <= max_len else text[: max_len - 1].rstrip() + "…"


async def build_trip_itinerary_service(
    trip_id: str,
    *,
    user_id: str | None = None,
    cuisine_preference: str | None = None,
    place_category: str | None = None,
    include_weather: bool = True,
    max_days: int = 10,
    db: Database[Any] | None = None,
) -> dict[str, Any]:
    """Build and save a day-by-day trip itinerary in MongoDB using live destination data."""
    if not trip_id or not trip_id.strip():
        raise ValueError("trip_id must be a non-empty string.")
    if max_days < 1 or max_days > 30:
        raise ValueError("max_days must be between 1 and 30.")

    trip = get_trip(trip_id.strip(), user_id=user_id, db=db)
    if trip is None:
        raise RecordNotFoundError(f"Trip '{trip_id.strip()}' was not found.")

    trip_user_id = str(trip["user_id"])
    destination = str(trip["destination"])
    start_dt = date.fromisoformat(str(trip["start_date"]))
    end_dt = date.fromisoformat(str(trip["end_date"]))
    num_days = min(max_days, max(1, (end_dt - start_dt).days + 1))

    prefs = get_user_preferences(trip_user_id, db=db)
    nightly_budget = (
        float(prefs["budget_per_night"])
        if prefs and prefs.get("budget_per_night")
        else max(50.0, float(trip["total_budget"]) / num_days)
    )
    preferred_hotel_type = str(prefs.get("preferred_hotel_type", "any")) if prefs else None

    async def _safe_weather() -> list[dict[str, Any]]:
        if not include_weather:
            return []
        try:
            wx = await get_weather_forecast_service(
                destination,
                start_date=start_dt.isoformat(),
                end_date=end_dt.isoformat(),
            )
            return list(wx.get("days") or [])
        except Exception as exc:
            logger.warning("Weather lookup skipped for itinerary: %s", exc)
            return []

    async def _safe_places() -> list[dict[str, Any]]:
        try:
            res = await search_visiting_places_service(
                destination,
                category=place_category,
                limit=min(25, num_days * 2 + 4),
                user_id=trip_user_id,
                persist_search=False,
                db=db,
            )
            items = list(res.get("places") or [])
            if place_category and len(items) < num_days * 2:
                extra = await search_visiting_places_service(
                    destination,
                    limit=min(25, num_days * 2 + 4),
                    user_id=trip_user_id,
                    persist_search=False,
                    db=db,
                )
                seen = {str(p.get("name", "")).lower() for p in items}
                for p in extra.get("places") or []:
                    if str(p.get("name", "")).lower() not in seen:
                        items.append(p)
                        seen.add(str(p.get("name", "")).lower())
            return items
        except Exception as exc:
            logger.warning("Places lookup skipped for itinerary: %s", exc)
            return []

    async def _safe_restaurants() -> list[dict[str, Any]]:
        try:
            res = await search_restaurants_service(
                destination,
                cuisine=cuisine_preference,
                limit=min(15, num_days + 3),
                user_id=trip_user_id,
                persist_search=False,
                db=db,
            )
            return list(res.get("restaurants") or [])
        except Exception as exc:
            logger.warning("Restaurants lookup skipped for itinerary: %s", exc)
            return []

    hotels_res, places, restaurants, weather_days = await asyncio.gather(
        search_hotels_service(
            location=destination,
            budget=nightly_budget,
            guest_count=int(trip["number_of_travellers"]),
            hotel_type=preferred_hotel_type,
            user_id=trip_user_id,
            persist_search=False,
            limit=5,
            db=db,
        ),
        _safe_places(),
        _safe_restaurants(),
        _safe_weather(),
    )

    hotels = list(hotels_res.get("hotels") or [])
    selected_hotel = hotels[0] if hotels else None

    items: list[ItineraryItem] = []
    if selected_hotel:
        items.append(
            ItineraryItem(
                day_number=1,
                date=start_dt.isoformat(),
                time_slot="stay",
                item_type="hotel",
                title=str(selected_hotel["name"]),
                location=selected_hotel.get("address") or destination,
                notes=f"Suggested stay ({selected_hotel.get('source', 'live')})",
                details=selected_hotel,
            )
        )

    place_idx = 0
    rest_idx = 0
    for day_offset in range(num_days):
        day_num = day_offset + 1
        current_date = (start_dt + timedelta(days=day_offset)).isoformat()

        for slot in ("morning", "afternoon"):
            if place_idx < len(places):
                place = places[place_idx]
                place_idx += 1
                items.append(
                    ItineraryItem(
                        day_number=day_num,
                        date=current_date,
                        time_slot=slot,
                        item_type="place",
                        title=_clip_text(place["name"], 450) or "Local Landmark",
                        location=_clip_text(place.get("address") or destination, 1500),
                        notes=_clip_text(
                            place.get("description") or f"Category: {place.get('category', 'attraction')}",
                            3500,
                        ),
                        details=place,
                    )
                )

        if rest_idx < len(restaurants):
            rest = restaurants[rest_idx]
            rest_idx += 1
            items.append(
                ItineraryItem(
                    day_number=day_num,
                    date=current_date,
                    time_slot="evening",
                    item_type="restaurant",
                    title=_clip_text(rest["name"], 450) or "Local Restaurant",
                    location=_clip_text(rest.get("address") or destination, 1500),
                    notes=_clip_text(
                        f"Cuisine: {rest['cuisine']}" if rest.get("cuisine") else "Local dining",
                        1500,
                    ),
                    details=rest,
                )
            )

    return save_trip_itinerary(
        trip_id=str(trip["trip_id"]),
        user_id=trip_user_id,
        destination=destination,
        start_date=str(trip["start_date"]),
        end_date=str(trip["end_date"]),
        selected_hotel=selected_hotel,
        items=items,
        weather_summary=weather_days,
        db=db,
    )
