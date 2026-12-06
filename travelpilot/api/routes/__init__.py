"""API router exports."""

from travelpilot.api.routes.agent import router as agent_router
from travelpilot.api.routes.auth import router as auth_router
from travelpilot.api.routes.discovery import router as discovery_router
from travelpilot.api.routes.health import router as health_router
from travelpilot.api.routes.preferences import router as preferences_router
from travelpilot.api.routes.trips import router as trips_router

__all__ = [
    "agent_router",
    "auth_router",
    "discovery_router",
    "health_router",
    "preferences_router",
    "trips_router",
]
