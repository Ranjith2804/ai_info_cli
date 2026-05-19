from __future__ import annotations

from xml.etree import ElementTree as ET

import httpx

from ..schema import Item, compute_item_id, parse_datetime
from . import clean_text, request_text


ATOM = "{http://www.w3.org/2005/Atom}"


async def fetch_arxiv_items(client: httpx.AsyncClient, config) -> list[Item]:
    xml_text = await request_text(
        client,
        "http://export.arxiv.org/api/query",
        params={
            "search_query": "cat:cs.AI OR cat:cs.LG",
            "start": 0,
            "max_results": config.general.max_items_per_source,
            "sortBy": "submittedDate",
            "sortOrder": "descending",
        },
    )
    root = ET.fromstring(xml_text)
    items: list[Item] = []
    for entry in root.findall(f"{ATOM}entry"):
        title = clean_text(entry.findtext(f"{ATOM}title"))
        abstract = clean_text(entry.findtext(f"{ATOM}summary"))
        source_url = clean_text(entry.findtext(f"{ATOM}id"))
        authors = [clean_text(author.findtext(f"{ATOM}name")) for author in entry.findall(f"{ATOM}author")]
        categories = [node.attrib.get("term", "") for node in entry.findall(f"{ATOM}category") if node.attrib.get("term")]
        arxiv_id = source_url.rsplit("/", 1)[-1]
        items.append(
            Item(
                id=compute_item_id("arxiv", source_url),
                type="paper",
                title=title,
                source="arxiv",
                source_url=source_url,
                date=parse_datetime(entry.findtext(f"{ATOM}published")),
                author=authors[0] if authors else None,
                description=abstract,
                tags=categories,
                raw_signals={
                    "authors": authors,
                    "venue": "arXiv",
                    "arxiv_id": arxiv_id,
                    "categories": categories,
                    "citations": 0,
                    "comment_count": 0,
                },
            )
        )
    return items

