from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import asdict
import inspect

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from .fetchers import SOURCE_INTERVALS


class RefreshScheduler:
    def __init__(self, service) -> None:
        self.service = service
        self.scheduler = AsyncIOScheduler(timezone="UTC")
        self._started = False

    def start(self, on_source_update: Callable[[str, list], Awaitable[None] | None] | None = None) -> None:
        if self._started:
            return
        for source, enabled in asdict(self.service.config.sources).items():
            if not enabled:
                continue
            self.scheduler.add_job(
                self._refresh_source,
                "interval",
                minutes=SOURCE_INTERVALS.get(source, self.service.config.general.refresh_interval_minutes),
                args=[source, on_source_update],
                id=f"refresh-{source}",
                replace_existing=True,
                coalesce=True,
                max_instances=1,
            )
        self.scheduler.start()
        self._started = True

    async def _refresh_source(self, source: str, on_source_update=None) -> None:
        await self.service.refresh(force=True, selected_sources=[source], on_source_update=on_source_update)

    async def shutdown(self) -> None:
        if not self._started:
            return
        result = self.scheduler.shutdown(wait=False)
        if inspect.isawaitable(result):
            await result
        self._started = False
