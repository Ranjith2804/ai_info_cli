from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from typing import Any
import json


def utcnow() -> datetime:
    return datetime.now(UTC)


def ensure_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def parse_datetime(value: str | int | float | datetime | None) -> datetime:
    if isinstance(value, datetime):
        return ensure_utc(value)
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value, tz=UTC)
    if not value:
        return utcnow()
    normalized = value.replace("Z", "+00:00")
    return ensure_utc(datetime.fromisoformat(normalized))


def isoformat_z(value: datetime | None) -> str | None:
    if value is None:
        return None
    return ensure_utc(value).isoformat().replace("+00:00", "Z")


def compute_item_id(source: str, source_url: str) -> str:
    return sha256(f"{source}:{source_url}".encode("utf-8")).hexdigest()


def serialize_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=True, separators=(",", ":"))


def deserialize_json(value: str | None, default: Any) -> Any:
    if not value:
        return default
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return default


def time_window_start(window: str) -> datetime:
    now = utcnow()
    mapping = {
        "24h": timedelta(hours=24),
        "7d": timedelta(days=7),
        "30d": timedelta(days=30),
    }
    return now - mapping.get(window, timedelta(hours=24))


def relative_age(value: datetime, now: datetime | None = None) -> str:
    now = now or utcnow()
    delta = now - ensure_utc(value)
    seconds = int(delta.total_seconds())
    if seconds < 60:
        return f"{seconds}s"
    if seconds < 3600:
        return f"{seconds // 60}m"
    if seconds < 86400:
        return f"{seconds // 3600}h"
    if seconds < 604800:
        return f"{seconds // 86400}d"
    return value.strftime("%Y-%m-%d")


@dataclass(slots=True)
class Item:
    id: str
    type: str
    title: str
    source: str
    source_url: str
    date: datetime
    author: str | None = None
    description: str = ""
    summary: str | None = None
    tags: list[str] = field(default_factory=list)
    raw_signals: dict[str, Any] = field(default_factory=dict)
    influence_score: float = 0.0
    score_delta_7d: float = 0.0
    score_history: list[dict[str, Any]] = field(default_factory=list)
    summary_generated_at: datetime | None = None

    def to_db_params(self) -> tuple[Any, ...]:
        return (
            self.id,
            self.type,
            self.title,
            self.source,
            self.source_url,
            isoformat_z(self.date),
            self.author,
            self.description,
            self.summary,
            isoformat_z(self.summary_generated_at),
            serialize_json(self.tags),
            serialize_json(self.raw_signals),
            float(self.influence_score),
            float(self.score_delta_7d),
            isoformat_z(utcnow()),
        )

    @classmethod
    def from_row(
        cls,
        row: Any,
        *,
        score_history: list[dict[str, Any]] | None = None,
    ) -> "Item":
        return cls(
            id=row["id"],
            type=row["type"],
            title=row["title"],
            source=row["source"],
            source_url=row["source_url"],
            date=parse_datetime(row["date"]),
            author=row["author"],
            description=row["description"] or "",
            summary=row["summary"],
            tags=deserialize_json(row["tags"], []),
            raw_signals=deserialize_json(row["raw_signals"], {}),
            influence_score=float(row["influence_score"] or 0.0),
            score_delta_7d=float(row["score_delta_7d"] or 0.0),
            score_history=score_history or [],
            summary_generated_at=parse_datetime(row["summary_generated_at"])
            if row["summary_generated_at"]
            else None,
        )


@dataclass(slots=True)
class SourceStatus:
    source: str
    last_fetched_at: datetime | None = None
    last_error: str | None = None
    enabled: bool = True


@dataclass(slots=True)
class KPI:
    label: str
    value: str
    tone: str = "dim"


@dataclass(slots=True)
class DashboardSnapshot:
    overview: list[Item]
    models: list[Item]
    research: list[Item]
    tools: list[Item]
    github: list[Item]
    news: list[Item]
    statuses: dict[str, SourceStatus]
    kpis: list[KPI]
    landscape_summary: str
    activity_series: list[float]
    last_sync: datetime | None
