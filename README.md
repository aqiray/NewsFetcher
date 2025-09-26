# NewsFetcher

NewsFetcher is a lightweight Python pipeline that gathers headlines from multiple RSS feeds, keeps their metadata in JSONL format, and downloads cleaned article bodies. Its modular design makes it easy to embed in scripts or automation without extra overhead.

## Quick Start
1. Prepare a virtual environment and install dependencies:
   ```bash
   python -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```
2. Adjust the YAML files:
   - `config/feeds.yml` lists the RSS sources you want to follow.
   - `config/settings.yml` controls parameters such as `timezone`, ingestion horizon (`days`), and concurrency (`sem_limit`).
3. Run the recommended workflow:
   ```bash
   python ingest.py && python fetch.py
   ```
   The first command ingests new RSS items; the second downloads and cleans their full content. When the run finishes, artifacts are written under `data/` and `output/`.

## Output Layout
- `data/items.jsonl`: append-only ledger with item identifiers, source metadata, summaries, and fetch flags.
- `output/<source_slug>/raw/*.html`: raw HTML responses.
- `output/<source_slug>/clean/*.md`: cleaned Markdown content produced via `trafilatura` (falling back to BeautifulSoup).
- `output/<source_slug>/meta/*.json`: per-article metadata such as URLs, timestamps, and content length.

To re-download a source, delete its `output/<source_slug>` directory and rerun the pipeline.

## Optional Interfaces
- `python cli.py ...` exposes the Typer CLI (e.g., `rss list`, `ingest`, `fetch`, `status`).
- `python tui.py` launches the Textual dashboard. These interfaces are optional; the core workflow is fully covered by `python ingest.py && python fetch.py`.

## Legal & Ethical Use
- You are solely responsible for how you employ NewsFetcher and any content you collect. Always review each site’s terms of service, robots directives, and usage policies before ingesting data.
- Comply with all applicable regulations around data collection, copyright, and personal data. Remove any publisher that forbids automated access from `config/feeds.yml`.
- This software is provided “as-is” under the MIT License; compliance, risk evaluation, and distribution of downloaded material rest entirely with you.

## Contributing
Pull requests are welcome—don’t hesitate to open one even for small fixes. Share bug reports, feed suggestions, or workflow improvements. If the project proves useful, consider starring the repository to help others discover it.

## License
NewsFetcher is released under the MIT License. See `LICENSE` for details.

