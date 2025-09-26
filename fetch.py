# fetch_async.py
import asyncio 
import json
from pathlib import Path
from datetime import datetime
import httpx
import trafilatura
from bs4 import BeautifulSoup
from ingest import load_settings

ROOT = Path(".")
DATA_DIR = ROOT / "data"
ITEMS_FILE = DATA_DIR / "items.jsonl"
OUTPUT_DIR = ROOT / "output"
SETTINGS_FILE = ROOT / "config" / "settings.yml"

RAW_NAME = "raw"
CLEAN_NAME = "clean"
META_NAME = "meta"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/129.0 Safari/537.36"
)

settings = load_settings()
SEM_LIMIT = settings.get("sem_limit", 10)

def load_items():
    items = []
    if not ITEMS_FILE.exists():
        print("❌ No items.jsonl found. Run ingest first.")
        return items
    with open(ITEMS_FILE, "r", encoding="utf-8") as f:
        for line in f:
            try:
                items.append(json.loads(line))
            except:
                pass
    return items


def save_meta(path: Path, meta: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")


def extract_text(html: str, url: str) -> str | None:
    try:
        return trafilatura.extract(html, url=url, output_format="markdown")
    except Exception:
        return None


def fallback_extract(html: str) -> str | None:
    try:
        soup = BeautifulSoup(html, "html.parser")
        for tag in soup(["script", "style", "noscript"]):
            tag.decompose()
        text = soup.get_text("\n")
        return "\n".join([line.strip() for line in text.splitlines() if line.strip()])
    except Exception:
        return None


def mark_item_fetched(item_id: str):
    # Simply rewrites the items.jsonl file.
    items = []
    with open(ITEMS_FILE, "r", encoding="utf-8") as f:
        for line in f:
            try:
                obj = json.loads(line)
                if obj.get("id") == item_id:
                    obj["fetched"] = True
                    obj["fetched_at"] = datetime.utcnow().isoformat() + "Z"
                items.append(obj)
            except:
                pass
    with open(ITEMS_FILE, "w", encoding="utf-8") as f:
        for obj in items:
            f.write(json.dumps(obj, ensure_ascii=False) + "\n")


async def fetch_one(item, client, sem: asyncio.Semaphore):
    async with sem:
        if item.get("fetched"):
            return

        source_slug = item.get("source_slug", "no-source")
        out_base = OUTPUT_DIR / source_slug
        raw_dir = out_base / RAW_NAME
        clean_dir = out_base / CLEAN_NAME
        meta_dir = out_base / META_NAME
        raw_dir.mkdir(parents=True, exist_ok=True)
        clean_dir.mkdir(parents=True, exist_ok=True)
        meta_dir.mkdir(parents=True, exist_ok=True)

        article_id = item["id"]
        url = item["link"]

        raw_file = raw_dir / f"{article_id}.html"
        clean_file = clean_dir / f"{article_id}.md"
        meta_file = meta_dir / f"{article_id}.json"

        if clean_file.exists() and meta_file.exists():
            print(f"→ Skipping (exists): {article_id}")
            mark_item_fetched(article_id)
            return

        print(f"→ Fetching {url} ({article_id})")
        try:
            resp = await client.get(url)
            if resp.status_code != 200:
                print(f"⚠️ HTTP {resp.status_code} for {url}")
                return
            html = resp.text
        except Exception as e:
            print(f"⚠️ Download error for {url}: {e}")
            return

        raw_file.write_text(html, encoding="utf-8")

        text = extract_text(html, url)
        if not text or len(text.strip()) < 200:
            print(f"⚠️ trafilatura short/failed, fallback for {url}")
            text = fallback_extract(html)

        meta = {
            "id": article_id,
            "url": url,
            "title": item.get("title"),
            "source": item.get("source"),
            "feed_url": item.get("feed_url"),
            "published": item.get("published"),
            "ingested_at": item.get("ingested_at"),
            "extracted_at": datetime.utcnow().isoformat() + "Z",
            "text_length": len(text) if text else 0
        }

        if text:
            clean_file.write_text(text, encoding="utf-8")
            save_meta(meta_file, meta)
            print(f"✅ Saved: {clean_file} (+ meta)")
            mark_item_fetched(article_id)
        else:
            print(f"❌ Could not extract content for {url}")


async def fetch():
    items = load_items()
    if not items:
        return

    sem = asyncio.Semaphore(SEM_LIMIT)
    headers = {
    "User-Agent": USER_AGENT,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://www.google.com/"
}

    async with httpx.AsyncClient(timeout=15, follow_redirects=True, headers=headers) as client:
        tasks = [fetch_one(item, client, sem) for item in items if not item.get("fetched")]
        await asyncio.gather(*tasks)


if __name__ == "__main__":
    asyncio.run(fetch())
