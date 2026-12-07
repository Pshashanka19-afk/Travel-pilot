"""Fare-search orchestration with explicit provider availability."""
from datetime import date

from laya.config import get_provider_config
from laya.services.providers.fares import fetch_amadeus_flight_fares
from laya.services.providers.railcore import search_railcore_fares


def nearby_city(address: dict) -> str | None:
    """Choose transport-scale locality over neighborhood/suburb names."""
    return next((str(address[k]) for k in ("city", "town", "municipality", "county") if address.get(k)), None)


def compare_fares(results: list[dict], *, fx_rates: dict[str, float] | None = None,
                  fx_source: str | None = None) -> dict:
    """Rank returned provider offers by a transparent 60% fare / 40% duration blend."""
    if not results:
        return {"status": "unavailable", "winner": None,
                "explanation": "No provider returned fares, so Laya cannot recommend a mode."}
    modes = {str(row.get("mode")) for row in results}
    durations = [float((row.get("journey") or {}).get("duration_minutes")) for row in results
                 if (row.get("journey") or {}).get("duration_minutes") is not None]
    currencies = {str(row.get("currency") or "USD").upper() for row in results}
    if len(currencies) > 1 and not fx_rates:
        return {"status": "comparison_incomplete", "winner": None,
                "explanation": "Returned fares use different currencies and a currency conversion was unavailable; no best mode was selected."}
    if fx_rates and any(currency != "USD" and (currency not in fx_rates or float(fx_rates[currency]) <= 0) for currency in currencies):
        return {"status": "comparison_incomplete", "winner": None,
                "explanation": "An exchange rate was unavailable for one or more returned currencies; no best mode was selected."}
    fares = []
    for row in results:
        currency = str(row.get("currency") or "USD").upper()
        rate = float((fx_rates or {}).get(currency, 1.0))
        fares.append(float(row.get("fare", 0)) / rate if currency != "USD" else float(row.get("fare", 0)))
    min_fare, max_fare = min(fares), max(fares)
    min_duration, max_duration = (min(durations), max(durations)) if durations else (0.0, 0.0)
    scored: list[tuple[float, dict]] = []
    for row, normalized_fare in zip(results, fares):
        journey = row.get("journey") or {}
        fare_score = 1.0 if max_fare == min_fare else 1 - (normalized_fare - min_fare) / (max_fare - min_fare)
        duration = journey.get("duration_minutes")
        time_score = (1.0 if not durations or max_duration == min_duration else
                      (1 - (float(duration) - min_duration) / (max_duration - min_duration)) if duration is not None else 0.5)
        scored.append((round(0.6 * fare_score + 0.4 * time_score, 3), row))
    winner = max(scored, key=lambda pair: pair[0])[1]
    fx_note = f" Fares were converted using {fx_source or 'configured exchange rates'}." if len(currencies) > 1 else ""
    if fx_source == "offline_fallback":
        fx_note += " Conversion uses offline fallback rates, so this comparison is approximate."
    if len(modes) < 2:
        return {"status": "single_mode", "winner": winner,
                "explanation": f"Best balanced option among returned {winner.get('mode')} results; other transport modes did not return comparable offers.{fx_note}"}
    return {"status": "compared", "winner": winner,
            "explanation": "Best balance among returned offers, weighted 60% fare and 40% journey duration. Only modes with provider results were compared." + fx_note}


async def search_fares(*, origin: str, destination: str, travel_date: date, mode: str) -> dict:
    cfg = get_provider_config()
    modes = ["flights", "buses", "trains"] if mode == "all" else [mode]
    results = []
    availability = {}
    messages = {}
    for item in modes:
        if item == "flights" and cfg.has_flight_fares:
            offers = await fetch_amadeus_flight_fares(client_id=cfg.amadeus_client_id,
                client_secret=cfg.amadeus_client_secret, base_url=cfg.amadeus_base_url,
                origin=origin, destination=destination, travel_date=travel_date)
            results.extend(offers)
            availability[item] = (offers[0]["status"] if offers else "unavailable")
        elif item == "trains" and cfg.has_train_fares:
            offers = await search_railcore_fares(api_key=cfg.railcore_api_key,
                origin=origin, destination=destination, travel_date=travel_date,
                signing_secret=getattr(cfg, "railcore_hmac_secret", ""))
            results.extend(offers)
            availability[item] = "live" if offers else "unavailable"
            if not offers:
                messages[item] = "No published train fares were returned for this route and date."
        else:
            availability[item] = "unavailable"
    messages.setdefault("buses", "No authorized bus fare provider is configured.")
    if "trains" in availability and availability["trains"] == "unavailable" and "trains" not in messages and not cfg.has_train_fares:
        messages["trains"] = "Configure RAILCORE_API_KEY for Indian train schedules and fare results."
    messages.setdefault("flights", "Configure AMADEUS_CLIENT_ID and AMADEUS_CLIENT_SECRET for flight offers.")
    fx_rates = None
    fx_source = None
    if len({str(r.get("currency") or "USD").upper() for r in results}) > 1:
        from laya.services.currency import get_live_exchange_rates
        fx = await get_live_exchange_rates("USD")
        fx_rates = fx.get("rates")
        fx_source = fx.get("source")
    return {"origin": origin, "destination": destination, "travel_date": travel_date.isoformat(),
            "mode": mode, "results": results, "availability": availability,
            "comparison": compare_fares(results, fx_rates=fx_rates, fx_source=fx_source),
            "messages": {m: messages[m] for m, status in availability.items() if status == "unavailable" and m in messages}}
