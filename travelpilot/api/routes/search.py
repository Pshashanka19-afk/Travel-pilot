"""Live search routes for hotels, visiting places, restaurants, history, and weather."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query

from travelpilot.db.operations import get_place_search_history, get_search_history
from travelpilot.services.hotel_search import search_hotels_service
from travelpilot.services.places import (
    search_restaurants_service,
    search_visiting_places_service,
)
from travelpilot.services.weather import get_weather_forecast_service

router = APIRouter(prefix="/api", tags=["search & weather"])


@router.get("/search/hotels")
async def search_hotels(
    location: str = Query(..., min_length=1),
    budget: float = Query(..., gt=0.0),
    guest_count: int = Query(default=1, ge=1, le=50),
    min_rating: float = Query(default=1.0, ge=1.0, le=5.0),
    hotel_type: str | None = Query(default=None),
    user_id: str | None = Query(default=None),
    persist: bool = Query(default=True),
    live: bool = Query(default=True),
    limit: int = Query(default=12, ge=1, le=25),
) -> dict[str, Any]:
    """Search real hotels across live providers and optionally persist to MongoDB."""
    result = await search_hotels_service(
        location=location,
        budget=budget,
        guest_count=guest_count,
        min_rating=min_rating,
        hotel_type=hotel_type,
        user_id=user_id,
        persist_search=persist,
        use_live_data=live,
        limit=limit,
    )
    return {"status": "ok", **result}


@router.get("/search/places")
async def search_places(
    location: str = Query(..., min_length=1),
    category: str | None = Query(default=None),
    limit: int = Query(default=10, ge=1, le=25),
    user_id: str | None = Query(default=None),
    persist: bool = Query(default=True),
) -> dict[str, Any]:
    """Search real tourist attractions and visiting places."""
    result = await search_visiting_places_service(
        location=location,
        category=category,
        limit=limit,
        user_id=user_id,
        persist_search=persist,
    )
    return {"status": "ok", **result}


@router.get("/search/restaurants")
async def search_restaurants(
    location: str = Query(..., min_length=1),
    cuisine: str | None = Query(default=None),
    limit: int = Query(default=10, ge=1, le=25),
    user_id: str | None = Query(default=None),
    persist: bool = Query(default=True),
) -> dict[str, Any]:
    """Search real restaurants and cafes."""
    result = await search_restaurants_service(
        location=location,
        cuisine=cuisine,
        limit=limit,
        user_id=user_id,
        persist_search=persist,
    )
    return {"status": "ok", **result}


@router.get("/search/history")
def hotel_search_history(
    user_id: str | None = Query(default=None),
    location: str | None = Query(default=None),
    limit: int = Query(default=10, ge=1, le=100),
) -> dict[str, Any]:
    """Retrieve stored hotel search history."""
    searches = get_search_history(user_id=user_id, location=location, limit=limit)
    return {"status": "ok", "count": len(searches), "searches": searches}


@router.get("/search/places/history")
def place_search_history(
    user_id: str | None = Query(default=None),
    search_type: str | None = Query(default=None, description="places or restaurants"),
    location: str | None = Query(default=None),
    limit: int = Query(default=10, ge=1, le=100),
) -> dict[str, Any]:
    """Retrieve stored visiting-place and restaurant search history."""
    searches = get_place_search_history(
        user_id=user_id,
        search_type=search_type,
        location=location,
        limit=limit,
    )
    return {"status": "ok", "count": len(searches), "searches": searches}


@router.get("/weather")
async def weather_forecast(
    location: str = Query(..., min_length=1),
    start_date: str | None = Query(default=None, description="YYYY-MM-DD"),
    end_date: str | None = Query(default=None, description="YYYY-MM-DD"),
) -> dict[str, Any]:
    """Fetch live weather forecast for a destination and optional date range."""
    forecast = await get_weather_forecast_service(
        location=location,
        start_date=start_date,
        end_date=end_date,
    )
    return {"status": "ok", "forecast": forecast}
