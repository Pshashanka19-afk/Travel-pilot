"""Live multi-currency conversion service for TravelPilot (12 major currencies)."""

from __future__ import annotations

import logging
import time
from typing import Any

import httpx

logger = logging.getLogger(__name__)

SUPPORTED_CURRENCIES: dict[str, dict[str, str]] = {
    "USD": {"name": "US Dollar", "symbol": "$"},
    "INR": {"name": "Indian Rupee", "symbol": "₹"},
    "EUR": {"name": "Euro", "symbol": "€"},
    "GBP": {"name": "British Pound", "symbol": "£"},
    "JPY": {"name": "Japanese Yen", "symbol": "¥"},
    "AED": {"name": "UAE Dirham", "symbol": "AED "},
    "AUD": {"name": "Australian Dollar", "symbol": "A$"},
    "CAD": {"name": "Canadian Dollar", "symbol": "C$"},
    "SGD": {"name": "Singapore Dollar", "symbol": "S$"},
    "THB": {"name": "Thai Baht", "symbol": "฿"},
    "CHF": {"name": "Swiss Franc", "symbol": "CHF "},
    "KRW": {"name": "South Korean Won", "symbol": "₩"},
}

# Emergency offline fallback rates relative to 1 USD if both live FX endpoints fail
_FALLBACK_USD_RATES: dict[str, float] = {
    "USD": 1.0,
    "INR": 84.5,
    "EUR": 0.92,
    "GBP": 0.79,
    "JPY": 152.0,
    "AED": 3.6725,
    "AUD": 1.54,
    "CAD": 1.40,
    "SGD": 1.34,
    "THB": 34.5,
    "CHF": 0.88,
    "KRW": 1395.0,
}

_CACHE_TTL_SECONDS = 3600.0
_rate_cache: dict[str, tuple[float, dict[str, float], str]] = {}


def normalize_currency(code: str | None) -> str:
    cleaned = (code or "USD").strip().upper()
    return cleaned if cleaned in SUPPORTED_CURRENCIES else "USD"


def currency_symbol(code: str | None) -> str:
    return SUPPORTED_CURRENCIES[normalize_currency(code)]["symbol"]


async def get_live_exchange_rates(base_currency: str = "USD") -> dict[str, Any]:
    """Fetch real-time exchange rates for supported currencies from Open ER-API / Frankfurter."""
    base = normalize_currency(base_currency)
    now = time.monotonic()
    cached = _rate_cache.get(base)
    if cached and (now - cached[0]) < _CACHE_TTL_SECONDS:
        _, cached_rates, source = cached
        return {
            "base": base,
            "source": source,
            "currencies": SUPPORTED_CURRENCIES,
            "rates": cached_rates,
        }

    rates: dict[str, float] | None = None
    source_used = "fallback_rates"

    async with httpx.AsyncClient(timeout=8.0) as client:
        # Primary: open.er-api.com (zero-key, supports all 12 currencies including INR, AED, SGD, THB, KRW)
        try:
            resp = await client.get(f"https://open.er-api.com/v6/latest/{base}")
            resp.raise_for_status()
            payload = resp.json()
            raw_rates = payload.get("rates") or {}
            if isinstance(raw_rates, dict) and raw_rates.get("USD"):
                rates = {
                    code: round(float(raw_rates.get(code, _FALLBACK_USD_RATES[code])), 6)
                    for code in SUPPORTED_CURRENCIES
                }
                rates[base] = 1.0
                source_used = "open_er_api_live"
        except (httpx.HTTPError, ValueError, KeyError) as exc:
            logger.warning("Open ER-API lookup failed for %s: %s", base, exc)

        # Secondary: Frankfurter API (ECB rates)
        if rates is None:
            try:
                symbols = ",".join(c for c in SUPPORTED_CURRENCIES if c != base)
                resp = await client.get(
                    "https://api.frankfurter.app/latest",
                    params={"from": base, "to": symbols},
                )
                resp.raise_for_status()
                raw_rates = resp.json().get("rates") or {}
                if isinstance(raw_rates, dict) and raw_rates:
                    base_in_usd = _FALLBACK_USD_RATES[base]
                    rates = {}
                    for code in SUPPORTED_CURRENCIES:
                        if code == base:
                            rates[code] = 1.0
                        elif code in raw_rates:
                            rates[code] = round(float(raw_rates[code]), 6)
                        else:
                            rates[code] = round(_FALLBACK_USD_RATES[code] / base_in_usd, 6)
                    source_used = "frankfurter_ecb_live"
            except (httpx.HTTPError, ValueError, KeyError) as exc:
                logger.warning("Frankfurter FX lookup failed for %s: %s", base, exc)

    if rates is None:
        base_in_usd = _FALLBACK_USD_RATES[base]
        rates = {
            code: round(_FALLBACK_USD_RATES[code] / base_in_usd, 6)
            for code in SUPPORTED_CURRENCIES
        }
        rates[base] = 1.0
        source_used = "offline_fallback"

    _rate_cache[base] = (now, rates, source_used)
    return {
        "base": base,
        "source": source_used,
        "currencies": SUPPORTED_CURRENCIES,
        "rates": rates,
    }


def convert_amount(
    amount: float,
    *,
    from_currency: str,
    to_currency: str,
    rates_from_base: dict[str, float],
    base_currency: str = "USD",
) -> float:
    """Convert an amount using a rate dictionary keyed relative to `base_currency`."""
    src = normalize_currency(from_currency)
    dst = normalize_currency(to_currency)
    if src == dst:
        return round(amount, 2)
    base = normalize_currency(base_currency)
    src_rate = 1.0 if src == base else float(rates_from_base.get(src, 1.0))
    dst_rate = 1.0 if dst == base else float(rates_from_base.get(dst, 1.0))
    if src_rate <= 0:
        src_rate = 1.0
    converted = (float(amount) / src_rate) * dst_rate
    return round(converted, 0 if dst in {"JPY", "KRW"} else 2)
