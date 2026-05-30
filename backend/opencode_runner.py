from __future__ import annotations

import asyncio
import json
import os
import random
import shutil
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from uuid import uuid4

import httpx

from backend.parser import AgentOutputParseError, extract_agent_json, normalize_agent_json
from backend.perspectives import Perspective
from backend.prompts import PromptBundle
from backend.settings import Settings
from backend.opencode_project import ensure_agent_project, ensure_opencode_project


@dataclass
class AgentRunResult:
    agent_id: str
    index: int
    status: str
    model: str
    perspective_key: str
    perspective_title: str
    perspective_tone: str
    perspective_instruction: str
    temperature: float
    top_p: float
    seed: int
    prompt: str
    label_to_option: dict[str, str]
    opencode_session_id: str | None = None
    original_choice_label: str | None = None
    normalized_choice: str | None = None
    confidence: float | None = None
    reasoning: str | None = None
    key_factors: list[str] = field(default_factory=list)
    raw_output: str = ""
    error: str | None = None
    duration_seconds: float | None = None

    def public_dict(self) -> dict:
        return {
            "agent_id": self.agent_id,
            "index": self.index,
            "status": self.status,
            "model": self.model,
            "perspective_key": self.perspective_key,
            "perspective_title": self.perspective_title,
            "perspective_tone": self.perspective_tone,
            "perspective_instruction": self.perspective_instruction,
            "temperature": self.temperature,
            "top_p": self.top_p,
            "seed": self.seed,
            "opencode_session_id": self.opencode_session_id,
            "original_choice_label": self.original_choice_label,
            "normalized_choice": self.normalized_choice,
            "confidence": self.confidence,
            "reasoning": self.reasoning,
            "key_factors": self.key_factors,
            "error": self.error,
            "duration_seconds": self.duration_seconds,
        }

    def full_dict(self) -> dict:
        data = self.public_dict()
        data.update(
            {
                "prompt": self.prompt,
                "label_to_option": self.label_to_option,
                "raw_output": self.raw_output,
            }
        )
        return data


def _render_env_placeholders(text: str, settings: Settings, model: str) -> str:
    replacements = {
        "{env:OPENCODE_LLM_PROXY_BASE_URL}": settings.opencode_llm_proxy_base_url,
        "{env:OPENCODE_LLM_PROXY_API_KEY}": settings.opencode_llm_proxy_api_key,
        "{env:OPENCODE_MODEL}": model,
        "{env:OPENCODE_SMALL_MODEL}": settings.opencode_small_model,
    }
    for placeholder, value in replacements.items():
        text = text.replace(placeholder, value)
    return text


def prepare_agent_workspace(settings: Settings, agent_id: str, model: str) -> Path:
    workspace = settings.workspace_dir / agent_id
    workspace.mkdir(parents=True, exist_ok=True)

    source_config = settings.project_root / "opencode.json"
    target_config = workspace / "opencode.json"
    if source_config.exists():
        rendered_config = _render_env_placeholders(source_config.read_text(encoding="utf-8"), settings, model)
        target_config.write_text(rendered_config, encoding="utf-8")

    source_agents = settings.project_root / ".opencode" / "agents"
    target_agents = workspace / ".opencode" / "agents"
    if source_agents.exists():
        if target_agents.exists():
            shutil.rmtree(target_agents)
        target_agents.mkdir(parents=True, exist_ok=True)
        for item in source_agents.iterdir():
            if item.is_file():
                rendered_agent = _render_env_placeholders(item.read_text(encoding="utf-8"), settings, model)
                (target_agents / item.name).write_text(rendered_agent, encoding="utf-8")

    return workspace


def _resolve_opencode_bin(settings: Settings) -> str:
    configured = settings.opencode_bin.strip() or "opencode"
    if os.path.sep in configured or (os.path.altsep and os.path.altsep in configured):
        return configured
    resolved = shutil.which(configured)
    return resolved or configured


def _run_command_sync(command: list[str], workspace: Path, env: dict[str, str], timeout_seconds: int) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        cwd=str(workspace),
        env=env,
        text=True,
        encoding="utf-8",
        errors="replace",
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout_seconds,
        check=False,
    )


def split_provider_model(model: str) -> tuple[str, str]:
    provider, sep, model_id = model.partition("/")
    if not sep or not provider or not model_id:
        raise ValueError(f"Model must have provider/model format, got: {model!r}")
    return provider, model_id


def _normalize_url(url: str) -> str:
    value = url.strip().rstrip("/")
    if not value.startswith(("http://", "https://")):
        raise ValueError(f"OpenCode attach URL must start with http:// or https://, got: {url!r}")
    return value


def _directory_for_header(path: Path) -> str:
    # OpenCode uses x-opencode-directory to select the project. Forward slashes avoid
    # several Windows header/path issues that appear with raw backslashes.
    return path.resolve().as_posix()


def _extract_session_id(session_payload: dict) -> str:
    session_id = session_payload.get("id") or session_payload.get("sessionID")
    if not isinstance(session_id, str) or not session_id:
        raise RuntimeError(f"OpenCode did not return a session id: {session_payload!r}")
    return session_id


def _collect_text_from_message_payload(payload: object) -> str:
    texts: list[str] = []

    def walk(value: object) -> None:
        if isinstance(value, dict):
            if value.get("type") == "text" and isinstance(value.get("text"), str):
                texts.append(value["text"])
            state = value.get("state")
            if isinstance(state, dict):
                output = state.get("output")
                if isinstance(output, str):
                    texts.append(output)
                metadata = state.get("metadata")
                if isinstance(metadata, dict):
                    meta_output = metadata.get("output")
                    if isinstance(meta_output, str):
                        texts.append(meta_output)
            for child in value.values():
                if isinstance(child, (dict, list)):
                    walk(child)
        elif isinstance(value, list):
            for item in value:
                walk(item)

    walk(payload)
    # Deduplicate while preserving order. OpenCode responses can include both final
    # response parts and cached message-list parts.
    unique: list[str] = []
    seen: set[str] = set()
    for item in texts:
        normalized = item.strip()
        if normalized and normalized not in seen:
            unique.append(normalized)
            seen.add(normalized)
    return "\n\n".join(unique)


async def _run_opencode_server_api_agent(
    settings: Settings,
    run_id: str,
    index: int,
    agent_id: str,
    model: str,
    perspective: Perspective,
    bundle: PromptBundle,
    seed: int,
    result: AgentRunResult,
) -> AgentRunResult:
    provider_id, model_id = split_provider_model(model)
    base_url = _normalize_url(settings.opencode_attach_url)
    agent_project_dir, agent_name = ensure_agent_project(settings, run_id, agent_id, model, perspective)
    project_dir = _directory_for_header(agent_project_dir)
    title = f"crowd-wisdom-{run_id}-{agent_id}"

    headers = {
        "x-opencode-directory": project_dir,
        "content-type": "application/json",
    }
    auth = None
    if settings.opencode_password:
        auth = (settings.opencode_username or "opencode", settings.opencode_password)

    timeout = httpx.Timeout(
        connect=10.0,
        read=float(settings.agent_timeout_seconds),
        write=30.0,
        pool=30.0,
    )

    async with httpx.AsyncClient(base_url=base_url, headers=headers, auth=auth, timeout=timeout) as client:
        health_response = await client.get("/global/health")
        health_response.raise_for_status()

        session_response = await client.post("/session", json={"title": title})
        session_response.raise_for_status()
        session_payload = session_response.json()
        session_id = _extract_session_id(session_payload)
        result.opencode_session_id = session_id

        message_payload = {
            "agent": agent_name,
            "model": {"providerID": provider_id, "modelID": model_id},
            "parts": [{"type": "text", "text": bundle.prompt}],
        }
        message_response = await client.post(f"/session/{session_id}/message", json=message_payload)
        message_response.raise_for_status()

        response_text = message_response.text.strip()
        if response_text:
            try:
                message_json = message_response.json()
            except json.JSONDecodeError:
                message_json = {"raw": response_text}
        else:
            # Some OpenCode versions can return an empty body if the route swallows an
            # internal provider error. Fetch the stored messages so the UI still shows
            # useful diagnostics and any partial assistant text.
            messages_response = await client.get(f"/session/{session_id}/message")
            messages_response.raise_for_status()
            message_json = messages_response.json()

        assistant_text = _collect_text_from_message_payload(message_json)
        result.raw_output = json.dumps(message_json, ensure_ascii=False, indent=2)
        if assistant_text:
            result.raw_output = f"{assistant_text}\n\n[opencode_json]\n{result.raw_output}"

        if not assistant_text and not response_text:
            result.status = "failed"
            result.error = (
                "OpenCode API returned an empty response. Check OpenCode logs and provider config. "
                "Most often this means the server was started without OPENCODE_LLM_PROXY_BASE_URL/KEY "
                "or the gateway rejected the request."
            )
            return result

        parsed = extract_agent_json(result.raw_output)
        label, confidence, reasoning, factors, normalized = normalize_agent_json(parsed, bundle.label_to_option)
        result.original_choice_label = label
        result.normalized_choice = normalized
        result.confidence = confidence
        result.reasoning = reasoning
        result.key_factors = factors
        result.status = "finished"
        return result


async def _run_opencode_cli_agent(
    settings: Settings,
    run_id: str,
    index: int,
    agent_id: str,
    model: str,
    perspective: Perspective,
    bundle: PromptBundle,
    seed: int,
    result: AgentRunResult,
) -> AgentRunResult:
    workspace = prepare_agent_workspace(settings, agent_id, model)

    command = [
        _resolve_opencode_bin(settings),
        "run",
    ]

    if settings.opencode_use_attach:
        command.extend(
            [
                "--attach",
                settings.opencode_attach_url,
                "--username",
                settings.opencode_username,
                "--password",
                settings.opencode_password,
            ]
        )

    command.extend(
        [
            "--dir",
            str(workspace),
            "--agent",
            "crowd-forecaster",
            "--model",
            model,
            "--format",
            "json",
            "--title",
            f"crowd-wisdom-{run_id}-{agent_id}",
            bundle.prompt,
        ]
    )

    env = os.environ.copy()
    env["OPENCODE_MODEL"] = model
    env["OPENCODE_SMALL_MODEL"] = settings.opencode_small_model
    env["OPENCODE_LLM_PROXY_BASE_URL"] = settings.opencode_llm_proxy_base_url
    env["OPENCODE_LLM_PROXY_API_KEY"] = settings.opencode_llm_proxy_api_key

    completed = await asyncio.to_thread(
        _run_command_sync,
        command,
        workspace,
        env,
        settings.agent_timeout_seconds,
    )

    stdout = completed.stdout or ""
    stderr = completed.stderr or ""
    result.raw_output = stdout if not stderr else f"{stdout}\n\n[stderr]\n{stderr}"

    if completed.returncode != 0:
        result.status = "failed"
        error_tail = stderr[-2000:] or stdout[-2000:] or "empty opencode output"
        hint = ""
        if "Session not found" in error_tail:
            hint = (
                " Hint: this OpenCode version has a known `opencode run`/session lookup problem. "
                "Use OPENCODE_RUNNER=server_api and start OpenCode with scripts/start_opencode_web.bat."
            )
        elif "/chat/completions" in error_tail and "cannot be parsed as a URL" in error_tail:
            hint = (
                " Hint: OpenCode received an empty provider baseURL. "
                "Restart OpenCode via scripts/start_opencode_web.bat so it gets OPENCODE_LLM_PROXY_BASE_URL."
            )
        result.error = f"opencode exited with code {completed.returncode}: {error_tail}{hint}"
        return result

    parsed = extract_agent_json(stdout)
    label, confidence, reasoning, factors, normalized = normalize_agent_json(parsed, bundle.label_to_option)
    result.original_choice_label = label
    result.normalized_choice = normalized
    result.confidence = confidence
    result.reasoning = reasoning
    result.key_factors = factors
    result.status = "finished"
    return result


async def run_opencode_agent(
    settings: Settings,
    run_id: str,
    index: int,
    model: str,
    perspective: Perspective,
    bundle: PromptBundle,
    seed: int,
) -> AgentRunResult:
    agent_id = f"agent_{index + 1:03d}_{uuid4().hex[:8]}"
    result = AgentRunResult(
        agent_id=agent_id,
        index=index,
        status="running",
        model=model,
        perspective_key=perspective.key,
        perspective_title=perspective.title,
        perspective_tone=perspective.tone,
        perspective_instruction=perspective.instruction,
        temperature=perspective.temperature,
        top_p=perspective.top_p,
        seed=seed,
        prompt=bundle.prompt,
        label_to_option=bundle.label_to_option,
    )

    start = time.monotonic()

    required_provider_env = ["OPENCODE_LLM_PROXY_BASE_URL", "OPENCODE_LLM_PROXY_API_KEY"]
    missing_provider_env = [name for name in required_provider_env if not getattr(settings, name.lower())]
    if missing_provider_env:
        result.status = "failed"
        result.error = "Missing OpenCode provider environment variables: " + ", ".join(missing_provider_env)
        return result

    try:
        if settings.opencode_runner == "server_api":
            return await _run_opencode_server_api_agent(settings, run_id, index, agent_id, model, perspective, bundle, seed, result)
        if settings.opencode_runner == "cli":
            return await _run_opencode_cli_agent(settings, run_id, index, agent_id, model, perspective, bundle, seed, result)
        raise RuntimeError(f"Unknown OPENCODE_RUNNER value: {settings.opencode_runner!r}")

    except subprocess.TimeoutExpired:
        result.status = "failed"
        result.error = f"Agent timed out after {settings.agent_timeout_seconds} seconds"
        return result
    except FileNotFoundError:
        result.status = "failed"
        result.error = f"opencode executable was not found in PATH. Checked command: {settings.opencode_bin!r}"
        return result
    except httpx.ConnectError as exc:
        result.status = "failed"
        result.error = (
            f"Cannot connect to OpenCode server at {settings.opencode_attach_url}: {exc}. "
            "Start it with scripts/start_opencode_web.bat or set CROWD_USE_MOCK=true for UI testing."
        )
        return result
    except httpx.HTTPStatusError as exc:
        result.status = "failed"
        response_text = exc.response.text[-2000:] if exc.response is not None else ""
        result.error = f"OpenCode API HTTP error {exc.response.status_code}: {response_text}"
        return result
    except httpx.TimeoutException:
        result.status = "failed"
        result.error = f"OpenCode API timed out after {settings.agent_timeout_seconds} seconds"
        return result
    except AgentOutputParseError as exc:
        result.status = "failed"
        result.error = str(exc)
        return result
    except Exception as exc:
        result.status = "failed"
        result.error = f"Unexpected agent error: {type(exc).__name__}: {exc}"
        return result
    finally:
        result.duration_seconds = round(time.monotonic() - start, 3)


async def run_mock_agent(
    settings: Settings,
    run_id: str,
    index: int,
    model: str,
    perspective: Perspective,
    bundle: PromptBundle,
    seed: int,
) -> AgentRunResult:
    agent_id = f"mock_agent_{index + 1:03d}_{uuid4().hex[:8]}"
    start = time.monotonic()
    await asyncio.sleep(0.25 + (index % 5) * 0.15)

    rng = random.Random(f"{run_id}:{index}:{perspective.key}:{seed}:{perspective.temperature}:{perspective.top_p}")
    labels = list(bundle.label_to_option.keys())
    weights = [1.0 for _ in labels]

    # Slightly bias different tones so the UI demonstrates a realistic distribution.
    if "optimist" in perspective.key or "breakthrough" in perspective.key:
        weights[0] += 0.75
    if "skeptic" in perspective.key or "bottleneck" in perspective.key:
        weights[-1] += 0.75
    if len(weights) >= 3 and ("realist" in perspective.key or "historical" in perspective.key):
        weights[1] += 0.85

    choice = rng.choices(labels, weights=weights, k=1)[0]
    confidence = round(rng.uniform(0.52, 0.84), 2)
    normalized = bundle.label_to_option[choice]

    payload = {
        "choice": choice,
        "confidence": confidence,
        "reasoning": f"Mock answer from {perspective.title}: this option looks most plausible under the assigned perspective.",
        "key_factors": [perspective.key, "independent estimate", "short-horizon uncertainty"],
    }

    return AgentRunResult(
        agent_id=agent_id,
        index=index,
        status="finished",
        model=model,
        perspective_key=perspective.key,
        perspective_title=perspective.title,
        perspective_tone=perspective.tone,
        perspective_instruction=perspective.instruction,
        temperature=perspective.temperature,
        top_p=perspective.top_p,
        seed=seed,
        prompt=bundle.prompt,
        label_to_option=bundle.label_to_option,
        original_choice_label=choice,
        normalized_choice=normalized,
        confidence=confidence,
        reasoning=payload["reasoning"],
        key_factors=payload["key_factors"],
        raw_output=json.dumps(payload, ensure_ascii=False),
        duration_seconds=round(time.monotonic() - start, 3),
    )
