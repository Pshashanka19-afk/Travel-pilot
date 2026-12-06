"""External travel data provider adapters."""

from travelpilot.services.providers.amadeus import fetch_amadeus_hotels
from travelpilot.services.providers.google_places import (
    fetch_google_hotels,
    fetch_google_places,
    fetch_google_restaurants,
)
from travelpilot.services.providers.open_travel import (
    fetch_open_weather,
    fetch_osm_hotels,
    fetch_osm_restaurants,
    fetch_osm_visiting_places,
    geocode_destination,
)

__all__ = [
    "fetch_amadeus_hotels",
    "fetch_google_hotels",
    "fetch_google_places",
    "fetch_google_restaurants",
    "fetch_open_weather",
    "fetch_osm_hotels",
    "fetch_osm_restaurants",
    "fetch_osm_visiting_places",
    "geocode_destination",
]
