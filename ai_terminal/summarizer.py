from __future__ import annotations

from datetime import timedelta
import asyncio

import httpx

from .cache import CacheStore
from .config import AppConfig
from .schema import Item, utcnow


MODEL_ALIASES = {
    "claude-haiku-20240307": "claude-3-haiku-20240307",
}


class ClaudeSummarizer:
    def __init__(self, config: AppConfig, cache: CacheStore) -> None:
        self.config = config
        self.cache = cache

    @property
    def enabled(self) -> bool:
        return bool(self.config.ai.enable_summaries and self.config.anthropic_api_key)

    @property
    def model(self) -> str:
        return MODEL_ALIASES.get(self.config.ai.summary_model, self.config.ai.summary_model)

    async def summarize_item(self, item: Item, *, force: bool = False) -> str | None:
        if not self.enabled:
            return None
        existing, generated_at = await self.cache.get_summary(item.id)
        if (
            existing
            and generated_at
            and generated_at >= utcnow() - timedelta(days=7)
            and not force
        ):
            return existing
        prompt = (
            "You are a concise AI analyst writing for developers.\n"
            "In exactly 2-3 sentences explain:\n"
            "1. What this is\n"
            "2. Why it matters right now\n"
            "3. One concrete implication for developers or researchers\n\n"
            f"Item title: {item.title}\n"
            f"Description: {item.description[:500]}\n\n"
            "Be direct. No filler phrases. No markdown."
        )
        summary = await self._request_summary(prompt)
        if summary:
            await self.cache.save_summary(item.id, summary, utcnow())
        return summary

    async def summarize_landscape(self, items: list[Item], *, force: bool = False) -> str:
        date_key = utcnow().date().isoformat()
        cached = await self.cache.get_landscape_summary(date_key)
        if cached and not force:
            return cached
        if not self.enabled:
            summary = self.heuristic_landscape(items)
            await self.cache.save_landscape_summary(date_key, summary)
            return summary
        highlights = "\n".join(
            f"- {item.type}: {item.title} ({item.source}, score {item.influence_score:.1f})"
            for item in items[:10]
        )
        prompt = (
            "You are a concise AI analyst writing for developers.\n"
            "Write exactly 3-4 sentences summarizing the current AI landscape.\n"
            "Focus on the strongest themes, explain why they matter now, and end with one concrete implication.\n"
            "No markdown.\n\n"
            f"Top signals:\n{highlights}"
        )
        summary = await self._request_summary(prompt)
        if not summary:
            summary = self.heuristic_landscape(items)
        await self.cache.save_landscape_summary(date_key, summary)
        return summary

    def heuristic_landscape(self, items: list[Item]) -> str:
        if not items:
            return "No cached activity is available yet. Run a refresh to populate the dashboard."
        top = items[0]
        repo = next((item for item in items if item.type == "repo"), None)
        paper = next((item for item in items if item.type == "paper"), None)
        tool = next((item for item in items if item.type == "tool"), None)
        parts = [
            f"Current momentum is concentrated around {top.title}, which is leading the mixed signal feed right now."
        ]
        if repo:
            parts.append(f"Open-source activity is anchored by {repo.title}, showing strong developer pull.")
        if paper:
            parts.append(f"Research attention is flowing toward {paper.title}, keeping new papers in the loop with product and infrastructure work.")
        if tool:
            parts.append(f"For builders, the immediate implication is to watch toolchain shifts like {tool.title} because the integration surface is moving quickly.")
        return " ".join(parts[:4])

    async def backfill(self, items: list[Item], limit: int = 6) -> None:
        if not self.enabled:
            return
        candidates = sorted(items, key=lambda item: item.influence_score, reverse=True)
        for item in candidates[:limit]:
            await self.summarize_item(item)
            await asyncio.sleep(0.3)

    async def _request_summary(self, prompt: str) -> str | None:
        headers = {
            "x-api-key": self.config.anthropic_api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        payload = {
            "model": self.model,
            "max_tokens": 220,
            "temperature": 0.2,
            "messages": [{"role": "user", "content": prompt}],
        }
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    "https://api.anthropic.com/v1/messages",
                    headers=headers,
                    json=payload,
                )
                response.raise_for_status()
            body = response.json()
            content = body.get("content", [])
            text_parts = [part.get("text", "") for part in content if part.get("type") == "text"]
            return " ".join(part.strip() for part in text_parts if part.strip()) or None
        except Exception as exc:  # pragma: no cover - network failures are expected
            await self.cache.append_error_log("summarizer", str(exc))
            return None

