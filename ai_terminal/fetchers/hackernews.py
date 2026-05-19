from __future__ import annotations

from datetime import UTC, datetime, timedelta

import httpx

from ..schema import Item, compute_item_id, parse_datetime
from . import clean_text, infer_item_type, infer_tags, request_json, source_domain


QUERIES = ["AI", "LLM", "GPT", "Claude", "Gemini"]


async def fetch_hackernews_items(client: httpx.AsyncClient, config) -> list[Item]:
    since = int((datetime.now(UTC) - timedelta(hours=24)).timestamp())
    seen: dict[str, Item] = {}
    per_query_limit = max(config.general.max_items_per_source // len(QUERIES), 8)
    for query in QUERIES:
        payload = await request_json(
            client,
            "https://hn.algolia.com/api/v1/search_by_date",
            params={
                "query": query,
                "tags": "story",
                "hitsPerPage": per_query_limit,
                "numericFilters": f"created_at_i>{since}",
            },
        )
        for hit in payload.get("hits", []):
            title = clean_text(hit.get("title") or hit.get("story_title"))
            if not title:
                continue
            external_url = hit.get("url") or f"https://news.ycombinator.com/item?id={hit.get('objectID')}"
            domain = source_domain(external_url)
            item = Item(
                id=compute_item_id("hn", external_url),
                type=infer_item_type(title, domain, "hn"),
                title=title,
                source="hn",
                source_url=external_url,
                date=parse_datetime(hit.get("created_at")),
                author=hit.get("author"),
                description=domain,
                tags=infer_tags(title, domain) + ([domain] if domain else []),
                raw_signals={
                    "hn_score": hit.get("points", 0) or 0,
                    "comment_count": hit.get("num_comments", 0) or 0,
                    "discussion_url": f"https://news.ycombinator.com/item?id={hit.get('objectID')}",
                    "hn_id": hit.get("objectID"),
                    "domain": domain,
                },
            )
            existing = seen.get(item.id)
            if existing is None or item.raw_signals["hn_score"] > existing.raw_signals.get("hn_score", 0):
                seen[item.id] = item
    return sorted(seen.values(), key=lambda item: item.raw_signals.get("hn_score", 0), reverse=True)[
        : config.general.max_items_per_source
    ]

