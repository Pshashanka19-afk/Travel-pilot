"""Authorized fare-provider adapters. Currently Amadeus flight offers only."""
from __future__ import annotations

from datetime import date, datetime, timezone
import re
from typing import Any

import httpx

from laya.services.providers.amadeus import _get_amadeus_token


async def fetch_amadeus_flight_fares(*, client_id: str, client_secret: str,
                                     base_url: str, origin: str,
                                     destination: str, travel_date: date) -> list[dict[str, Any]]:
    """Use Amadeus documented location and flight-offer endpoints."""
    base = base_url.rstrip("/")
    async with httpx.AsyncClient(timeout=15.0) as client:
        token = await _get_amadeus_token(client, base, client_id, client_secret)
        headers = {"Authorization": f"Bearer {token}"}
        async def airport_code(place: str) -> str:
            response = await client.get(f"{base}/v1/reference-data/locations", headers=headers,
                params={"subType": "CITY,AIRPORT", "keyword": place, "page[limit]": 1})
            response.raise_for_status()
            data = response.json().get("data") or []
            if not data:
                raise ValueError(f"Amadeus could not resolve an airport for {place}.")
            item = data[0]
            return str(item.get("iataCode") or (item.get("address") or {}).get("cityCode") or "")
        origin_code, destination_code = await airport_code(origin), await airport_code(destination)
        if not origin_code or not destination_code:
            raise ValueError("Amadeus could not resolve both airports.")
        response = await client.get(f"{base}/v2/shopping/flight-offers", headers=headers,
            params={"originLocationCode": origin_code, "destinationLocationCode": destination_code,
                    "departureDate": travel_date.isoformat(), "adults": 1, "currencyCode": "USD", "max": 10})
        response.raise_for_status()
        body = response.json()
    retrieved = datetime.now(timezone.utc).isoformat()
    result_status = "estimated" if "test.api.amadeus.com" in base.lower() else "live"
    offers = []
    for offer in body.get("data") or []:
        itinerary = (offer.get("itineraries") or [{}])[0]
        segments = itinerary.get("segments") or []
        first, last = (segments[0], segments[-1]) if segments else ({}, {})
        duration_match = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?", str(itinerary.get("duration") or ""))
        duration_minutes = (int(duration_match.group(1) or 0) * 60 + int(duration_match.group(2) or 0)) if duration_match else None
        offers.append({"mode": "flights", "fare": float((offer.get("price") or {}).get("grandTotal") or 0),
            "currency": (offer.get("price") or {}).get("currency", "USD"), "provider": "Amadeus",
            "journey": {"departure": (first.get("departure") or {}).get("at"), "arrival": (last.get("arrival") or {}).get("at"),
                        "stops": max(0, len(segments)-1), "origin": origin_code, "destination": destination_code,
                        "duration_minutes": duration_minutes},
            "retrieved_at": retrieved, "status": result_status})
    return offers
