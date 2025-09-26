#!/usr/bin/env python3
import sys
from pathlib import Path
from datetime import datetime
import json
import yaml
import asyncio
from typing import Optional

import typer

app = typer.Typer(
    help="News/RSS pipeline CLI — manage feeds, ingest, fetch, and monitor status.",
    add_completion=False,
    no_args_is_help=True,
)

# --- Paths ---
ROOT = Path(".")
CONFIG_DIR = ROOT / "config"
DATA_DIR = ROOT / "data"
OUTPUT_DIR = ROOT / "output"

CONFIG_DIR.mkdir(exist_ok=True)
DATA_DIR.mkdir(exist_ok=True)
OUTPUT_DIR.mkdir(exist_ok=True)

FEEDS_FILE = CONFIG_DIR / "feeds.yml"
SETTINGS_FILE = CONFIG_DIR / "settings.yml"
ITEMS_FILE = DATA_DIR / "items.jsonl"

# --- Lazy imports ---
ingest_mod = None
fetch_callable = None
is_fetch_async = False

try:
    import ingest as ingest_mod
except Exception as e:
    typer.echo(f"Warning: couldn't import ingest.py ({e})", err=True)

try:
    from fetch import fetch as async_fetch
    fetch_callable = async_fetch
    is_fetch_async = True
except ImportError:
    try:
        from fetch import fetch as sync_fetch  # type: ignore
        fetch_callable = sync_fetch
        is_fetch_async = False
    except Exception as e:
        typer.echo(f"Warning: couldn't import fetch implementation ({e})", err=True)


# --- Helpers ---
def _read_yaml(path: Path) -> dict:
    if not path.exists():
        return {}
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def _write_yaml(path: Path,  dict):
    with open(path, "w", encoding="utf-8") as f:
        yaml.safe_dump(data, f, allow_unicode=True, sort_keys=False) #type: ignore


# --- RSS Subcommands ---
rss_app = typer.Typer(
    help="Manage RSS feed sources: add, remove, or list configured feeds.",
    no_args_is_help=True,
)
app.add_typer(rss_app, name="rss")


@rss_app.command("list")
def rss_list():
    """List all currently configured RSS sources with name and URL."""
    cfg = _read_yaml(FEEDS_FILE)
    sources = cfg.get("sources", [])
    if not sources:
        typer.echo("No RSS sources configured.")
        return
    typer.echo(f"{'Name':40}  URL")
    typer.echo("-" * 100)
    for s in sources:
        name = s.get("name") or s.get("url", "")[:38]
        url = s.get("url", "")
        typer.echo(f"{name[:40]:40}  {url}")


@rss_app.command("add")
def rss_add(
    url: str = typer.Argument(..., help="The RSS feed URL to add."),
    name: Optional[str] = typer.Option(None, "--name", "-n", help="Optional display name for the feed."),
):
    """Add a new RSS feed source by URL. Optionally assign a friendly name."""
    cfg = _read_yaml(FEEDS_FILE)
    cfg.setdefault("sources", [])
    entry = {"url": url}
    if name:
        entry["name"] = name
    cfg["sources"].append(entry)
    _write_yaml(FEEDS_FILE, cfg)
    typer.echo("✅ Added RSS source.")


@rss_app.command("remove")
def rss_remove(
    url: Optional[str] = typer.Option(None, "--url", "-u", help="Feed URL to remove."),
    name: Optional[str] = typer.Option(None, "--name", "-n", help="Feed name to remove."),
):
    """Remove an RSS source by URL or name (at least one must be provided)."""
    if not url and not name:
        typer.echo("❌ Error: You must provide --url or --name to remove a feed.", err=True)
        raise typer.Exit(1)

    cfg = _read_yaml(FEEDS_FILE)
    sources = cfg.get("sources", [])
    before = len(sources)

    filtered = [
        s for s in sources
        if not (
            (url and s.get("url") == url) or
            (name and s.get("name") == name)
        )
    ]

    cfg["sources"] = filtered
    _write_yaml(FEEDS_FILE, cfg)
    removed = before - len(filtered)
    typer.echo(f"🗑️  Removed {removed} source(s).")


# --- Settings Subcommands ---
settings_app = typer.Typer(
    help="View or update application settings stored in settings.yml.",
    no_args_is_help=True,
)
app.add_typer(settings_app, name="settings")


@settings_app.command("show")
def settings_show():
    """Display the current contents of settings.yml."""
    st = _read_yaml(SETTINGS_FILE)
    if not st:
        typer.echo("(empty settings)")
        return
    typer.echo(yaml.safe_dump(st, allow_unicode=True, sort_keys=False))


@settings_app.command("set")
def settings_set(
    key: str = typer.Argument(..., help="Top-level setting key to set (e.g., 'max_workers')."),
    value: str = typer.Argument(..., help="Value to assign (auto-converted to bool/int/float if possible)."),
):
    """Set a top-level configuration key in settings.yml.

    Examples:
        cli.py settings set debug true
        cli.py settings set days_back 7
        cli.py settings set api_key "secret123"
    """
    st = _read_yaml(SETTINGS_FILE)

    # Type coercion
    if value.lower() in ("true", "false"):
        v = value.lower() == "true"
    else:
        try:
            if "." in value and value.replace(".", "").isdigit():
                v = float(value)
            else:
                v = int(value)
        except ValueError:
            v = value

    st[key] = v
    _write_yaml(SETTINGS_FILE, st)
    typer.echo(f"🔧 Set {key} = {v}")


# --- Main Pipeline Commands ---
@app.command()
def ingest(
    days: Optional[int] = typer.Option(
        None,
        "--days",
        "-d",
        help="Number of past days to include from RSS feeds (default: 7 or ingest.Default_Days)."
    ),
):
    """Parse configured RSS feeds and write items to data/items.jsonl."""
    if ingest_mod is None or not hasattr(ingest_mod, "ingest"):
        typer.echo("❌ ingest.py not found or missing 'ingest()' function.", err=True)
        raise typer.Exit(1)
    d = days if days is not None else getattr(ingest_mod, "Default_Days", 7)
    typer.echo(f"📥 Ingesting feeds (last {d} days)...")
    ingest_mod.ingest(days=d)
    typer.echo("✅ Ingest complete.")


@app.command()
def fetch():
    """Download and extract full content for unfetched items in data/items.jsonl."""
    if fetch_callable is None:
        typer.echo("❌ No fetch implementation found (missing fetch.py or 'fetch' function).", err=True)
        raise typer.Exit(1)
    typer.echo("🌐 Fetching content for items...")
    if is_fetch_async:
        asyncio.run(fetch_callable())
    else:
        fetch_callable()
    typer.echo("✅ Fetch complete.")


@app.command()
def all(
    days: Optional[int] = typer.Option(
        None,
        "--days",
        "-d",
        help="Number of past days to include during ingest phase."
    ),
):
    """Run the full pipeline: ingest RSS feeds, then fetch full content."""
    typer.echo("🚀 Running full pipeline...")
    ingest(days=days)
    fetch()
    typer.echo("🎉 Pipeline finished.")


@app.command()
def status():
    """Show summary of current pipeline state: total items, fetched count, last fetch time."""
    total = fetched = 0
    latest = None
    if ITEMS_FILE.exists():
        with open(ITEMS_FILE, "r", encoding="utf-8") as f:
            for line in f:
                try:
                    obj = json.loads(line)
                except Exception:
                    continue
                total += 1
                if obj.get("fetched"):
                    fetched += 1
                    ts = obj.get("fetched_at")
                    if ts:
                        try:
                            dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
                            if latest is None or dt > latest:
                                latest = dt
                        except Exception:
                            pass
    typer.echo(f"📊 Items total: {total}")
    typer.echo(f"✅ Fetched    : {fetched}")
    if latest:
        typer.echo(f"🕒 Last fetched at: {latest.isoformat()}")
    else:
        typer.echo("🕒 Last fetched at: —")


# --- Entry Point ---
if __name__ == "__main__":
    app()