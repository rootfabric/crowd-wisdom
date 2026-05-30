from __future__ import annotations

import random
import string
from dataclasses import dataclass

from backend.perspectives import Perspective


@dataclass(frozen=True)
class PromptBundle:
    prompt: str
    label_to_option: dict[str, str]
    option_to_label: dict[str, str]


def _labels(count: int) -> list[str]:
    alphabet = list(string.ascii_uppercase)
    if count > len(alphabet):
        raise ValueError("Maximum supported options count is 26")
    return alphabet[:count]


def build_agent_prompt(
    question: str,
    options: list[str],
    perspective: Perspective,
    seed: int,
    shuffle_options: bool = True,
) -> PromptBundle:
    rng = random.Random(seed)
    ordered_options = list(options)
    if shuffle_options:
        rng.shuffle(ordered_options)

    labels = _labels(len(ordered_options))
    label_to_option = dict(zip(labels, ordered_options, strict=True))
    option_to_label = {option: label for label, option in label_to_option.items()}

    options_text = "\n".join(f"{label}) {text}" for label, text in label_to_option.items())

    prompt = f"""
You are one independent forecasting agent.

Question:
{question.strip()}

Available answer options:
{options_text}

Your assigned reasoning perspective:
{perspective.title}

Tone:
{perspective.tone}

Perspective-specific instruction:
{perspective.instruction}

Run seed: {seed}

Important rules:
- Choose exactly one option label from the list above.
- Do not invent new options.
- Do not choose multiple options.
- Do not reveal hidden reasoning.
- Give a short, concrete explanation in 1-4 sentences.
- Return only valid JSON.
- Do not wrap the answer in markdown.
- Confidence must be a number from 0.0 to 1.0.
- key_factors must contain 2-5 short strings.

Sampling parameters for this agent:
- temperature: {perspective.temperature:.3f}
- top_p: {perspective.top_p:.3f}

Required JSON schema:
{{
  "choice": "one of: {", ".join(labels)}",
  "confidence": 0.0,
  "reasoning": "short explanation",
  "key_factors": ["factor 1", "factor 2", "factor 3"]
}}
""".strip()

    return PromptBundle(prompt=prompt, label_to_option=label_to_option, option_to_label=option_to_label)
