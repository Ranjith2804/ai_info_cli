from __future__ import annotations

from datetime import datetime
from random import random
from typing import Any, Awaitable, Callable
from urllib.parse import urlparse
import asyncio
import re

import httpx
from dataclasses import asdict


SourceFetcher = Callable[[httpx.AsyncClient, Any], Awaitable[list[Any]]]

SOURCE_INTERVALS = {
    "github": 120,
    "arxiv": 360,
    "hn": 30,
    "reddit": 30,
    "blogs": 240,
}

DEFAULT_HEADERS = {
    "User-Agent": "ai-terminal/1.0 (+https://github.com/)",
    "Accept": "application/json, text/html, application/xml, text/xml;q=0.9",
}

MODEL_KEYWORDS = [
    "gpt",
    "claude",
    "gemini",
    "llama",
    "mistral",
    "qwen",
    "deepseek",
    "grok",
    "sonnet",
    "haiku",
]
TOOL_KEYWORDS = [
    "agent",
    "framework",
    "sdk",
    "cli",
    "benchmark",
    "inference",
    "serving",
    "observability",
    "router",
    "rag",
    "vector",
    "playground",
    "copilot",
    "editor",
]
CATEGORY_KEYWORDS = {
    "LLM": ["model", "llm", "chat", "instruct"],
    "AGENTS": ["agent", "workflow", "automation"],
    "INFRA": ["inference", "serving", "runtime", "deploy", "gpu", "observability"],
    "EVAL": ["eval", "benchmark", "judge", "testing"],
    "SEARCH": ["search", "retrieval", "rag", "vector", "knowledge"],
}
COMPANY_KEYWORDS = {
    "OpenAI": ["openai", "gpt"],
    "Anthropic": ["anthropic", "claude"],
    "Google": ["gemini", "google", "deepmind"],
    "Meta": ["meta", "llama"],
    "Mistral": ["mistral"],
    "Alibaba": ["qwen", "alibaba"],
    "xAI": ["grok", "xai"],
    "DeepSeek": ["deepseek"],
}
BENCHMARK_KEYWORDS = ["mmlu", "gpqa", "swe-bench", "humanity's last exam", "math", "arena"]
LICENSE_KEYWORDS = {
    "apache-2.0": ["apache", "apache 2.0"],
    "mit": ["mit license", " mit "],
    "open": ["open source", "oss"],
    "commercial": ["proprietary", "commercial", "hosted api", "closed"],
}


def get_fetcher_map() -> dict[str, SourceFetcher]:
    from .arxiv import fetch_arxiv_items
    from .blogs import fetch_blog_items
    from .github import fetch_github_trending
    from .hackernews import fetch_hackernews_items
    from .reddit import fetch_reddit_items

    return {
        "github": fetch_github_trending,
        "arxiv": fetch_arxiv_items,
        "hn": fetch_hackernews_items,
        "reddit": fetch_reddit_items,
        "blogs": fetch_blog_items,
    }


def enabled_sources(config: Any) -> list[str]:
    return [name for name, enabled in asdict(config.sources).items() if enabled]


async def request_text(
    client: httpx.AsyncClient,
    url: str,
    *,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
) -> str:
    response = await _request_with_backoff(client, url, params=params, headers=headers)
    return response.text


async def request_json(
    client: httpx.AsyncClient,
    url: str,
    *,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
) -> dict[str, Any]:
    response = await _request_with_backoff(client, url, params=params, headers=headers)
    return response.json()


async def _request_with_backoff(
    client: httpx.AsyncClient,
    url: str,
    *,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
) -> httpx.Response:
    merged_headers = {**DEFAULT_HEADERS, **(headers or {})}
    last_error: Exception | None = None
    for attempt in range(4):
        try:
            response = await client.get(url, params=params, headers=merged_headers, follow_redirects=True)
            if response.status_code in {429, 500, 502, 503, 504}:
                response.raise_for_status()
            response.raise_for_status()
            return response
        except Exception as exc:
            last_error = exc
            if attempt == 3:
                break
            await asyncio.sleep((2**attempt) + random())
    raise RuntimeError(f"request failed for {url}: {last_error}")


def clean_text(value: str | None) -> str:
    return re.sub(r"\s+", " ", (value or "").strip())


def infer_item_type(title: str, description: str = "", source: str = "") -> str:
    haystack = f"{title} {description}".lower()
    if source == "arxiv":
        return "paper"
    if source == "github":
        return "repo"
    if any(keyword in haystack for keyword in MODEL_KEYWORDS):
        return "model"
    if any(keyword in haystack for keyword in TOOL_KEYWORDS):
        return "tool"
    return "news"


def infer_tool_category(title: str, description: str = "") -> str:
    haystack = f"{title} {description}".lower()
    for category, keywords in CATEGORY_KEYWORDS.items():
        if any(keyword in haystack for keyword in keywords):
            return category
    return "INFRA"


def infer_company(text: str) -> str:
    haystack = text.lower()
    for company, keywords in COMPANY_KEYWORDS.items():
        if any(keyword in haystack for keyword in keywords):
            return company
    return "-"


def infer_context_window(text: str) -> str:
    match = re.search(r"\b(\d{2,4}k)\b", text.lower())
    return match.group(1).upper() if match else "-"


def infer_benchmark(text: str) -> str:
    haystack = text.lower()
    for benchmark in BENCHMARK_KEYWORDS:
        if benchmark in haystack:
            return benchmark.upper()
    return "-"


def infer_license(text: str) -> str:
    haystack = f" {text.lower()} "
    for label, keywords in LICENSE_KEYWORDS.items():
        if any(keyword in haystack for keyword in keywords):
            return label
    return "unknown"


def infer_tags(title: str, description: str = "", source_name: str | None = None) -> list[str]:
    tags: list[str] = []
    category = infer_tool_category(title, description)
    if category:
        tags.append(category)
    company = infer_company(f"{title} {description}")
    if company != "-":
        tags.append(company)
    if source_name:
        tags.append(source_name)
    return list(dict.fromkeys(tags))


def parse_datetime_fallback(value: str | None) -> datetime:
    from ..schema import parse_datetime

    return parse_datetime(value)


def format_number(value: float | int | None) -> str:
    if value is None:
        return "-"
    number = float(value)
    if abs(number) >= 1_000_000:
        return f"{number / 1_000_000:.1f}m"
    if abs(number) >= 1_000:
        return f"{number / 1_000:.1f}k"
    if number.is_integer():
        return str(int(number))
    return f"{number:.1f}"


def source_domain(url: str) -> str:
    return urlparse(url).netloc.replace("www.", "")
