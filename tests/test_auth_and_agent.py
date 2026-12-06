"""Tests for TravelPilot authentication, long-string support (>200 chars), and AI Tourist Guide."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from tests.conftest import MockDatabase
from travelpilot.api.app import create_app
from travelpilot.models import (
    GeoLocation,
    HotelResult,
    PlaceResult,
    RestaurantResult,
    WeatherDay,
    WeatherForecast,
)
from travelpilot.services.providers.open_travel import (
    _is_generic_venue_name,
    extract_location_candidates,
)


@pytest.fixture
def client(mock_db: MockDatabase, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setattr("travelpilot.api.app.connect_database", lambda: mock_db)
    monkeypatch.setattr("travelpilot.api.app.close_database", lambda: None)
    monkeypatch.setattr("travelpilot.api.routes.health.get_database", lambda: mock_db)
    monkeypatch.setattr(mock_db, "command", lambda name: {"ok": 1}, raising=False)

    app = create_app()
    with TestClient(app) as tc:
        yield tc


def test_auth_register_login_me_and_logout(client: TestClient) -> None:
    unauth = client.get("/api/auth/me")
    assert unauth.status_code == 401

    reg = client.post(
        "/api/auth/register",
        json={
            "name": "Shashank",
            "email": "shashank@example.com",
            "password": "securepassword123",
        },
    )
    assert reg.status_code == 201
    reg_data = reg.json()
    assert reg_data["status"] == "ok"
    assert reg_data["token"]
    assert reg_data["user"]["email"] == "shashank@example.com"
    assert "password_hash" not in reg_data["user"]

    # Duplicate email rejected
    dup = client.post(
        "/api/auth/register",
        json={
            "name": "Shashank 2",
            "email": "shashank@example.com",
            "password": "anotherpassword",
        },
    )
    assert dup.status_code == 409

    # Wrong password rejected
    bad_login = client.post(
        "/api/auth/login",
        json={"email": "shashank@example.com", "password": "wrongpassword"},
    )
    assert bad_login.status_code == 401

    # Valid login succeeds
    login = client.post(
        "/api/auth/login",
        json={"email": "shashank@example.com", "password": "securepassword123"},
    )
    assert login.status_code == 200
    token = login.json()["token"]

    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["user"]["name"] == "Shashank"

    logout = client.post("/api/auth/logout", headers={"Authorization": f"Bearer {token}"})
    assert logout.status_code == 200

    me_after = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_after.status_code == 401


def test_long_place_prompts_and_generic_venue_filtering() -> None:
    long_prompt = (
        "Plan my trip to Goa, India - I want to explore quiet sandy beaches, "
        "old Portuguese forts, local seafood shacks, spice gardens, sunset viewpoints, "
        "and boutique heritage stays with relaxed mornings and vibrant evening cafes "
        "away from overly crowded tourist traps."
    )
    assert len(long_prompt) > 250
    candidates = extract_location_candidates(long_prompt)
    assert any("Goa" in c for c in candidates)

    assert _is_generic_venue_name("Restaurant") is True
    assert _is_generic_venue_name("Restaurant 17") is True
    assert _is_generic_venue_name("Hotel") is True
    assert _is_generic_venue_name("Evergreen Restaurant") is False
    assert _is_generic_venue_name("Taj Fort Aguada") is False


def test_agent_plan_and_chat_with_over_200_char_inputs(
    client: TestClient,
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

    async def fake_osm_hotels(g: GeoLocation, *, hotel_type=None, limit=12):
        return [
            HotelResult(
                hotel_id="h1",
                name="Casa Candolim Boutique",
                location=g.display_name,
                hotel_type="boutique",
                price_per_night=110.0,
            )
        ]

    long_wiki_desc = "A historic coastal landmark overlooking the Arabian Sea. " * 20  # > 1000 chars
    assert len(long_wiki_desc) > 500

    async def fake_osm_places(g: GeoLocation, *, category=None, limit=12):
        return [
            PlaceResult(
                place_id="p1",
                name="Aguada Fort",
                category="fort",
                location=g.display_name,
                description=long_wiki_desc,
                latitude=15.492,
                longitude=73.773,
            ),
            PlaceResult(
                place_id="p2",
                name="Palolem Beach",
                category="beach",
                location=g.display_name,
                latitude=15.01,
                longitude=74.023,
            ),
        ]

    async def fake_osm_rest(g: GeoLocation, *, cuisine=None, limit=12):
        return [
            RestaurantResult(
                restaurant_id="r1",
                name="Fisherman's Wharf",
                cuisine=cuisine or "seafood",
                location=g.display_name,
            )
        ]

    async def fake_weather(g: GeoLocation, *, start_date=None, end_date=None):
        return WeatherForecast(
            location=g.display_name,
            latitude=g.latitude,
            longitude=g.longitude,
            timezone="Asia/Kolkata",
            days=[
                WeatherDay(
                    date="2026-12-20",
                    weather_summary="Clear sky",
                    temp_min_c=23.0,
                    temp_max_c=31.0,
                    precipitation_probability_max=5,
                )
            ],
        )

    monkeypatch.delenv("GOOGLE_PLACES_API_KEY", raising=False)
    monkeypatch.delenv("AMADEUS_CLIENT_ID", raising=False)
    monkeypatch.delenv("AMADEUS_CLIENT_SECRET", raising=False)
    monkeypatch.setattr("travelpilot.services.guide_agent.geocode_destination", fake_geo)
    monkeypatch.setattr("travelpilot.services.hotel_search.geocode_destination", fake_geo)
    monkeypatch.setattr("travelpilot.services.hotel_search.fetch_osm_hotels", fake_osm_hotels)
    monkeypatch.setattr("travelpilot.services.places.geocode_destination", fake_geo)
    monkeypatch.setattr("travelpilot.services.places.fetch_osm_visiting_places", fake_osm_places)
    monkeypatch.setattr("travelpilot.services.places.fetch_osm_restaurants", fake_osm_rest)
    monkeypatch.setattr("travelpilot.services.weather.geocode_destination", fake_geo)
    monkeypatch.setattr("travelpilot.services.weather.fetch_open_weather", fake_weather)

    reg = client.post(
        "/api/auth/register",
        json={"name": "Guide User", "email": "guide@example.com", "password": "password123"},
    )
    token = reg.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    long_place_query = (
        "Goa, India - I want to visit historic Portuguese forts, peaceful beaches, "
        "and try authentic seafood in cozy boutique restaurants across North and South Goa. "
        "Please recommend scenic morning stops and relaxed sunset dining spots for our trip."
    )
    assert len(long_place_query) > 220

    plan_res = client.post(
        "/api/agent/plan",
        headers=headers,
        json={
            "place_query": long_place_query,
            "start_date": "2026-12-20",
            "end_date": "2026-12-22",
            "total_budget": 1200,
        },
    )
    assert plan_res.status_code == 200
    body = plan_res.json()
    assert body["status"] == "ok"
    assert body["trip"]["destination"]
    assert len(body["days_guide"]) >= 1
    assert "Goa, India" in body["guide_message"]
    assert "let's discuss it" in body["guide_message"]

    trip_id = body["trip"]["trip_id"]
    long_chat = (
        "Please focus on beaches and forts, skip museums, recommend seafood restaurants, "
        "check the weather for what clothes I should pack, and update my itinerary with a "
        "budget of $1500 so we have extra room for great dining and boutique stays along the coast. "
        * 3
    )
    assert len(long_chat) > 600

    chat_res = client.post(
        "/api/agent/chat",
        headers=headers,
        json={"message": long_chat, "trip_id": trip_id},
    )
    assert chat_res.status_code == 200
    chat_body = chat_res.json()
    assert chat_body["status"] == "ok"
    assert "Aguada Fort" in chat_body["reply"] or "Palolem Beach" in chat_body["reply"]
    assert chat_body["trip"]["total_budget"] == 1500.0
    assert chat_body["days_guide"] is not None

    # Re-opening saved trip into AI guide works
    reopen = client.get(f"/api/agent/trips/{trip_id}/guide", headers=headers)
    assert reopen.status_code == 200
    assert reopen.json()["trip"]["trip_id"] == trip_id


def test_frontend_renders_auth_gate_and_two_step_guide_ui(client: TestClient) -> None:
    res = client.get("/")
    assert res.status_code == 200
    assert "auth-screen" in res.text
    assert "Plan your trip to" in res.text
    assert "guide-step-details" in res.text
    assert 'maxlength="4000"' in res.text
    assert 'maxlength="8000"' in res.text
    assert "nav-segmented" in res.text
    assert "place-suggestions-box" in res.text
    assert "plan-currency" in res.text
    # Vibe/gender selector must stay internal, not exposed in UI
    assert "signup-gender-pills" not in res.text
    assert "persona-vibe-select" not in res.text
    assert "persona-vibe-toggle" not in res.text


def test_internal_name_gender_inference_and_regional_slang(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from travelpilot.services.auth import infer_gender_from_name
    from travelpilot.services.guide_agent import get_local_destination_greeting

    assert infer_gender_from_name("P Shashanka") == "male"
    assert infer_gender_from_name("Ananya Sharma") == "female"
    assert "Vanakkam" in get_local_destination_greeting("Chennai, India", gender="male")
    assert "Kya bhidu" in get_local_destination_greeting("Mumbai, India", gender="male")
    assert "Namaskara macha" in get_local_destination_greeting("Bengaluru, India", gender="male")

    async def fake_osm_hotels(g: GeoLocation, *, hotel_type=None, limit=12):
        return [HotelResult(hotel_id="h1", name="Marina Stay", location=g.display_name, hotel_type="hotel")]

    async def fake_osm_places(g: GeoLocation, *, category=None, limit=12):
        return [PlaceResult(place_id="p1", name="Marina Beach", category="beach", location=g.display_name)]

    async def fake_osm_rest(g: GeoLocation, *, cuisine=None, limit=12):
        return [RestaurantResult(restaurant_id="r1", name="Murugan Idli", cuisine="indian", location=g.display_name)]

    async def fake_weather(g: GeoLocation, *, start_date=None, end_date=None):
        return WeatherForecast(
            location=g.display_name,
            latitude=g.latitude,
            longitude=g.longitude,
            timezone="Asia/Kolkata",
            current_temp_c=29.5,
            current_summary="Clear sky",
            days=[WeatherDay(date="2026-12-20", weather_summary="Clear sky", temp_min_c=23.0, temp_max_c=31.0)],
        )

    monkeypatch.delenv("GOOGLE_PLACES_API_KEY", raising=False)
    monkeypatch.delenv("AMADEUS_CLIENT_ID", raising=False)
    monkeypatch.delenv("AMADEUS_CLIENT_SECRET", raising=False)
    monkeypatch.setattr("travelpilot.services.hotel_search.fetch_osm_hotels", fake_osm_hotels)
    monkeypatch.setattr("travelpilot.services.places.fetch_osm_visiting_places", fake_osm_places)
    monkeypatch.setattr("travelpilot.services.places.fetch_osm_restaurants", fake_osm_rest)
    monkeypatch.setattr("travelpilot.services.weather.fetch_open_weather", fake_weather)

    # Register male name without passing gender -> inferred internally
    reg_m = client.post(
        "/api/auth/register",
        json={"name": "P Shashanka", "email": "shashanka_m@example.com", "password": "password123"},
    )
    assert reg_m.status_code == 201
    assert reg_m.json()["user"]["gender"] == "male"
    headers_m = {"Authorization": f"Bearer {reg_m.json()['token']}"}

    plan_m = client.post(
        "/api/agent/plan",
        headers=headers_m,
        json={
            "place_query": "Chennai, Tamil Nadu, India",
            "start_date": "2026-12-20",
            "end_date": "2026-12-21",
            "total_budget": 15000,
            "currency": "INR",
            "latitude": 13.0827,
            "longitude": 80.2707,
            "resolved_label": "Chennai, Tamil Nadu, India",
        },
    )
    assert plan_m.status_code == 200
    body_m = plan_m.json()
    assert "Yoo man" in body_m["guide_message"]
    assert "Vanakkam" in body_m["guide_message"]
    assert body_m["budget_breakdown"]["currency"] == "INR"

    # Register female name without passing gender -> inferred internally
    reg_f = client.post(
        "/api/auth/register",
        json={"name": "Ananya Sharma", "email": "ananya@example.com", "password": "password123"},
    )
    assert reg_f.status_code == 201
    assert reg_f.json()["user"]["gender"] == "female"
    headers_f = {"Authorization": f"Bearer {reg_f.json()['token']}"}

    chat_f = client.post(
        "/api/agent/chat",
        headers=headers_f,
        json={"message": "Hey let's discuss!", "destination": "Mumbai, India"},
    )
    assert chat_f.status_code == 200
    assert "Heyy beauty" in chat_f.json()["reply"]


def test_currency_rates_and_place_suggest_endpoints(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def fake_rates(base: str = "USD"):
        return {
            "base": base,
            "source": "mock_live",
            "currencies": {"USD": {"name": "US Dollar", "symbol": "$"}, "INR": {"name": "Indian Rupee", "symbol": "₹"}},
            "rates": {"USD": 1.0, "INR": 84.5, "EUR": 0.92, "GBP": 0.79, "JPY": 152.0, "AED": 3.67, "AUD": 1.54, "CAD": 1.4, "SGD": 1.34, "THB": 34.5, "CHF": 0.88, "KRW": 1395.0},
        }

    async def fake_suggest(q: str, *, limit: int = 6):
        return [
            {
                "short_name": "Nandi Hills",
                "display_name": "Nandi Hills, Chikkaballapur, Karnataka, India",
                "subtitle": "Karnataka, India",
                "country": "India",
                "place_type": "Peak",
                "latitude": 13.3702,
                "longitude": 77.6835,
                "bounding_box": None,
                "importance": 0.85,
                "source": "nominatim",
            }
        ]

    monkeypatch.setattr("travelpilot.api.routes.discovery.get_live_exchange_rates", fake_rates)
    monkeypatch.setattr("travelpilot.api.routes.discovery.suggest_destinations", fake_suggest)

    fx_res = client.get("/api/currency/rates?base=USD")
    assert fx_res.status_code == 200
    assert len(fx_res.json()["rates"]) >= 10

    sug_res = client.get("/api/places/suggest?q=Nandi+Hills")
    assert sug_res.status_code == 200
    assert sug_res.json()["suggestions"][0]["country"] == "India"
