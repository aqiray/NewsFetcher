# ingest.py
import feedparser
import json
import hashlib
from datetime import datetime, timedelta
from pathlib import Path
import yaml
import re
try:
    from zoneinfo import ZoneInfo
except ImportError:
    from backports.zoneinfo import ZoneInfo # type: ignore

ROOT = Path(".")
DATA_DIR = ROOT / "data"
ITEMS_FILE = DATA_DIR / "items.jsonl"
CONFIG_FILE = ROOT / "config" / "feeds.yml"
SETTINGS_FILE = ROOT / "config" / "settings.yml"

DATA_DIR.mkdir(exist_ok=True)

def load_config():
    with open(CONFIG_FILE, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)

def load_settings():
    with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)

def slugify(text: str) -> str:
    text = text.lower()
    text = re.sub(r"[^\w\s-]", "", text)
    text = re.sub(r"\s+", "-", text.strip())
    return text[:64]

def normalize_id(url: str) -> str:
    return hashlib.sha1(url.encode("utf-8")).hexdigest()[:16]

def read_seen_ids():
    s = set()
    if ITEMS_FILE.exists():
        with open(ITEMS_FILE, "r", encoding="utf-8") as f:
            for line in f:
                try:
                    s.add(json.loads(line)["id"])
                except Exception:
                    pass
    return s

settings = load_settings()
Default_Days = settings.get("days", 7)

def ingest(days:Default_Days): # type: ignore
    config = load_config()
    settings = load_settings()
    tz_name = settings.get("timezone", "UTC")
    try:
        tz_info = ZoneInfo(tz_name)
    except Exception:
        print(f"⚠️ Invalid timezone '{tz_name}', falling back to UTC")
        tz_info = ZoneInfo("UTC")

    cutoff = datetime.now(tz_info) - timedelta(days=days)
    seen_ids = read_seen_ids()
    new_items = []

    for src in config.get("sources", []):
        url = src["url"]
        name = src.get("name")
        print(f"→ Fetching RSS: {url}")
        feed = feedparser.parse(url)
        feed_title = feed.feed.get("title") if hasattr(feed, "feed") else None
        source_name = name or feed_title or url
        source_slug = slugify(source_name)

        for entry in getattr(feed, "entries", []):
            # published handling
            if getattr(entry, "published_parsed", None):
                parsed = entry.published_parsed
                dt = datetime(*parsed[:6], tzinfo=tz_info)
            elif getattr(entry, "updated_parsed", None):
                parsed = entry.updated_parsed
                dt = datetime(*parsed[:6], tzinfo=tz_info)
            else:
                dt = datetime.now(tz_info)

            if dt < cutoff:
                continue

            link = getattr(entry, "link", None) or getattr(entry, "id", None) or ""
            item_id = normalize_id(str(link) + (getattr(entry, "title", "") or ""))

            if item_id in seen_ids:
                continue

            item = {
                "id": item_id,
                "title": getattr(entry, "title", ""),
                "link": link,
                "published": dt.isoformat(),
                "source": source_name,
                "source_slug": source_slug,
                "feed_url": url,
                "summary": getattr(entry, "summary", "") or getattr(entry, "description", ""),
                "ingested_at": datetime.now(tz_info).isoformat(),
                "fetched": False
            }
            new_items.append(item)

    # append to items file
    appended = 0
    with open(ITEMS_FILE, "a", encoding="utf-8") as f:
        for it in new_items:
            f.write(json.dumps(it, ensure_ascii=False) + "\n")
            appended += 1

    print(f"✅ Ingest complete. {len(new_items)} new items appended.")

if __name__ == "__main__":
    
    ingest(days=Default_Days)
