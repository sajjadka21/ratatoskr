"""Persistent Telegram message cache."""

from __future__ import annotations

import json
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


# Events that are not deliveries: links that could not be read, and errors in the bot itself.
NOT_JOBS = ("probe", "bot")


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
                CREATE TABLE IF NOT EXISTS bot_users (
                    bot_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    PRIMARY KEY (bot_id, user_id)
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
            database.execute(
                """
                CREATE TABLE IF NOT EXISTS user_prefs (
                    user_id INTEGER PRIMARY KEY,
                    default_format TEXT NOT NULL
                )
                """
            )
            database.execute(
                "CREATE TABLE IF NOT EXISTS user_languages (user_id INTEGER PRIMARY KEY, language TEXT NOT NULL)"
            )
            # A file_id only works for the bot that received it, so every bot has its own rows.
            database.execute(
                """
                CREATE TABLE IF NOT EXISTS bot_file_links (
                    bot_id INTEGER NOT NULL,
                    file_unique_id TEXT NOT NULL,
                    chat_id INTEGER NOT NULL,
                    message_id INTEGER NOT NULL,
                    file_id TEXT NOT NULL,
                    file_name TEXT NOT NULL,
                    url TEXT NOT NULL,
                    expires_at INTEGER NOT NULL,
                    PRIMARY KEY (bot_id, file_unique_id)
                )
                """
            )
            database.execute(
                "CREATE TABLE IF NOT EXISTS broadcasts (id INTEGER PRIMARY KEY, created_at INTEGER NOT NULL)"
            )
            database.execute(
                """
                CREATE TABLE IF NOT EXISTS broadcast_messages (
                    broadcast_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    message_id INTEGER NOT NULL
                )
                """
            )
            # The rest feeds the admin TUI (dashboard.py). No links or titles are stored.
            # shortcut: events are kept forever (about 100 bytes each); prune old ones if the file gets too big
            database.execute(
                """
                CREATE TABLE IF NOT EXISTS events (
                    ts INTEGER NOT NULL,
                    user_id INTEGER,
                    source TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    error TEXT,
                    cached INTEGER NOT NULL,
                    bytes INTEGER NOT NULL,
                    transfer_seconds REAL NOT NULL,
                    wait_seconds REAL NOT NULL,
                    seconds REAL NOT NULL
                )
                """
            )
            database.execute("CREATE INDEX IF NOT EXISTS events_ts ON events(ts)")
            database.execute(
                "CREATE TABLE IF NOT EXISTS user_days (day INTEGER NOT NULL, user_id INTEGER NOT NULL, "
                "PRIMARY KEY (day, user_id)) WITHOUT ROWID"
            )
            database.execute(
                """
                CREATE TABLE IF NOT EXISTS bot_status (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    first_seen INTEGER NOT NULL,
                    started_at INTEGER NOT NULL,
                    seen_at INTEGER NOT NULL,
                    status TEXT NOT NULL
                )
                """
            )
            database.execute(
                "CREATE TABLE IF NOT EXISTS downtimes (kind TEXT NOT NULL, started_at INTEGER NOT NULL, ended_at INTEGER)"
            )
            database.execute(
                "CREATE TABLE IF NOT EXISTS commands "
                "(id INTEGER PRIMARY KEY AUTOINCREMENT, action TEXT NOT NULL, value TEXT NOT NULL, result TEXT)"
            )

    def adopt_legacy_data(self, bot_id: int) -> None:
        """Give users and file links saved before there were several bots to `bot_id`."""
        with connection(self.path) as database:
            database.execute(
                """
                INSERT INTO bot_users(bot_id, user_id)
                SELECT ?, user_id FROM users WHERE user_id NOT IN (SELECT user_id FROM bot_users)
                """,
                (bot_id,),
            )
            if database.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'file_links'").fetchone():
                database.execute(
                    """
                    INSERT OR IGNORE INTO bot_file_links
                    SELECT ?, file_unique_id, chat_id, message_id, file_id, file_name, url, expires_at FROM file_links
                    """,
                    (bot_id,),
                )
                database.execute("DROP TABLE file_links")

    def remember(self, bot_id: int, user_id: int, seen_at: int | None = None) -> None:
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
            database.execute("INSERT OR IGNORE INTO bot_users(bot_id, user_id) VALUES (?, ?)", (bot_id, user_id))
            database.execute("INSERT OR IGNORE INTO user_days(day, user_id) VALUES (?, ?)", (seen_at // 86400, user_id))

    def user_ids(self, bot_id: int) -> list[int]:
        """Users of one bot; Telegram does not let the other bots write to them."""
        with connection(self.path) as database:
            rows = database.execute(
                "SELECT user_id FROM bot_users WHERE bot_id = ? ORDER BY user_id", (bot_id,)
            ).fetchall()
        return [row[0] for row in rows]

    def user_counts(self, active_since: int) -> tuple[int, int]:
        """(all users, users seen at or after active_since), over all bots."""
        with connection(self.path) as database:
            row = database.execute(
                "SELECT COUNT(*), COUNT(CASE WHEN last_seen >= ? THEN 1 END) FROM users",
                (active_since,),
            ).fetchone()
        return row[0], row[1]

    def default_format(self, user_id: int) -> str | None:
        with connection(self.path) as database:
            row = database.execute(
                "SELECT default_format FROM user_prefs WHERE user_id = ?", (user_id,)
            ).fetchone()
        return row[0] if row else None

    def set_default_format(self, user_id: int, value: str | None) -> None:
        """None forgets the default, so the bot asks again."""
        with connection(self.path) as database:
            if value is None:
                database.execute("DELETE FROM user_prefs WHERE user_id = ?", (user_id,))
            else:
                database.execute(
                    """
                    INSERT INTO user_prefs(user_id, default_format) VALUES (?, ?)
                    ON CONFLICT(user_id) DO UPDATE SET default_format = excluded.default_format
                    """,
                    (user_id, value),
                )

    def language(self, user_id: int) -> str | None:
        """The language picked with /language, or None."""
        with connection(self.path) as database:
            row = database.execute("SELECT language FROM user_languages WHERE user_id = ?", (user_id,)).fetchone()
        return row[0] if row else None

    def set_language(self, user_id: int, value: str) -> None:
        with connection(self.path) as database:
            database.execute("INSERT OR REPLACE INTO user_languages VALUES (?, ?)", (user_id, value))

    def record_event(
        self, source: str, kind: str, error: str | None = None, user_id: int | None = None, cached: bool = False,
        size: int = 0, transfer: float = 0, waited: float = 0, seconds: float = 0,
    ) -> None:
        """A finished delivery, or a failure (`error`) of any kind. `size` bytes were fetched in
        `transfer` seconds; `seconds` is the whole delivery, `waited` its time in the queue."""
        column = "failed" if error else "ok"
        with connection(self.path) as database:
            if kind not in NOT_JOBS:
                database.execute(
                    f"""
                    INSERT INTO download_stats(source, {column}) VALUES (?, 1)
                    ON CONFLICT(source) DO UPDATE SET {column} = {column} + 1
                    """,
                    (source,),
                )
            database.execute(
                "INSERT INTO events VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (int(time.time()), user_id, source, kind, error, cached, size, transfer, waited, seconds),
            )

    def download_stats(self) -> dict[str, tuple[int, int]]:
        """source -> (successful, failed)."""
        with connection(self.path) as database:
            rows = database.execute("SELECT source, ok, failed FROM download_stats ORDER BY source").fetchall()
        return {source: (ok, failed) for source, ok, failed in rows}

    def mark_started(self, status: dict) -> None:
        """The bot is up: save the time since its last sign of life as a downtime, and
        drop commands meant for the previous run."""
        now = int(time.time())
        with connection(self.path) as database:
            row = database.execute("SELECT seen_at FROM bot_status").fetchone()
            if row:
                database.execute("UPDATE downtimes SET ended_at = ? WHERE ended_at IS NULL", row)
                database.execute("INSERT INTO downtimes VALUES ('bot offline', ?, ?)", (row[0], now))
            database.execute(
                """
                INSERT INTO bot_status VALUES (1, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    started_at = excluded.started_at, seen_at = excluded.seen_at, status = excluded.status
                """,
                (now, now, now, json.dumps(status)),
            )
            database.execute("DELETE FROM commands")

    def beat(self, status: dict) -> None:
        with connection(self.path) as database:
            database.execute("UPDATE bot_status SET seen_at = ?, status = ?", (int(time.time()), json.dumps(status)))

    def telegram_reachable(self, reachable: bool) -> None:
        """Open a downtime at the first failed check, close it at the next good one."""
        now = int(time.time())
        with connection(self.path) as database:
            is_down = database.execute("SELECT 1 FROM downtimes WHERE ended_at IS NULL").fetchone()
            if reachable and is_down:
                database.execute("UPDATE downtimes SET ended_at = ? WHERE ended_at IS NULL", (now,))
            elif not reachable and not is_down:
                database.execute("INSERT INTO downtimes VALUES ('Telegram unreachable', ?, NULL)", (now,))

    def send_command(self, action: str, value: str = "") -> int:
        with connection(self.path) as database:
            return database.execute("INSERT INTO commands(action, value) VALUES (?, ?)", (action, value)).lastrowid

    def take_commands(self) -> list[tuple[int, str, str]]:
        """New (id, action, value) rows. They are marked as taken first, so a crash never repeats one."""
        with connection(self.path) as database:
            rows = database.execute("SELECT id, action, value FROM commands WHERE result IS NULL ORDER BY id").fetchall()
            if rows:
                database.execute("UPDATE commands SET result = '' WHERE id <= ? AND result IS NULL", (rows[-1][0],))
        return rows

    def finish_command(self, command_id: int, result: str) -> None:
        with connection(self.path) as database:
            database.execute("UPDATE commands SET result = ? WHERE id = ?", (result, command_id))

    def command_result(self, command_id: int) -> str:
        """The bot's answer, or '' while there is none."""
        with connection(self.path) as database:
            row = database.execute("SELECT result FROM commands WHERE id = ?", (command_id,)).fetchone()
        return (row and row[0]) or ""

    def file_link(self, bot_id: int, file_unique_id: str) -> dict | None:
        """A file's cache-group copy and its latest download link, which may have expired."""
        with connection(self.path) as database:
            database.row_factory = sqlite3.Row
            row = database.execute(
                "SELECT * FROM bot_file_links WHERE bot_id = ? AND file_unique_id = ?", (bot_id, file_unique_id)
            ).fetchone()
        return dict(row) if row else None

    def put_file_link(
        self, bot_id: int, file_unique_id: str, chat_id: int, message_id: int, file_id: str, file_name: str,
        url: str, expires_at: int,
    ) -> None:
        with connection(self.path) as database:
            database.execute(
                "INSERT OR REPLACE INTO bot_file_links VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (bot_id, file_unique_id, chat_id, message_id, file_id, file_name, url, expires_at),
            )

    def new_broadcast(self) -> int:
        with connection(self.path) as database:
            return database.execute("INSERT INTO broadcasts(created_at) VALUES (?)", (int(time.time()),)).lastrowid

    def add_broadcast_message(self, broadcast_id: int, user_id: int, message_id: int) -> None:
        with connection(self.path) as database:
            database.execute(
                "INSERT INTO broadcast_messages(broadcast_id, user_id, message_id) VALUES (?, ?, ?)",
                (broadcast_id, user_id, message_id),
            )

    def broadcast_messages(self, broadcast_id: int) -> list[tuple[int, int]]:
        """(user_id, message_id) for every copy of a broadcast that was delivered."""
        with connection(self.path) as database:
            rows = database.execute(
                "SELECT user_id, message_id FROM broadcast_messages WHERE broadcast_id = ?", (broadcast_id,)
            ).fetchall()
        return [tuple(row) for row in rows]

    def forget_broadcast_messages(self, broadcast_id: int) -> None:
        with connection(self.path) as database:
            database.execute("DELETE FROM broadcast_messages WHERE broadcast_id = ?", (broadcast_id,))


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
