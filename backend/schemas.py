from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator


def parse_float(value: Any, default: float) -> float:
    if value is None or value == "":
        return default
    if isinstance(value, str):
        value = value.strip().replace(",", ".")
        if not value:
            return default
    try:
        parsed = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Expected number, got {value!r}") from exc
    if parsed != parsed:
        return default
    return parsed


def parse_int(value: Any, default: int) -> int:
    if value is None or value == "":
        return default
    if isinstance(value, str):
        value = value.strip()
        if not value:
            return default
    try:
        return int(float(value))
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Expected integer, got {value!r}") from exc


class PerspectiveRunConfig(BaseModel):
    key: str = Field(min_length=1, max_length=120)
    title: str = Field(min_length=1, max_length=200)
    tone: str = Field(min_length=1, max_length=800)
    instruction: str = Field(min_length=1, max_length=2000)
    temperature: float = Field(default=0.4, ge=0.0, le=2.0)
    top_p: float = Field(default=0.85, ge=0.01, le=1.0)
    agents_count: int = Field(default=0, ge=0, le=200)
    enabled: bool = True

    @field_validator("temperature", mode="before")
    @classmethod
    def parse_temperature(cls, value: Any) -> float:
        return parse_float(value, default=0.4)

    @field_validator("top_p", mode="before")
    @classmethod
    def parse_top_p(cls, value: Any) -> float:
        return parse_float(value, default=0.85)

    @field_validator("agents_count", mode="before")
    @classmethod
    def parse_agents_count(cls, value: Any) -> int:
        return parse_int(value, default=0)

    @field_validator("key")
    @classmethod
    def validate_key(cls, value: str) -> str:
        cleaned = value.strip().lower().replace(" ", "_")
        allowed = set("abcdefghijklmnopqrstuvwxyz0123456789_-.")
        cleaned = "".join(char for char in cleaned if char in allowed)
        if not cleaned:
            raise ValueError("Perspective key cannot be empty")
        return cleaned[:120]

    @field_validator("title", "tone", "instruction")
    @classmethod
    def strip_text(cls, value: str) -> str:
        return value.strip()


class RunCreateRequest(BaseModel):
    question: str = Field(min_length=3, max_length=8000)
    options: list[str] = Field(min_length=2, max_length=20)
    agents_count: int = Field(ge=1, le=200)
    model: str = Field(min_length=1, max_length=200)
    use_mock: bool = False
    shuffle_options: bool = True
    diversify_perspectives: bool = True
    perspectives: list[PerspectiveRunConfig] = Field(default_factory=list)

    @field_validator("question", "model", mode="before")
    @classmethod
    def parse_required_text(cls, value: Any) -> str:
        if value is None:
            return ""
        return str(value).strip()

    @field_validator("agents_count", mode="before")
    @classmethod
    def parse_total_agents_count(cls, value: Any) -> int:
        return max(0, parse_int(value, default=0))

    @field_validator("options", mode="before")
    @classmethod
    def parse_options_input(cls, value: Any) -> list[str]:
        if isinstance(value, str):
            return [item.strip() for item in value.replace("\r", "").split("\n") if item.strip()]
        return value

    @field_validator("options")
    @classmethod
    def validate_options(cls, value: list[str]) -> list[str]:
        cleaned = [item.strip() for item in value if item.strip()]
        if len(cleaned) < 2:
            raise ValueError("At least two non-empty options are required")
        if len(set(cleaned)) != len(cleaned):
            raise ValueError("Options must be unique")
        return cleaned

    @model_validator(mode="after")
    def validate_perspective_counts(self) -> "RunCreateRequest":
        if self.perspectives and self.diversify_perspectives:
            total = sum(item.agents_count for item in self.perspectives if item.enabled)
            if total <= 0:
                raise ValueError("At least one enabled perspective must have agents_count > 0")
        return self


class AppSettingsResponse(BaseModel):
    default_model: str
    default_agents_count: int
    max_agents_count: int
    agent_parallel_limit: int
    agent_timeout_seconds: int
    available_models: list[str]
    model_labels: dict[str, str]
    use_mock_default: bool
    perspectives: list[dict[str, Any]]


class AgentResultResponse(BaseModel):
    agent_id: str
    index: int
    status: str
    model: str
    perspective_key: str
    perspective_title: str
    perspective_tone: str = ""
    perspective_instruction: str = ""
    temperature: float | None = None
    top_p: float | None = None
    seed: int | None = None
    opencode_session_id: str | None = None
    original_choice_label: str | None = None
    normalized_choice: str | None = None
    confidence: float | None = None
    reasoning: str | None = None
    key_factors: list[str] = []
    error: str | None = None
    duration_seconds: float | None = None


class RunResponse(BaseModel):
    run_id: str
    status: str
    question: str
    options: list[str]
    agents_count: int
    model: str
    started_at: str
    finished_at: str | None = None
    progress: dict[str, int]
    distribution: dict[str, int]
    weighted_distribution: dict[str, float]
    perspective_distribution: dict[str, dict[str, int]]
    winner: str | None = None
    weighted_winner: str | None = None
    disagreement: str | None = None
    agents: list[AgentResultResponse]
