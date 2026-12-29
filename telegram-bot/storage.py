"""Small SQLite persistence layer for the Telegram bot.

Raw source URLs, cookies, payment card details, and credentials must never be
written here. Download jobs persist only non-sensitive metadata so interrupted
jobs can be reported safely after a restart.
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

SCHEMA_VERSION = 2

_SCHEMA = (
    """CREATE TABLE bot_users (
        telegram_id INTEGER PRIMARY KEY,
        language_code TEXT,
        first_seen_at TEXT NOT NULL,
        last_seen_at TEXT NOT NULL
    )""",
    """CREATE TABLE download_jobs (
        job_id TEXT PRIMARY KEY,
        telegram_id INTEGER NOT NULL REFERENCES bot_users(telegram_id) ON DELETE CASCADE,
        source_host TEXT,
        title TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL CHECK (status IN (
            'created', 'queued', 'downloading', 'uploading', 'completed',
            'failed', 'interrupted', 'cancelled', 'expired'
        )),
        error_code TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )""",
    "CREATE INDEX download_jobs_user_created ON download_jobs(telegram_id, created_at DESC)",
    """CREATE TABLE ads (
        ad_id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        body TEXT NOT NULL,
        button_label TEXT,
        button_url TEXT,
        enabled INTEGER NOT NULL DEFAULT 0 CHECK (enabled IN (0, 1)),
        sort_order INTEGER NOT NULL DEFAULT 0,
        impression_count INTEGER NOT NULL DEFAULT 0,
        click_count INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )""",
    "CREATE INDEX ads_enabled_order ON ads(enabled, sort_order, ad_id)",
    """CREATE TABLE plan_settings (
        setting_key TEXT PRIMARY KEY,
        setting_value TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )""",
    """CREATE TABLE payment_requests (
        order_id TEXT PRIMARY KEY,
        telegram_id INTEGER NOT NULL REFERENCES bot_users(telegram_id) ON DELETE CASCADE,
        amount INTEGER NOT NULL CHECK (amount > 0),
        currency TEXT NOT NULL,
        status TEXT NOT NULL CHECK (status IN (
            'awaiting_receipt', 'pending_review', 'approved', 'rejected', 'expired'
        )),
        receipt_file_id TEXT,
        transaction_reference TEXT,
        reviewed_by INTEGER,
        review_note TEXT,
        created_at TEXT NOT NULL,
        expires_at TEXT NOT NULL,
        submitted_at TEXT,
        reviewed_at TEXT
    )""",
    """CREATE UNIQUE INDEX payment_transaction_reference_unique
       ON payment_requests(transaction_reference)
       WHERE transaction_reference IS NOT NULL""",
    "CREATE INDEX payment_requests_review ON payment_requests(status, created_at)",
    """CREATE TABLE entitlements (
        telegram_id INTEGER PRIMARY KEY REFERENCES bot_users(telegram_id) ON DELETE CASCADE,
        status TEXT NOT NULL CHECK (status IN ('active', 'expired', 'revoked')),
        starts_at TEXT NOT NULL,
        expires_at TEXT NOT NULL,
        source_order_id TEXT REFERENCES payment_requests(order_id),
        updated_at TEXT NOT NULL
    )""",
    """CREATE TABLE creator_audit (
        audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
        creator_id INTEGER NOT NULL,
        action TEXT NOT NULL,
        target_type TEXT NOT NULL,
        target_id TEXT,
        created_at TEXT NOT NULL
    )""",
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Storage:
    """SQLite repository that opens a short-lived connection per operation."""

    def __init__(self, path: str | Path):
        self.path = Path(path).expanduser().resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._migrate()
        try:
            self.path.chmod(0o600)
        except OSError:
            pass

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=30)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 30000")
        connection.execute("PRAGMA synchronous = FULL")
        return connection

    @contextmanager
    def _session(self):
        connection = self._connect()
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _migrate(self) -> None:
        with self._session() as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.execute("PRAGMA synchronous = FULL")
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            if version > SCHEMA_VERSION:
                raise RuntimeError(
                    f"Database schema {version} is newer than supported {SCHEMA_VERSION}"
                )
            if version == 0:
                connection.execute("BEGIN IMMEDIATE")
                try:
                    for statement in _SCHEMA:
                        connection.execute(statement)
                    connection.execute("PRAGMA user_version = 1")
                    connection.commit()
                    version = 1
                except Exception:
                    connection.rollback()
                    raise
            if version == 1 and SCHEMA_VERSION >= 2:
                connection.execute("BEGIN IMMEDIATE")
                try:
                    connection.execute(
                        "ALTER TABLE payment_requests ADD COLUMN duration_days INTEGER NOT NULL DEFAULT 30"
                    )
                    connection.execute("PRAGMA user_version = 2")
                    connection.commit()
                except Exception:
                    connection.rollback()
                    raise

    @property
    def schema_version(self) -> int:
        with self._session() as connection:
            return int(connection.execute("PRAGMA user_version").fetchone()[0])

    def upsert_user(self, telegram_id: int, language_code: str | None) -> None:
        now = _now()
        with self._session() as connection:
            connection.execute(
                """INSERT INTO bot_users (telegram_id, language_code, first_seen_at, last_seen_at)
                   VALUES (?, ?, ?, ?)
                   ON CONFLICT(telegram_id) DO UPDATE SET
                     language_code = excluded.language_code,
                     last_seen_at = excluded.last_seen_at""",
                (telegram_id, language_code, now, now),
            )

    def user_count(self) -> int:
        with self._session() as connection:
            return int(connection.execute("SELECT COUNT(*) FROM bot_users").fetchone()[0])

    def audit_creator_action(
        self, creator_id: int, action: str, target_type: str, target_id: str | None = None
    ) -> None:
        with self._session() as connection:
            connection.execute(
                """INSERT INTO creator_audit
                   (creator_id, action, target_type, target_id, created_at)
                   VALUES (?, ?, ?, ?, ?)""",
                (creator_id, action, target_type, target_id, _now()),
            )

    def user_language(self, telegram_id: int) -> str | None:
        with self._session() as connection:
            row = connection.execute(
                "SELECT language_code FROM bot_users WHERE telegram_id = ?", (telegram_id,)
            ).fetchone()
            return str(row[0]) if row and row[0] else None

    def job_count(self) -> int:
        with self._session() as connection:
            return int(connection.execute("SELECT COUNT(*) FROM download_jobs").fetchone()[0])

    def list_ads(self, limit: int = 10, offset: int = 0) -> list[dict]:
        with self._session() as connection:
            rows = connection.execute(
                "SELECT * FROM ads ORDER BY sort_order, ad_id LIMIT ? OFFSET ?",
                (max(1, min(limit, 20)), max(0, offset)),
            ).fetchall()
            return [dict(row) for row in rows]

    def ad_count(self) -> int:
        with self._session() as connection:
            return int(connection.execute("SELECT COUNT(*) FROM ads").fetchone()[0])

    def get_ad(self, ad_id: int) -> dict | None:
        with self._session() as connection:
            row = connection.execute(
                "SELECT * FROM ads WHERE ad_id = ?", (ad_id,)
            ).fetchone()
            return dict(row) if row else None

    def create_ad(
        self,
        title: str,
        body: str,
        button_label: str | None = None,
        button_url: str | None = None,
    ) -> int:
        now = _now()
        with self._session() as connection:
            next_order = connection.execute(
                "SELECT COALESCE(MAX(sort_order), -1) + 1 FROM ads"
            ).fetchone()[0]
            cursor = connection.execute(
                """INSERT INTO ads
                   (title, body, button_label, button_url, enabled, sort_order, created_at, updated_at)
                   VALUES (?, ?, ?, ?, 0, ?, ?, ?)""",
                (title, body, button_label, button_url, next_order, now, now),
            )
            return int(cursor.lastrowid)

    def update_ad(
        self,
        ad_id: int,
        title: str,
        body: str,
        button_label: str | None,
        button_url: str | None,
    ) -> bool:
        with self._session() as connection:
            cursor = connection.execute(
                """UPDATE ads SET title = ?, body = ?, button_label = ?, button_url = ?, updated_at = ?
                   WHERE ad_id = ?""",
                (title, body, button_label, button_url, _now(), ad_id),
            )
            return cursor.rowcount == 1

    def set_ad_enabled(self, ad_id: int, enabled: bool) -> bool:
        with self._session() as connection:
            cursor = connection.execute(
                "UPDATE ads SET enabled = ?, updated_at = ? WHERE ad_id = ?",
                (int(enabled), _now(), ad_id),
            )
            return cursor.rowcount == 1

    def delete_ad(self, ad_id: int) -> bool:
        with self._session() as connection:
            cursor = connection.execute("DELETE FROM ads WHERE ad_id = ?", (ad_id,))
            return cursor.rowcount == 1

    def move_ad(self, ad_id: int, direction: int) -> bool:
        if direction not in (-1, 1):
            raise ValueError("direction must be -1 or 1")
        with self._session() as connection:
            connection.execute("BEGIN IMMEDIATE")
            ids = [
                row[0]
                for row in connection.execute(
                    "SELECT ad_id FROM ads ORDER BY sort_order, ad_id"
                ).fetchall()
            ]
            if ad_id not in ids:
                return False
            current = ids.index(ad_id)
            target = current + direction
            if target < 0 or target >= len(ids):
                return False
            ids[current], ids[target] = ids[target], ids[current]
            now = _now()
            for order, item_id in enumerate(ids):
                connection.execute(
                    "UPDATE ads SET sort_order = ?, updated_at = ? WHERE ad_id = ?",
                    (order, now, item_id),
                )
            return True

    def next_ad(self) -> dict | None:
        """Select an enabled ad fairly and count its delivery as an impression."""
        with self._session() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                """SELECT * FROM ads WHERE enabled = 1
                   ORDER BY impression_count, sort_order, ad_id LIMIT 1"""
            ).fetchone()
            if not row:
                return None
            connection.execute(
                "UPDATE ads SET impression_count = impression_count + 1, updated_at = ? WHERE ad_id = ?",
                (_now(), row["ad_id"]),
            )
            result = dict(row)
            result["impression_count"] += 1
            return result

    def has_active_entitlement(self, telegram_id: int) -> bool:
        now = _now()
        with self._session() as connection:
            connection.execute(
                """UPDATE entitlements SET status = 'expired', updated_at = ?
                   WHERE telegram_id = ? AND status = 'active' AND expires_at <= ?""",
                (now, telegram_id, now),
            )
            row = connection.execute(
                "SELECT 1 FROM entitlements WHERE telegram_id = ? AND status = 'active' AND expires_at > ?",
                (telegram_id, now),
            ).fetchone()
            return row is not None

    def entitlement_expiry(self, telegram_id: int) -> str | None:
        now = _now()
        with self._session() as connection:
            connection.execute(
                """UPDATE entitlements SET status = 'expired', updated_at = ?
                   WHERE telegram_id = ? AND status = 'active' AND expires_at <= ?""",
                (now, telegram_id, now),
            )
            row = connection.execute(
                "SELECT expires_at FROM entitlements WHERE telegram_id = ? AND status = 'active'",
                (telegram_id,),
            ).fetchone()
            return str(row[0]) if row else None

    def get_plan_setting(self, key: str, default: str | None = None) -> str | None:
        with self._session() as connection:
            row = connection.execute(
                "SELECT setting_value FROM plan_settings WHERE setting_key = ?", (key,)
            ).fetchone()
            return str(row[0]) if row else default

    def set_plan_setting(self, key: str, value: str) -> None:
        with self._session() as connection:
            connection.execute(
                """INSERT INTO plan_settings (setting_key, setting_value, updated_at)
                   VALUES (?, ?, ?)
                   ON CONFLICT(setting_key) DO UPDATE SET
                     setting_value = excluded.setting_value, updated_at = excluded.updated_at""",
                (key, value, _now()),
            )

    def set_plan_default(self, key: str, value: str) -> None:
        with self._session() as connection:
            connection.execute(
                "INSERT OR IGNORE INTO plan_settings (setting_key, setting_value, updated_at) VALUES (?, ?, ?)",
                (key, value, _now()),
            )

    def open_payment_request(self, telegram_id: int) -> dict | None:
        now = _now()
        retention_cutoff = (
            datetime.now(timezone.utc) - timedelta(days=30)
        ).isoformat(timespec="seconds")
        with self._session() as connection:
            connection.execute(
                """UPDATE payment_requests SET status = 'expired', receipt_file_id = NULL
                   WHERE telegram_id = ? AND status = 'awaiting_receipt' AND expires_at <= ?""",
                (telegram_id, now),
            )
            connection.execute(
                """UPDATE payment_requests SET status = 'expired', receipt_file_id = NULL
                   WHERE telegram_id = ? AND status = 'pending_review' AND submitted_at < ?""",
                (telegram_id, retention_cutoff),
            )
            row = connection.execute(
                """SELECT * FROM payment_requests
                   WHERE telegram_id = ? AND status IN ('awaiting_receipt', 'pending_review')
                   ORDER BY created_at DESC LIMIT 1""",
                (telegram_id,),
            ).fetchone()
            return dict(row) if row else None

    def create_payment_request(
        self,
        order_id: str,
        telegram_id: int,
        amount: int,
        currency: str,
        duration_days: int = 30,
        expires_in_hours: int = 24,
    ) -> None:
        if amount <= 0 or expires_in_hours <= 0 or not 1 <= duration_days <= 3650:
            raise ValueError("invalid payment request amount or expiry")
        now_dt = datetime.now(timezone.utc)
        with self._session() as connection:
            connection.execute(
                """INSERT INTO payment_requests
                   (order_id, telegram_id, amount, currency, status, created_at, expires_at, duration_days)
                   VALUES (?, ?, ?, ?, 'awaiting_receipt', ?, ?, ?)""",
                (
                    order_id,
                    telegram_id,
                    amount,
                    currency,
                    now_dt.isoformat(timespec="seconds"),
                    (now_dt + timedelta(hours=expires_in_hours)).isoformat(timespec="seconds"),
                    duration_days,
                ),
            )

    def cancel_payment_request(self, order_id: str, telegram_id: int) -> bool:
        with self._session() as connection:
            cursor = connection.execute(
                """UPDATE payment_requests SET status = 'expired', receipt_file_id = NULL
                   WHERE order_id = ? AND telegram_id = ? AND status = 'awaiting_receipt'""",
                (order_id, telegram_id),
            )
            return cursor.rowcount == 1

    def attach_payment_receipt(self, order_id: str, telegram_id: int, file_id: str) -> bool:
        now = _now()
        with self._session() as connection:
            cursor = connection.execute(
                """UPDATE payment_requests
                   SET receipt_file_id = ?, status = 'pending_review', submitted_at = ?
                   WHERE order_id = ? AND telegram_id = ? AND status = 'awaiting_receipt' AND expires_at > ?""",
                (file_id, now, order_id, telegram_id, now),
            )
            return cursor.rowcount == 1

    def pending_payment_count(self) -> int:
        with self._session() as connection:
            return int(
                connection.execute(
                    "SELECT COUNT(*) FROM payment_requests WHERE status = 'pending_review'"
                ).fetchone()[0]
            )

    def expire_stale_pending_payments(self, retention_days: int = 30) -> int:
        cutoff = (datetime.now(timezone.utc) - timedelta(days=retention_days)).isoformat(
            timespec="seconds"
        )
        with self._session() as connection:
            cursor = connection.execute(
                """UPDATE payment_requests SET status = 'expired', receipt_file_id = NULL
                   WHERE status = 'pending_review' AND submitted_at < ?""",
                (cutoff,),
            )
            return cursor.rowcount

    def list_pending_payments(self, limit: int = 10, offset: int = 0) -> list[dict]:
        with self._session() as connection:
            rows = connection.execute(
                """SELECT * FROM payment_requests WHERE status = 'pending_review'
                   ORDER BY submitted_at, order_id LIMIT ? OFFSET ?""",
                (max(1, min(limit, 20)), max(0, offset)),
            ).fetchall()
            return [dict(row) for row in rows]

    def get_payment_request(self, order_id: str) -> dict | None:
        with self._session() as connection:
            row = connection.execute(
                "SELECT * FROM payment_requests WHERE order_id = ?", (order_id,)
            ).fetchone()
            return dict(row) if row else None

    def review_payment_request(
        self,
        order_id: str,
        reviewer_id: int,
        approve: bool,
        transaction_reference: str | None = None,
    ) -> bool:
        reference = transaction_reference.strip() if transaction_reference else None
        if approve and (not reference or not 3 <= len(reference) <= 100):
            raise ValueError("a valid bank transaction reference is required")
        now_dt = datetime.now(timezone.utc)
        now = now_dt.isoformat(timespec="seconds")
        try:
            with self._session() as connection:
                connection.execute("BEGIN IMMEDIATE")
                payment = connection.execute(
                    "SELECT * FROM payment_requests WHERE order_id = ? AND status = 'pending_review'",
                    (order_id,),
                ).fetchone()
                if not payment:
                    return False
                if approve:
                    connection.execute(
                        """UPDATE payment_requests SET status = 'approved', transaction_reference = ?,
                           reviewed_by = ?, reviewed_at = ?, receipt_file_id = NULL
                           WHERE order_id = ? AND status = 'pending_review'""",
                        (reference, reviewer_id, now, order_id),
                    )
                    prior = connection.execute(
                        "SELECT status, expires_at FROM entitlements WHERE telegram_id = ?",
                        (payment["telegram_id"],),
                    ).fetchone()
                    starts_dt = now_dt
                    if prior and prior["status"] == "active":
                        prior_expiry = datetime.fromisoformat(prior["expires_at"])
                        if prior_expiry > now_dt:
                            starts_dt = prior_expiry
                    starts = starts_dt.isoformat(timespec="seconds")
                    expires = (starts_dt + timedelta(days=payment["duration_days"])).isoformat(
                        timespec="seconds"
                    )
                    connection.execute(
                        """INSERT INTO entitlements
                           (telegram_id, status, starts_at, expires_at, source_order_id, updated_at)
                           VALUES (?, 'active', ?, ?, ?, ?)
                           ON CONFLICT(telegram_id) DO UPDATE SET
                             status = 'active', starts_at = excluded.starts_at,
                             expires_at = excluded.expires_at, source_order_id = excluded.source_order_id,
                             updated_at = excluded.updated_at""",
                        (payment["telegram_id"], starts, expires, order_id, now),
                    )
                    action = "payment_approved"
                else:
                    connection.execute(
                        """UPDATE payment_requests SET status = 'rejected', reviewed_by = ?,
                           reviewed_at = ?, receipt_file_id = NULL WHERE order_id = ?""",
                        (reviewer_id, now, order_id),
                    )
                    action = "payment_rejected"
                connection.execute(
                    """INSERT INTO creator_audit
                       (creator_id, action, target_type, target_id, created_at)
                       VALUES (?, ?, 'payment', ?, ?)""",
                    (reviewer_id, action, order_id, now),
                )
                return True
        except sqlite3.IntegrityError as error:
            if "payment_transaction_reference_unique" in str(error) or "transaction_reference" in str(error):
                raise ValueError("transaction reference has already been used") from None
            raise

    def create_job(
        self,
        job_id: str,
        telegram_id: int,
        source_host: str | None,
        title: str = "",
        status: str = "created",
    ) -> None:
        """Persist job metadata only; intentionally accepts no source URL."""
        now = _now()
        with self._session() as connection:
            connection.execute(
                """INSERT INTO download_jobs
                   (job_id, telegram_id, source_host, title, status, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (job_id, telegram_id, source_host, title[:300], status, now, now),
            )

    def get_job(self, job_id: str) -> dict | None:
        with self._session() as connection:
            row = connection.execute(
                "SELECT * FROM download_jobs WHERE job_id = ?", (job_id,)
            ).fetchone()
            return dict(row) if row else None

    def mark_inflight_interrupted(self) -> int:
        """Mark in-memory choices and transfers interrupted after restart."""
        now = _now()
        with self._session() as connection:
            cursor = connection.execute(
                """UPDATE download_jobs SET status = 'interrupted', updated_at = ?
                   WHERE status IN ('created', 'queued', 'downloading', 'uploading')""",
                (now,),
            )
            return cursor.rowcount

    def prune_terminal_jobs(self, retention_days: int = 90) -> int:
        cutoff = (datetime.now(timezone.utc) - timedelta(days=retention_days)).isoformat(
            timespec="seconds"
        )
        with self._session() as connection:
            cursor = connection.execute(
                """DELETE FROM download_jobs
                   WHERE status IN ('completed', 'failed', 'interrupted', 'cancelled', 'expired')
                     AND updated_at < ?""",
                (cutoff,),
            )
            return cursor.rowcount

    def transition_job(
        self,
        job_id: str,
        expected_statuses: tuple[str, ...],
        new_status: str,
        error_code: str | None = None,
    ) -> bool:
        allowed_transitions = {
            "created": {"queued", "failed", "interrupted", "cancelled", "expired"},
            "queued": {"downloading", "failed", "interrupted", "cancelled"},
            "downloading": {"uploading", "failed", "interrupted", "cancelled"},
            "uploading": {"completed", "failed", "interrupted"},
            "completed": set(),
            "failed": set(),
            "interrupted": set(),
            "cancelled": set(),
            "expired": set(),
        }
        valid_statuses = set(allowed_transitions)
        if new_status not in valid_statuses or not expected_statuses:
            raise ValueError("invalid job transition")
        if any(status not in valid_statuses for status in expected_statuses):
            raise ValueError("invalid expected job status")
        if any(new_status not in allowed_transitions[status] for status in expected_statuses):
            raise ValueError("job transition is not allowed")
        placeholders = ",".join("?" for _ in expected_statuses)
        with self._session() as connection:
            cursor = connection.execute(
                f"""UPDATE download_jobs
                    SET status = ?, error_code = ?, updated_at = ?
                    WHERE job_id = ? AND status IN ({placeholders})""",
                (new_status, error_code, _now(), job_id, *expected_statuses),
            )
            return cursor.rowcount == 1

