"""Unit tests for live travel providers (OSM, Wikipedia, Open-Meteo, Google Places, Amadeus) and itinerary builder."""

from __future__ import annotations

import asyncio
import json
from typing import Any

import pytest

from tests.conftest import MockDatabase
from travelpilot.db import create_trip
from travelpilot.models import (
    GeoLocation,
    HotelResult,
    PlaceResult,
    RestaurantResult,
    WeatherDay,
    WeatherForecast,
)
from travelpilot.server import mcp
from travelpilot.services.hotel_search import search_hotels_service
from travelpilot.services.places import (
    search_restaurants_service,
    search_visiting_places_service,
)


def _extract_payload(call_result: Any) -> dict[str, Any]:
    if getattr(call_result, "structuredContent", None):
        return dict(call_result.structuredContent)
    return json.loads(call_result.content[0].text)


def test_hotel_search_uses_osm_live_provider_when_no_api_keys(
    mock_db: MockDatabase,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("GOOGLE_PLACES_API_KEY", raising=False)
    monkeypatch.delenv("AMADEUS_CLIENT_ID", raising=False)
    monkeypatch.delenv("AMADEUS_CLIENT_SECRET", raising=False)
    monkeypatch.delenv("TRAVELPILOT_HOTEL_API_URL", raising=False)

    geo = GeoLocation(
        query="Goa",
        display_name="Goa, India",
        latitude=15.3004,
        longitude=74.0855,
        bounding_box=[14.75, 15.80, 73.67, 74.33],
    )

    async def fake_geo(location: str) -> GeoLocation:
        return geo

    async def fake_osm_hotels(g: GeoLocation, *, hotel_type=None, limit=12):
        return [
            HotelResult(
                hotel_id="osm_n_101",
                name="Hotel Grande Delmon",
                location=g.display_name,
                hotel_type="hotel",
                latitude=15.49,
                longitude=73.82,
                source="openstreetmap_nominatim",
            )
        ]

    monkeypatch.setattr("travelpilot.services.hotel_search.geocode_destination", fake_geo)
    monkeypatch.setattr("travelpilot.services.hotel_search.fetch_osm_hotels", fake_osm_hotels)

    res = asyncio.run(
        search_hotels_service("Goa", 200.0, 2, user_id="u_osm", db=mock_db)
    )
    assert res["source"] == "openstreetmap"
    assert res["count"] == 1
    assert res["hotels"][0]["name"] == "Hotel Grande Delmon"
    assert res["pricing_note"] is not None


def test_hotel_search_prefers_amadeus_when_configured(
    mock_db: MockDatabase,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("AMADEUS_CLIENT_ID", "demo_id")
    monkeypatch.setenv("AMADEUS_CLIENT_SECRET", "demo_secret")
    monkeypatch.delenv("TRAVELPILOT_HOTEL_API_URL", raising=False)

    geo = GeoLocation(
        query="Paris",
        display_name="Paris, France",
        latitude=48.8566,
        longitude=2.3522,
    )

    async def fake_geo(location: str) -> GeoLocation:
        return geo

    async def fake_amadeus(**kwargs):
        return [
            HotelResult(
                hotel_id="amadeus_PAR123",
                name="Hotel Lutetia",
                location="Paris, France",
                price_per_night=280.0,
                currency="EUR",
                hotel_type="hotel",
                source="amadeus",
            )
        ]

    monkeypatch.setattr("travelpilot.services.hotel_search.geocode_destination", fake_geo)
    monkeypatch.setattr("travelpilot.services.hotel_search.fetch_amadeus_hotels", fake_amadeus)

    res = asyncio.run(
        search_hotels_service("Paris", 350.0, 2, user_id="u_ama", db=mock_db)
    )
    assert res["source"] == "amadeus"
    assert res["hotels"][0]["price_per_night"] == 280.0
    assert res["hotels"][0]["currency"] == "EUR"


def test_places_and_restaurants_prefer_google_places_when_key_set(
    mock_db: MockDatabase,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GOOGLE_PLACES_API_KEY", "fake_google_key")

    async def fake_gp_places(key: str, location: str, *, category=None, limit=10):
        return [
            PlaceResult(
                place_id="gp_1",
                name="Fort Aguada",
                category="historic",
                location=location,
                rating=4.6,
                source="google_places",
            )
        ]

    async def fake_gp_rest(key: str, location: str, *, cuisine=None, limit=10):
        return [
            RestaurantResult(
                restaurant_id="gp_r1",
                name="Fisherman's Wharf",
                cuisine="seafood",
                location=location,
                rating=4.5,
                price_level="$$",
                source="google_places",
            )
        ]

    monkeypatch.setattr("travelpilot.services.places.fetch_google_places", fake_gp_places)
    monkeypatch.setattr("travelpilot.services.places.fetch_google_restaurants", fake_gp_rest)

    places_res = asyncio.run(
        search_visiting_places_service("Goa", user_id="u_gp", db=mock_db)
    )
    assert places_res["source"] == "google_places"
    assert places_res["places"][0]["name"] == "Fort Aguada"

    rest_res = asyncio.run(
        search_restaurants_service("Goa", cuisine="seafood", user_id="u_gp", db=mock_db)
    )
    assert rest_res["source"] == "google_places"
    assert rest_res["restaurants"][0]["name"] == "Fisherman's Wharf"


def test_mcp_places_restaurants_weather_and_itinerary_tools(
    mock_db: MockDatabase,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    create_trip(
        trip_id="trip_it_mcp",
        user_id="user_it",
        destination="Goa, India",
        start_date="2026-12-20",
        end_date="2026-12-21",
        number_of_travellers=2,
        total_budget=900.0,
        db=mock_db,
    )

    geo = GeoLocation(
        query="Goa, India",
        display_name="Goa, India",
        latitude=15.3004,
        longitude=74.0855,
    )

    async def fake_geo(location: str) -> GeoLocation:
        return geo

    async def fake_osm_places(g: GeoLocation, *, category=None, limit=12):
        return [
            PlaceResult(place_id="p1", name="Palolem Beach", category="beach", location=g.display_name),
            PlaceResult(place_id="p2", name="Aguada Fort", category="fort", location=g.display_name),
            PlaceResult(place_id="p3", name="Goa Museum", category="museum", location=g.display_name),
        ]

    async def fake_osm_rest(g: GeoLocation, *, cuisine=None, limit=12):
        return [
            RestaurantResult(restaurant_id="r1", name="Evergreen Restaurant", cuisine="indian", location=g.display_name),
            RestaurantResult(restaurant_id="r2", name="Matsya Restaurant", cuisine="seafood", location=g.display_name),
        ]

    async def fake_osm_hotels(g: GeoLocation, *, hotel_type=None, limit=12):
        return [
            HotelResult(hotel_id="h1", name="Taj Fort Aguada", location=g.display_name, hotel_type="resort")
        ]

    async def fake_weather(g: GeoLocation, *, start_date=None, end_date=None):
        return WeatherForecast(
            location=g.display_name,
            latitude=g.latitude,
            longitude=g.longitude,
            timezone="Asia/Kolkata",
            is_exact_date_match=True,
            days=[
                WeatherDay(date="2026-12-20", weather_summary="Clear sky", temp_min_c=22.0, temp_max_c=31.0),
                WeatherDay(date="2026-12-21", weather_summary="Partly cloudy", temp_min_c=23.0, temp_max_c=30.0),
            ],
        )

    monkeypatch.delenv("GOOGLE_PLACES_API_KEY", raising=False)
    monkeypatch.delenv("AMADEUS_CLIENT_ID", raising=False)
    monkeypatch.delenv("AMADEUS_CLIENT_SECRET", raising=False)
    monkeypatch.setattr("travelpilot.services.hotel_search.geocode_destination", fake_geo)
    monkeypatch.setattr("travelpilot.services.hotel_search.fetch_osm_hotels", fake_osm_hotels)
    monkeypatch.setattr("travelpilot.services.places.geocode_destination", fake_geo)
    monkeypatch.setattr("travelpilot.services.places.fetch_osm_visiting_places", fake_osm_places)
    monkeypatch.setattr("travelpilot.services.places.fetch_osm_restaurants", fake_osm_rest)
    monkeypatch.setattr("travelpilot.services.weather.geocode_destination", fake_geo)
    monkeypatch.setattr("travelpilot.services.weather.fetch_open_weather", fake_weather)

    p_res = _extract_payload(
        asyncio.run(mcp.call_tool("search_visiting_places", {"location": "Goa", "user_id": "user_it"}))
    )
    assert p_res["status"] == "ok"
    assert p_res["count"] == 3

    r_res = _extract_payload(
        asyncio.run(mcp.call_tool("search_restaurants", {"location": "Goa", "user_id": "user_it"}))
    )
    assert r_res["status"] == "ok"
    assert r_res["count"] == 2

    w_res = _extract_payload(
        asyncio.run(mcp.call_tool("get_weather_forecast", {"location": "Goa"}))
    )
    assert w_res["status"] == "ok"
    assert len(w_res["forecast"]["days"]) == 2

    it_res = _extract_payload(
        asyncio.run(mcp.call_tool("build_trip_itinerary", {"trip_id": "trip_it_mcp"}))
    )
    assert it_res["status"] == "ok"
    assert it_res["itinerary"]["selected_hotel"]["name"] == "Taj Fort Aguada"
    assert len(it_res["itinerary"]["items"]) >= 4

    get_it_res = _extract_payload(
        asyncio.run(mcp.call_tool("get_trip_itinerary", {"trip_id": "trip_it_mcp"}))
    )
    assert get_it_res["status"] == "ok"
    assert get_it_res["itinerary"]["trip_id"] == "trip_it_mcp"
