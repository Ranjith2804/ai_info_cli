from __future__ import annotations

from datetime import UTC, datetime
import re

from bs4 import BeautifulSoup
import httpx

from ..schema import Item, compute_item_id
from . import clean_text, infer_tags, request_text


def _parse_metric(value: str | None) -> int:
    if not value:
        return 0
    text = clean_text(value).lower().replace(",", "")
    if text.endswith("k"):
        return int(float(text[:-1]) * 1000)
    if text.endswith("m"):
        return int(float(text[:-1]) * 1_000_000)
    match = re.search(r"\d+", text)
    return int(match.group()) if match else 0


async def fetch_github_trending(client: httpx.AsyncClient, config) -> list[Item]:
    html = await request_text(client, "https://github.com/trending", params={"since": "daily"})
    soup = BeautifulSoup(html, "html.parser")
    now = datetime.now(UTC)
    items: list[Item] = []
    cards = soup.select("article.Box-row")[: config.general.max_items_per_source]
    for card in cards:
        link = card.select_one("h2 a")
        if link is None or not link.get("href"):
            continue
        repo_slug = "/".join(part.strip() for part in link.get_text(" ", strip=True).split("/"))
        owner, repo = [part.strip() for part in repo_slug.split("/", 1)]
        url = f"https://github.com{link['href']}"
        description = clean_text(card.select_one("p").get_text(" ", strip=True) if card.select_one("p") else "")
        language = clean_text(
            card.select_one("span[itemprop='programmingLanguage']").get_text(" ", strip=True)
            if card.select_one("span[itemprop='programmingLanguage']")
            else ""
        )
        stats = [clean_text(node.get_text(" ", strip=True)) for node in card.select("a.Link--muted")]
        stars_total = _parse_metric(stats[0] if stats else "0")
        forks = _parse_metric(stats[1] if len(stats) > 1 else "0")
        stars_today_text = clean_text(
            card.select_one("span.d-inline-block.float-sm-right").get_text(" ", strip=True)
            if card.select_one("span.d-inline-block.float-sm-right")
            else ""
        )
        stars_today = _parse_metric(stars_today_text)
        items.append(
            Item(
                id=compute_item_id("github", url),
                type="repo",
                title=repo,
                source="github",
                source_url=url,
                date=now,
                author=owner,
                description=description,
                tags=infer_tags(repo, description) + ([language] if language else []),
                raw_signals={
                    "repo": repo,
                    "owner": owner,
                    "language": language or "-",
                    "stars_total": stars_total,
                    "stars_today": stars_today,
                    "forks": forks,
                    "contributors": 0,
                    "open_issues": 0,
                    "trend_points": [max(stars_today - (index * max(stars_today // 6, 1)), 0) for index in range(7)][::-1],
                },
            )
        )
    return items

