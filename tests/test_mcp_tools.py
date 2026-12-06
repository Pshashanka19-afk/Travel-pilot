"""End-to-end tests for TravelPilot MCP Server tools using mocked MongoDB."""

from __future__ import annotations

import asyncio
import json
from typing import Any

from tests.conftest import MockDatabase
from travelpilot.db import DatabaseOperationError
from travelpilot.server import mcp


def _extract_payload(call_result: Any) -> dict[str, Any]:
    """Extract structured JSON dict from MCP CallToolResult."""
    if getattr(call_result, "structuredContent", None):
        return dict(call_result.structuredContent)
    text_blocks = [
        block.text for block in call_result.content if getattr(block, "text", None)
    ]
    return json.loads(text_blocks[0])


def test_mcp_server_exposes_all_required_tools() -> None:
    tools = asyncio.run(mcp.list_tools())
    tool_names = {tool.name for tool in tools}
    expected = {
        "save_preferences",
        "get_preferences",
        "get_search_history",
        "create_trip",
        "get_trip_details",
        "update_trip",
        "search_hotels",
        "recommend_hotels",
        "search_visiting_places",
        "search_restaurants",
        "get_weather_forecast",
        "build_trip_itinerary",
        "get_trip_itinerary",
    }
    assert expected.issubset(tool_names)


def test_mcp_tools_preferences_search_trips_and_recommendations(mock_db: MockDatabase) -> None:
    save_res = _extract_payload(
        asyncio.run(
            mcp.call_tool(
                "save_preferences",
                {
                    "user_id": "user_mcp",
                    "preferred_location": "Goa",
                    "preferred_hotel_rating": 4.3,
                    "budget_per_night": 230.0,
                    "preferred_hotel_type": "resort",
                },
            )
        )
    )
    assert save_res["status"] == "ok"
    assert save_res["preferences"]["preferred_location"] == "Goa"

    get_pref_res = _extract_payload(
        asyncio.run(mcp.call_tool("get_preferences", {"user_id": "user_mcp"}))
    )
    assert get_pref_res["status"] == "ok"
    assert get_pref_res["preferences"]["budget_per_night"] == 230.0

    search_res = _extract_payload(
        asyncio.run(
            mcp.call_tool(
                "search_hotels",
                {
                    "location": "Goa",
                    "budget": 250.0,
                    "guest_count": 2,
                    "user_id": "user_mcp",
                    "use_live_data": False,
                },
            )
        )
    )
    assert search_res["status"] == "ok"
    assert search_res["count"] >= 1
    assert search_res["search_id"] is not None

    history_res = _extract_payload(
        asyncio.run(mcp.call_tool("get_search_history", {"user_id": "user_mcp", "limit": 5}))
    )
    assert history_res["status"] == "ok"
    assert history_res["count"] == 1

    rec_res = _extract_payload(
        asyncio.run(mcp.call_tool("recommend_hotels", {"user_id": "user_mcp"}))
    )
    assert rec_res["status"] == "ok"
    assert rec_res["used_saved_preferences"] is True
    assert len(rec_res["recommendations"]) >= 1

    create_trip_res = _extract_payload(
        asyncio.run(
            mcp.call_tool(
                "create_trip",
                {
                    "user_id": "user_mcp",
                    "destination": "Goa, India",
                    "start_date": "2026-12-24",
                    "end_date": "2026-12-28",
                    "number_of_travellers": 2,
                    "total_budget": 1200.0,
                    "trip_id": "trip_mcp_1",
                },
            )
        )
    )
    assert create_trip_res["status"] == "ok"
    assert create_trip_res["trip"]["trip_id"] == "trip_mcp_1"

    trip_details_res = _extract_payload(
        asyncio.run(mcp.call_tool("get_trip_details", {"trip_id": "trip_mcp_1"}))
    )
    assert trip_details_res["status"] == "ok"
    assert trip_details_res["trip"]["destination"] == "Goa, India"

    update_trip_res = _extract_payload(
        asyncio.run(
            mcp.call_tool(
                "update_trip",
                {"trip_id": "trip_mcp_1", "status": "active", "total_budget": 1500.0},
            )
        )
    )
    assert update_trip_res["status"] == "ok"
    assert update_trip_res["trip"]["status"] == "active"
    assert update_trip_res["trip"]["total_budget"] == 1500.0


def test_mcp_tool_returns_safe_error_when_database_fails(monkeypatch) -> None:
    def raise_db_err(*args, **kwargs):
        raise DatabaseOperationError(
            "Failed on mongodb+srv://user:supersecret@cluster0.mongodb.net"
        )

    monkeypatch.setattr("travelpilot.server.db_get_user_preferences", raise_db_err)

    res = _extract_payload(
        asyncio.run(mcp.call_tool("get_preferences", {"user_id": "u1"}))
    )
    assert res["status"] == "error"
    assert res["error_type"] == "database_error"
    assert "supersecret" not in res["message"]
    assert "***:***@" in res["message"]
