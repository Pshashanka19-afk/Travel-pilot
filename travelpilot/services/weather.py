"""Weather forecast service using Open-Meteo and destination geocoding."""

from __future__ import annotations

from typing import Any

from travelpilot.models import GeoLocation
from travelpilot.services.providers.open_travel import fetch_open_weather, geocode_destination


async def get_weather_forecast_service(
    location: str,
    *,
    start_date: str | None = None,
    end_date: str | None = None,
    geo: GeoLocation | None = None,
) -> dict[str, Any]:
    """Resolve a destination and fetch its live conditions & daily weather forecast."""
    if not location or not location.strip():
        raise ValueError("location must be a non-empty string.")

    resolved_geo = geo or await geocode_destination(location.strip())
    forecast = await fetch_open_weather(resolved_geo, start_date=start_date, end_date=end_date)
    return forecast.model_dump()
