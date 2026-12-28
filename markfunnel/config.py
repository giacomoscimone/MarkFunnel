"""Persistent configuration stored in config.json beside MarkFunnel.exe."""

from __future__ import annotations

import json
import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from markfunnel.formats import get_default_selected_extras, normalize_extras
from markfunnel.paths import get_config_path

CURRENT_SCHEMA_VERSION = 1
VALID_THEMES: tuple[str, ...] = ("system", "light", "dark")


def utc_now_iso() -> str:
    """Return the current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _sanitize_theme(value: Any) -> str:
    if isinstance(value, str):
        candidate = value.strip().lower()
        if candidate in VALID_THEMES:
            return candidate
    return "system"


def _sanitize_str_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return normalize_extras(item for item in value if isinstance(item, str))


@dataclass
class AppConfig:
    """User settings and runtime metadata persisted inside config.json."""

    schema_version: int = CURRENT_SCHEMA_VERSION
    setup_completed: bool = False
    theme: str = "system"
    selected_extras: list[str] = field(default_factory=get_default_selected_extras)
    installed_extras: list[str] = field(default_factory=list)
    markitdown_version: str = ""
    last_app_dir: str = ""
    last_updated_utc: str = ""

    def to_dict(self) -> dict[str, Any]:
        """Serialize configuration to a JSON-compatible dictionary."""
        return {
            "schema_version": CURRENT_SCHEMA_VERSION,
            "setup_completed": bool(self.setup_completed),
            "theme": _sanitize_theme(self.theme),
            "selected_extras": normalize_extras(self.selected_extras),
            "installed_extras": normalize_extras(self.installed_extras),
            "markitdown_version": str(self.markitdown_version).strip(),
            "last_app_dir": str(self.last_app_dir),
            "last_updated_utc": str(self.last_updated_utc),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> AppConfig:
        """Create a validated AppConfig from decoded JSON data."""
        raw_schema = data.get("schema_version", CURRENT_SCHEMA_VERSION)
        schema_version = raw_schema if isinstance(raw_schema, int) else CURRENT_SCHEMA_VERSION

        setup_completed = bool(data.get("setup_completed", False))
        theme = _sanitize_theme(data.get("theme", "system"))

        if "selected_extras" in data:
            selected_extras = _sanitize_str_list(data.get("selected_extras"))
        else:
            selected_extras = get_default_selected_extras()

        installed_extras = _sanitize_str_list(data.get("installed_extras", []))

        raw_version = data.get("markitdown_version", "")
        markitdown_version = raw_version.strip() if isinstance(raw_version, str) else ""

        raw_last_dir = data.get("last_app_dir", "")
        last_app_dir = raw_last_dir if isinstance(raw_last_dir, str) else ""

        raw_updated = data.get("last_updated_utc", "")
        last_updated_utc = raw_updated if isinstance(raw_updated, str) else ""

        return cls(
            schema_version=schema_version,
            setup_completed=setup_completed,
            theme=theme,
            selected_extras=selected_extras,
            installed_extras=installed_extras,
            markitdown_version=markitdown_version,
            last_app_dir=last_app_dir,
            last_updated_utc=last_updated_utc,
        )


def load_config(path: Path | None = None) -> AppConfig:
    """Load config.json or return safe defaults if missing or corrupted."""
    config_path = path if path is not None else get_config_path()
    if not config_path.is_file():
        return AppConfig()

    try:
        raw_text = config_path.read_text(encoding="utf-8")
        decoded = json.loads(raw_text)
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return AppConfig()

    if not isinstance(decoded, Mapping):
        return AppConfig()

    return AppConfig.from_dict(decoded)


def save_config(config: AppConfig, path: Path | None = None) -> None:
    """Atomically write config.json to avoid corruption on crash or power loss."""
    config_path = path if path is not None else get_config_path()
    config_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = config_path.with_name(f"{config_path.name}.tmp")

    payload = json.dumps(config.to_dict(), indent=2, ensure_ascii=False) + "\n"
    try:
        tmp_path.write_text(payload, encoding="utf-8")
        os.replace(tmp_path, config_path)
    except OSError:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise