"""Database and application configuration for Laya MCP Server."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

DEFAULT_DATABASE_NAME = "laya"
DEFAULT_SERVER_SELECTION_TIMEOUT_MS = 5000
DEFAULT_CONNECT_TIMEOUT_MS = 5000

_URI_CREDENTIALS_PATTERN = re.compile(r"(mongodb(?:\+srv)?://)([^:@/\s]+):([^@/\s]+)@")


class ConfigurationError(ValueError):
    """Raised when required configuration is missing or invalid."""


def redact_mongodb_uri(value: str) -> str:
    """Mask username and password inside any MongoDB URI string."""
    if not value:
        return value
    return _URI_CREDENTIALS_PATTERN.sub(r"\1***:***@", value)


def redact_secret(value: str | None) -> str:
    """Mask an API key or client secret for safe logging."""
    if not value:
        return ""
    stripped = value.strip()
    if len(stripped) <= 6:
        return "***"
    return f"{stripped[:2]}***{stripped[-2:]}"


def load_environment(env_file: str | Path | None = None) -> Path | None:
    """Load environment variables from `.env` without overriding explicit process vars.

    Searches an explicit path first, then `Laya/.env`, then the parent workspace `.env`.
    Returns the loaded `.env` path if found, otherwise `None`.
    """
    candidates: list[Path] = []
    if env_file is not None:
        candidates.append(Path(env_file))
    else:
        project_root = Path(__file__).resolve().parent.parent
        candidates.extend(
            [
                project_root / ".env",
                project_root.parent / ".env",
                Path.cwd() / ".env",
            ]
        )

    seen: set[Path] = set()
    for candidate in candidates:
        resolved = candidate.resolve()
        if resolved in seen:
            continue
        seen.add(resolved)
        if resolved.is_file():
            load_dotenv(dotenv_path=resolved, override=False)
            return resolved
    return None


@dataclass(frozen=True)
class DatabaseConfig:
    """Validated MongoDB Atlas connection settings."""

    mongodb_uri: str
    database_name: str = DEFAULT_DATABASE_NAME
    server_selection_timeout_ms: int = DEFAULT_SERVER_SELECTION_TIMEOUT_MS
    connect_timeout_ms: int = DEFAULT_CONNECT_TIMEOUT_MS

    def __post_init__(self) -> None:
        uri = self.mongodb_uri.strip()
        if not uri:
            raise ConfigurationError("MONGODB_URI is required and cannot be empty.")
        if not (uri.startswith("mongodb://") or uri.startswith("mongodb+srv://")):
            raise ConfigurationError(
                "MONGODB_URI must start with 'mongodb://' or 'mongodb+srv://'."
            )
        if "<username>" in uri or "<password>" in uri or "<cluster" in uri:
            raise ConfigurationError(
                "MONGODB_URI still contains placeholder values. Set real credentials in .env."
            )

        db_name = self.database_name.strip()
        if not db_name:
            raise ConfigurationError("MONGODB_DATABASE cannot be empty.")
        if any(ch in db_name for ch in (' ', '/', '\\', '.', '"', '$')):
            raise ConfigurationError("MONGODB_DATABASE contains invalid characters.")

        object.__setattr__(self, "mongodb_uri", uri)
        object.__setattr__(self, "database_name", db_name)

    @property
    def safe_uri(self) -> str:
        """Return the MongoDB URI with credentials redacted for safe logging."""
        return redact_mongodb_uri(self.mongodb_uri)

    def __repr__(self) -> str:
        return (
            f"DatabaseConfig(mongodb_uri={self.safe_uri!r}, "
            f"database_name={self.database_name!r}, "
            f"server_selection_timeout_ms={self.server_selection_timeout_ms}, "
            f"connect_timeout_ms={self.connect_timeout_ms})"
        )


def get_database_config(
    env_file: str | Path | None = None,
    *,
    reload_env: bool = True,
) -> DatabaseConfig:
    """Build and validate `DatabaseConfig` from environment variables."""
    if reload_env:
        load_environment(env_file=env_file)

    uri = os.getenv("MONGODB_URI", "")
    db_name = os.getenv("MONGODB_DATABASE", DEFAULT_DATABASE_NAME)
    timeout_raw = os.getenv(
        "MONGODB_SERVER_SELECTION_TIMEOUT_MS",
        str(DEFAULT_SERVER_SELECTION_TIMEOUT_MS),
    )
    connect_raw = os.getenv(
        "MONGODB_CONNECT_TIMEOUT_MS",
        str(DEFAULT_CONNECT_TIMEOUT_MS),
    )

    try:
        server_timeout = int(timeout_raw)
        connect_timeout = int(connect_raw)
    except ValueError as exc:
        raise ConfigurationError(
            "MongoDB timeout settings must be valid integers."
        ) from exc

    if server_timeout <= 0 or connect_timeout <= 0:
        raise ConfigurationError("MongoDB timeout settings must be positive integers.")

    return DatabaseConfig(
        mongodb_uri=uri,
        database_name=db_name,
        server_selection_timeout_ms=server_timeout,
        connect_timeout_ms=connect_timeout,
    )


DEFAULT_AMADEUS_BASE_URL = "https://test.api.amadeus.com"


@dataclass(frozen=True)
class ProviderConfig:
    """Optional external travel provider credentials and defaults."""

    google_places_api_key: str = ""
    amadeus_client_id: str = ""
    amadeus_client_secret: str = ""
    amadeus_base_url: str = DEFAULT_AMADEUS_BASE_URL
    hotel_api_url: str = ""
    railcore_api_key: str = ""
    railcore_hmac_secret: str = ""

    @property
    def has_google_places(self) -> bool:
        return bool(self.google_places_api_key.strip())

    @property
    def has_amadeus(self) -> bool:
        return bool(self.amadeus_client_id.strip() and self.amadeus_client_secret.strip())

    @property
    def has_flight_fares(self) -> bool:
        return self.has_amadeus

    @property
    def has_train_fares(self) -> bool:
        return bool(self.railcore_api_key.strip())

    def __repr__(self) -> str:
        return (
            f"ProviderConfig(has_google_places={self.has_google_places}, "
            f"has_amadeus={self.has_amadeus}, "
            f"google_key={redact_secret(self.google_places_api_key)!r}, "
            f"amadeus_base_url={self.amadeus_base_url!r})"
        )


def get_provider_config(
    env_file: str | Path | None = None,
    *,
    reload_env: bool = True,
) -> ProviderConfig:
    """Load optional external travel provider API keys from environment variables."""
    if reload_env:
        load_environment(env_file=env_file)

    return ProviderConfig(
        google_places_api_key=os.getenv("GOOGLE_PLACES_API_KEY", "").strip(),
        amadeus_client_id=os.getenv("AMADEUS_CLIENT_ID", "").strip(),
        amadeus_client_secret=os.getenv("AMADEUS_CLIENT_SECRET", "").strip(),
        amadeus_base_url=os.getenv("AMADEUS_BASE_URL", DEFAULT_AMADEUS_BASE_URL).strip()
        or DEFAULT_AMADEUS_BASE_URL,
        hotel_api_url=os.getenv("LAYA_HOTEL_API_URL", "").strip(),
        railcore_api_key=os.getenv("RAILCORE_API_KEY", "").strip(),
        railcore_hmac_secret=os.getenv("RAILCORE_HMAC_SECRET", "").strip(),
    )
