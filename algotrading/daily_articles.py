"""One local collection attempt per calendar day, triggered by a page load."""

import logging
import sqlite3
from contextlib import closing
from datetime import date
from importlib.util import find_spec
from pathlib import Path
from threading import Thread

LOG = logging.getLogger(__name__)


def _collect(research):
    try:
        from tools.article_capture import main

        main(research)
    except Exception:
        LOG.exception("Daily article collection had errors. Check Event studies for feed status.")


def start_once(research: Path) -> bool:
    if not all(find_spec(name) for name in ("requests", "bs4")):
        raise RuntimeError(
            "Daily news collection requires the articles extra. Install .[articles]."
        )
    articles = research / "articles"
    articles.mkdir(parents=True, exist_ok=True)
    day = date.today().isoformat()
    # Commit before any network I/O. A partial feed failure still counts as an attempt.
    with closing(sqlite3.connect(articles / "daily.db")) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS attempts(day TEXT PRIMARY KEY)")
        if not db.execute("INSERT OR IGNORE INTO attempts VALUES (?)", (day,)).rowcount:
            return False
    try:
        Thread(target=_collect, args=(research,), name="daily-articles", daemon=True).start()
    except RuntimeError:
        # No worker was started. A subsequent page load can still start today's run.
        with closing(sqlite3.connect(articles / "daily.db")) as db, db:
            db.execute("DELETE FROM attempts WHERE day=?", (day,))
        raise
    return True
