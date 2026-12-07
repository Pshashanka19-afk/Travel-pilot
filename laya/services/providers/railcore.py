"""RailCore documented Indian rail station, route, and fare API adapter."""
from __future__ import annotations

from datetime import date, datetime, timezone
import base64
import hashlib
import hmac
import secrets
from typing import Any
from urllib.parse import quote

import httpx


BASE_URL = "https://ir.railcore.tech/v1"


class RailCoreError(RuntimeError):
    """Safe provider error that never includes request headers or API keys."""
    def __init__(self, status_code: int, *, code: str | None = None):
        self.status_code = status_code
        if code == "SIGNATURE_INVALID":
            message = "RailCore rejected the request signature. If this is a Growth, Scale, or Enterprise key, set RAILCORE_HMAC_SECRET to its signing secret."
        elif code == "SCOPE_MISSING":
            message = "RailCore key is valid but missing a required scope. Enable stations:read, journeys:read, and fares:read for the key."
        elif status_code == 401:
            message = "RailCore rejected the API key. Check RAILCORE_API_KEY and that it is active."
        elif status_code == 403:
            message = "RailCore denied this request. Check the key plan and station, journey, and fare API permissions."
        elif status_code == 402:
            message = "RailCore account request credits are exhausted. Check the provider plan or monthly quota."
        elif status_code == 429:
            message = "RailCore rate limit reached. Wait briefly and try again."
        else:
            message = f"RailCore could not complete the fare lookup (HTTP {status_code}). Try again later."
        super().__init__(message)


def _check_response(response: httpx.Response) -> None:
    if response.status_code >= 400:
        try:
            code = (response.json().get("error") or {}).get("code")
        except (ValueError, AttributeError):
            code = None
        raise RailCoreError(response.status_code, code=code)


def _check_payload(body: dict[str, Any], response: httpx.Response) -> None:
    if body.get("success") is False or body.get("error"):
        error = body.get("error") or {}
        code = str(error.get("code") or "")
        try:
            status = int(error.get("status") or error.get("http_status") or response.status_code)
        except (TypeError, ValueError):
            status = response.status_code
        raise RailCoreError(status if status >= 400 else 502, code=code)


def _signed_headers(*, api_key: str, signing_secret: str = "", path: str,
                    params: dict[str, str], timestamp: str | None = None,
                    nonce: str | None = None) -> tuple[dict[str, str], str]:
    """Build headers and canonical query for a GET request per RailCore HMAC docs."""
    query = "&".join(f"{quote(k, safe='-_.~')}={quote(str(v), safe='-_.~')}"
                      for k, v in sorted(params.items()))
    headers = {"X-RailCore-Key": api_key}
    if signing_secret:
        stamp = timestamp or str(int(datetime.now(timezone.utc).timestamp()))
        request_nonce = nonce or secrets.token_hex(16)
        body_hash = hashlib.sha256(b"").hexdigest()
        payload = "\n".join(("GET", path, query, body_hash, stamp, request_nonce))
        signature = base64.b64encode(hmac.new(signing_secret.encode(), payload.encode(), hashlib.sha256).digest()).decode()
        headers.update({"X-RailCore-Timestamp": stamp, "X-RailCore-Nonce": request_nonce,
                        "X-RailCore-Signature": signature})
    return headers, query


async def search_railcore_fares(*, api_key: str, origin: str, destination: str,
                                travel_date: date, signing_secret: str = "") -> list[dict[str, Any]]:
    """Resolve city inputs to station codes and return route fares with schedule details."""
    async with httpx.AsyncClient(timeout=20.0) as client:
        async def station_code(query: str) -> str:
            path = "/v1/stations/search"
            params = {"q": query, "limit": "5"}
            headers, query_string = _signed_headers(api_key=api_key, signing_secret=signing_secret, path=path, params=params)
            response = await client.get(f"https://ir.railcore.tech{path}?{query_string}", headers=headers)
            _check_response(response)
            body = response.json()
            _check_payload(body, response)
            candidates = (body.get("data") or {}).get("results") or []
            if not candidates:
                raise ValueError(f"No Indian rail station matched {query!r}. Try a station name or code.")
            # Provider ranks canonical major stations first; users see city-level matches.
            return str(candidates[0].get("station_code") or "")

        from_code = await station_code(origin)
        to_code = await station_code(destination)
        if not from_code or not to_code:
            raise ValueError("Could not resolve both origins to Indian rail stations.")
        route_path = "/v1/routes/trains"
        route_params = {"from": from_code, "to": to_code, "date": travel_date.isoformat(), "quota": "GN", "match": "station"}
        route_headers, route_query = _signed_headers(api_key=api_key, signing_secret=signing_secret, path=route_path, params=route_params)
        route_response = await client.get(f"https://ir.railcore.tech{route_path}?{route_query}", headers=route_headers)
        _check_response(route_response)
        route_body = route_response.json()
        _check_payload(route_body, route_response)
        data = route_body.get("data") or {}
        fare_path = "/v1/fares/search"
        fare_params = {"from": from_code, "to": to_code, "date": travel_date.isoformat(), "quota": "GN"}
        fare_headers, fare_query = _signed_headers(api_key=api_key, signing_secret=signing_secret, path=fare_path, params=fare_params)
        fare_response = await client.get(f"https://ir.railcore.tech{fare_path}?{fare_query}", headers=fare_headers)
        if fare_response.status_code == 404:
            return []
        _check_response(fare_response)
        fare_body = fare_response.json()
        _check_payload(fare_body, fare_response)
        fare_data = fare_body.get("data") or {}
    meta = fare_body.get("meta") or {}
    freshness = meta.get("freshness") or {}
    retrieved_at = freshness.get("retrieved_at") or meta.get("timestamp") or datetime.now(timezone.utc).isoformat()
    result_status = "cached" if str(freshness.get("mode", "live")).lower() == "cached" else "live"
    route_by_number = {str(t.get("train_number")): t for t in data.get("trains") or []}
    results: list[dict[str, Any]] = []
    for fare_train in fare_data.get("trains") or []:
        train_number = str(fare_train.get("train_number") or "")
        train = route_by_number.get(train_number, {})
        fares = fare_train.get("fares") or []
        for item in fares:
            amount = item.get("fare")
            if amount is None:
                continue
            results.append({"mode": "trains", "fare": float(amount),
                "currency": str(item.get("currency") or "INR"), "provider": "RailCore (independent data provider)",
                "journey": {"train_number": train_number,
                    "train_name": str(train.get("extended_train_name") or train.get("train_name") or "Train"),
                    "departure": train.get("departure_time"), "arrival": train.get("arrival_time"),
                    "duration_minutes": train.get("duration_minutes"),
                    "origin": str(train.get("from_station_name") or data.get("from_station_code") or from_code),
                    "destination": str(train.get("to_station_name") or data.get("to_station_code") or to_code),
                    "class_code": str(item.get("class_code") or "")},
                "retrieved_at": retrieved_at, "status": result_status})
    return results
