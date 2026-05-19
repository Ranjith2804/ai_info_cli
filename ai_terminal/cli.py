from __future__ import annotations

import asyncio

import click
from rich.console import Console
from rich.table import Table

from .app import AITerminalApp
from .config import CONFIG_PATH, ensure_config_exists, load_config
from .fetchers import format_number, infer_tool_category
from .service import AITerminalService, item_api, item_benchmark, item_company, item_context, item_license


console = Console()


async def _build_service() -> AITerminalService:
    config = load_config()
    service = AITerminalService(config)
    await service.initialize()
    return service


async def _ensure_data(service: AITerminalService) -> None:
    snapshot = await service.load_snapshot()
    if snapshot.overview:
        return
    await service.refresh(force=True)


def _run_tui(watch_mode: bool = False) -> None:
    config = load_config()
    app = AITerminalApp(config, watch_mode=watch_mode)
    app.run()


@click.group(invoke_without_command=True)
@click.pass_context
def cli(ctx: click.Context) -> None:
    """Launch ai-terminal or run one-shot commands."""
    if ctx.invoked_subcommand is None:
        _run_tui()


@cli.command()
def watch() -> None:
    """Launch the TUI with scheduled background refresh."""
    _run_tui(watch_mode=True)


@cli.command()
def refresh() -> None:
    """Force a full refresh and exit."""

    async def _runner() -> None:
        service = await _build_service()
        items = await service.refresh(force=True)
        console.print(f"refreshed {len(items)} items")

    asyncio.run(_runner())


@cli.command()
def models() -> None:
    """Print the models table and exit."""

    async def _runner() -> None:
        service = await _build_service()
        await _ensure_data(service)
        snapshot = await service.load_snapshot()
        table = Table(title="Models")
        table.add_column("Model")
        table.add_column("Company")
        table.add_column("Released")
        table.add_column("Context")
        table.add_column("Benchmark")
        table.add_column("Score", justify="right")
        table.add_column("D7", justify="right")
        table.add_column("API")
        table.add_column("License")
        for item in snapshot.models[:20]:
            table.add_row(
                item.title,
                item_company(item),
                item.date.strftime("%Y-%m-%d"),
                item_context(item),
                item_benchmark(item),
                f"{item.influence_score:.1f}",
                f"{item.score_delta_7d:+.1f}",
                item_api(item),
                item_license(item),
            )
        console.print(table)

    asyncio.run(_runner())


@cli.command()
def trending() -> None:
    """Print the top mixed trending items and exit."""

    async def _runner() -> None:
        service = await _build_service()
        await _ensure_data(service)
        snapshot = await service.load_snapshot()
        table = Table(title="Trending")
        table.add_column("#", justify="right")
        table.add_column("Type")
        table.add_column("Title")
        table.add_column("Source")
        table.add_column("Score", justify="right")
        table.add_column("D7", justify="right")
        for index, item in enumerate(snapshot.overview[:10], start=1):
            table.add_row(
                str(index),
                item.type,
                item.title,
                item.source,
                f"{item.influence_score:.1f}",
                f"{item.score_delta_7d:+.1f}",
            )
        console.print(table)

    asyncio.run(_runner())


@cli.command()
@click.argument("query")
def search(query: str) -> None:
    """Search cached items and print results."""

    async def _runner() -> None:
        service = await _build_service()
        results = await service.search(query)
        table = Table(title=f"Search: {query}")
        table.add_column("Type")
        table.add_column("Title")
        table.add_column("Source")
        table.add_column("Score", justify="right")
        for item in results[:25]:
            table.add_row(item.type, item.title, item.source, f"{item.influence_score:.1f}")
        console.print(table)

    asyncio.run(_runner())


@cli.command()
def config() -> None:
    """Open config.toml in $EDITOR."""
    path = ensure_config_exists(CONFIG_PATH)
    click.edit(filename=str(path))
    console.print(str(path))


if __name__ == "__main__":
    cli()
