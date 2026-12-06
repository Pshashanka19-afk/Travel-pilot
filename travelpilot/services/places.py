"""Services for searching real visiting places (attractions) and restaurants."""

from __future__ import annotations

import logging
from typing import Any

import httpx
from pymongo.database import Database

from travelpilot.config import get_provider_config
from travelpilot.db.operations import save_place_search
from travelpilot.models import GeoLocation, PlaceResult, RestaurantResult
from travelpilot.services.providers.google_places import (
    fetch_google_places,
    fetch_google_restaurants,
)
from travelpilot.services.providers.open_travel import (
    fetch_osm_restaurants,
    fetch_osm_visiting_places,
    geocode_destination,
)

logger = logging.getLogger(__name__)


async def search_visiting_places_service(
    location: str,
    *,
    category: str | None = None,
    limit: int = 10,
    user_id: str | None = None,
    persist_search: bool = True,
    geo: GeoLocation | None = None,
    db: Database[Any] | None = None,
) -> dict[str, Any]:
    """Search real tourist attractions, landmarks, museums, beaches, and parks."""
    if not location or not location.strip():
        raise ValueError("location must be a non-empty string.")
    if limit < 1 or limit > 25:
        raise ValueError("limit must be between 1 and 25.")

    clean_location = location.strip()
    providers = get_provider_config(reload_env=False)
    places: list[PlaceResult] = []
    source_used = "openstreetmap"
    resolved_location = clean_location

    if providers.has_google_places:
        try:
            places = await fetch_google_places(
                providers.google_places_api_key,
                clean_location,
                category=category,
                limit=limit,
            )
            if places:
                source_used = "google_places"
        except (httpx.HTTPError, ValueError) as exc:
            logger.warning("Google Places attractions lookup failed: %s", exc)

    if not places:
        resolved_geo = geo or await geocode_destination(clean_location)
        resolved_location = resolved_geo.display_name
        places = await fetch_osm_visiting_places(resolved_geo, category=category, limit=limit)
        if any(p.source == "wikipedia" for p in places) and any(
            p.source.startswith("openstreetmap") for p in places
        ):
            source_used = "openstreetmap+wikipedia"
        elif places and places[0].source == "wikipedia":
            source_used = "wikipedia"
        else:
            source_used = "openstreetmap"

    serialized = [p.model_dump() for p in places]
    saved_record: dict[str, Any] | None = None
    if persist_search:
        saved_record = save_place_search(
            search_type="places",
            location=clean_location,
            query_filter=category,
            results=serialized,
            user_id=user_id,
            db=db,
        )

    return {
        "search_id": saved_record["search_id"] if saved_record else None,
        "location": clean_location,
        "resolved_location": resolved_location,
        "category": category,
        "source": source_used,
        "count": len(serialized),
        "places": serialized,
    }


async def search_restaurants_service(
    location: str,
    *,
    cuisine: str | None = None,
    limit: int = 10,
    user_id: str | None = None,
    persist_search: bool = True,
    geo: GeoLocation | None = None,
    db: Database[Any] | None = None,
) -> dict[str, Any]:
    """Search real restaurants and cafes in a destination."""
    if not location or not location.strip():
        raise ValueError("location must be a non-empty string.")
    if limit < 1 or limit > 25:
        raise ValueError("limit must be between 1 and 25.")

    clean_location = location.strip()
    providers = get_provider_config(reload_env=False)
    restaurants: list[RestaurantResult] = []
    source_used = "openstreetmap"
    resolved_location = clean_location

    if providers.has_google_places:
        try:
            restaurants = await fetch_google_restaurants(
                providers.google_places_api_key,
                clean_location,
                cuisine=cuisine,
                limit=limit,
            )
            if restaurants:
                source_used = "google_places"
        except (httpx.HTTPError, ValueError) as exc:
            logger.warning("Google Places restaurant lookup failed: %s", exc)

    if not restaurants:
        resolved_geo = geo or await geocode_destination(clean_location)
        resolved_location = resolved_geo.display_name
        restaurants = await fetch_osm_restaurants(resolved_geo, cuisine=cuisine, limit=limit)
        source_used = "openstreetmap"

    serialized = [r.model_dump() for r in restaurants]
    saved_record: dict[str, Any] | None = None
    if persist_search:
        saved_record = save_place_search(
            search_type="restaurants",
            location=clean_location,
            query_filter=cuisine,
            results=serialized,
            user_id=user_id,
            db=db,
        )

    return {
        "search_id": saved_record["search_id"] if saved_record else None,
        "location": clean_location,
        "resolved_location": resolved_location,
        "cuisine": cuisine,
        "source": source_used,
        "count": len(serialized),
        "restaurants": serialized,
    }
