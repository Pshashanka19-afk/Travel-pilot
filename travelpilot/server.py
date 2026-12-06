"""TravelPilot MCP Server powered by FastMCP (MCPServer in official MCP SDK v2) and MongoDB Atlas."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator

import httpx
from mcp.server.mcpserver import MCPServer
from pydantic import ValidationError

from travelpilot.config import ConfigurationError, redact_mongodb_uri
from travelpilot.db.connection import (
    DatabaseConnectionError,
    DatabaseError,
    close_database,
    connect_database,
)
from travelpilot.db.operations import (
    create_trip as db_create_trip,
    get_search_history as db_get_search_history,
    get_trip as db_get_trip,
    get_trip_itinerary as db_get_trip_itinerary,
    get_user_preferences as db_get_user_preferences,
    save_user_preferences as db_save_user_preferences,
    update_trip as db_update_trip,
)
from travelpilot.services.hotel_search import search_hotels_service
from travelpilot.services.itinerary import build_trip_itinerary_service
from travelpilot.services.places import (
    search_restaurants_service,
    search_visiting_places_service,
)
from travelpilot.services.recommendations import recommend_hotels_for_user
from travelpilot.services.weather import get_weather_forecast_service

logger = logging.getLogger(__name__)


def _error_response(error_type: str, exc: Exception) -> dict[str, Any]:
    """Return a credential-safe structured error payload."""
    return {
        "status": "error",
        "error_type": error_type,
        "message": redact_mongodb_uri(str(exc)),
    }


@asynccontextmanager
async def _server_lifespan(_server: MCPServer) -> AsyncIterator[dict[str, Any]]:
    """Manage MongoDB Atlas connection lifecycle with the MCP server."""
    db_connected = False
    try:
        connect_database()
        db_connected = True
    except (ConfigurationError, DatabaseConnectionError) as exc:
        logger.warning(
            "Startup MongoDB connection deferred: %s",
            redact_mongodb_uri(str(exc)),
        )

    try:
        yield {"db_connected": db_connected}
    finally:
        close_database()


mcp = MCPServer(
    name="TravelPilot",
    instructions=(
        "TravelPilot helps users search real hotels, visiting places, restaurants, and weather; "
        "save travel preferences; review search history; manage trips and day-by-day itineraries "
        "in MongoDB Atlas; and get personalized hotel recommendations. Never fabricate bookings "
        "or claim a booking is confirmed without a real provider confirmation."
    ),
    lifespan=_server_lifespan,
)


@mcp.tool(
    name="save_preferences",
    description=(
        "Save or update a user's travel preferences in MongoDB "
        "(preferred location, minimum hotel rating 1.0-5.0, nightly budget, and hotel type)."
    ),
)
def save_preferences(
    user_id: str,
    preferred_location: str,
    preferred_hotel_rating: float,
    budget_per_night: float,
    preferred_hotel_type: str = "any",
) -> dict[str, Any]:
    """Save a user's travel preferences."""
    try:
        preferences = db_save_user_preferences(
            user_id=user_id,
            preferred_location=preferred_location,
            preferred_hotel_rating=preferred_hotel_rating,
            budget_per_night=budget_per_night,
            preferred_hotel_type=preferred_hotel_type,
        )
        return {"status": "ok", "preferences": preferences}
    except (ValidationError, ValueError) as exc:
        return _error_response("validation_error", exc)
    except (ConfigurationError, DatabaseError) as exc:
        return _error_response("database_error", exc)


@mcp.tool(
    name="get_preferences",
    description="Retrieve a user's previously saved travel preferences from MongoDB.",
)
def get_preferences(user_id: str) -> dict[str, Any]:
    """Retrieve previously saved preferences for a user."""
    try:
        preferences = db_get_user_preferences(user_id=user_id)
        if preferences is None:
            return {
                "status": "not_found",
                "user_id": user_id.strip(),
                "preferences": None,
                "message": "No saved preferences found for this user.",
            }
        return {"status": "ok", "preferences": preferences}
    except ValueError as exc:
        return _error_response("validation_error", exc)
    except (ConfigurationError, DatabaseError) as exc:
        return _error_response("database_error", exc)


@mcp.tool(
    name="get_search_history",
    description=(
        "Retrieve previous hotel searches stored in MongoDB, optionally filtered "
        "by user_id and/or location, ordered from newest to oldest."
    ),
)
def get_search_history(
    user_id: str | None = None,
    location: str | None = None,
    limit: int = 10,
) -> dict[str, Any]:
    """Retrieve previous hotel searches."""
    try:
        searches = db_get_search_history(
            user_id=user_id,
            location=location,
            limit=limit,
        )
        return {
            "status": "ok",
            "count": len(searches),
            "searches": searches,
        }
    except ValueError as exc:
        return _error_response("validation_error", exc)
    except (ConfigurationError, DatabaseError) as exc:
        return _error_response("database_error", exc)


@mcp.tool(
    name="create_trip",
    description=(
        "Save a new trip in MongoDB with destination, ISO start_date/end_date (YYYY-MM-DD), "
        "number_of_travellers, total_budget, and status (planned, active, completed, cancelled)."
    ),
)
def create_trip(
    user_id: str,
    destination: str,
    start_date: str,
    end_date: str,
    number_of_travellers: int,
    total_budget: float,
    status: str = "planned",
    trip_id: str | None = None,
) -> dict[str, Any]:
    """Save a new trip to MongoDB."""
    try:
        trip = db_create_trip(
            user_id=user_id,
            destination=destination,
            start_date=start_date,
            end_date=end_date,
            number_of_travellers=number_of_travellers,
            total_budget=total_budget,
            status=status,
            trip_id=trip_id,
        )
        return {"status": "ok", "trip": trip}
    except (ValidationError, ValueError) as exc:
        return _error_response("validation_error", exc)
    except (ConfigurationError, DatabaseError) as exc:
        return _error_response("database_error", exc)


@mcp.tool(
    name="get_trip_details",
    description="Retrieve stored trip information from MongoDB by trip_id.",
)
def get_trip_details(trip_id: str, user_id: str | None = None) -> dict[str, Any]:
    """Retrieve stored trip information."""
    try:
        trip = db_get_trip(trip_id=trip_id, user_id=user_id)
        if trip is None:
            return {
                "status": "not_found",
                "trip_id": trip_id.strip(),
                "trip": None,
                "message": "Trip not found.",
            }
        return {"status": "ok", "trip": trip}
    except ValueError as exc:
        return _error_response("validation_error", exc)
    except (ConfigurationError, DatabaseError) as exc:
        return _error_response("database_error", exc)


@mcp.tool(
    name="update_trip",
    description=(
        "Modify an existing trip in MongoDB by trip_id. Supports updating destination, "
        "start_date, end_date, number_of_travellers, total_budget, or status."
    ),
)
def update_trip(
    trip_id: str,
    destination: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    number_of_travellers: int | None = None,
    total_budget: float | None = None,
    status: str | None = None,
    user_id: str | None = None,
) -> dict[str, Any]:
    """Modify an existing trip."""
    try:
        trip = db_update_trip(
            trip_id=trip_id,
            destination=destination,
            start_date=start_date,
            end_date=end_date,
            number_of_travellers=number_of_travellers,
            total_budget=total_budget,
            status=status,
            user_id=user_id,
        )
        return {"status": "ok", "trip": trip}
    except (ValidationError, ValueError) as exc:
        return _error_response("validation_error", exc)
    except (ConfigurationError, DatabaseError) as exc:
        return _error_response("database_error", exc)


@mcp.tool(
    name="search_hotels",
    description=(
        "Search real hotels by location, nightly budget, guest count, optional minimum rating, "
        "and hotel type (Amadeus/Google Places/OpenStreetMap with catalog fallback) and save to MongoDB."
    ),
)
async def search_hotels(
    location: str,
    budget: float,
    guest_count: int = 1,
    min_rating: float = 1.0,
    hotel_type: str | None = None,
    user_id: str | None = None,
    persist_search: bool = True,
    use_live_data: bool = True,
) -> dict[str, Any]:
    """Search hotels and persist the search in MongoDB."""
    try:
        result = await search_hotels_service(
            location=location,
            budget=budget,
            guest_count=guest_count,
            min_rating=min_rating,
            hotel_type=hotel_type,
            user_id=user_id,
            persist_search=persist_search,
            use_live_data=use_live_data,
        )
        return {"status": "ok", **result}
    except (ValidationError, ValueError) as exc:
        return _error_response("validation_error", exc)
    except (ConfigurationError, DatabaseError) as exc:
        return _error_response("database_error", exc)
    except httpx.HTTPError as exc:
        return _error_response("provider_error", exc)


@mcp.tool(
    name="recommend_hotels",
    description=(
        "Recommend hotels personalized for a user using their saved MongoDB preferences "
        "and recent hotel search history."
    ),
)
def recommend_hotels(
    user_id: str,
    location_override: str | None = None,
    max_results: int = 5,
) -> dict[str, Any]:
    """Recommend hotels based on stored user preferences and search history."""
    try:
        recommendations = recommend_hotels_for_user(
            user_id=user_id,
            location_override=location_override,
            max_results=max_results,
        )
        return {"status": "ok", **recommendations}
    except ValueError as exc:
        return _error_response("validation_error", exc)
    except (ConfigurationError, DatabaseError) as exc:
        return _error_response("database_error", exc)


@mcp.tool(
    name="search_visiting_places",
    description=(
        "Search real tourist attractions, landmarks, beaches, museums, and parks for a destination "
        "(using Google Places or OpenStreetMap + Wikipedia) and save the search to MongoDB."
    ),
)
async def search_visiting_places(
    location: str,
    category: str | None = None,
    limit: int = 10,
    user_id: str | None = None,
    persist_search: bool = True,
) -> dict[str, Any]:
    """Search visiting places / tourist attractions."""
    try:
        result = await search_visiting_places_service(
            location=location,
            category=category,
            limit=limit,
            user_id=user_id,
            persist_search=persist_search,
        )
        return {"status": "ok", **result}
    except (ValidationError, ValueError) as exc:
        return _error_response("validation_error", exc)
    except (ConfigurationError, DatabaseError) as exc:
        return _error_response("database_error", exc)
    except httpx.HTTPError as exc:
        return _error_response("provider_error", exc)


@mcp.tool(
    name="search_restaurants",
    description=(
        "Search real restaurants and cafes in a destination with optional cuisine filter "
        "(using Google Places or OpenStreetMap) and save the search to MongoDB."
    ),
)
async def search_restaurants(
    location: str,
    cuisine: str | None = None,
    limit: int = 10,
    user_id: str | None = None,
    persist_search: bool = True,
) -> dict[str, Any]:
    """Search restaurants and cafes."""
    try:
        result = await search_restaurants_service(
            location=location,
            cuisine=cuisine,
            limit=limit,
            user_id=user_id,
            persist_search=persist_search,
        )
        return {"status": "ok", **result}
    except (ValidationError, ValueError) as exc:
        return _error_response("validation_error", exc)
    except (ConfigurationError, DatabaseError) as exc:
        return _error_response("database_error", exc)
    except httpx.HTTPError as exc:
        return _error_response("provider_error", exc)


@mcp.tool(
    name="get_weather_forecast",
    description=(
        "Get a real daily weather forecast (min/max temperature, rain probability, conditions) "
        "for a destination and optional start_date/end_date (YYYY-MM-DD) via Open-Meteo."
    ),
)
async def get_weather_forecast(
    location: str,
    start_date: str | None = None,
    end_date: str | None = None,
) -> dict[str, Any]:
    """Fetch weather forecast for a destination."""
    try:
        forecast = await get_weather_forecast_service(
            location=location,
            start_date=start_date,
            end_date=end_date,
        )
        return {"status": "ok", "forecast": forecast}
    except ValueError as exc:
        return _error_response("validation_error", exc)
    except httpx.HTTPError as exc:
        return _error_response("provider_error", exc)


@mcp.tool(
    name="build_trip_itinerary",
    description=(
        "Build and save a day-by-day trip itinerary in MongoDB for an existing trip_id by combining "
        "real hotels, visiting places, restaurants, and weather forecast."
    ),
)
async def build_trip_itinerary(
    trip_id: str,
    user_id: str | None = None,
    cuisine_preference: str | None = None,
    include_weather: bool = True,
    max_days: int = 10,
) -> dict[str, Any]:
    """Build and persist a complete trip itinerary in MongoDB."""
    try:
        itinerary = await build_trip_itinerary_service(
            trip_id=trip_id,
            user_id=user_id,
            cuisine_preference=cuisine_preference,
            include_weather=include_weather,
            max_days=max_days,
        )
        return {"status": "ok", "itinerary": itinerary}
    except (ValidationError, ValueError) as exc:
        return _error_response("validation_error", exc)
    except (ConfigurationError, DatabaseError) as exc:
        return _error_response("database_error", exc)
    except httpx.HTTPError as exc:
        return _error_response("provider_error", exc)


@mcp.tool(
    name="get_trip_itinerary",
    description="Retrieve a previously built trip itinerary from MongoDB by trip_id.",
)
def get_trip_itinerary(trip_id: str, user_id: str | None = None) -> dict[str, Any]:
    """Retrieve stored trip itinerary."""
    try:
        itinerary = db_get_trip_itinerary(trip_id=trip_id, user_id=user_id)
        if itinerary is None:
            return {
                "status": "not_found",
                "trip_id": trip_id.strip(),
                "itinerary": None,
                "message": "No itinerary found for this trip_id.",
            }
        return {"status": "ok", "itinerary": itinerary}
    except ValueError as exc:
        return _error_response("validation_error", exc)
    except (ConfigurationError, DatabaseError) as exc:
        return _error_response("database_error", exc)


def run_server() -> None:
    """Start the TravelPilot MCP Server over stdio transport."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    mcp.run(transport="stdio")
