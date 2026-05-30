from __future__ import annotations

from collections import Counter, defaultdict
from math import log2


def vote_distribution(options: list[str], votes: list[str]) -> dict[str, int]:
    counter = Counter(votes)
    return {option: int(counter.get(option, 0)) for option in options}


def weighted_distribution(options: list[str], votes_with_confidence: list[tuple[str, float]]) -> dict[str, float]:
    scores: dict[str, float] = defaultdict(float)
    for option, confidence in votes_with_confidence:
        scores[option] += float(confidence)
    return {option: round(scores.get(option, 0.0), 4) for option in options}


def perspective_distribution(options: list[str], votes: list[tuple[str, str]]) -> dict[str, dict[str, int]]:
    grouped: dict[str, list[str]] = defaultdict(list)
    for perspective_title, option in votes:
        grouped[perspective_title].append(option)
    return {title: vote_distribution(options, group_votes) for title, group_votes in sorted(grouped.items())}


def choose_winner(distribution: dict[str, int] | dict[str, float]) -> str | None:
    if not distribution:
        return None
    max_value = max(distribution.values())
    if max_value <= 0:
        return None
    winners = [option for option, value in distribution.items() if value == max_value]
    return winners[0] if len(winners) == 1 else None


def disagreement_level(distribution: dict[str, int]) -> str | None:
    total = sum(distribution.values())
    if total == 0:
        return None
    probabilities = [count / total for count in distribution.values() if count > 0]
    if len(probabilities) <= 1:
        return "low"
    entropy = -sum(p * log2(p) for p in probabilities)
    max_entropy = log2(len(distribution)) if len(distribution) > 1 else 1.0
    normalized = entropy / max_entropy if max_entropy else 0.0
    if normalized < 0.35:
        return "low"
    if normalized < 0.75:
        return "medium"
    return "high"
