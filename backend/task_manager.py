from __future__ import annotations

import asyncio
import json
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from backend.aggregator import (
    choose_winner,
    disagreement_level,
    perspective_distribution,
    vote_distribution,
    weighted_distribution,
)
from backend.opencode_runner import AgentRunResult, run_mock_agent, run_opencode_agent
from backend.perspectives import PERSPECTIVES, Perspective, get_perspective
from backend.prompts import build_agent_prompt
from backend.schemas import PerspectiveRunConfig, RunCreateRequest
from backend.settings import Settings


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class CrowdRun:
    run_id: str
    question: str
    options: list[str]
    agents_count: int
    model: str
    use_mock: bool
    shuffle_options: bool
    diversify_perspectives: bool
    perspective_configs: list[dict] = field(default_factory=list)
    status: str = "queued"
    started_at: str = field(default_factory=utc_now_iso)
    finished_at: str | None = None
    agents: list[AgentRunResult] = field(default_factory=list)
    error: str | None = None

    def progress(self) -> dict[str, int]:
        counts = {"queued": 0, "running": 0, "finished": 0, "failed": 0}
        for agent in self.agents:
            counts[agent.status] = counts.get(agent.status, 0) + 1
        counts["total"] = self.agents_count
        return counts

    def finished_votes(self) -> list[str]:
        return [agent.normalized_choice for agent in self.agents if agent.status == "finished" and agent.normalized_choice]

    def finished_weighted_votes(self) -> list[tuple[str, float]]:
        return [
            (agent.normalized_choice, float(agent.confidence or 0.0))
            for agent in self.agents
            if agent.status == "finished" and agent.normalized_choice
        ]

    def finished_perspective_votes(self) -> list[tuple[str, str]]:
        return [
            (agent.perspective_title, agent.normalized_choice)
            for agent in self.agents
            if agent.status == "finished" and agent.normalized_choice
        ]

    def response_dict(self) -> dict:
        distribution = vote_distribution(self.options, self.finished_votes())
        weighted = weighted_distribution(self.options, self.finished_weighted_votes())
        by_perspective = perspective_distribution(self.options, self.finished_perspective_votes())
        return {
            "run_id": self.run_id,
            "status": self.status,
            "question": self.question,
            "options": self.options,
            "agents_count": self.agents_count,
            "model": self.model,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "progress": self.progress(),
            "distribution": distribution,
            "weighted_distribution": weighted,
            "perspective_distribution": by_perspective,
            "winner": choose_winner(distribution),
            "weighted_winner": choose_winner(weighted),
            "disagreement": disagreement_level(distribution),
            "agents": [agent.public_dict() for agent in sorted(self.agents, key=lambda item: item.index)],
        }

    def full_dict(self) -> dict:
        data = self.response_dict()
        data["use_mock"] = self.use_mock
        data["shuffle_options"] = self.shuffle_options
        data["diversify_perspectives"] = self.diversify_perspectives
        data["perspective_configs"] = self.perspective_configs
        data["error"] = self.error
        data["agents"] = [agent.full_dict() for agent in sorted(self.agents, key=lambda item: item.index)]
        return data


def _config_to_perspective(config: PerspectiveRunConfig | dict) -> Perspective:
    if isinstance(config, dict):
        return Perspective(
            key=str(config["key"]),
            title=str(config["title"]),
            tone=str(config["tone"]),
            instruction=str(config["instruction"]),
            temperature=float(config["temperature"]),
            top_p=float(config["top_p"]),
        )
    return Perspective(
        key=config.key,
        title=config.title,
        tone=config.tone,
        instruction=config.instruction,
        temperature=config.temperature,
        top_p=config.top_p,
    )


def _config_to_dict(config: PerspectiveRunConfig) -> dict:
    return {
        "key": config.key,
        "title": config.title,
        "tone": config.tone,
        "instruction": config.instruction,
        "temperature": config.temperature,
        "top_p": config.top_p,
        "agents_count": config.agents_count,
        "enabled": config.enabled,
    }


def _build_plan_from_configs(configs: list[dict]) -> list[Perspective]:
    plan: list[Perspective] = []
    for config in configs:
        if not bool(config.get("enabled", True)):
            continue
        count = int(config.get("agents_count", 0))
        if count <= 0:
            continue
        perspective = _config_to_perspective(config)
        plan.extend([perspective] * count)
    return plan


class TaskManager:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.runs: dict[str, CrowdRun] = {}
        self._lock = asyncio.Lock()
        self.settings.workspace_dir.mkdir(parents=True, exist_ok=True)
        self.settings.results_dir.mkdir(parents=True, exist_ok=True)

    async def create_run(self, request: RunCreateRequest) -> CrowdRun:
        if request.model not in self.settings.available_models:
            raise ValueError(f"Unknown model: {request.model}")

        perspective_configs = [_config_to_dict(item) for item in request.perspectives]
        if request.diversify_perspectives and perspective_configs:
            effective_agents_count = sum(
                int(item["agents_count"]) for item in perspective_configs if bool(item.get("enabled", True))
            )
        else:
            effective_agents_count = request.agents_count

        if effective_agents_count <= 0:
            raise ValueError("agents_count must be greater than zero")
        if effective_agents_count > self.settings.max_agents_count:
            raise ValueError(f"agents_count must be <= {self.settings.max_agents_count}")

        run = CrowdRun(
            run_id=uuid4().hex[:12],
            question=request.question.strip(),
            options=request.options,
            agents_count=effective_agents_count,
            model=request.model,
            use_mock=bool(request.use_mock),
            shuffle_options=bool(request.shuffle_options),
            diversify_perspectives=bool(request.diversify_perspectives),
            perspective_configs=perspective_configs,
        )
        async with self._lock:
            self.runs[run.run_id] = run
        asyncio.create_task(self._execute_run(run))
        return run

    def get_run(self, run_id: str) -> CrowdRun | None:
        return self.runs.get(run_id) or self._load_run_from_disk(run_id)

    def export_path(self, run_id: str) -> Path | None:
        path = self.settings.results_dir / f"{run_id}.json"
        return path if path.exists() else None

    def _build_perspective_plan(self, run: CrowdRun) -> list[Perspective]:
        if run.diversify_perspectives and run.perspective_configs:
            plan = _build_plan_from_configs(run.perspective_configs)
            if plan:
                return plan
        if run.diversify_perspectives:
            return [get_perspective(index) for index in range(run.agents_count)]
        return [PERSPECTIVES[0] for _ in range(run.agents_count)]

    async def _execute_run(self, run: CrowdRun) -> None:
        run.status = "running"
        semaphore = asyncio.Semaphore(self.settings.agent_parallel_limit)
        base_seed = int(time.time() * 1000) % 1_000_000_000
        perspective_plan = self._build_perspective_plan(run)
        run.agents_count = len(perspective_plan)

        jobs: list[tuple[int, Perspective, object, int]] = []
        run.agents = []

        for index, perspective in enumerate(perspective_plan):
            seed = base_seed + index * 9973
            bundle = build_agent_prompt(
                question=run.question,
                options=run.options,
                perspective=perspective,
                seed=seed,
                shuffle_options=run.shuffle_options,
            )
            run.agents.append(
                AgentRunResult(
                    agent_id=f"agent_{index + 1:03d}_queued",
                    index=index,
                    status="queued",
                    model=run.model,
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
            )
            jobs.append((index, perspective, bundle, seed))

        await self._save_run_async(run)

        async def run_one(index: int, perspective: Perspective, bundle: object, seed: int) -> None:
            async with semaphore:
                run.agents[index].status = "running"
                await self._save_run_async(run)
                if run.use_mock:
                    result = await run_mock_agent(self.settings, run.run_id, index, run.model, perspective, bundle, seed)
                else:
                    result = await run_opencode_agent(self.settings, run.run_id, index, run.model, perspective, bundle, seed)
                run.agents[index] = result
                await self._save_run_async(run)

        try:
            await asyncio.gather(*(run_one(index, perspective, bundle, seed) for index, perspective, bundle, seed in jobs))
            run.status = "finished" if any(agent.status == "finished" for agent in run.agents) else "failed"
        except Exception as exc:
            run.status = "failed"
            run.error = f"Unexpected run error: {type(exc).__name__}: {exc}"
        finally:
            run.finished_at = utc_now_iso()
            await self._save_run_async(run)

    async def _save_run_async(self, run: CrowdRun) -> None:
        async with self._lock:
            self._save_run(run)

    def _save_run(self, run: CrowdRun) -> None:
        path = self.settings.results_dir / f"{run.run_id}.json"
        temp_path = path.with_suffix(f".json.{uuid4().hex}.tmp")
        temp_path.write_text(json.dumps(run.full_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        temp_path.replace(path)

    def _load_run_from_disk(self, run_id: str) -> CrowdRun | None:
        path = self.settings.results_dir / f"{run_id}.json"
        if not path.exists():
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return None
        run = CrowdRun(
            run_id=data["run_id"],
            question=data["question"],
            options=data["options"],
            agents_count=data["agents_count"],
            model=data["model"],
            use_mock=bool(data.get("use_mock", False)),
            shuffle_options=bool(data.get("shuffle_options", True)),
            diversify_perspectives=bool(data.get("diversify_perspectives", True)),
            perspective_configs=data.get("perspective_configs", []),
            status=data.get("status", "finished"),
            started_at=data.get("started_at", utc_now_iso()),
            finished_at=data.get("finished_at"),
            error=data.get("error"),
        )
        for item in data.get("agents", []):
            run.agents.append(
                AgentRunResult(
                    agent_id=item.get("agent_id", "unknown"),
                    index=int(item.get("index", len(run.agents))),
                    status=item.get("status", "failed"),
                    model=item.get("model", run.model),
                    perspective_key=item.get("perspective_key", "unknown"),
                    perspective_title=item.get("perspective_title", "Unknown"),
                    perspective_tone=item.get("perspective_tone", ""),
                    perspective_instruction=item.get("perspective_instruction", ""),
                    temperature=item.get("temperature"),
                    top_p=item.get("top_p"),
                    seed=item.get("seed"),
                    opencode_session_id=item.get("opencode_session_id"),
                    prompt=item.get("prompt", ""),
                    label_to_option=item.get("label_to_option", {}),
                    original_choice_label=item.get("original_choice_label"),
                    normalized_choice=item.get("normalized_choice"),
                    confidence=item.get("confidence"),
                    reasoning=item.get("reasoning"),
                    key_factors=item.get("key_factors", []),
                    raw_output=item.get("raw_output", ""),
                    error=item.get("error"),
                    duration_seconds=item.get("duration_seconds"),
                )
            )
        self.runs[run_id] = run
        return run
