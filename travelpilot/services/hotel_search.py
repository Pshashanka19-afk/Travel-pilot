"""Hotel search service routing across Amadeus, Google Places, OpenStreetMap, and catalog fallback."""

from __future__ import annotations

import logging
from typing import Any

import httpx
from pymongo.database import Database

from travelpilot.config import get_provider_config
from travelpilot.db.operations import save_hotel_search
from travelpilot.models import GeoLocation, HotelResult
from travelpilot.services.providers.amadeus import fetch_amadeus_hotels
from travelpilot.services.providers.google_places import fetch_google_hotels
from travelpilot.services.providers.open_travel import (
    extract_location_candidates,
    fetch_osm_hotels,
    geocode_destination,
)

logger = logging.getLogger(__name__)

# Curated fallback catalog used when live providers are disabled or unavailable.
_CATALOG_HOTELS: list[dict[str, Any]] = [
    {
        "hotel_id": "htl_goa_01",
        "name": "Taj Fort Aguada Resort & Spa",
        "location": "Goa, India",
        "rating": 4.8,
        "price_per_night": 220.0,
        "hotel_type": "resort",
        "amenities": ["Beachfront", "Pool", "Spa", "Wi-Fi", "Breakfast"],
    },
    {
        "hotel_id": "htl_goa_02",
        "name": "Casa Candolim Boutique Stay",
        "location": "Goa, India",
        "rating": 4.4,
        "price_per_night": 95.0,
        "hotel_type": "boutique",
        "amenities": ["Pool", "Wi-Fi", "Airport Shuttle", "Breakfast"],
    },
    {
        "hotel_id": "htl_goa_03",
        "name": "Palm Grove Budget Inn",
        "location": "Goa, India",
        "rating": 3.9,
        "price_per_night": 48.0,
        "hotel_type": "budget",
        "amenities": ["Wi-Fi", "Air Conditioning"],
    },
    {
        "hotel_id": "htl_par_01",
        "name": "Hotel Le Marais Elegance",
        "location": "Paris, France",
        "rating": 4.6,
        "price_per_night": 240.0,
        "hotel_type": "boutique",
        "amenities": ["Central Location", "Wi-Fi", "Concierge", "Breakfast"],
    },
    {
        "hotel_id": "htl_par_02",
        "name": "Seine Horizon Business Suites",
        "location": "Paris, France",
        "rating": 4.3,
        "price_per_night": 175.0,
        "hotel_type": "business",
        "amenities": ["Workspace", "Gym", "Wi-Fi", "Metro Access"],
    },
    {
        "hotel_id": "htl_tok_01",
        "name": "Shinjuku Sky Luxury Hotel",
        "location": "Tokyo, Japan",
        "rating": 4.7,
        "price_per_night": 260.0,
        "hotel_type": "luxury",
        "amenities": ["City View", "Spa", "Gym", "Wi-Fi", "Rail Access"],
    },
    {
        "hotel_id": "htl_tok_02",
        "name": "Asakusa Cozy Capsule & Stay",
        "location": "Tokyo, Japan",
        "rating": 4.2,
        "price_per_night": 75.0,
        "hotel_type": "budget",
        "amenities": ["Wi-Fi", "Laundry", "24h Desk"],
    },
    {
        "hotel_id": "htl_blr_01",
        "name": "Indiranagar Garden Boutique",
        "location": "Bengaluru, India",
        "rating": 4.5,
        "price_per_night": 110.0,
        "hotel_type": "boutique",
        "amenities": ["Wi-Fi", "Breakfast", "Workspace", "Cafe"],
    },
    {
        "hotel_id": "htl_blr_02",
        "name": "TechPark Executive Suites",
        "location": "Bengaluru, India",
        "rating": 4.3,
        "price_per_night": 135.0,
        "hotel_type": "business",
        "amenities": ["Conference Room", "Gym", "Wi-Fi", "Airport Transfer"],
    },
    {
        "hotel_id": "htl_lon_01",
        "name": "Kensington Heritage Hotel",
        "location": "London, UK",
        "rating": 4.6,
        "price_per_night": 230.0,
        "hotel_type": "luxury",
        "amenities": ["Concierge", "Wi-Fi", "Breakfast", "Park View"],
    },
    {
        "hotel_id": "htl_nyc_01",
        "name": "Midtown Loft Residences",
        "location": "New York, USA",
        "rating": 4.4,
        "price_per_night": 250.0,
        "hotel_type": "apartment",
        "amenities": ["Kitchenette", "Wi-Fi", "Gym", "Subway Access"],
    },
    {
        "hotel_id": "htl_dxb_01",
        "name": "Marina Oasis Resort",
        "location": "Dubai, UAE",
        "rating": 4.8,
        "price_per_night": 290.0,
        "hotel_type": "resort",
        "amenities": ["Private Beach", "Pool", "Spa", "Wi-Fi"],
    },
]


def get_catalog_hotels() -> list[HotelResult]:
    """Return validated hotel entries from the built-in catalog."""
    return [HotelResult(**entry, source="curated_catalog") for entry in _CATALOG_HOTELS]


async def _fetch_external_hotels(
    api_url: str,
    location: str,
    budget: float,
    guest_count: int,
) -> list[HotelResult]:
    """Query a custom external hotel search HTTP endpoint via HTTPX."""
    async with httpx.AsyncClient(timeout=8.0) as client:
        response = await client.get(
            api_url,
            params={
                "location": location,
                "max_price": budget,
                "guests": guest_count,
            },
        )
        response.raise_for_status()
        payload = response.json()

    raw_items = payload.get("hotels", payload) if isinstance(payload, dict) else payload
    if not isinstance(raw_items, list):
        return []

    results: list[HotelResult] = []
    for item in raw_items:
        if isinstance(item, dict):
            results.append(HotelResult(**item, source="external_api"))
    return results


def filter_catalog_hotels(
    location: str,
    budget: float,
    min_rating: float = 1.0,
    hotel_type: str | None = None,
) -> list[HotelResult]:
    """Filter curated catalog hotels by location, budget, rating, and type."""
    needle = location.strip().lower()
    normalized_type = hotel_type.strip().lower() if hotel_type else None

    matches: list[HotelResult] = []
    for hotel in get_catalog_hotels():
        if needle and needle not in hotel.location.lower():
            continue
        if hotel.price_per_night is not None and hotel.price_per_night > budget:
            continue
        if hotel.rating is not None and hotel.rating < min_rating:
            continue
        if normalized_type and normalized_type != "any" and hotel.hotel_type.lower() != normalized_type:
            continue
        matches.append(hotel)

    matches.sort(key=lambda item: (-(item.rating or 0.0), item.price_per_night or float("inf")))
    return matches


def _filter_live_hotels(
    hotels: list[HotelResult],
    budget: float,
    min_rating: float,
) -> list[HotelResult]:
    """Filter live hotels on budget/rating when the provider supplies those fields."""
    filtered: list[HotelResult] = []
    for hotel in hotels:
        if hotel.price_per_night is not None and hotel.price_per_night > budget:
            continue
        if hotel.rating is not None and hotel.rating < min_rating:
            continue
        filtered.append(hotel)

    filtered.sort(
        key=lambda item: (
            item.price_per_night is None,
            -(item.rating or 0.0),
            item.price_per_night or float("inf"),
        )
    )
    return filtered


async def search_hotels_service(
    location: str,
    budget: float,
    guest_count: int = 1,
    *,
    min_rating: float = 1.0,
    hotel_type: str | None = None,
    user_id: str | None = None,
    persist_search: bool = True,
    use_live_data: bool = True,
    limit: int = 12,
    geo: GeoLocation | None = None,
    db: Database[Any] | None = None,
) -> dict[str, Any]:
    """Search hotels across live providers (Amadeus, Google Places, OpenStreetMap) and fallback catalog."""
    if not location or not location.strip():
        raise ValueError("location must be a non-empty string.")
    if budget <= 0:
        raise ValueError("budget must be greater than zero.")
    if guest_count < 1:
        raise ValueError("guest_count must be at least 1.")

    clean_location = location.strip()
    providers = get_provider_config(reload_env=False)
    hotels: list[HotelResult] = []
    source_used = "curated_catalog"

    if providers.hotel_api_url:
        try:
            hotels = await _fetch_external_hotels(
                providers.hotel_api_url,
                clean_location,
                budget,
                guest_count,
            )
            if hotels:
                source_used = "external_api"
        except (httpx.HTTPError, ValueError) as exc:
            logger.warning("External hotel API unavailable: %s", exc)

    if not hotels and use_live_data:
        resolved_geo = geo
        if providers.has_amadeus:
            try:
                resolved_geo = resolved_geo or await geocode_destination(clean_location)
                hotels = await fetch_amadeus_hotels(
                    client_id=providers.amadeus_client_id,
                    client_secret=providers.amadeus_client_secret,
                    base_url=providers.amadeus_base_url,
                    geo=resolved_geo,
                    guest_count=guest_count,
                    limit=limit,
                )
                hotels = _filter_live_hotels(hotels, budget, min_rating)
                if hotels:
                    source_used = "amadeus"
            except (httpx.HTTPError, ValueError) as exc:
                logger.warning("Amadeus hotel search failed: %s", exc)

        if not hotels and providers.has_google_places:
            try:
                hotels = await fetch_google_hotels(
                    providers.google_places_api_key,
                    clean_location,
                    hotel_type=hotel_type,
                    limit=limit,
                )
                hotels = _filter_live_hotels(hotels, budget, min_rating)
                if hotels:
                    source_used = "google_places"
            except (httpx.HTTPError, ValueError) as exc:
                logger.warning("Google Places hotel search failed: %s", exc)

        if not hotels:
            try:
                resolved_geo = resolved_geo or await geocode_destination(clean_location)
                hotels = await fetch_osm_hotels(resolved_geo, hotel_type=hotel_type, limit=limit)
                hotels = _filter_live_hotels(hotels, budget, min_rating)
                if hotels:
                    source_used = "openstreetmap"
            except (httpx.HTTPError, ValueError) as exc:
                logger.warning("OpenStreetMap hotel search failed: %s", exc)

    if not hotels:
        candidates = [clean_location, *extract_location_candidates(clean_location)]
        for candidate in candidates:
            hotels = filter_catalog_hotels(
                location=candidate,
                budget=budget,
                min_rating=min_rating,
                hotel_type=hotel_type,
            )[:limit]
            if hotels:
                break
        source_used = "curated_catalog"

    serialized_results = [hotel.model_dump() for hotel in hotels]

    saved_record: dict[str, Any] | None = None
    if persist_search:
        saved_record = save_hotel_search(
            location=clean_location,
            budget=budget,
            guest_count=guest_count,
            search_results=serialized_results,
            user_id=user_id,
            db=db,
        )

    return {
        "search_id": saved_record["search_id"] if saved_record else None,
        "location": clean_location,
        "budget": budget,
        "guest_count": guest_count,
        "source": source_used,
        "pricing_note": (
            "Live OpenStreetMap venues do not include room prices; add AMADEUS_* or GOOGLE_PLACES_API_KEY in .env for live nightly rates."
            if source_used == "openstreetmap"
            else None
        ),
        "count": len(serialized_results),
        "hotels": serialized_results,
    }
