"""SQLite 持久化：观测会话与采样点。"""
import sqlite3
from datetime import datetime
from pathlib import Path

from . import config

_SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    bvid TEXT NOT NULL,
    aid INTEGER,
    cid INTEGER,
    title TEXT,
    owner TEXT,
    interval_seconds REAL NOT NULL,
    started_at TEXT NOT NULL,
    stopped_at TEXT,
    status TEXT NOT NULL DEFAULT 'running',
    last_error TEXT
);
CREATE TABLE IF NOT EXISTS samples (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    ts TEXT NOT NULL,
    view INTEGER,
    like_count INTEGER,
    favorite INTEGER,
    coin INTEGER,
    danmaku INTEGER,
    share INTEGER,
    reply INTEGER,
    online INTEGER
);
CREATE INDEX IF NOT EXISTS idx_samples_session ON samples(session_id, ts);
"""


def now_iso() -> str:
    """本地现实时间，ISO 8601（秒级精度）。"""
    return datetime.now().isoformat(timespec="seconds")


class DB:
    def __init__(self, path: Path | str | None = None):
        self.path = Path(path) if path else config.DB_PATH
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.executescript(_SCHEMA)
        self.conn.commit()

    def _dict(self, row):
        return dict(row) if row is not None else None

    # ---- sessions ----
    def create_session(self, bvid, interval_seconds, aid=None, cid=None, title=None, owner=None):
        cur = self.conn.execute(
            "INSERT INTO sessions (bvid, aid, cid, title, owner, interval_seconds, started_at, status) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (bvid, aid, cid, title, owner, interval_seconds, now_iso(), "running"),
        )
        self.conn.commit()
        return cur.lastrowid

    def get_session(self, session_id):
        row = self.conn.execute("SELECT * FROM sessions WHERE id=?", (session_id,)).fetchone()
        return self._dict(row)

    def update_session_video(self, session_id, aid, cid, title, owner):
        self.conn.execute(
            "UPDATE sessions SET aid=?, cid=?, title=?, owner=? WHERE id=?",
            (aid, cid, title, owner, session_id),
        )
        self.conn.commit()

    def set_status(self, session_id, status, last_error=None):
        self.conn.execute(
            "UPDATE sessions SET status=?, last_error=?, "
            "stopped_at=CASE WHEN ? IN ('stopped','error') AND stopped_at IS NULL THEN ? ELSE stopped_at END "
            "WHERE id=?",
            (status, last_error, status, now_iso(), session_id),
        )
        self.conn.commit()

    def list_sessions(self):
        rows = self.conn.execute(
            "SELECT s.*, "
            "(SELECT COUNT(*) FROM samples x WHERE x.session_id = s.id) AS sample_count, "
            "(SELECT MAX(ts) FROM samples x WHERE x.session_id = s.id) AS last_ts "
            "FROM sessions s ORDER BY s.id DESC"
        ).fetchall()
        return [dict(r) for r in rows]

    def delete_session(self, session_id):
        self.conn.execute("DELETE FROM sessions WHERE id=?", (session_id,))
        self.conn.commit()

    # ---- samples ----
    def insert_sample(self, session_id, ts, stats):
        self.conn.execute(
            "INSERT INTO samples (session_id, ts, view, like_count, favorite, coin, danmaku, share, reply, online) "
            "VALUES (?,?,?,?,?,?,?,?,?,?)",
            (
                session_id, ts,
                stats.get("view"), stats.get("like"), stats.get("favorite"), stats.get("coin"),
                stats.get("danmaku"), stats.get("share"), stats.get("reply"), stats.get("online"),
            ),
        )
        self.conn.commit()

    def list_samples(self, session_id):
        rows = self.conn.execute(
            "SELECT * FROM samples WHERE session_id=? ORDER BY ts", (session_id,)
        ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["like"] = d.pop("like_count")
            out.append(d)
        return out

    def close(self):
        self.conn.close()