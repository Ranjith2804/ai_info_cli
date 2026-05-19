from __future__ import annotations

from collections import defaultdict
from contextlib import asynccontextmanager
from datetime import timedelta
from pathlib import Path
from typing import Any
import json

import aiosqlite

from .config import AppConfig
from .schema import Item, SourceStatus, isoformat_z, parse_datetime, relative_age, utcnow
from .scorer import compute_influence_scores


class CacheStore:
    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self.cache_dir = config.cache_path
        self.db_path = self.cache_dir / "items.db"
        self.errors_path = self.cache_dir / "errors.log"
        self.sources_path = self.cache_dir / "sources.json"

    async def _connect(self) -> aiosqlite.Connection:
        connection = await aiosqlite.connect(self.db_path, timeout=30)
        connection.row_factory = aiosqlite.Row
        await connection.execute("PRAGMA journal_mode=WAL")
        await connection.execute("PRAGMA synchronous=NORMAL")
        return connection

    @asynccontextmanager
    async def _connection(self):
        connection = await self._connect()
        try:
            yield connection
        finally:
            await connection.close()

    async def initialize(self) -> None:
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        async with self._connection() as conn:
            await conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS items (
                    id TEXT PRIMARY KEY,
                    type TEXT NOT NULL,
                    title TEXT NOT NULL,
                    source TEXT NOT NULL,
                    source_url TEXT NOT NULL,
                    date TEXT NOT NULL,
                    author TEXT,
                    description TEXT NOT NULL,
                    summary TEXT,
                    summary_generated_at TEXT,
                    tags TEXT NOT NULL,
                    raw_signals TEXT NOT NULL,
                    influence_score REAL DEFAULT 0,
                    score_delta_7d REAL DEFAULT 0,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS score_history (
                    item_id TEXT NOT NULL,
                    date TEXT NOT NULL,
                    score REAL NOT NULL,
                    PRIMARY KEY (item_id, date)
                );

                CREATE TABLE IF NOT EXISTS source_status (
                    source TEXT PRIMARY KEY,
                    last_fetched_at TEXT,
                    last_error TEXT
                );

                CREATE TABLE IF NOT EXISTS summaries (
                    item_id TEXT PRIMARY KEY,
                    summary TEXT NOT NULL,
                    generated_at TEXT NOT NULL
                );
                """
            )
            await conn.commit()
        if not self.sources_path.exists():
            self.sources_path.write_text("{}", encoding="utf-8")

    async def append_error_log(self, source: str, message: str) -> None:
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        line = f"{isoformat_z(utcnow())} [{source}] {message.strip()}\n"
        with self.errors_path.open("a", encoding="utf-8") as handle:
            handle.write(line)

    async def upsert_items(self, items: list[Item]) -> None:
        if not items:
            return
        async with self._connection() as conn:
            await conn.executemany(
                """
                INSERT INTO items (
                    id, type, title, source, source_url, date, author,
                    description, summary, summary_generated_at, tags, raw_signals,
                    influence_score, score_delta_7d, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    type = excluded.type,
                    title = excluded.title,
                    source = excluded.source,
                    source_url = excluded.source_url,
                    date = excluded.date,
                    author = excluded.author,
                    description = excluded.description,
                    summary = COALESCE(excluded.summary, items.summary),
                    summary_generated_at = COALESCE(excluded.summary_generated_at, items.summary_generated_at),
                    tags = excluded.tags,
                    raw_signals = excluded.raw_signals,
                    influence_score = excluded.influence_score,
                    score_delta_7d = excluded.score_delta_7d,
                    updated_at = excluded.updated_at
                """,
                [item.to_db_params() for item in items],
            )
            await conn.commit()

    async def _load_histories(
        self,
        conn: aiosqlite.Connection,
        item_ids: list[str],
        days: int = 30,
    ) -> dict[str, list[dict[str, Any]]]:
        if not item_ids:
            return {}
        placeholders = ",".join("?" for _ in item_ids)
        since = (utcnow() - timedelta(days=days)).date().isoformat()
        cursor = await conn.execute(
            f"""
            SELECT item_id, date, score
            FROM score_history
            WHERE item_id IN ({placeholders}) AND date >= ?
            ORDER BY date ASC
            """,
            [*item_ids, since],
        )
        rows = await cursor.fetchall()
        history: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for row in rows:
            history[row["item_id"]].append({"date": row["date"], "score": row["score"]})
        return history

    async def load_items(
        self,
        *,
        item_type: str | list[str] | None = None,
        sources: list[str] | None = None,
        since: Any | None = None,
        search: str | None = None,
        limit: int = 200,
    ) -> list[Item]:
        clauses = ["1=1"]
        params: list[Any] = []
        if item_type:
            if isinstance(item_type, list):
                placeholders = ",".join("?" for _ in item_type)
                clauses.append(f"type IN ({placeholders})")
                params.extend(item_type)
            else:
                clauses.append("type = ?")
                params.append(item_type)
        if sources:
            placeholders = ",".join("?" for _ in sources)
            clauses.append(f"source IN ({placeholders})")
            params.extend(sources)
        if since:
            clauses.append("date >= ?")
            params.append(isoformat_z(parse_datetime(since)))
        if search:
            clauses.append("(title LIKE ? OR description LIKE ? OR tags LIKE ?)")
            needle = f"%{search}%"
            params.extend([needle, needle, needle])
        async with self._connection() as conn:
            cursor = await conn.execute(
                f"""
                SELECT *
                FROM items
                WHERE {" AND ".join(clauses)}
                ORDER BY influence_score DESC, date DESC
                LIMIT ?
                """,
                [*params, limit],
            )
            rows = await cursor.fetchall()
            histories = await self._load_histories(conn, [row["id"] for row in rows])
        return [Item.from_row(row, score_history=histories.get(row["id"], [])) for row in rows]

    async def get_item(self, item_id: str) -> Item | None:
        async with self._connection() as conn:
            cursor = await conn.execute("SELECT * FROM items WHERE id = ?", (item_id,))
            row = await cursor.fetchone()
            if row is None:
                return None
            histories = await self._load_histories(conn, [item_id], days=60)
        return Item.from_row(row, score_history=histories.get(item_id, []))

    async def search_items(self, query: str, limit: int = 50) -> list[Item]:
        return await self.load_items(search=query, limit=limit)

    async def set_source_status(
        self,
        source: str,
        *,
        last_fetched_at: Any | None = None,
        last_error: str | None = None,
    ) -> None:
        async with self._connection() as conn:
            await conn.execute(
                """
                INSERT INTO source_status (source, last_fetched_at, last_error)
                VALUES (?, ?, ?)
                ON CONFLICT(source) DO UPDATE SET
                    last_fetched_at = COALESCE(excluded.last_fetched_at, source_status.last_fetched_at),
                    last_error = excluded.last_error
                """,
                (source, isoformat_z(parse_datetime(last_fetched_at)) if last_fetched_at else None, last_error),
            )
            await conn.commit()
        await self.write_sources_json()

    async def list_source_statuses(self) -> dict[str, SourceStatus]:
        async with self._connection() as conn:
            cursor = await conn.execute("SELECT * FROM source_status ORDER BY source")
            rows = await cursor.fetchall()
        return {
            row["source"]: SourceStatus(
                source=row["source"],
                last_fetched_at=parse_datetime(row["last_fetched_at"]) if row["last_fetched_at"] else None,
                last_error=row["last_error"],
            )
            for row in rows
        }

    async def write_sources_json(self) -> None:
        statuses = await self.list_source_statuses()
        payload = {
            name: {
                "last_fetched_at": isoformat_z(status.last_fetched_at),
                "last_error": status.last_error,
                "age": relative_age(status.last_fetched_at) if status.last_fetched_at else None,
            }
            for name, status in statuses.items()
        }
        self.sources_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    async def get_last_sync(self) -> Any | None:
        async with self._connection() as conn:
            cursor = await conn.execute("SELECT MAX(last_fetched_at) AS last_sync FROM source_status")
            row = await cursor.fetchone()
        if row and row["last_sync"]:
            return parse_datetime(row["last_sync"])
        return None

    async def get_summary(self, item_id: str) -> tuple[str | None, Any | None]:
        async with self._connection() as conn:
            cursor = await conn.execute(
                "SELECT summary, generated_at FROM summaries WHERE item_id = ?",
                (item_id,),
            )
            row = await cursor.fetchone()
        if row is None:
            return None, None
        return row["summary"], parse_datetime(row["generated_at"])

    async def save_summary(self, item_id: str, summary: str, generated_at: Any | None = None) -> None:
        generated = parse_datetime(generated_at) if generated_at else utcnow()
        async with self._connection() as conn:
            await conn.execute(
                """
                INSERT INTO summaries (item_id, summary, generated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(item_id) DO UPDATE SET
                    summary = excluded.summary,
                    generated_at = excluded.generated_at
                """,
                (item_id, summary, isoformat_z(generated)),
            )
            await conn.execute(
                """
                UPDATE items
                SET summary = ?, summary_generated_at = ?
                WHERE id = ?
                """,
                (summary, isoformat_z(generated), item_id),
            )
            await conn.commit()

    async def get_landscape_summary(self, date_key: str) -> str | None:
        summary, _ = await self.get_summary(f"landscape:{date_key}")
        return summary

    async def save_landscape_summary(self, date_key: str, summary: str) -> None:
        await self.save_summary(f"landscape:{date_key}", summary, utcnow())

    async def recompute_scores(self, window_days: int = 30) -> None:
        since = utcnow() - timedelta(days=window_days)
        items = await self.load_items(since=since, limit=5000)
        if not items:
            return
        scored_items = compute_influence_scores(items)
        today = utcnow().date().isoformat()
        seven_days_ago = (utcnow().date() - timedelta(days=7)).isoformat()
        async with self._connection() as conn:
            await conn.executemany(
                "UPDATE items SET influence_score = ? WHERE id = ?",
                [(item.influence_score, item.id) for item in scored_items],
            )
            await conn.executemany(
                """
                INSERT INTO score_history (item_id, date, score)
                VALUES (?, ?, ?)
                ON CONFLICT(item_id, date) DO UPDATE SET score = excluded.score
                """,
                [(item.id, today, item.influence_score) for item in scored_items],
            )
            cursor = await conn.execute(
                "SELECT item_id, score FROM score_history WHERE date = ?",
                (seven_days_ago,),
            )
            rows = await cursor.fetchall()
            old_scores = {row["item_id"]: float(row["score"]) for row in rows}
            for item in scored_items:
                delta = round(item.influence_score - old_scores.get(item.id, 0.0), 2)
                item.score_delta_7d = delta
            await conn.executemany(
                "UPDATE items SET score_delta_7d = ? WHERE id = ?",
                [(item.score_delta_7d, item.id) for item in scored_items],
            )
            await conn.commit()

    async def get_activity_series(self, days: int = 30) -> list[float]:
        since = (utcnow().date() - timedelta(days=days - 1)).isoformat()
        async with self._connection() as conn:
            cursor = await conn.execute(
                """
                SELECT date, SUM(score) AS total_score
                FROM score_history
                WHERE date >= ?
                GROUP BY date
                ORDER BY date ASC
                """,
                (since,),
            )
            rows = await cursor.fetchall()
        totals = {row["date"]: float(row["total_score"] or 0.0) for row in rows}
        series: list[float] = []
        for offset in range(days):
            date_key = (utcnow().date() - timedelta(days=days - offset - 1)).isoformat()
            series.append(totals.get(date_key, 0.0))
        return series
