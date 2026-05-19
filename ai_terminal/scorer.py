from __future__ import annotations

from datetime import datetime, timedelta
from math import log

from .schema import Item, ensure_utc, utcnow


def _signal(raw_signals: dict[str, object], *keys: str) -> float:
    for key in keys:
        value = raw_signals.get(key)
        if value is None:
            continue
        try:
            return float(value)
        except (TypeError, ValueError):
            continue
    return 0.0


def recency_bonus(value: datetime, now: datetime | None = None) -> float:
    now = now or utcnow()
    delta = now - ensure_utc(value)
    if delta < timedelta(hours=6):
        return 10.0
    if delta < timedelta(hours=24):
        return 7.0
    if delta < timedelta(days=7):
        return 4.0
    if delta < timedelta(days=30):
        return 1.0
    return 0.0


def compute_raw_score(item: Item, now: datetime | None = None) -> float:
    stars_today = _signal(item.raw_signals, "stars_today")
    stars_total = _signal(item.raw_signals, "stars_total", "stars")
    hn_score = _signal(item.raw_signals, "hn_score")
    reddit_score = _signal(item.raw_signals, "reddit_score")
    comment_count = _signal(item.raw_signals, "comment_count", "num_comments")
    recency = recency_bonus(item.date, now)
    raw_score = (
        (stars_today * 0.30)
        + (log(stars_total + 1) * 0.10)
        + (hn_score * 0.25)
        + (reddit_score * 0.15)
        + (comment_count * 0.10)
        + (recency * 0.10)
    )
    return raw_score


def normalize_scores(raw_scores: list[float]) -> list[float]:
    if not raw_scores:
        return []
    minimum = min(raw_scores)
    maximum = max(raw_scores)
    if maximum == minimum:
        if maximum == 0:
            return [0.0 for _ in raw_scores]
        return [100.0 for _ in raw_scores]
    spread = maximum - minimum
    return [((score - minimum) / spread) * 100.0 for score in raw_scores]


def compute_influence_scores(items: list[Item], now: datetime | None = None) -> list[Item]:
    now = now or utcnow()
    raw_scores = [compute_raw_score(item, now) for item in items]
    normalized = normalize_scores(raw_scores)
    for item, score in zip(items, normalized, strict=False):
        item.influence_score = round(score, 2)
    return items

