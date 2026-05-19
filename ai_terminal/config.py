from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
import os
import tomllib


APP_NAME = "ai-terminal"


def _preferred_config_dir() -> Path:
    xdg_config_home = os.getenv("XDG_CONFIG_HOME")
    if xdg_config_home:
        return Path(xdg_config_home).expanduser() / APP_NAME
    return Path("~/.config").expanduser() / APP_NAME


def _config_dir_candidates() -> list[Path]:
    candidates = [_preferred_config_dir()]
    if os.name == "nt":
        for base in (os.getenv("APPDATA"), os.getenv("LOCALAPPDATA")):
            if base:
                candidates.append(Path(base) / APP_NAME)
        temp = os.getenv("TEMP")
        if temp:
            candidates.append(Path(temp).expanduser() / APP_NAME / "config")
    return candidates


def _preferred_cache_dir() -> Path:
    xdg_cache_home = os.getenv("XDG_CACHE_HOME")
    if xdg_cache_home:
        return Path(xdg_cache_home).expanduser() / APP_NAME
    return Path("~/.cache").expanduser() / APP_NAME


def _cache_dir_candidates() -> list[Path]:
    candidates = [_preferred_cache_dir()]
    if os.name == "nt":
        for base in (os.getenv("LOCALAPPDATA"), os.getenv("APPDATA")):
            if base:
                candidates.append(Path(base) / APP_NAME / "cache")
        temp = os.getenv("TEMP")
        if temp:
            candidates.append(Path(temp).expanduser() / APP_NAME / "cache")
    return candidates


def _pick_writable_dir(*candidates: Path) -> Path:
    last_error: Exception | None = None
    for candidate in candidates:
        try:
            candidate.mkdir(parents=True, exist_ok=True)
            probe = candidate / ".__ai_terminal_write_probe__"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink(missing_ok=True)
            return candidate
        except Exception as exc:
            last_error = exc
    if last_error:
        raise last_error
    raise RuntimeError("no writable directory candidates found")


def resolve_config_dir() -> Path:
    return _pick_writable_dir(*_config_dir_candidates())


def resolve_cache_dir() -> Path:
    return _pick_writable_dir(*_cache_dir_candidates())


CONFIG_DIR = resolve_config_dir()
CONFIG_PATH = CONFIG_DIR / "config.toml"


@dataclass(slots=True)
class GeneralConfig:
    refresh_interval_minutes: int = 30
    cache_dir: str = str(resolve_cache_dir())
    max_items_per_source: int = 50
    default_time_window: str = "24h"


@dataclass(slots=True)
class SourcesConfig:
    github: bool = True
    arxiv: bool = True
    hn: bool = True
    reddit: bool = True
    blogs: bool = True


@dataclass(slots=True)
class AIConfig:
    anthropic_api_key: str = ""
    enable_summaries: bool = True
    summary_model: str = "claude-haiku-20240307"


@dataclass(slots=True)
class DisplayConfig:
    color_theme: str = "dark"
    show_sparklines: bool = True
    table_row_height: int = 1
    date_format: str = "relative"


@dataclass(slots=True)
class AppConfig:
    general: GeneralConfig = field(default_factory=GeneralConfig)
    sources: SourcesConfig = field(default_factory=SourcesConfig)
    ai: AIConfig = field(default_factory=AIConfig)
    display: DisplayConfig = field(default_factory=DisplayConfig)

    @property
    def cache_path(self) -> Path:
        return Path(self.general.cache_dir).expanduser()

    @property
    def anthropic_api_key(self) -> str:
        return self.ai.anthropic_api_key or os.getenv("ANTHROPIC_API_KEY", "")

    def source_flags(self) -> dict[str, bool]:
        return asdict(self.sources)


def _merge_dataclass(instance: object, data: dict[str, object]) -> object:
    values = asdict(instance)
    values.update({key: value for key, value in data.items() if key in values})
    return instance.__class__(**values)


def _toml_string(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def render_config(config: AppConfig) -> str:
    return f"""[general]
refresh_interval_minutes = {config.general.refresh_interval_minutes}
cache_dir = {_toml_string(config.general.cache_dir)}
max_items_per_source = {config.general.max_items_per_source}
default_time_window = {_toml_string(config.general.default_time_window)}

[sources]
github = {str(config.sources.github).lower()}
arxiv = {str(config.sources.arxiv).lower()}
hn = {str(config.sources.hn).lower()}
reddit = {str(config.sources.reddit).lower()}
blogs = {str(config.sources.blogs).lower()}

[ai]
anthropic_api_key = {_toml_string(config.ai.anthropic_api_key)}
enable_summaries = {str(config.ai.enable_summaries).lower()}
summary_model = {_toml_string(config.ai.summary_model)}

[display]
color_theme = {_toml_string(config.display.color_theme)}
show_sparklines = {str(config.display.show_sparklines).lower()}
table_row_height = {config.display.table_row_height}
date_format = {_toml_string(config.display.date_format)}
"""


def ensure_config_exists(path: Path | None = None) -> Path:
    target = path or CONFIG_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        target.write_text(render_config(AppConfig()), encoding="utf-8")
    return target


def load_config(path: Path | None = None) -> AppConfig:
    target = ensure_config_exists(path)
    try:
        data = tomllib.loads(target.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError:
        broken_path = target.with_suffix(".broken.toml")
        broken_path.write_text(target.read_text(encoding="utf-8"), encoding="utf-8")
        target.write_text(render_config(AppConfig()), encoding="utf-8")
        data = tomllib.loads(target.read_text(encoding="utf-8"))
    defaults = AppConfig()
    return AppConfig(
        general=_merge_dataclass(defaults.general, data.get("general", {})),
        sources=_merge_dataclass(defaults.sources, data.get("sources", {})),
        ai=_merge_dataclass(defaults.ai, data.get("ai", {})),
        display=_merge_dataclass(defaults.display, data.get("display", {})),
    )
