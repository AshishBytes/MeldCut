"""Load and validate configurable AI provider routing without exposing secrets."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ai_video_studio.core.config import ConfigError, load_json_config

DEFAULT_AI_PROVIDERS_CONFIG = Path("config/ai-providers.json")


@dataclass(frozen=True)
class TaskRoute:
    """Provider and model assignment for one AI workflow task."""

    task: str
    provider: str
    model: str


@dataclass(frozen=True)
class AIProviderConfig:
    """Configuration for a single AI provider (cloud or local)."""

    name: str
    enabled: bool
    kind: str
    default_model: str
    supports_audio_input: bool
    api_key_env: str = ""
    base_url: str = ""
    base_url_env: str = ""
    notes: str = ""

    def is_configured(self, env: dict[str, str] | None = None) -> bool:
        """Return True when the provider has required credentials or local endpoint."""
        environ = env if env is not None else os.environ
        if self.kind == "local":
            resolved_url = environ.get(self.base_url_env, self.base_url) if self.base_url_env else self.base_url
            return bool(resolved_url and resolved_url.strip())
        if not self.api_key_env:
            return False
        return bool(environ.get(self.api_key_env, "").strip())


@dataclass(frozen=True)
class AIProvidersRegistry:
    """Validated AI provider registry and task routing table."""

    schema_version: int
    task_routes: dict[str, TaskRoute]
    retry_backoff_minutes: tuple[int, ...]
    providers: dict[str, AIProviderConfig]

    def route_for(self, task: str, *, override_provider: str | None = None, override_model: str | None = None) -> TaskRoute:
        """Resolve the provider and model for a task, applying optional overrides."""
        base = self.task_routes.get(task)
        if base is None and not override_provider:
            raise ConfigError(f"No AI task route configured for '{task}'.")
        provider_name = override_provider or base.provider  # type: ignore[union-attr]
        provider = self.providers.get(provider_name)
        if provider is None:
            raise ConfigError(f"Unknown AI provider '{provider_name}' for task '{task}'.")
        if not provider.enabled:
            raise ConfigError(f"AI provider '{provider_name}' is disabled in configuration.")
        model = override_model or (base.model if base and base.provider == provider_name else provider.default_model)
        return TaskRoute(task=task, provider=provider_name, model=model)


def _parse_provider(name: str, raw: Any) -> AIProviderConfig:
    if not isinstance(raw, dict):
        raise ConfigError(f"Provider '{name}' entry must be a JSON object.")
    kind = str(raw.get("kind", "cloud")).strip()
    if kind not in {"cloud", "local"}:
        raise ConfigError(f"Provider '{name}' kind must be 'cloud' or 'local', got '{kind}'.")
    default_model = str(raw.get("default_model", "")).strip()
    if not default_model:
        raise ConfigError(f"Provider '{name}' must define a non-empty default_model.")
    return AIProviderConfig(
        name=name,
        enabled=bool(raw.get("enabled", False)),
        kind=kind,
        default_model=default_model,
        supports_audio_input=bool(raw.get("supports_audio_input", False)),
        api_key_env=str(raw.get("api_key_env", "")).strip(),
        base_url=str(raw.get("base_url", "")).strip(),
        base_url_env=str(raw.get("base_url_env", "")).strip(),
        notes=str(raw.get("notes", "")).strip(),
    )


def load_ai_providers(config_path: Path = DEFAULT_AI_PROVIDERS_CONFIG) -> AIProvidersRegistry:
    """Load and validate config/ai-providers.json."""
    resolved = config_path if config_path.is_absolute() or config_path.parent != Path(".") else Path("config") / config_path
    raw = load_json_config(resolved.resolve())
    schema_version = raw.get("schema_version", 1)
    if not isinstance(schema_version, int) or schema_version < 1:
        raise ConfigError("ai-providers.json schema_version must be a positive integer.")

    raw_providers = raw.get("providers")
    if not isinstance(raw_providers, dict) or not raw_providers:
        raise ConfigError("ai-providers.json must define a non-empty 'providers' object.")
    providers = {name: _parse_provider(name, item) for name, item in raw_providers.items()}

    raw_routes = raw.get("default_task_routes", {})
    if not isinstance(raw_routes, dict):
        raise ConfigError("ai-providers.json 'default_task_routes' must be an object.")
    task_routes: dict[str, TaskRoute] = {}
    for task, route_obj in raw_routes.items():
        if not isinstance(route_obj, dict):
            raise ConfigError(f"Task route '{task}' must be a JSON object.")
        provider_name = str(route_obj.get("provider", "")).strip()
        model = str(route_obj.get("model", "")).strip()
        if provider_name not in providers:
            raise ConfigError(f"Task route '{task}' references unknown provider '{provider_name}'.")
        if not model:
            model = providers[provider_name].default_model
        task_routes[task] = TaskRoute(task=task, provider=provider_name, model=model)

    raw_backoff = raw.get("retry_backoff_minutes", [3, 6, 12, 20, 30])
    if not isinstance(raw_backoff, list) or not all(isinstance(x, int) and x > 0 for x in raw_backoff):
        raise ConfigError("ai-providers.json 'retry_backoff_minutes' must be a list of positive integers.")

    return AIProvidersRegistry(
        schema_version=schema_version,
        task_routes=task_routes,
        retry_backoff_minutes=tuple(raw_backoff),
        providers=providers,
    )


def save_ai_providers(registry: AIProvidersRegistry, config_path: Path = DEFAULT_AI_PROVIDERS_CONFIG) -> Path:
    """Atomically persist config/ai-providers.json without any secret values."""
    import json
    import os
    import tempfile
    from dataclasses import asdict

    resolved = config_path if config_path.is_absolute() or config_path.parent != Path(".") else Path("config") / config_path
    target = resolved.resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": registry.schema_version,
        "default_task_routes": {
            task: {"provider": route.provider, "model": route.model}
            for task, route in registry.task_routes.items()
        },
        "retry_backoff_minutes": list(registry.retry_backoff_minutes),
        "providers": {
            name: {
                k: v
                for k, v in asdict(cfg).items()
                if k != "name"
            }
            for name, cfg in registry.providers.items()
        },
    }
    encoded = json.dumps(payload, indent=2) + "\n"
    fd, tmp_name = tempfile.mkstemp(prefix=".providers-", suffix=".tmp", dir=str(target.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(encoded)
        os.replace(tmp_name, target)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise
    return target
