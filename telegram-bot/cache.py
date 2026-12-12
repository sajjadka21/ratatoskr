"""Persistent Telegram message cache."""

from __future__ import annotations

import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path


@contextmanager
def connection(path: Path):
    database = sqlite3.connect(path)
    try:
        yield database
        database.commit()
    finally:
        database.close()


def can_cache_media(chat_id: int | None, cookies_file: str | None) -> bool:
    return chat_id is not None and not cookies_file


class UserStore:
    def __init__(self, path: str) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with connection(self.path) as database:
            database.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    user_id INTEGER PRIMARY KEY,
                    first_seen INTEGER NOT NULL,
                    last_seen INTEGER NOT NULL
                )
                """
            )
            database.execute(
                """
                CREATE TABLE IF NOT EXISTS download_stats (
                    source TEXT PRIMARY KEY,
                    ok INTEGER NOT NULL DEFAULT 0,
                    failed INTEGER NOT NULL DEFAULT 0
                )
                """
            )

    def remember(self, user_id: int, seen_at: int | None = None) -> None:
        seen_at = int(time.time()) if seen_at is None else seen_at
        with connection(self.path) as database:
            database.execute(
                """
                INSERT INTO users(user_id, first_seen, last_seen)
                VALUES (?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET last_seen = excluded.last_seen
                """,
                (user_id, seen_at, seen_at),
            )

    def user_ids(self) -> list[int]:
        with connection(self.path) as database:
            rows = database.execute("SELECT user_id FROM users ORDER BY user_id").fetchall()
        return [row[0] for row in rows]

    def user_counts(self, active_since: int) -> tuple[int, int]:
        """(all users, users seen at or after active_since)."""
        with connection(self.path) as database:
            row = database.execute(
                "SELECT COUNT(*), COUNT(CASE WHEN last_seen >= ? THEN 1 END) FROM users",
                (active_since,),
            ).fetchone()
        return row[0], row[1]

    def record_download(self, source: str, ok: bool) -> None:
        column = "ok" if ok else "failed"
        with connection(self.path) as database:
            database.execute(
                f"""
                INSERT INTO download_stats(source, {column}) VALUES (?, 1)
                ON CONFLICT(source) DO UPDATE SET {column} = {column} + 1
                """,
                (source,),
            )

    def download_stats(self) -> dict[str, tuple[int, int]]:
        """source -> (successful, failed)."""
        with connection(self.path) as database:
            rows = database.execute("SELECT source, ok, failed FROM download_stats ORDER BY source").fetchall()
        return {source: (ok, failed) for source, ok, failed in rows}


class MediaCache:
    def __init__(self, path: str, chat_id: int) -> None:
        self.path = Path(path)
        self.chat_id = chat_id
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with connection(self.path) as database:
            database.execute(
                """
                CREATE TABLE IF NOT EXISTS media_cache (
                    cache_key TEXT PRIMARY KEY,
                    chat_id INTEGER NOT NULL,
                    message_id INTEGER NOT NULL
                )
                """
            )

    def get(self, cache_key: str) -> int | None:
        with connection(self.path) as database:
            row = database.execute(
                "SELECT message_id FROM media_cache WHERE cache_key = ? AND chat_id = ?",
                (cache_key, self.chat_id),
            ).fetchone()
        return row[0] if row else None

    def put(self, cache_key: str, message_id: int) -> None:
        with connection(self.path) as database:
            database.execute(
                """
                INSERT INTO media_cache(cache_key, chat_id, message_id)
                VALUES (?, ?, ?)
                ON CONFLICT(cache_key) DO UPDATE SET
                    chat_id = excluded.chat_id,
                    message_id = excluded.message_id
                """,
                (cache_key, self.chat_id, message_id),
            )

    def delete(self, cache_key: str) -> None:
        with connection(self.path) as database:
            database.execute(
                "DELETE FROM media_cache WHERE cache_key = ? AND chat_id = ?",
                (cache_key, self.chat_id),
            )
