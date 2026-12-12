import sqlite3
from pathlib import Path
from typing import Optional

from app.config import settings
from app.models import Edition
from app.pipeline.builder import render_markdown


def _get_db_path() -> Path:
    data_dir = Path(settings.data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir / "editions.db"


def init_db() -> None:
    with sqlite3.connect(_get_db_path()) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS editions (
                edition_id TEXT PRIMARY KEY,
                generated_at TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                markdown_text TEXT NOT NULL
            )
            """
        )


def save_edition(edition: Edition) -> tuple[Path, Path]:
    """Save edition to SQLite and export latest edition.json & edition.md."""
    init_db()
    payload_json = edition.model_dump_json(indent=2)
    markdown_text = render_markdown(edition)

    with sqlite3.connect(_get_db_path()) as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO editions (edition_id, generated_at, payload_json, markdown_text)
            VALUES (?, ?, ?, ?)
            """,
            (
                edition.edition_id,
                edition.generated_at.isoformat(),
                payload_json,
                markdown_text,
            ),
        )

    data_dir = Path(settings.data_dir)
    json_path = data_dir / "edition.json"
    md_path = data_dir / "edition.md"
    json_path.write_text(payload_json, encoding="utf-8")
    md_path.write_text(markdown_text, encoding="utf-8")
    return json_path, md_path


def load_latest_edition() -> Optional[Edition]:
    """Fetch the most recent edition from SQLite."""
    init_db()
    with sqlite3.connect(_get_db_path()) as conn:
        row = conn.execute(
            "SELECT payload_json FROM editions ORDER BY generated_at DESC LIMIT 1"
        ).fetchone()

    if not row:
        return None
    return Edition.model_validate_json(row[0])
