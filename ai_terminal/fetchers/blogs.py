from __future__ import annotations

from xml.etree import ElementTree as ET

import httpx

from ..schema import Item, compute_item_id, parse_datetime
from . import clean_text, infer_item_type, infer_tags, request_text


FEEDS = {
    "Anthropic": "https://www.anthropic.com/news/rss.xml",
    "OpenAI": "https://openai.com/news/rss.xml",
    "Google AI": "https://blog.google/technology/ai/rss/",
    "Meta AI": "https://ai.meta.com/blog/rss/",
    "Mistral": "https://mistral.ai/news/rss.xml",
}


def _iter_entries(root: ET.Element) -> list[ET.Element]:
    channel = root.find("channel")
    if channel is not None:
        return channel.findall("item")
    namespace = "{http://www.w3.org/2005/Atom}"
    return root.findall(f"{namespace}entry")


async def fetch_blog_items(client: httpx.AsyncClient, config) -> list[Item]:
    items: list[Item] = []
    per_feed_limit = max(config.general.max_items_per_source // len(FEEDS), 4)
    for source_name, feed_url in FEEDS.items():
        xml_text = await request_text(client, feed_url)
        root = ET.fromstring(xml_text)
        for entry in _iter_entries(root)[:per_feed_limit]:
            title = clean_text(entry.findtext("title") or entry.findtext("{http://www.w3.org/2005/Atom}title"))
            description = clean_text(
                entry.findtext("description")
                or entry.findtext("summary")
                or entry.findtext("{http://www.w3.org/2005/Atom}summary")
            )
            source_url = clean_text(entry.findtext("link"))
            if not source_url:
                link = entry.find("{http://www.w3.org/2005/Atom}link")
                source_url = link.attrib.get("href", "") if link is not None else ""
            published = (
                entry.findtext("pubDate")
                or entry.findtext("published")
                or entry.findtext("{http://www.w3.org/2005/Atom}published")
            )
            if not title or not source_url:
                continue
            items.append(
                Item(
                    id=compute_item_id("blog", source_url),
                    type=infer_item_type(title, description, "blog"),
                    title=title,
                    source="blog",
                    source_url=source_url,
                    date=parse_datetime(published),
                    author=source_name,
                    description=description[:500],
                    tags=infer_tags(title, description, source_name),
                    raw_signals={
                        "source_name": source_name,
                        "excerpt": description[:240],
                        "comment_count": 0,
                    },
                )
            )
    return sorted(items, key=lambda item: item.date, reverse=True)[: config.general.max_items_per_source]

