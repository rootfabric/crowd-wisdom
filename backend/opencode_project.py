from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

from backend.perspectives import Perspective
from backend.settings import Settings


def _replace_env_tokens(text: str, settings: Settings, model: str | None = None) -> str:
    selected_model = model or settings.opencode_model
    replacements = {
        "{env:OPENCODE_LLM_PROXY_BASE_URL}": settings.opencode_llm_proxy_base_url,
        "{env:OPENCODE_LLM_PROXY_API_KEY}": settings.opencode_llm_proxy_api_key,
        "{env:OPENCODE_MODEL}": selected_model,
        "{env:OPENCODE_SMALL_MODEL}": settings.opencode_small_model,
    }
    for key, value in replacements.items():
        text = text.replace(key, value)
    return text


def _validate_generated_config(path: Path) -> None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Generated OpenCode config is not valid JSON: {path}") from exc

    provider = data.get("provider", {}).get("llmproxy", {})
    options = provider.get("options", {})
    base_url = str(options.get("baseURL", "")).strip()
    api_key = str(options.get("apiKey", "")).strip()
    if not base_url.startswith(("http://", "https://")):
        raise RuntimeError(f"Generated OpenCode config has invalid llmproxy.options.baseURL: {base_url!r}")
    if not api_key:
        raise RuntimeError("Generated OpenCode config has empty llmproxy.options.apiKey")


def _write_rendered_config(settings: Settings, target_dir: Path, model: str | None) -> None:
    source_config = settings.project_root / "opencode.json"
    target_config = target_dir / "opencode.json"
    if not source_config.exists():
        raise RuntimeError(f"OpenCode config template was not found: {source_config}")
    rendered_config = _replace_env_tokens(source_config.read_text(encoding="utf-8"), settings, model)
    target_config.write_text(rendered_config, encoding="utf-8")
    _validate_generated_config(target_config)


def _copy_static_agents(settings: Settings, target_dir: Path, model: str | None) -> None:
    source_agents = settings.project_root / ".opencode" / "agents"
    target_agents = target_dir / ".opencode" / "agents"
    if source_agents.exists():
        if target_agents.exists():
            shutil.rmtree(target_agents)
        target_agents.mkdir(parents=True, exist_ok=True)
        for item in source_agents.iterdir():
            if item.is_file():
                rendered_agent = _replace_env_tokens(item.read_text(encoding="utf-8"), settings, model)
                (target_agents / item.name).write_text(rendered_agent, encoding="utf-8")


def ensure_opencode_project(settings: Settings, model: str | None = None) -> Path:
    """Create the default runtime OpenCode project with rendered config."""
    project_dir = settings.opencode_project_dir
    project_dir.mkdir(parents=True, exist_ok=True)
    _write_rendered_config(settings, project_dir, model)
    _copy_static_agents(settings, project_dir, model)
    return project_dir.resolve()


def _safe_name(value: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_.-]+", "-", value.strip())
    cleaned = cleaned.strip("-_.").lower()
    return cleaned[:140] or "agent"


def _quote_yaml_text(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def _dynamic_agent_markdown(agent_name: str, model: str, perspective: Perspective) -> str:
    return f"""---
description: CrowdWisdom dynamic forecaster: {perspective.title}
mode: primary
model: {_quote_yaml_text(model)}
temperature: {perspective.temperature:.3f}
top_p: {perspective.top_p:.3f}
permission:
  edit: deny
  bash: deny
  webfetch: allow
  websearch: allow
---
You are an independent forecasting agent in a crowd wisdom experiment.

Answer only with valid JSON.

Your fixed reasoning perspective for this run is: {perspective.title}
Tone: {perspective.tone}
Instruction: {perspective.instruction}

Rules:
- Choose exactly one option from the prompt.
- Do not invent new options.
- Keep the explanation short and concrete.
- Do not reveal hidden chain-of-thought.
- Return JSON only, without markdown.
"""


def ensure_agent_project(settings: Settings, run_id: str, agent_id: str, model: str, perspective: Perspective) -> tuple[Path, str]:
    """Create an isolated OpenCode project for one agent.

    One project per agent lets us set temperature/top_p through dynamic agent
    frontmatter without concurrent agents overwriting each other's config files.
    """
    safe_run_id = _safe_name(run_id)
    safe_agent_id = _safe_name(agent_id)
    project_dir = settings.opencode_project_dir / "runs" / safe_run_id / safe_agent_id
    project_dir.mkdir(parents=True, exist_ok=True)
    _write_rendered_config(settings, project_dir, model)

    agents_dir = project_dir / ".opencode" / "agents"
    if agents_dir.exists():
        shutil.rmtree(agents_dir)
    agents_dir.mkdir(parents=True, exist_ok=True)

    agent_name = _safe_name(f"crowd-forecaster-{safe_agent_id}")
    (agents_dir / f"{agent_name}.md").write_text(
        _dynamic_agent_markdown(agent_name, model, perspective),
        encoding="utf-8",
    )
    return project_dir.resolve(), agent_name
