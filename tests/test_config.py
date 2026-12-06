"""Tests for database configuration and credential redaction."""

from __future__ import annotations

from pathlib import Path

import pytest

from travelpilot.config import (
    ConfigurationError,
    DatabaseConfig,
    get_database_config,
    redact_mongodb_uri,
)


def test_redact_mongodb_uri_masks_credentials() -> None:
    raw = "mongodb+srv://alice:s3cr3tPass@cluster0.abcde.mongodb.net/?retryWrites=true"
    redacted = redact_mongodb_uri(raw)
    assert "alice" not in redacted
    assert "s3cr3tPass" not in redacted
    assert "mongodb+srv://***:***@cluster0.abcde.mongodb.net/" in redacted


def test_database_config_repr_never_exposes_password() -> None:
    cfg = DatabaseConfig(
        mongodb_uri="mongodb+srv://dbuser:topsecret99@cluster0.example.mongodb.net/",
        database_name="travelpilot",
    )
    rendered = repr(cfg)
    assert "topsecret99" not in rendered
    assert "dbuser" not in rendered
    assert "***:***@" in rendered


def test_get_database_config_reads_env_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MONGODB_URI", raising=False)
    monkeypatch.delenv("MONGODB_DATABASE", raising=False)

    env_file = tmp_path / ".env"
    env_file.write_text(
        "MONGODB_URI=mongodb+srv://u1:p1@cluster0.test.mongodb.net/\n"
        "MONGODB_DATABASE=travelpilot_test\n",
        encoding="utf-8",
    )

    cfg = get_database_config(env_file=env_file)
    assert cfg.database_name == "travelpilot_test"
    assert cfg.safe_uri == "mongodb+srv://***:***@cluster0.test.mongodb.net/"


@pytest.mark.parametrize(
    "bad_uri",
    [
        "",
        "http://localhost:27017",
        "mongodb+srv://<username>:<password>@cluster0.mongodb.net/",
    ],
)
def test_invalid_mongodb_uri_raises_configuration_error(bad_uri: str) -> None:
    with pytest.raises(ConfigurationError):
        DatabaseConfig(mongodb_uri=bad_uri, database_name="travelpilot")


def test_missing_env_uri_raises_configuration_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("MONGODB_URI", raising=False)
    empty_env = tmp_path / ".env"
    empty_env.write_text("MONGODB_DATABASE=travelpilot\n", encoding="utf-8")

    with pytest.raises(ConfigurationError, match="MONGODB_URI"):
        get_database_config(env_file=empty_env)
