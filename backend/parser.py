from __future__ import annotations

import json
import re
from typing import Any


class AgentOutputParseError(ValueError):
    pass


def _strip_code_fences(text: str) -> str:
    text = text.strip()
    fence = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", text, flags=re.DOTALL | re.IGNORECASE)
    if fence:
        return fence.group(1).strip()
    return text


def _iter_json_candidates(text: str) -> list[str]:
    candidates: list[str] = []
    cleaned = _strip_code_fences(text)
    candidates.append(cleaned)

    for match in re.finditer(r"```(?:json)?\s*(.*?)\s*```", text, flags=re.DOTALL | re.IGNORECASE):
        candidates.append(match.group(1).strip())

    starts = [index for index, char in enumerate(text) if char == "{"]
    for start in starts:
        depth = 0
        in_string = False
        escape = False
        for pos in range(start, len(text)):
            char = text[pos]
            if escape:
                escape = False
                continue
            if char == "\\":
                escape = True
                continue
            if char == '"':
                in_string = not in_string
                continue
            if in_string:
                continue
            if char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    candidates.append(text[start : pos + 1])
                    break

    lines = [line.strip() for line in text.splitlines() if line.strip()]
    candidates.extend(reversed(lines))

    unique: list[str] = []
    seen: set[str] = set()
    for candidate in candidates:
        if candidate and candidate not in seen:
            unique.append(candidate)
            seen.add(candidate)
    return unique


def _find_schema_dict(value: Any) -> dict[str, Any] | None:
    if isinstance(value, dict):
        keys = set(value.keys())
        if {"choice", "confidence", "reasoning"}.issubset(keys):
            return value
        for nested in value.values():
            found = _find_schema_dict(nested)
            if found is not None:
                return found
    elif isinstance(value, list):
        for item in value:
            found = _find_schema_dict(item)
            if found is not None:
                return found
    elif isinstance(value, str):
        try:
            return extract_agent_json(value)
        except AgentOutputParseError:
            return None
    return None


def extract_agent_json(raw_output: str) -> dict[str, Any]:
    errors: list[str] = []
    for candidate in _iter_json_candidates(raw_output):
        try:
            parsed = json.loads(candidate)
        except json.JSONDecodeError as exc:
            errors.append(str(exc))
            continue
        found = _find_schema_dict(parsed)
        if found is not None:
            return found
    details = "; ".join(errors[:3])
    raise AgentOutputParseError(f"Could not find valid agent JSON in output. {details}")


def normalize_agent_json(payload: dict[str, Any], label_to_option: dict[str, str]) -> tuple[str, float, str, list[str], str]:
    raw_choice = str(payload.get("choice", "")).strip().upper()
    raw_choice = raw_choice.rstrip(").:")

    if raw_choice not in label_to_option:
        allowed = ", ".join(label_to_option.keys())
        raise AgentOutputParseError(f"Choice {raw_choice!r} is not in allowed labels: {allowed}")

    try:
        confidence = float(payload.get("confidence"))
    except (TypeError, ValueError) as exc:
        raise AgentOutputParseError("confidence must be a number") from exc

    confidence = max(0.0, min(1.0, confidence))
    reasoning = str(payload.get("reasoning", "")).strip()
    if not reasoning:
        raise AgentOutputParseError("reasoning is required")

    raw_factors = payload.get("key_factors", [])
    if isinstance(raw_factors, list):
        factors = [str(item).strip() for item in raw_factors if str(item).strip()]
    else:
        factors = [str(raw_factors).strip()] if str(raw_factors).strip() else []

    return raw_choice, confidence, reasoning, factors[:5], label_to_option[raw_choice]
