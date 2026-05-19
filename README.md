# ai-terminal

Install locally with `pip install -e .`

Install from GitHub with `pip install git+https://github.com/<your-user>/<your-repo>.git`

`ai-terminal` is a keyboard-driven terminal dashboard for tracking AI models, tools, research, news, and GitHub activity in one Textual TUI.

## First Run

The config file is created at `~/.config/ai-terminal/config.toml` on first launch.

Set `ANTHROPIC_API_KEY` in your environment or add it under:

```toml
[ai]
anthropic_api_key = "your-key"
enable_summaries = true
summary_model = "claude-haiku-20240307"
```

Cache files live under `~/.cache/ai-terminal/`:

- `items.db`
- `errors.log`
- `sources.json`

## CLI

```bash
ai-terminal
ai-terminal watch
ai-terminal models
ai-terminal trending
ai-terminal search llama
ai-terminal refresh
ai-terminal config
```

For the simplest cross-machine POC flow:

```bash
pip install git+https://github.com/<your-user>/<your-repo>.git
python -m ai_terminal
```

## Keybindings

| Key | Action |
| --- | --- |
| `1`-`6` | Switch tabs |
| `j` / `k` | Move selection down / up |
| `Enter` | Open detail panel |
| `Escape` | Close detail panel or overlay |
| `/` | Search active tab |
| `r` | Force refresh |
| `s` | Cycle sort mode |
| `f` | Open time-window filter (`1` = `24h`, `2` = `7d`, `3` = `30d`) |
| `Tab` | Cycle tool category filter in Tools |
| `h` / `d` / `x` / `b` / `a` | Filter News by HN / Reddit / X / Blogs / All |
| `?` | Help overlay |
| `q` | Quit |

## Layout

The TUI is built to feel closer to `htop` or `lazygit` than a chat client:

```text
AI TERMINAL v1.0    [sources: GH ✓  HN ✓  arXiv ✓  RDT ✓  BLOG ✓]   15:30:07
TOP MODEL: Claude 4 +8   HOT PAPER: ...   REPO: vllm +14   NEWS: ...
[1]OVERVIEW  [2]MODELS  [3]RESEARCH  [4]TOOLS  [5]GH  [6]NEWS
+---------------------------------------------------------------+-------------+
| mixed feed table                                              | summary     |
| #  type   title                           source score delta  | 3-4 lines   |
| 1  repo   vllm                            github 92.0 +14.0   | sparkline   |
| 2  paper  ...                             arxiv  77.0 +4.0    |             |
+---------------------------------------------------------------+-------------+
/ search   r refresh   s sort   f window   q quit   last sync: ...
```

Example tab detail states:

```text
+-----------------------------+-----------------------------------+
| MODELS TABLE                | DETAIL PANEL                      |
| GPT-5      OpenAI   ...     | Description                       |
| Claude ... Anthropic ...    | Benchmark Breakdown               |
| Gemini ... Google    ...    | API / Pricing                     |
+-----------------------------+-----------------------------------+
```

```text
+---------------------------------------------------------------+
| TOOLS                                                         |
| [ALL] [LLM] [AGENTS] [INFRA] [EVAL] [SEARCH]                  |
| +----------------------+  +----------------------+            |
| | Tool card            |  | Tool card            |            |
| | stars / score / D7   |  | stars / score / D7   |            |
| +----------------------+  +----------------------+            |
+---------------------------------------------------------------+
```

## Adding a New Data Source

1. Add a new async fetcher in `ai_terminal/fetchers/`.
2. Return normalized `Item` objects only.
3. Use the shared backoff helpers from `ai_terminal/fetchers/__init__.py`.
4. Register the fetcher in `get_fetcher_map()` and add its refresh interval to `SOURCE_INTERVALS`.
5. If the source should be toggleable, add a config flag under `[sources]`.

Fetcher template:

```python
import httpx

from ai_terminal.schema import Item, compute_item_id, parse_datetime
from ai_terminal.fetchers import clean_text, infer_item_type, infer_tags, request_json


async def fetch_example_items(client: httpx.AsyncClient, config) -> list[Item]:
    payload = await request_json(client, "https://example.com/api")
    items: list[Item] = []
    for row in payload["items"][: config.general.max_items_per_source]:
        title = clean_text(row["title"])
        url = row["url"]
        items.append(
            Item(
                id=compute_item_id("example", url),
                type=infer_item_type(title, row.get("description", ""), "example"),
                title=title,
                source="example",
                source_url=url,
                date=parse_datetime(row["published_at"]),
                author=row.get("author"),
                description=clean_text(row.get("description")),
                tags=infer_tags(title, row.get("description", ""), "example"),
                raw_signals={"comment_count": row.get("comments", 0)},
            )
        )
    return items
```

## Notes

- The app always loads cached data first.
- If the network is unavailable, the UI still opens with local cache data.
- Claude summaries are optional and never block the main TUI refresh path.
