"""Optional Amadeus Hotel List & Live Offers provider adapter."""

from __future__ import annotations

import logging
from typing import Any

import httpx

from travelpilot.models import GeoLocation, HotelResult

logger = logging.getLogger(__name__)


async def _get_amadeus_token(
    client: httpx.AsyncClient,
    base_url: str,
    client_id: str,
    client_secret: str,
) -> str:
    """Obtain an OAuth2 access token from Amadeus."""
    resp = await client.post(
        f"{base_url.rstrip('/')}/v1/security/oauth2/token",
        data={
            "grant_type": "client_credentials",
            "client_id": client_id,
            "client_secret": client_secret,
        },
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    resp.raise_for_status()
    return str(resp.json()["access_token"])


async def fetch_amadeus_hotels(
    *,
    client_id: str,
    client_secret: str,
    base_url: str,
    geo: GeoLocation,
    guest_count: int = 1,
    limit: int = 10,
) -> list[HotelResult]:
    """Fetch real hotels and live offers (when available) from Amadeus API."""
    base = base_url.rstrip("/")
    async with httpx.AsyncClient(timeout=12.0) as client:
        token = await _get_amadeus_token(client, base, client_id, client_secret)
        headers = {"Authorization": f"Bearer {token}"}

        list_resp = await client.get(
            f"{base}/v1/reference-data/locations/hotels/by-geocode",
            headers=headers,
            params={
                "latitude": geo.latitude,
                "longitude": geo.longitude,
                "radius": 15,
                "radiusUnit": "KM",
            },
        )
        list_resp.raise_for_status()
        hotel_items = list(list_resp.json().get("data") or [])[:limit]
        if not hotel_items:
            return []

        hotel_ids = [str(item["hotelId"]) for item in hotel_items if item.get("hotelId")]
        offers_by_id: dict[str, dict[str, Any]] = {}
        if hotel_ids:
            try:
                offers_resp = await client.get(
                    f"{base}/v3/shopping/hotel-offers",
                    headers=headers,
                    params={
                        "hotelIds": ",".join(hotel_ids[:10]),
                        "adults": guest_count,
                    },
                )
                if offers_resp.is_success:
                    for offer_entry in offers_resp.json().get("data") or []:
                        hid = (offer_entry.get("hotel") or {}).get("hotelId")
                        if hid:
                            offers_by_id[str(hid)] = offer_entry
            except httpx.HTTPError as exc:
                logger.warning("Amadeus hotel-offers lookup skipped: %s", exc)

        results: list[HotelResult] = []
        for item in hotel_items:
            hid = str(item.get("hotelId") or "")
            name = str(item.get("name") or "").strip()
            if not hid or not name:
                continue
            geo_code = item.get("geoCode") or {}
            offer_entry = offers_by_id.get(hid, {})
            offers = offer_entry.get("offers") or []
            price_val: float | None = None
            currency = "USD"
            if offers:
                price_obj = offers[0].get("price") or {}
                total_raw = price_obj.get("total")
                if total_raw:
                    try:
                        parsed = float(total_raw)
                        if parsed > 0:
                            price_val = parsed
                    except ValueError:
                        pass
                currency = str(price_obj.get("currency") or "USD")

            addr_obj = item.get("address") or {}
            addr_lines = addr_obj.get("lines") or []
            address_str = ", ".join(
                str(x)
                for x in [*addr_lines, addr_obj.get("cityName"), addr_obj.get("countryCode")]
                if x
            )

            results.append(
                HotelResult(
                    hotel_id=f"amadeus_{hid}",
                    name=name.title(),
                    location=geo.display_name,
                    rating=None,
                    price_per_night=price_val,
                    currency=currency,
                    hotel_type="hotel",
                    address=address_str or None,
                    latitude=float(geo_code["latitude"]) if "latitude" in geo_code else None,
                    longitude=float(geo_code["longitude"]) if "longitude" in geo_code else None,
                    source="amadeus",
                )
            )
        return results
