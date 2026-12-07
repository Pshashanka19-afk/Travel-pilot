"""Trip management and itinerary builder REST routes."""

from __future__ import annotations

from fastapi import APIRouter, Query, status

from laya.api.schemas import BuildItineraryRequest
from laya.db.connection import RecordNotFoundError
from laya.db.operations import (
    create_trip,
    get_trip,
    get_trip_itinerary,
    list_trips,
    update_trip,
)
from laya.models import TripCreateInput, TripStatus, TripUpdateInput
from laya.services.itinerary import build_trip_itinerary_service

router = APIRouter(prefix="/api/trips", tags=["Trips & Itineraries"])


@router.post("", status_code=status.HTTP_201_CREATED, summary="Create a new trip")
def create_trip_endpoint(payload: TripCreateInput) -> dict[str, object]:
    """Create and persist a new trip in MongoDB."""
    trip = create_trip(
        user_id=payload.user_id,
        destination=payload.destination,
        start_date=payload.start_date,
        end_date=payload.end_date,
        number_of_travellers=payload.number_of_travellers,
        travelling_with=payload.travelling_with,
        currency=payload.currency,
        total_budget=payload.total_budget,
        status=payload.status,
        trip_id=payload.trip_id,
    )
    return {"status": "ok", "trip": trip}


@router.get("", summary="List saved trips")
def list_trips_endpoint(
    user_id: str | None = Query(default=None),
    trip_status: TripStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=20, ge=1, le=100),
) -> dict[str, object]:
    """List trips ordered newest-first, optionally filtered by user_id and status."""
    trips = list_trips(user_id=user_id, status=trip_status, limit=limit)
    return {"status": "ok", "count": len(trips), "trips": trips}


@router.get("/{trip_id}", summary="Get details for a single trip")
def get_trip_endpoint(
    trip_id: str,
    user_id: str | None = Query(default=None),
) -> dict[str, object]:
    """Retrieve stored trip information by `trip_id`."""
    trip = get_trip(trip_id=trip_id, user_id=user_id)
    if trip is None:
        raise RecordNotFoundError(f"Trip '{trip_id.strip()}' was not found.")
    return {"status": "ok", "trip": trip}


@router.patch("/{trip_id}", summary="Update an existing trip")
def update_trip_endpoint(
    trip_id: str,
    payload: TripUpdateInput,
    user_id: str | None = Query(default=None),
) -> dict[str, object]:
    """Safely modify allowlisted fields on an existing trip."""
    trip = update_trip(
        trip_id=trip_id,
        destination=payload.destination,
        start_date=payload.start_date,
        end_date=payload.end_date,
        number_of_travellers=payload.number_of_travellers,
        travelling_with=payload.travelling_with,
        currency=payload.currency,
        total_budget=payload.total_budget,
        status=payload.status,
        user_id=user_id,
    )
    return {"status": "ok", "trip": trip}


@router.post("/{trip_id}/itinerary", summary="Build and save a day-by-day trip itinerary")
async def build_itinerary_endpoint(
    trip_id: str,
    payload: BuildItineraryRequest | None = None,
) -> dict[str, object]:
    """Generate and persist a day-by-day itinerary combining live hotels, places, restaurants, and weather."""
    body = payload or BuildItineraryRequest()
    itinerary = await build_trip_itinerary_service(
        trip_id=trip_id,
        user_id=body.user_id,
        cuisine_preference=body.cuisine_preference,
        include_weather=body.include_weather,
        max_days=body.max_days,
    )
    return {"status": "ok", "itinerary": itinerary}


@router.get("/{trip_id}/itinerary", summary="Retrieve a saved trip itinerary")
def get_itinerary_endpoint(
    trip_id: str,
    user_id: str | None = Query(default=None),
) -> dict[str, object]:
    """Retrieve a saved itinerary for `trip_id`."""
    itinerary = get_trip_itinerary(trip_id=trip_id, user_id=user_id)
    if itinerary is None:
        raise RecordNotFoundError(f"No itinerary found for trip '{trip_id.strip()}'.")
    return {"status": "ok", "itinerary": itinerary}
