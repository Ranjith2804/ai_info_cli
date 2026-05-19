from __future__ import annotations

import httpx

from ..schema import Item, compute_item_id, parse_datetime
from . import clean_text, infer_item_type, infer_tags, request_json


SUBREDDITS = ["MachineLearning", "LocalLLaMA", "artificial"]


async def fetch_reddit_items(client: httpx.AsyncClient, config) -> list[Item]:
    per_subreddit_limit = max(config.general.max_items_per_source // len(SUBREDDITS), 8)
    items: list[Item] = []
    for subreddit in SUBREDDITS:
        payload = await request_json(
            client,
            f"https://www.reddit.com/r/{subreddit}/hot.json",
            params={"limit": per_subreddit_limit},
            headers={"Accept": "application/json"},
        )
        for child in payload.get("data", {}).get("children", []):
            data = child.get("data", {})
            title = clean_text(data.get("title"))
            if not title:
                continue
            permalink = data.get("permalink", "")
            thread_url = f"https://www.reddit.com{permalink}" if permalink else data.get("url", "")
            description = clean_text(data.get("selftext", ""))[:280]
            items.append(
                Item(
                    id=compute_item_id("reddit", thread_url),
                    type=infer_item_type(title, description, "reddit"),
                    title=title,
                    source="reddit",
                    source_url=thread_url,
                    date=parse_datetime(data.get("created_utc")),
                    author=data.get("author"),
                    description=description or subreddit,
                    tags=infer_tags(title, description, subreddit),
                    raw_signals={
                        "reddit_score": data.get("score", 0) or 0,
                        "comment_count": data.get("num_comments", 0) or 0,
                        "subreddit": subreddit,
                        "external_url": data.get("url_overridden_by_dest") or data.get("url", ""),
                    },
                )
            )
    return sorted(items, key=lambda item: item.raw_signals.get("reddit_score", 0), reverse=True)[
        : config.general.max_items_per_source
    ]
