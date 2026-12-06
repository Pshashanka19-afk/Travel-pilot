"""Automated API tests for the TravelPilot FastAPI Backend."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from tests.conftest import MockDatabase
from travelpilot.api.app import create_app
from travelpilot.db.connection import DatabaseOperationError
from travelpilot.models import (
    GeoLocation,
    HotelResult,
    PlaceResult,
    RestaurantResult,
    WeatherDay,
    WeatherForecast,
)


@pytest.fixture
def api_client(mock_db: MockDatabase, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    """Provide a FastAPI TestClient wired to `MockDatabase` without live Atlas calls."""
    monkeypatch.setattr("travelpilot.api.app.connect_database", lambda: mock_db)
    monkeypatch.setattr("travelpilot.api.app.close_database", lambda: None)
    monkeypatch.setattr("travelpilot.api.routes.health.get_database", lambda: mock_db)

    # Give MockDatabase a `.command("ping")` method for `/api/health`
    monkeypatch.setattr(mock_db, "command", lambda name: {"ok": 1}, raising=False)

    app = create_app()
    with TestClient(app) as client:
        yield client


def test_root_and_health_endpoints(api_client: TestClient) -> None:
    page_res = api_client.get("/")
    assert page_res.status_code == 200
    assert "TravelPilot" in page_res.text
    assert "intro3d.js" in page_res.text

    static_three = api_client.get("/static/vendor/three.min.js")
    assert static_three.status_code == 200

    api_res = api_client.get("/api")
    assert api_res.status_code == 200
    assert api_res.json()["docs"] == "/docs"

    health_res = api_client.get("/api/health")
    assert health_res.status_code == 200
    body = health_res.json()
    assert body["status"] == "ok"
    assert body["database"] == "connected"
    assert body["providers"]["openstreetmap"] is True


def test_preferences_crud_endpoints(api_client: TestClient) -> None:
    missing = api_client.get("/api/preferences/nobody")
    assert missing.status_code == 404

    save_res = api_client.put(
        "/api/preferences",
        json={
            "user_id": "api_user_1",
            "preferred_location": "Goa",
            "preferred_hotel_rating": 4.4,
            "budget_per_night": 230.0,
            "preferred_hotel_type": "resort",
        },
    )
    assert save_res.status_code == 200
    assert save_res.json()["preferences"]["preferred_location"] == "Goa"

    get_res = api_client.get("/api/preferences/api_user_1")
    assert get_res.status_code == 200
    assert get_res.json()["preferences"]["budget_per_night"] == 230.0

    bad_res = api_client.put(
        "/api/preferences",
        json={
            "user_id": "api_user_1",
            "preferred_location": "Goa",
            "preferred_hotel_rating": 6.5,
            "budget_per_night": 200.0,
        },
    )
    assert bad_res.status_code == 422


def test_discovery_weather_and_recommendations_endpoints(
    api_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    geo = GeoLocation(
        query="Goa",
        display_name="Goa, India",
        latitude=15.3004,
        longitude=74.0855,
    )

    async def fake_geo(location: str) -> GeoLocation:
        return geo

    async def fake_places(g: GeoLocation, *, category=None, limit=12):
        return [
            PlaceResult(
                place_id="p_api_1",
                name="Palolem Beach",
                category="beach",
                location=g.display_name,
            )
        ]

    async def fake_rest(g: GeoLocation, *, cuisine=None, limit=12):
        return [
            RestaurantResult(
                restaurant_id="r_api_1",
                name="Evergreen Restaurant",
                cuisine="seafood",
                location=g.display_name,
            )
        ]

    async def fake_weather(g: GeoLocation, *, start_date=None, end_date=None):
        return WeatherForecast(
            location=g.display_name,
            latitude=g.latitude,
            longitude=g.longitude,
            timezone="Asia/Kolkata",
            is_exact_date_match=True,
            days=[
                WeatherDay(
                    date="2026-12-06",
                    weather_summary="Clear sky",
                    temp_min_c=22.0,
                    temp_max_c=32.0,
                )
            ],
        )

    monkeypatch.delenv("GOOGLE_PLACES_API_KEY", raising=False)
    monkeypatch.delenv("AMADEUS_CLIENT_ID", raising=False)
    monkeypatch.delenv("AMADEUS_CLIENT_SECRET", raising=False)
    monkeypatch.setattr("travelpilot.services.places.geocode_destination", fake_geo)
    monkeypatch.setattr("travelpilot.services.places.fetch_osm_visiting_places", fake_places)
    monkeypatch.setattr("travelpilot.services.places.fetch_osm_restaurants", fake_rest)
    monkeypatch.setattr("travelpilot.services.weather.geocode_destination", fake_geo)
    monkeypatch.setattr("travelpilot.services.weather.fetch_open_weather", fake_weather)

    api_client.put(
        "/api/preferences",
        json={
            "user_id": "api_user_1",
            "preferred_location": "Goa",
            "preferred_hotel_rating": 4.2,
            "budget_per_night": 250.0,
            "preferred_hotel_type": "resort",
        },
    )

    hotels_res = api_client.get(
        "/api/search/hotels",
        params={"location": "Goa", "budget": 250, "guest_count": 2, "user_id": "api_user_1", "use_live_data": False},
    )
    assert hotels_res.status_code == 200
    assert hotels_res.json()["count"] >= 1

    places_res = api_client.get(
        "/api/search/places",
        params={"location": "Goa", "user_id": "api_user_1"},
    )
    assert places_res.status_code == 200
    assert places_res.json()["places"][0]["name"] == "Palolem Beach"

    rest_res = api_client.get(
        "/api/search/restaurants",
        params={"location": "Goa", "user_id": "api_user_1"},
    )
    assert rest_res.status_code == 200
    assert rest_res.json()["restaurants"][0]["name"] == "Evergreen Restaurant"

    hist_hotels = api_client.get("/api/search/history", params={"search_kind": "hotels", "user_id": "api_user_1"})
    assert hist_hotels.status_code == 200
    assert hist_hotels.json()["count"] == 1

    hist_places = api_client.get("/api/search/history", params={"search_kind": "places", "user_id": "api_user_1"})
    assert hist_places.status_code == 200
    assert hist_places.json()["count"] == 1

    wx_res = api_client.get("/api/weather", params={"location": "Goa"})
    assert wx_res.status_code == 200
    assert wx_res.json()["forecast"]["days"][0]["weather_summary"] == "Clear sky"

    rec_res = api_client.get("/api/recommendations/api_user_1")
    assert rec_res.status_code == 200
    assert rec_res.json()["used_saved_preferences"] is True
    assert len(rec_res.json()["recommendations"]) >= 1


def test_trips_and_itinerary_endpoints(
    api_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    geo = GeoLocation(
        query="Goa, India",
        display_name="Goa, India",
        latitude=15.3004,
        longitude=74.0855,
    )

    async def fake_geo(location: str) -> GeoLocation:
        return geo

    async def fake_osm_hotels(g: GeoLocation, *, hotel_type=None, limit=12):
        return [
            HotelResult(
                hotel_id="h_api_1",
                name="Taj Fort Aguada",
                location=g.display_name,
                hotel_type="resort",
            )
        ]

    async def fake_osm_places(g: GeoLocation, *, category=None, limit=12):
        return [
            PlaceResult(place_id="p1", name="Aguada Fort", category="fort", location=g.display_name),
        ]

    async def fake_osm_rest(g: GeoLocation, *, cuisine=None, limit=12):
        return [
            RestaurantResult(restaurant_id="r1", name="Goa Grill", cuisine="indian", location=g.display_name),
        ]

    async def fake_weather(g: GeoLocation, *, start_date=None, end_date=None):
        return WeatherForecast(
            location=g.display_name,
            latitude=g.latitude,
            longitude=g.longitude,
            timezone="Asia/Kolkata",
            is_exact_date_match=True,
            days=[WeatherDay(date="2026-12-20", weather_summary="Clear sky", temp_min_c=22.0, temp_max_c=31.0)],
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

    create_res = api_client.post(
        "/api/trips",
        json={
            "trip_id": "trip_api_1",
            "user_id": "api_user_1",
            "destination": "Goa, India",
            "start_date": "2026-12-20",
            "end_date": "2026-12-21",
            "number_of_travellers": 2,
            "total_budget": 1400.0,
        },
    )
    assert create_res.status_code == 201
    assert create_res.json()["trip"]["trip_id"] == "trip_api_1"

    dup_res = api_client.post(
        "/api/trips",
        json={
            "trip_id": "trip_api_1",
            "user_id": "api_user_1",
            "destination": "Goa, India",
            "start_date": "2026-12-20",
            "end_date": "2026-12-21",
            "number_of_travellers": 2,
            "total_budget": 1400.0,
        },
    )
    assert dup_res.status_code == 409

    list_res = api_client.get("/api/trips", params={"user_id": "api_user_1"})
    assert list_res.status_code == 200
    assert list_res.json()["count"] == 1

    get_res = api_client.get("/api/trips/trip_api_1")
    assert get_res.status_code == 200

    patch_res = api_client.patch(
        "/api/trips/trip_api_1",
        json={"status": "active", "total_budget": 1650.0},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["trip"]["status"] == "active"

    build_it = api_client.post("/api/trips/trip_api_1/itinerary", json={"cuisine_preference": "indian"})
    assert build_it.status_code == 200
    assert build_it.json()["itinerary"]["selected_hotel"]["name"] == "Taj Fort Aguada"

    get_it = api_client.get("/api/trips/trip_api_1/itinerary")
    assert get_it.status_code == 200
    assert get_it.json()["itinerary"]["trip_id"] == "trip_api_1"


def test_api_redacts_credentials_on_database_error(
    api_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def boom(*args, **kwargs):
        raise DatabaseOperationError(
            "Failure on mongodb+srv://admin:ultraSecretPass@cluster0.mongodb.net"
        )

    monkeypatch.setattr("travelpilot.api.routes.preferences.get_user_preferences", boom)

    res = api_client.get("/api/preferences/user_1")
    assert res.status_code == 500
    body = res.json()
    assert body["error_type"] == "database_error"
    assert "ultraSecretPass" not in body["message"]
    assert "***:***@" in body["message"]
