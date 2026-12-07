from datetime import date, timedelta
import asyncio

import pytest

from laya.services.fares import compare_fares, nearby_city, search_fares
from laya.services.india_city_guide import get_india_city_guide
from laya.services.providers.railcore import RailCoreError, _signed_headers
from fastapi.testclient import TestClient
from tests.conftest import MockDatabase
from laya.api.app import create_app
import pytest


@pytest.fixture
def fare_client(monkeypatch, mock_db):
    monkeypatch.setattr("laya.api.app.connect_database", lambda: mock_db)
    monkeypatch.setattr("laya.api.app.close_database", lambda: None)
    return TestClient(create_app())


def test_fare_endpoint_validation(fare_client):
    assert fare_client.post("/api/fares/search", json={"origin": "A", "destination": "B", "travel_date": "2030-01-01", "mode": "ships"}).status_code == 422
    assert fare_client.post("/api/fares/search", json={"origin": "Bengaluru", "destination": "Hyderabad", "travel_date": "not-a-date", "mode": "all"}).status_code == 422


def test_fare_endpoint_past_date_rejected(fare_client):
    response = fare_client.post("/api/fares/search", json={"origin": "Bengaluru", "destination": "Hyderabad", "travel_date": "2020-01-01", "mode": "all"})
    assert response.status_code == 422


def test_nearby_city_prefers_transport_city_over_neighborhood():
    assert nearby_city({"suburb": "Basavanagudi", "city": "Bengaluru"}) == "Bengaluru"
    assert nearby_city({"neighbourhood": "Nampally", "city": "Hyderabad"}) == "Hyderabad"
    assert nearby_city({"suburb": "Remote place"}) is None


def test_india_city_guide_has_mysore_food_and_local_transport():
    guide = get_india_city_guide("Mysore Palace, Mysuru, India")
    assert guide["city"] == "Mysuru"
    assert "Mysore pak" in guide["foods"]
    assert guide["transit"]


def test_fare_comparison_is_explicit_about_missing_modes():
    result = compare_fares([{"mode": "trains", "fare": 500, "currency": "INR", "journey": {"duration_minutes": 300}}])
    assert result["status"] == "single_mode"
    assert "other transport modes did not return" in result["explanation"]


def test_fare_comparison_converts_mixed_currencies():
    offers = [
        {"mode": "flights", "fare": 100, "currency": "USD", "journey": {"duration_minutes": 90}},
        {"mode": "trains", "fare": 8000, "currency": "INR", "journey": {"duration_minutes": 600}},
    ]
    result = compare_fares(offers, fx_rates={"USD": 1, "INR": 80}, fx_source="test_rates")
    assert result["status"] == "compared"
    assert "converted" in result["explanation"]


def test_railcore_auth_error_has_actionable_safe_message():
    error = RailCoreError(401)
    assert "rejected" in str(error)
    assert "RAILCORE_API_KEY" in str(error)
    assert "rk_live" not in str(error)


def test_railcore_hmac_request_signature_is_server_generated():
    headers, query = _signed_headers(api_key="key", signing_secret="signing-secret",
        path="/v1/stations/search", params={"q": "Mysore City", "limit": "5"},
        timestamp="1700000000", nonce="0123456789abcdef0123456789abcdef")
    assert query == "limit=5&q=Mysore%20City"
    assert headers["X-RailCore-Timestamp"] == "1700000000"
    assert headers["X-RailCore-Nonce"] == "0123456789abcdef0123456789abcdef"
    assert len(headers["X-RailCore-Signature"]) > 20


def test_fares_report_unconfigured_sources(monkeypatch):
    monkeypatch.setattr("laya.services.fares.get_provider_config", lambda: type("C", (), {"has_flight_fares": False, "has_train_fares": False})())
    result = asyncio.run(search_fares(origin="Bengaluru", destination="Hyderabad", travel_date=date.today()+timedelta(days=1), mode="all"))
    assert result["results"] == []
    assert result["availability"] == {"flights": "unavailable", "buses": "unavailable", "trains": "unavailable"}
    assert "No authorized bus" in result["messages"]["buses"]


def test_fares_use_amadeus_provider(monkeypatch):
    monkeypatch.setattr("laya.services.fares.get_provider_config", lambda: type("C", (), {
        "has_flight_fares": True, "amadeus_client_id": "id", "amadeus_client_secret": "secret",
        "amadeus_base_url": "https://example.test"})())
    async def fake_provider(**_kwargs):
        return [{"fare": 100, "currency": "USD", "provider": "Amadeus", "status": "live"}]
    monkeypatch.setattr("laya.services.fares.fetch_amadeus_flight_fares", fake_provider)
    result = asyncio.run(search_fares(origin="Bengaluru", destination="Hyderabad", travel_date=date.today()+timedelta(days=1), mode="flights"))
    assert result["availability"]["flights"] == "live"
    assert result["results"][0]["fare"] == 100


def test_fare_provider_errors_propagate(monkeypatch):
    monkeypatch.setattr("laya.services.fares.get_provider_config", lambda: type("C", (), {
        "has_flight_fares": True, "amadeus_client_id": "id", "amadeus_client_secret": "secret",
        "amadeus_base_url": "https://example.test"})())
    async def fail(**_kwargs):
        import httpx
        raise httpx.HTTPStatusError("provider failed", request=httpx.Request("GET", "https://example.test"), response=httpx.Response(503))
    monkeypatch.setattr("laya.services.fares.fetch_amadeus_flight_fares", fail)
    with pytest.raises(Exception):
        asyncio.run(search_fares(origin="Bengaluru", destination="Hyderabad", travel_date=date.today()+timedelta(days=1), mode="flights"))


def test_fares_use_railcore_train_provider(monkeypatch):
    monkeypatch.setattr("laya.services.fares.get_provider_config", lambda: type("C", (), {
        "has_flight_fares": False, "has_train_fares": True, "railcore_api_key": "test-key"})())
    async def fake_provider(**_kwargs):
        return [{"mode": "trains", "fare": 765, "currency": "INR", "provider": "RailCore", "status": "live",
                 "journey": {"train_name": "Express", "class_code": "SL"}}]
    monkeypatch.setattr("laya.services.fares.search_railcore_fares", fake_provider)
    result = asyncio.run(search_fares(origin="Bengaluru", destination="Hyderabad", travel_date=date.today()+timedelta(days=1), mode="trains"))
    assert result["availability"]["trains"] == "live"
    assert result["results"][0]["journey"]["train_name"] == "Express"
