#!/usr/bin/env python3
import asyncio
import json
from pathlib import Path
from textual.app import App, ComposeResult
from textual.widgets import Header, Footer, Button, DataTable, RichLog
from textual.containers import Horizontal, Vertical
from textual.scrollbar import ScrollBar

ITEMS_FILE = Path("data/items.jsonl")


class NewsDashboard(App):
    CSS_PATH = "ui.css"
    BINDINGS = [
        ("q", "quit", "Quit"),
        ("r", "refresh_status", "Refresh Status"),
    ]

    def __init__(self):
        super().__init__()
        self.log_text = ""

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with Horizontal():
            with Vertical(id="menu"):
                yield Button("Ingest", id="ingest", variant="primary")
                yield Button("Fetch", id="fetch", variant="primary")
                yield Button("Run All", id="all", variant="success")
                yield Button("List RSS", id="rss_list", variant="default")
                yield Button("Show Settings", id="settings_show", variant="default")
                yield Button("Refresh Status", id="status", variant="default")
            with Vertical(id="output"):
                # RichLog already includes scroll capability
                yield RichLog(
                    id="log",
                    highlight=True,
                    markup=True,
                    auto_scroll=True,
                    wrap=True,
                    # show_line_numbers=False,  # Not available in older Textual releases
                )
                yield DataTable(id="table", show_cursor=False)
        yield Footer()

    def append_log(self, text: str):
        """Append text to the log panel."""
        log_widget = self.query_one("#log", RichLog)
        log_widget.write(text)

    async def run_command(self, cmd: list[str]):
        """Run a CLI command and stream its output to the log panel."""
        log_widget = self.query_one("#log", RichLog)
        log_widget.clear()
        log_widget.write(f"[bold green]→ Running: {' '.join(cmd)}[/]\n")

        try:
            process = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
            )

            async for line in process.stdout:
                decoded = line.decode("utf-8", errors="replace").rstrip()
                if decoded:
                    log_widget.write(decoded)

            await process.wait()
            log_widget.write(f"\n[bold cyan]✅ Command finished (exit code: {process.returncode})[/]\n")
        except Exception as e:
            log_widget.write(f"[bold red]❌ Failed to run command: {e}[/]\n")

    def load_status(self):
        """Read items.jsonl and populate the table."""
        table = self.query_one("#table", DataTable)
        table.clear(columns=True)
        table.add_columns("ID", "Title", "Fetched", "URL")
        table.cursor_type = "row"

        if not ITEMS_FILE.exists():
            table.add_row("—", "No data (items.jsonl not found)", "—", "—")
            return

        count = 0
        with open(ITEMS_FILE, "r", encoding="utf-8") as f:
            for line in f:
                if count >= 100:  # Limit row count for performance
                    break
                try:
                    obj = json.loads(line)
                    item_id = str(obj.get("id", ""))[:8]
                    title = (obj.get("title") or "Untitled")[:50]
                    fetched = "✅" if obj.get("fetched") else "❌"
                    url = (obj.get("url") or "")[:40]
                    table.add_row(item_id, title, fetched, url)
                    count += 1
                except Exception:
                    continue

        if count == 0:
            table.add_row("—", "No valid items in file", "—", "—")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        btn_id = event.button.id
        cmd_map = {
            "ingest": ["python", "cli.py", "ingest"],
            "fetch": ["python", "cli.py", "fetch"],
            "all": ["python", "cli.py", "all"],
            "rss_list": ["python", "cli.py", "rss", "list"],
            "settings_show": ["python", "cli.py", "settings", "show"],
        }

        if btn_id == "status":
            self.load_status()
        elif btn_id in cmd_map:
            asyncio.create_task(self.run_command(cmd_map[btn_id]))

    def action_refresh_status(self):
        """Refresh status data when the 'r' key is pressed."""
        self.load_status()


if __name__ == "__main__":
    NewsDashboard().run()
