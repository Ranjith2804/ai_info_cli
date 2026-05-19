from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import asdict
from datetime import timedelta
import asyncio
import inspect

import httpx

from .cache import CacheStore
from .config import AppConfig
from .fetchers import (
    SOURCE_INTERVALS,
    enabled_sources,
    get_fetcher_map,
    infer_benchmark,
    infer_company,
    infer_context_window,
    infer_license,
    infer_tool_category,
)
from .schema import DashboardSnapshot, Item, KPI, SourceStatus, time_window_start, utcnow
from .summarizer import ClaudeSummarizer


class AITerminalService:
    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self.cache = CacheStore(config)
        self.summarizer = ClaudeSummarizer(config, self.cache)

    async def initialize(self) -> None:
        await self.cache.initialize()

    async def load_snapshot(self, window: str | None = None) -> DashboardSnapshot:
        active_window = window or self.config.general.default_time_window
        since = time_window_start(active_window)
        overview = await self.cache.load_items(since=since, limit=150)
        models = await self._load_models(since)
        research = await self.cache.load_items(item_type="paper", since=since, limit=100)
        tools = await self._load_tools(since)
        github = await self.cache.load_items(item_type="repo", since=since, limit=100)
        news = await self.cache.load_items(item_type=["news", "model", "tool"], sources=["hn", "reddit", "blog"], since=since, limit=100)
        statuses = await self._merged_statuses()
        activity_series = await self.cache.get_activity_series(30)
        last_sync = await self.cache.get_last_sync()
        landscape_summary = await self.cache.get_landscape_summary(utcnow().date().isoformat())
        if not landscape_summary:
            landscape_summary = self.summarizer.heuristic_landscape(overview[:12])
        return DashboardSnapshot(
            overview=overview,
            models=models,
            research=research,
            tools=tools,
            github=github,
            news=news,
            statuses=statuses,
            kpis=self._build_kpis(overview, models, research, github, news),
            landscape_summary=landscape_summary,
            activity_series=activity_series,
            last_sync=last_sync,
        )

    async def refresh(
        self,
        *,
        force: bool = False,
        selected_sources: list[str] | None = None,
        on_source_update: Callable[[str, list[Item]], Awaitable[None] | None] | None = None,
    ) -> list[Item]:
        fetcher_map = get_fetcher_map()
        sources = selected_sources or enabled_sources(self.config)
        if not force:
            sources = await self.sources_needing_refresh(sources)
        if not sources:
            return []
        fetched_items: list[Item] = []
        async with httpx.AsyncClient(timeout=25.0, headers={"User-Agent": "ai-terminal/1.0"}) as client:
            tasks = [asyncio.create_task(self._fetch_source(client, source, fetcher_map[source])) for source in sources]
            for task in asyncio.as_completed(tasks):
                source, items = await task
                if items:
                    await self.cache.upsert_items(items)
                    fetched_items.extend(items)
                if on_source_update:
                    result = on_source_update(source, items)
                    if inspect.isawaitable(result):
                        await result
        await self.cache.recompute_scores()
        if fetched_items:
            asyncio.create_task(self._backfill_top_summaries())
            asyncio.create_task(self.refresh_landscape_summary())
        return fetched_items

    async def maybe_refresh_stale(
        self,
        on_source_update: Callable[[str, list[Item]], Awaitable[None] | None] | None = None,
    ) -> list[Item]:
        return await self.refresh(force=False, on_source_update=on_source_update)

    async def refresh_landscape_summary(self) -> str:
        items = await self.cache.load_items(limit=25, since=time_window_start(self.config.general.default_time_window))
        return await self.summarizer.summarize_landscape(items)

    async def search(self, query: str) -> list[Item]:
        return await self.cache.search_items(query)

    async def related_threads(self, item: Item, limit: int = 5) -> list[Item]:
        keywords = [token.lower() for token in item.title.split() if len(token) > 3][:5]
        if not keywords:
            return []
        candidates = await self.cache.load_items(sources=["hn", "reddit"], limit=200)
        scored: list[tuple[int, Item]] = []
        for candidate in candidates:
            if candidate.id == item.id:
                continue
            haystack = f"{candidate.title} {candidate.description}".lower()
            overlap = sum(1 for keyword in keywords if keyword in haystack)
            if overlap:
                scored.append((overlap, candidate))
        scored.sort(key=lambda pair: (pair[0], pair[1].influence_score), reverse=True)
        return [candidate for _, candidate in scored[:limit]]

    async def sources_needing_refresh(self, candidates: list[str] | None = None) -> list[str]:
        statuses = await self._merged_statuses()
        sources = candidates or enabled_sources(self.config)
        due: list[str] = []
        now = utcnow()
        for source in sources:
            status = statuses.get(source)
            if status is None or status.last_fetched_at is None:
                due.append(source)
                continue
            minutes = SOURCE_INTERVALS.get(source, self.config.general.refresh_interval_minutes)
            if now - status.last_fetched_at >= timedelta(minutes=minutes):
                due.append(source)
        return due

    async def _fetch_source(self, client: httpx.AsyncClient, source: str, fetcher) -> tuple[str, list[Item]]:
        try:
            items = await fetcher(client, self.config)
            await self.cache.set_source_status(source, last_fetched_at=utcnow(), last_error=None)
            return source, items
        except Exception as exc:  # pragma: no cover - network failures are expected
            await self.cache.append_error_log(source, str(exc))
            await self.cache.set_source_status(source, last_error=str(exc))
            return source, []

    async def _merged_statuses(self) -> dict[str, SourceStatus]:
        statuses = await self.cache.list_source_statuses()
        for source, enabled in asdict(self.config.sources).items():
            statuses.setdefault(source, SourceStatus(source=source, enabled=enabled))
            statuses[source].enabled = enabled
        return statuses

    async def _load_models(self, since) -> list[Item]:
        models = await self.cache.load_items(item_type="model", since=since, limit=100)
        if models:
            return models
        fallbacks = await self.cache.load_items(sources=["blog", "hn", "reddit"], since=since, limit=200)
        return [item for item in fallbacks if infer_company(f"{item.title} {item.description}") != "-"][:100]

    async def _load_tools(self, since) -> list[Item]:
        tools = await self.cache.load_items(item_type=["tool", "repo"], since=since, limit=150)
        if tools:
            return tools
        repos = await self.cache.load_items(item_type="repo", since=since, limit=150)
        return [item for item in repos if infer_tool_category(item.title, item.description)][:100]

    async def _backfill_top_summaries(self) -> None:
        items = await self.cache.load_items(limit=20)
        await self.summarizer.backfill(items)

    def _build_kpis(
        self,
        overview: list[Item],
        models: list[Item],
        research: list[Item],
        github: list[Item],
        news: list[Item],
    ) -> list[KPI]:
        def _format(item: Item | None) -> str:
            if not item:
                return "-"
            delta = f"{item.score_delta_7d:+.0f}"
            return f"{item.title[:28]} {delta}"

        return [
            KPI("TOP MODEL", _format(models[0] if models else (overview[0] if overview else None)), "cyan"),
            KPI("HOT PAPER", _format(research[0] if research else None), "amber"),
            KPI("REPO", _format(github[0] if github else None), "green"),
            KPI("NEWS", _format(news[0] if news else None), "dim"),
        ]


def item_company(item: Item) -> str:
    return infer_company(f"{item.title} {item.description}")


def item_context(item: Item) -> str:
    return infer_context_window(f"{item.title} {item.description}")


def item_benchmark(item: Item) -> str:
    return infer_benchmark(f"{item.title} {item.description}")


def item_license(item: Item) -> str:
    return infer_license(f"{item.title} {item.description} {' '.join(item.tags)}")


def item_api(item: Item) -> str:
    text = f"{item.title} {item.description}".lower()
    if item.source in {"blog", "hn"} and any(keyword in text for keyword in ("api", "endpoint", "sdk")):
        return "yes"
    if item.source == "github":
        return "self-host"
    return "-"
