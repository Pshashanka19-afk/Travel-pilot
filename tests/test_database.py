"""Unit tests for MongoDB connection, CRUD operations, validation, and error handling."""

from __future__ import annotations

import pytest
from pydantic import ValidationError
from pymongo.errors import PyMongoError

from tests.conftest import MockAdmin, MockDatabase, MockMongoClient
from travelpilot.config import DatabaseConfig
from travelpilot.db import (
    COLLECTIONS,
    DatabaseConnectionError,
    DatabaseOperationError,
    DuplicateRecordError,
    RecordNotFoundError,
    close_database,
    connect_database,
    create_trip,
    get_place_search_history,
    get_search_history,
    get_trip,
    get_trip_itinerary,
    get_user_preferences,
    save_hotel_search,
    save_place_search,
    save_trip_itinerary,
    save_user_preferences,
    update_trip,
)
from travelpilot.models import BookingDocument


def test_connect_and_close_database_creates_indexes() -> None:
    close_database()
    cfg = DatabaseConfig(
        mongodb_uri="mongodb+srv://user1:pass1@cluster0.mock.mongodb.net/",
        database_name="travelpilot",
    )
    created_clients: list[MockMongoClient] = []

    def factory(uri: str, **kwargs):
        client = MockMongoClient(uri, **kwargs)
        created_clients.append(client)
        return client

    db = connect_database(config=cfg, client_factory=factory)
    assert set(db.list_collection_names()) == set(COLLECTIONS)
    assert len(db["users"].indexes) >= 2
    assert len(db["user_preferences"].indexes) >= 2
    assert len(db["hotel_searches"].indexes) >= 4
    assert len(db["trips"].indexes) >= 4
    assert len(db["bookings"].indexes) >= 4
    assert len(db["place_searches"].indexes) >= 4
    assert len(db["itineraries"].indexes) >= 3

    close_database()
    assert created_clients[0].closed is True


def test_connect_database_masks_credentials_on_failure() -> None:
    close_database()
    cfg = DatabaseConfig(
        mongodb_uri="mongodb+srv://user:secretpass@cluster0.example.mongodb.net/",
        database_name="travelpilot",
    )

    def failing_factory(uri: str, **kwargs):
        client = MockMongoClient(uri, **kwargs)
        client.admin = MockAdmin(should_fail=True)
        return client

    with pytest.raises(DatabaseConnectionError) as exc_info:
        connect_database(config=cfg, client_factory=failing_factory)

    assert "secretpass" not in str(exc_info.value)
    assert "***:***@" in str(exc_info.value)
    close_database()


def test_save_and_get_user_preferences(mock_db: MockDatabase) -> None:
    saved = save_user_preferences(
        user_id="user_01",
        preferred_location="Goa, India",
        preferred_hotel_rating=4.5,
        budget_per_night=180.0,
        preferred_hotel_type="resort",
        db=mock_db,
    )
    assert saved["user_id"] == "user_01"
    assert saved["preferred_location"] == "Goa, India"
    assert saved["preferred_hotel_rating"] == 4.5
    assert saved["budget_per_night"] == 180.0
    assert saved["preferred_hotel_type"] == "resort"
    assert "preferences_updated_at" in saved

    # Updating again should upsert without duplicating user or preferences
    save_user_preferences(
        user_id="user_01",
        preferred_location="Paris, France",
        preferred_hotel_rating=4.2,
        budget_per_night=250.0,
        preferred_hotel_type="boutique",
        db=mock_db,
    )
    assert len(mock_db["users"].docs) == 1
    assert len(mock_db["user_preferences"].docs) == 1

    fetched = get_user_preferences("user_01", db=mock_db)
    assert fetched is not None
    assert fetched["preferred_location"] == "Paris, France"
    assert get_user_preferences("unknown_user", db=mock_db) is None


def test_save_and_get_search_history(mock_db: MockDatabase) -> None:
    first = save_hotel_search(
        user_id="user_01",
        location="Goa",
        budget=150.0,
        guest_count=2,
        search_results=[{"hotel_id": "h1", "name": "Beach Inn"}],
        search_id="search_1",
        db=mock_db,
    )
    second = save_hotel_search(
        user_id="user_01",
        location="Tokyo",
        budget=280.0,
        guest_count=1,
        search_results=[{"hotel_id": "h2", "name": "Sky Stay"}],
        search_id="search_2",
        db=mock_db,
    )
    assert first["search_id"] == "search_1"
    assert second["search_id"] == "search_2"

    with pytest.raises(DuplicateRecordError):
        save_hotel_search(
            user_id="user_01",
            location="Goa",
            budget=150.0,
            guest_count=2,
            search_results=[],
            search_id="search_1",
            db=mock_db,
        )

    all_history = get_search_history(user_id="user_01", limit=10, db=mock_db)
    assert len(all_history) == 2
    assert all_history[0]["search_id"] == "search_2"

    goa_history = get_search_history(user_id="user_01", location="goa", db=mock_db)
    assert len(goa_history) == 1
    assert goa_history[0]["search_id"] == "search_1"


def test_create_get_and_update_trip(mock_db: MockDatabase) -> None:
    created = create_trip(
        trip_id="trip_100",
        user_id="user_01",
        destination="Paris, France",
        start_date="2026-12-20",
        end_date="2026-12-26",
        number_of_travellers=2,
        total_budget=2500.0,
        db=mock_db,
    )
    assert created["trip_id"] == "trip_100"
    assert created["status"] == "planned"

    fetched = get_trip("trip_100", db=mock_db)
    assert fetched is not None
    assert fetched["destination"] == "Paris, France"

    updated = update_trip(
        "trip_100",
        total_budget=3000.0,
        status="active",
        db=mock_db,
    )
    assert updated["total_budget"] == 3000.0
    assert updated["status"] == "active"

    with pytest.raises(ValueError, match="end_date"):
        update_trip("trip_100", end_date="2026-12-10", db=mock_db)

    with pytest.raises(RecordNotFoundError):
        update_trip("missing_trip", status="cancelled", db=mock_db)


def test_database_operation_error_on_pymongo_failure(mock_db: MockDatabase, monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*args, **kwargs):
        raise PyMongoError("write error on mongodb+srv://u:secret@cluster0.mongodb.net")

    monkeypatch.setattr(mock_db["user_preferences"], "find_one_and_update", boom)

    with pytest.raises(DatabaseOperationError) as exc_info:
        save_user_preferences(
            user_id="user_01",
            preferred_location="London",
            preferred_hotel_rating=4.0,
            budget_per_night=200.0,
            db=mock_db,
        )

    assert "secret" not in str(exc_info.value)


def test_booking_model_rejects_sensitive_fields_and_unconfirmed_fake_confirmations() -> None:
    with pytest.raises(ValidationError):
        BookingDocument(
            user_id="u1",
            trip_id="t1",
            booking_type="hotel",
            provider="ExampleProvider",
            amount=500.0,
            card_number="4111111111111111",  # type: ignore[call-arg]
        )

    with pytest.raises(ValidationError):
        BookingDocument(
            user_id="u1",
            trip_id="t1",
            booking_type="hotel",
            provider="ExampleProvider",
            amount=500.0,
            status="confirmed",  # type: ignore[arg-type]
            provider_reference=None,
        )


def test_place_searches_and_trip_itinerary_persistence(mock_db: MockDatabase) -> None:
    saved_places = save_place_search(
        search_type="places",
        location="Goa",
        query_filter="beach",
        results=[{"place_id": "p1", "name": "Palolem Beach"}],
        user_id="user_01",
        db=mock_db,
    )
    assert saved_places["search_type"] == "places"
    history = get_place_search_history(user_id="user_01", search_type="places", db=mock_db)
    assert len(history) == 1
    assert history[0]["results"][0]["name"] == "Palolem Beach"

    itinerary = save_trip_itinerary(
        trip_id="trip_it_1",
        user_id="user_01",
        destination="Goa, India",
        start_date="2026-12-20",
        end_date="2026-12-22",
        items=[
            {
                "day_number": 1,
                "date": "2026-12-20",
                "time_slot": "morning",
                "item_type": "place",
                "title": "Aguada Fort",
                "location": "Goa",
            }
        ],
        selected_hotel={"hotel_id": "h1", "name": "Taj Fort Aguada"},
        db=mock_db,
    )
    assert itinerary["trip_id"] == "trip_it_1"
    fetched = get_trip_itinerary("trip_it_1", db=mock_db)
    assert fetched is not None
    assert fetched["items"][0]["title"] == "Aguada Fort"
