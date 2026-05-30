from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")
load_dotenv(PROJECT_ROOT / ".env.example")


def _env(name: str, default: str | None = None) -> str:
    value = os.getenv(name, default)
    if value is None or value == "":
        raise RuntimeError(f"Environment variable {name} is required")
    return value


def _int_env(name: str, default: int) -> int:
    value = os.getenv(name)
    if value is None or value == "":
        return default
    try:
        return int(value)
    except ValueError as exc:
        raise RuntimeError(f"Environment variable {name} must be an integer, got: {value!r}") from exc


def _bool_env(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None or value == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "y", "on"}


def _list_env(name: str, default: str = "") -> list[str]:
    value = os.getenv(name, default)
    return [item.strip() for item in value.split(",") if item.strip()]


def _json_env(name: str, default: dict[str, str] | None = None) -> dict[str, str]:
    value = os.getenv(name)
    if not value:
        return default or {}
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Environment variable {name} must contain valid JSON") from exc
    if not isinstance(parsed, dict):
        raise RuntimeError(f"Environment variable {name} must be a JSON object")
    return {str(key): str(val) for key, val in parsed.items()}


@dataclass(frozen=True)
class Settings:
    project_root: Path
    opencode_bin: str
    opencode_attach_url: str
    opencode_use_attach: bool
    opencode_runner: str
    opencode_username: str
    opencode_password: str
    opencode_model: str
    opencode_small_model: str
    opencode_llm_proxy_base_url: str
    opencode_llm_proxy_api_key: str
    default_model: str
    available_models: list[str]
    model_labels: dict[str, str]
    default_agents_count: int
    max_agents_count: int
    agent_timeout_seconds: int
    agent_parallel_limit: int
    use_mock: bool
    workspace_dir: Path
    results_dir: Path
    opencode_project_dir: Path


def load_settings() -> Settings:
    project_root = PROJECT_ROOT
    workspace_dir = Path(_env("CROWD_WORKSPACE_DIR", "./workspace"))
    results_dir = Path(_env("CROWD_RESULTS_DIR", "./results"))
    opencode_project_dir = Path(_env("CROWD_OPENCODE_PROJECT_DIR", "./runtime/opencode-project"))

    if not workspace_dir.is_absolute():
        workspace_dir = project_root / workspace_dir
    if not results_dir.is_absolute():
        results_dir = project_root / results_dir
    if not opencode_project_dir.is_absolute():
        opencode_project_dir = project_root / opencode_project_dir

    available_models = _list_env("CROWD_AVAILABLE_MODELS")
    default_model = _env("CROWD_DEFAULT_MODEL", _env("OPENCODE_MODEL"))
    if default_model not in available_models:
        available_models.insert(0, default_model)

    return Settings(
        project_root=project_root,
        opencode_bin=_env("OPENCODE_BIN", "opencode"),
        opencode_attach_url=_env("OPENCODE_ATTACH_URL"),
        opencode_use_attach=_bool_env("OPENCODE_USE_ATTACH", False),
        opencode_runner=_env("OPENCODE_RUNNER", "server_api").strip().lower(),
        opencode_username=_env("OPENCODE_SERVER_USERNAME"),
        opencode_password=_env("OPENCODE_SERVER_PASSWORD"),
        opencode_model=_env("OPENCODE_MODEL"),
        opencode_small_model=_env("OPENCODE_SMALL_MODEL"),
        opencode_llm_proxy_base_url=_env("OPENCODE_LLM_PROXY_BASE_URL"),
        opencode_llm_proxy_api_key=_env("OPENCODE_LLM_PROXY_API_KEY"),
        default_model=default_model,
        available_models=available_models,
        model_labels=_json_env("CROWD_MODEL_LABELS"),
        default_agents_count=_int_env("CROWD_DEFAULT_AGENTS_COUNT", 10),
        max_agents_count=_int_env("CROWD_MAX_AGENTS_COUNT", 120),
        agent_timeout_seconds=_int_env("CROWD_AGENT_TIMEOUT_SECONDS", 900),
        agent_parallel_limit=max(1, _int_env("CROWD_AGENT_PARALLEL_LIMIT", 5)),
        use_mock=_bool_env("CROWD_USE_MOCK", False),
        workspace_dir=workspace_dir.resolve(),
        results_dir=results_dir.resolve(),
        opencode_project_dir=opencode_project_dir.resolve(),
    )
