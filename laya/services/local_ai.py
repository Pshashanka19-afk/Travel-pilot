"""Local Ollama model integration for natural language voice commands."""

from __future__ import annotations

import json
import os
from datetime import date
from typing import Any

import httpx


VOICE_INTENT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "action": {"type": "string", "enum": ["plan_trip", "guide_chat", "fare_search", "hotel_search", "restaurant_search", "places_search", "weather", "open_page", "greeting", "clarify"]},
        "reply": {"type": "string"},
        "destination": {"type": ["string", "null"]},
        "origin": {"type": ["string", "null"]},
        "start_date": {"type": ["string", "null"]},
        "end_date": {"type": ["string", "null"]},
        "duration_days": {"type": ["integer", "null"]},
        "budget": {"type": ["number", "null"]},
        "currency": {"type": ["string", "null"]},
        "travellers": {"type": ["integer", "null"]},
        "travelling_with": {"type": ["string", "null"]},
        "category": {"type": ["string", "null"]},
        "cuisine": {"type": ["string", "null"]},
        "mode": {"type": ["string", "null"], "enum": ["flights", "buses", "trains", "all", None]},
        "page": {"type": ["string", "null"], "enum": ["guide", "fares", "trips", "history", None]},
    },
    "required": ["action", "reply", "destination", "origin", "start_date", "end_date", "duration_days", "budget", "currency", "travellers", "travelling_with", "category", "cuisine", "mode", "page"],
    "additionalProperties": False,
}


def ollama_settings() -> tuple[str, str]:
    base_url = os.getenv("LOCAL_AI_URL", "http://127.0.0.1:11434").strip().rstrip("/")
    model = os.getenv("LOCAL_AI_MODEL", "qwen3:4b").strip()
    return base_url, model


async def interpret_voice_command(message: str, context: dict[str, Any] | None = None) -> dict[str, Any]:
    """Convert a transcript into a constrained travel action using local Ollama."""
    base_url, model = ollama_settings()
    prompt = {
        "transcript": message,
        "current_context": context or {},
        "today": (context or {}).get("today") or date.today().isoformat(),
    }
    system = (
        "You are Laya's voice travel assistant. Understand the latest utterance using the recent turns only to resolve references. "
        "Return one JSON object matching the supplied schema. The reply field is spoken aloud: answer the user's actual question "
        "directly in one concise, natural sentence, or ask only for the next missing detail. Never invent a search result, "
        "price, opening time, reservation, or completed action. Use guide_chat for general questions about the trip context. "
        "Use the appropriate search action for current weather, transport fares, hotels, restaurants, attractions, or shopping. "
        "Choose plan_trip when the user is planning or "
        "changing a trip; ask a concise follow-up in reply and set missing values to null. For a new trip, capture "
        "both the number of travelers and who they are (solo, partner, family, friends, colleagues, or another group); "
        "do not assume either value. For fare searches, "
        "always choose fare_search even when route or date details are missing, and ask for the missing details in reply. "
        "Dates must be YYYY-MM-DD; "
        "resolve relative dates using today in the request. Budget must be numeric and currency an ISO code. "
        "Choose fare_search for flights, buses, trains, or fare comparisons; hotel_search for places to stay; "
        "restaurant_search for eateries; places_search for attractions or shopping streets; weather for forecasts; "
        "open_page for navigation requests; "
        "guide_chat for questions about an active trip; greeting for greetings. Never claim a booking is made. "
        "For trip planning, keep plan_trip when some trip fields are missing so the app can remember collected details. "
        "Use clarify only when the intent itself is unclear, and ask only for the next useful detail."
    )
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(90.0, connect=3.0)) as client:
            response = await client.post(
                f"{base_url}/api/chat",
                json={
                    "model": model,
                    "stream": False,
                    "think": False,
                    "format": VOICE_INTENT_SCHEMA,
                    "options": {"temperature": 0.1, "num_predict": 256},
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": json.dumps(prompt, ensure_ascii=False)},
                    ],
                },
            )
            response.raise_for_status()
            data = response.json()
        result = json.loads(data["message"]["content"])
    except (httpx.HTTPError, KeyError, ValueError, TypeError) as exc:
        raise RuntimeError(
            "The local AI model is unavailable. Start Ollama and download the configured model "
            f"('{model}'), then try again. Details: {exc}"
        ) from exc
    return result
