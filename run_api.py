"""Entry point for running the TravelPilot FastAPI REST Backend."""

from __future__ import annotations

import logging
import os

import uvicorn


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    host = os.getenv("API_HOST", "127.0.0.1")
    port = int(os.getenv("API_PORT", "8000"))
    reload_enabled = os.getenv("API_RELOAD", "false").lower() == "true"
    uvicorn.run("travelpilot.api.app:app", host=host, port=port, reload=reload_enabled)


if __name__ == "__main__":
    main()
