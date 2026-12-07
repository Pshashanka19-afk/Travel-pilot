"""HTTP API Pydantic request and response schemas for Laya."""

from __future__ import annotations

from typing import Any, Literal
from datetime import date

from pydantic import BaseModel, ConfigDict, Field


class BuildItineraryRequest(BaseModel):
    """Optional parameters when generating a trip itinerary via REST API."""

    model_config = ConfigDict(extra="forbid")

    user_id: str | None = Field(default=None, max_length=128)
    cuisine_preference: str | None = Field(default=None, max_length=256)
    include_weather: bool = True
    max_days: int = Field(default=10, ge=1, le=30)


class RegisterRequest(BaseModel):
    """User registration payload."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1, max_length=200)
    email: str = Field(..., min_length=3, max_length=254)
    password: str = Field(..., min_length=6, max_length=256)
    gender: str = Field(default="neutral", max_length=32)


class ProfileUpdateRequest(BaseModel):
    """Authenticated user profile / guide persona update payload."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=200)
    gender: str | None = Field(default=None, max_length=32)


class LoginRequest(BaseModel):
    """User sign-in payload."""

    model_config = ConfigDict(extra="forbid")

    email: str = Field(..., min_length=1, max_length=254)
    password: str = Field(..., min_length=1, max_length=256)


class AgentPlanRequest(BaseModel):
    """Two-step guided trip request: place(s) + dates & budget."""

    model_config = ConfigDict(extra="forbid")

    place_query: str = Field(..., min_length=1, max_length=4000)
    start_date: str = Field(..., min_length=8, max_length=32)
    end_date: str = Field(..., min_length=8, max_length=32)
    total_budget: float = Field(..., gt=0.0, le=100_000_000.0)
    currency: str = Field(default="USD", min_length=3, max_length=10)
    travellers: int = Field(default=2, ge=1, le=50)
    travelling_with: str | None = Field(default=None, max_length=80)
    latitude: float | None = None
    longitude: float | None = None
    bounding_box: list[float] | None = None
    resolved_label: str | None = Field(default=None, max_length=500)
    user_id: str | None = Field(default=None, max_length=128)
    user_name: str | None = Field(default=None, max_length=150)
    gender: str | None = Field(default=None, max_length=32)


class AgentChatRequest(BaseModel):
    """Conversational follow-up request to the Laya AI Tourist Guide."""

    model_config = ConfigDict(extra="forbid")

    message: str = Field(..., min_length=1, max_length=8000)
    trip_id: str | None = Field(default=None, max_length=128)
    destination: str | None = Field(default=None, max_length=4000)
    start_date: str | None = Field(default=None, max_length=32)
    end_date: str | None = Field(default=None, max_length=32)
    total_budget: float | None = Field(default=None, gt=0.0, le=100_000_000.0)
    currency: str | None = Field(default=None, min_length=3, max_length=10)
    user_id: str | None = Field(default=None, max_length=128)
    user_name: str | None = Field(default=None, max_length=150)
    gender: str | None = Field(default=None, max_length=32)


class VoiceCommandRequest(BaseModel):
    """Transcribed user utterance and lightweight UI context for local AI routing."""

    model_config = ConfigDict(extra="forbid")

    message: str = Field(..., min_length=1, max_length=4000)
    context: dict[str, Any] = Field(default_factory=dict)


class ApiErrorResponse(BaseModel):
    """Standard credential-safe JSON error payload."""

    status: str = "error"
    error_type: str
    message: str


class HealthResponse(BaseModel):
    """Health check response."""

    status: str
    database: str
    providers: dict[str, bool]
    details: dict[str, Any] = Field(default_factory=dict)


class FareSearchRequest(BaseModel):
    """Validated one-way fare search; coordinates are never retained."""
    model_config = ConfigDict(extra="forbid")
    origin: str = Field(..., min_length=2, max_length=200)
    destination: str = Field(..., min_length=2, max_length=200)
    travel_date: date
    mode: Literal["flights", "buses", "trains", "all"] = "all"
