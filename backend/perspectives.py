from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Perspective:
    key: str
    title: str
    tone: str
    instruction: str
    temperature: float
    top_p: float

    def public_dict(self, agents_count: int = 1, enabled: bool = True) -> dict:
        return {
            "key": self.key,
            "title": self.title,
            "tone": self.tone,
            "instruction": self.instruction,
            "temperature": self.temperature,
            "top_p": self.top_p,
            "agents_count": agents_count,
            "enabled": enabled,
        }


PERSPECTIVES: list[Perspective] = [
    Perspective(
        key="acceleration_optimist",
        title="Acceleration optimist",
        tone="bold, forward-looking, but still evidence-aware",
        instruction=(
            "Focus on compounding progress, AI-assisted research, rapid product iteration, "
            "scaling effects, and the possibility that capability jumps arrive earlier than consensus expects."
        ),
        temperature=0.70,
        top_p=0.95,
    ),
    Perspective(
        key="deployment_realist",
        title="Deployment realist",
        tone="practical, operational, implementation-focused",
        instruction=(
            "Focus on whether systems can be deployed reliably in real environments, not just shown in demos. "
            "Consider evaluation, integration, productization, monitoring, and failure handling."
        ),
        temperature=0.35,
        top_p=0.80,
    ),
    Perspective(
        key="safety_regulation_skeptic",
        title="Safety and regulation skeptic",
        tone="cautious, risk-aware, skeptical of fast deployment",
        instruction=(
            "Focus on safety, misuse, governance, liability, regulation, institutional resistance, "
            "and reasons why society may delay broad AGI deployment even after technical progress."
        ),
        temperature=0.30,
        top_p=0.75,
    ),
    Perspective(
        key="historical_base_rates",
        title="Historical base-rate analyst",
        tone="calm, comparative, historically grounded",
        instruction=(
            "Compare AGI development with earlier general-purpose technologies. Focus on base rates, "
            "hype cycles, long tails, and the gap between prototypes and robust transformation."
        ),
        temperature=0.40,
        top_p=0.85,
    ),
    Perspective(
        key="hardware_compute_bottleneck",
        title="Hardware and compute bottleneck analyst",
        tone="technical, constraint-focused, quantitative where possible",
        instruction=(
            "Focus on chips, memory, energy, datacenters, inference cost, training cost, supply chains, "
            "and whether compute constraints accelerate or delay AGI."
        ),
        temperature=0.35,
        top_p=0.80,
    ),
    Perspective(
        key="agentic_systems_engineer",
        title="Agentic systems engineer",
        tone="engineering-first, reliability-focused",
        instruction=(
            "Focus on autonomy, long-horizon task execution, tool use, memory, planning, self-correction, "
            "software engineering reliability, and whether agents can act independently for complex goals."
        ),
        temperature=0.45,
        top_p=0.85,
    ),
    Perspective(
        key="economic_market_pressure",
        title="Economic and market-pressure analyst",
        tone="business-like, incentive-focused",
        instruction=(
            "Focus on commercial incentives, investment pressure, labor substitution, enterprise adoption, "
            "military and government demand, and competitive pressure between labs and countries."
        ),
        temperature=0.50,
        top_p=0.90,
    ),
    Perspective(
        key="scientific_breakthrough_hunter",
        title="Scientific breakthrough hunter",
        tone="curious, speculative, research-focused",
        instruction=(
            "Focus on possible algorithmic breakthroughs, automated research loops, synthetic data, reasoning, "
            "world models, multimodal grounding, and whether one or two discoveries could move timelines."
        ),
        temperature=0.75,
        top_p=0.95,
    ),
    Perspective(
        key="benchmark_skeptic",
        title="Benchmark skeptic",
        tone="strict, skeptical, anti-hype",
        instruction=(
            "Focus on benchmark contamination, shallow test performance, brittle reasoning, hidden failures, "
            "lack of causal understanding, and the difference between benchmark success and AGI."
        ),
        temperature=0.25,
        top_p=0.70,
    ),
    Perspective(
        key="contrarian_median_forecaster",
        title="Contrarian median forecaster",
        tone="balanced, adversarial, bias-checking",
        instruction=(
            "Actively check for overconfidence in both directions. Look for neglected evidence, reverse the obvious answer, "
            "and choose the option that survives bias checks best."
        ),
        temperature=0.55,
        top_p=0.90,
    ),
]


def get_perspective(index: int) -> Perspective:
    return PERSPECTIVES[index % len(PERSPECTIVES)]


def default_perspective_configs(total_agents: int = 10) -> list[dict]:
    if total_agents <= 0:
        total_agents = 10
    base = total_agents // len(PERSPECTIVES)
    rest = total_agents % len(PERSPECTIVES)
    configs: list[dict] = []
    for index, item in enumerate(PERSPECTIVES):
        configs.append(item.public_dict(agents_count=base + (1 if index < rest else 0), enabled=True))
    return configs
