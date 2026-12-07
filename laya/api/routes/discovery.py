"""Live travel discovery, weather, search history, and recommendations routes."""

from __future__ import annotations

from fastapi import APIRouter, Query, HTTPException

from laya.db.operations import (
    get_place_search_history,
    get_search_history,
    get_user_preferences,
)
from laya.models import HotelResult
from laya.services.currency import get_live_exchange_rates
from laya.services.hotel_search import search_hotels_service
from laya.services.places import (
    search_restaurants_service,
    search_visiting_places_service,
)
from laya.services.providers.open_travel import suggest_destinations
from laya.services.recommendations import recommend_hotels_for_user
from laya.services.weather import get_weather_forecast_service
from laya.api.schemas import FareSearchRequest
from laya.services.fares import nearby_city, search_fares

router = APIRouter(prefix="/api", tags=["Discovery"])


@router.post("/fares/search", summary="Compare available transport fares")
async def fares_search_endpoint(request: FareSearchRequest) -> dict[str, object]:
    """Return provider-backed fares and explicit availability for selected modes."""
    from datetime import date
    if request.travel_date < date.today():
        raise HTTPException(422, detail="Travel date must be today or a future date.")
    try:
        return {"status": "ok", **await search_fares(origin=request.origin.strip(),
            destination=request.destination.strip(), travel_date=request.travel_date, mode=request.mode)}
    except ValueError as exc:
        raise HTTPException(422, detail=str(exc)) from exc


@router.get("/fares/resolve-origin", summary="Resolve clicked browser location to nearby city")
async def resolve_fare_origin(lat: float = Query(..., ge=-90, le=90), lon: float = Query(..., ge=-180, le=180)) -> dict[str, str]:
    """Reverse geocode a one-time, user-authorized browser position."""
    import httpx
    from laya.services.providers.open_travel import _default_headers
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get("https://nominatim.openstreetmap.org/reverse",
                params={"format": "jsonv2", "lat": lat, "lon": lon, "zoom": 10, "addressdetails": 1}, headers=_default_headers())
            response.raise_for_status()
            body = response.json()
    except httpx.HTTPError as exc:
        raise HTTPException(502, detail="Location lookup is temporarily unavailable. Enter an origin manually.") from exc
    address = body.get("address") or {}
    city = nearby_city(address)
    if not city:
        raise HTTPException(422, detail="Could not resolve this location to a nearby city. Enter an origin manually.")
    return {"origin": str(city), "display_name": str(body.get("display_name") or city)}


@router.get("/search/hotels", summary="Search live hotels and save search history")
async def search_hotels_endpoint(
    location: str = Query(..., min_length=1),
    budget: float = Query(..., gt=0),
    guest_count: int = Query(default=1, ge=1, le=50),
    min_rating: float = Query(default=1.0, ge=1.0, le=5.0),
    hotel_type: str | None = Query(default=None),
    user_id: str | None = Query(default=None),
    persist_search: bool = Query(default=True),
    use_live_data: bool = Query(default=True),
    limit: int = Query(default=12, ge=1, le=25),
) -> dict[str, object]:
    """Search hotels across live providers (Amadeus/Google/OSM) with catalog fallback."""
    result = await search_hotels_service(
        location=location,
        budget=budget,
        guest_count=guest_count,
        min_rating=min_rating,
        hotel_type=hotel_type,
        user_id=user_id,
        persist_search=persist_search,
        use_live_data=use_live_data,
        limit=limit,
    )
    return {"status": "ok", **result}


@router.get("/search/places", summary="Search real visiting places and attractions")
async def search_places_endpoint(
    location: str = Query(..., min_length=1),
    category: str | None = Query(default=None),
    limit: int = Query(default=10, ge=1, le=25),
    user_id: str | None = Query(default=None),
    persist_search: bool = Query(default=True),
) -> dict[str, object]:
    """Search tourist attractions, museums, beaches, forts, and parks."""
    result = await search_visiting_places_service(
        location=location,
        category=category,
        limit=limit,
        user_id=user_id,
        persist_search=persist_search,
    )
    return {"status": "ok", **result}


@router.get("/search/restaurants", summary="Search real restaurants and cafes")
async def search_restaurants_endpoint(
    location: str = Query(..., min_length=1),
    cuisine: str | None = Query(default=None),
    limit: int = Query(default=10, ge=1, le=25),
    user_id: str | None = Query(default=None),
    persist_search: bool = Query(default=True),
) -> dict[str, object]:
    """Search real restaurants and cafes with optional cuisine filter."""
    result = await search_restaurants_service(
        location=location,
        cuisine=cuisine,
        limit=limit,
        user_id=user_id,
        persist_search=persist_search,
    )
    return {"status": "ok", **result}


@router.get("/search/history", summary="Retrieve stored hotel, place, or restaurant search history")
def search_history_endpoint(
    search_kind: str = Query(default="hotels", pattern="^(hotels|places|restaurants)$"),
    user_id: str | None = Query(default=None),
    location: str | None = Query(default=None),
    limit: int = Query(default=10, ge=1, le=100),
) -> dict[str, object]:
    """Retrieve stored search history ordered newest-first."""
    if search_kind == "hotels":
        searches = get_search_history(user_id=user_id, location=location, limit=limit)
    else:
        searches = get_place_search_history(
            user_id=user_id,
            search_type=search_kind,
            location=location,
            limit=limit,
        )
    return {"status": "ok", "search_kind": search_kind, "count": len(searches), "searches": searches}


@router.get("/weather", summary="Get real weather forecast for a destination")
async def weather_endpoint(
    location: str = Query(..., min_length=1),
    start_date: str | None = Query(default=None),
    end_date: str | None = Query(default=None),
) -> dict[str, object]:
    """Fetch daily weather forecast via Open-Meteo."""
    forecast = await get_weather_forecast_service(
        location=location,
        start_date=start_date,
        end_date=end_date,
    )
    return {"status": "ok", "forecast": forecast}


@router.get("/places/suggest", summary="Autocomplete and disambiguate destinations")
async def suggest_places_endpoint(
    q: str = Query(..., min_length=2, max_length=300),
    limit: int = Query(default=6, ge=1, le=10),
) -> dict[str, object]:
    """Return precise location matches (e.g. Mysore India vs others, Nandi Hills India vs Kenya)."""
    suggestions = await suggest_destinations(q, limit=limit)
    return {"status": "ok", "query": q, "count": len(suggestions), "suggestions": suggestions}


@router.get("/currency/rates", summary="Get live multi-currency exchange rates")
async def currency_rates_endpoint(
    base: str = Query(default="USD", min_length=3, max_length=10),
) -> dict[str, object]:
    """Return real-time exchange rates across 12 supported currencies."""
    rates = await get_live_exchange_rates(base)
    return {"status": "ok", **rates}


@router.get("/recommendations/{user_id}", summary="Get personalized hotel recommendations")
async def recommendations_endpoint(
    user_id: str,
    location_override: str | None = Query(default=None),
    max_results: int = Query(default=5, ge=1, le=20),
    include_live: bool = Query(default=False),
) -> dict[str, object]:
    """Score and rank hotels using saved preferences, history, and optional live venues."""
    extra_candidates: list[HotelResult] | None = None
    if include_live:
        prefs = get_user_preferences(user_id)
        history = get_search_history(user_id=user_id, limit=1)
        target_loc = (
            location_override.strip()
            if location_override and location_override.strip()
            else (
                prefs.get("preferred_location")
                if prefs
                else (history[0].get("location") if history else None)
            )
        )
        if target_loc:
            budget = float(prefs["budget_per_night"]) if prefs and prefs.get("budget_per_night") else 250.0
            try:
                live_res = await search_hotels_service(
                    location=str(target_loc),
                    budget=budget,
                    guest_count=1,
                    persist_search=False,
                    use_live_data=True,
                    limit=max(10, max_results),
                )
                extra_candidates = [HotelResult(**h) for h in live_res.get("hotels", [])]
            except Exception:
                extra_candidates = None

    rec = recommend_hotels_for_user(
        user_id=user_id,
        location_override=location_override,
        max_results=max_results,
        extra_candidates=extra_candidates,
    )
    return {"status": "ok", **rec}
