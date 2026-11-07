"""Safe loading of repository configuration JSON files."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


class ConfigError(RuntimeError):
    """An expected configuration loading or shape error."""


def load_json_config(filename: str | Path, config_dir: Path = Path("config")) -> dict[str, Any]:
    """Load one JSON object from the configured directory with readable errors."""
    config_path = Path(filename)
    if not config_path.is_absolute():
        config_path = config_dir / config_path
    config_path = config_path.resolve()
    if not config_path.is_file():
        raise ConfigError(f"Configuration file does not exist: {config_path}")
    try:
        data = json.loads(config_path.read_text(encoding="utf-8"))
    except UnicodeDecodeError as exc:
        raise ConfigError(f"Configuration is not UTF-8 text: {config_path}") from exc
    except json.JSONDecodeError as exc:
        raise ConfigError(f"Invalid JSON in {config_path}: {exc.msg}") from exc
    if not isinstance(data, dict):
        raise ConfigError(f"Configuration must contain a JSON object: {config_path}")
    return data
