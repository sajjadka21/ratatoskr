import os
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from storage import SCHEMA_VERSION, Storage  # noqa: E402


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "bot.sqlite3"
        self.storage = Storage(self.db_path)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_initial_migration_creates_expected_tables(self):
        self.assertEqual(self.storage.schema_version, SCHEMA_VERSION)
        with sqlite3.connect(self.db_path) as connection:
            tables = {
                row[0]
                for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                )
            }
        self.assertTrue(
            {
                "bot_users",
                "download_jobs",
                "ads",
                "plan_settings",
                "payment_requests",
                "entitlements",
                "creator_audit",
            }.issubset(tables)
        )

    def test_schema_upgrade_adds_per_order_plan_duration(self):
        legacy_path = Path(self.temp_dir.name) / "legacy.sqlite3"
        with sqlite3.connect(legacy_path) as connection:
            connection.execute("CREATE TABLE payment_requests (order_id TEXT PRIMARY KEY)")
            connection.execute("PRAGMA user_version = 1")
        upgraded = Storage(legacy_path)
        self.assertEqual(upgraded.schema_version, 2)
        with sqlite3.connect(legacy_path) as connection:
            columns = {
                row[1]
                for row in connection.execute("PRAGMA table_info(payment_requests)")
            }
        self.assertIn("duration_days", columns)

    def test_user_records_survive_reopen_and_are_upserted(self):
        self.storage.upsert_user(12345, "fa")
        self.storage = Storage(self.db_path)
        self.storage.upsert_user(12345, "en")
        self.assertEqual(self.storage.user_count(), 1)
        with sqlite3.connect(self.db_path) as connection:
            row = connection.execute(
                "SELECT language_code, first_seen_at, last_seen_at FROM bot_users WHERE telegram_id = ?",
                (12345,),
            ).fetchone()
        self.assertEqual(row[0], "en")
        self.assertLessEqual(row[1], row[2])

    def test_jobs_persist_only_safe_metadata(self):
        self.storage.upsert_user(12345, "fa")
        self.storage.create_job("job-1", 12345, "video.example", "Sample video")
        job = self.storage.get_job("job-1")
        self.assertEqual(job["source_host"], "video.example")
        self.assertEqual(job["status"], "created")
        self.assertNotIn("url", job)
        self.assertNotIn("source_url", job)

    def test_invalid_job_status_is_rejected(self):
        self.storage.upsert_user(12345, "fa")
        with self.assertRaises(sqlite3.IntegrityError):
            self.storage.create_job("job-1", 12345, "video.example", status="unknown")

    def test_foreign_key_prevents_orphan_jobs(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.storage.create_job("job-1", 99999, "video.example")

    def test_restart_marks_inflight_jobs_interrupted(self):
        self.storage.upsert_user(12345, "fa")
        self.storage.create_job("job-1", 12345, "video.example", status="downloading")
        self.storage.create_job("job-2", 12345, "video.example", status="created")
        self.storage.create_job("job-3", 12345, "video.example", status="queued")
        self.storage.create_job("job-4", 12345, "video.example", status="uploading")
        self.assertEqual(self.storage.mark_inflight_interrupted(), 4)
        self.assertEqual(self.storage.get_job("job-1")["status"], "interrupted")
        self.assertEqual(self.storage.get_job("job-2")["status"], "interrupted")
        self.assertEqual(self.storage.get_job("job-3")["status"], "interrupted")
        self.assertEqual(self.storage.get_job("job-4")["status"], "interrupted")

    def test_job_claim_and_transition_are_atomic_and_replay_safe(self):
        self.storage.upsert_user(12345, "fa")
        self.storage.create_job("job-1", 12345, "video.example")
        self.assertTrue(self.storage.transition_job("job-1", ("created",), "queued"))
        self.assertFalse(self.storage.transition_job("job-1", ("created",), "queued"))
        self.assertTrue(
            self.storage.transition_job("job-1", ("queued",), "downloading")
        )
        self.assertTrue(
            self.storage.transition_job("job-1", ("downloading",), "uploading")
        )
        self.assertTrue(
            self.storage.transition_job("job-1", ("uploading",), "completed")
        )
        self.assertFalse(
            self.storage.transition_job("job-1", ("uploading",), "completed")
        )
        self.assertEqual(self.storage.get_job("job-1")["status"], "completed")
        with self.assertRaises(ValueError):
            self.storage.transition_job("job-1", ("completed",), "downloading")

    def test_transaction_reference_cannot_be_reused(self):
        self.storage.upsert_user(12345, "fa")
        self.storage.upsert_user(54321, "en")
        payment = (
            "order-1",
            12345,
            1000,
            "IRR",
            "pending_review",
            "telegram-file-id-1",
            "bank-ref-unique",
            "2026-10-19T00:00:00+00:00",
            "2026-10-20T00:00:00+00:00",
            "2026-10-19T00:01:00+00:00",
        )
        with sqlite3.connect(self.db_path) as connection:
            insert = """INSERT INTO payment_requests
                (order_id, telegram_id, amount, currency, status, receipt_file_id,
                 transaction_reference, created_at, expires_at, submitted_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"""
            connection.execute(insert, payment)
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute(insert, ("order-2", 54321, *payment[2:]))

    def test_ads_support_empty_inventory_crud_and_arbitrary_count(self):
        self.assertEqual(self.storage.list_ads(), [])
        self.assertIsNone(self.storage.next_ad())
        first = self.storage.create_ad("First", "First body")
        second = self.storage.create_ad("Second", "Second body", "Visit", "https://example.com")
        third = self.storage.create_ad("Third", "Third body")
        self.assertEqual([ad["ad_id"] for ad in self.storage.list_ads()], [first, second, third])

        self.assertTrue(self.storage.move_ad(third, -1))
        self.assertEqual([ad["ad_id"] for ad in self.storage.list_ads()], [first, third, second])
        self.assertTrue(self.storage.update_ad(second, "Changed", "Updated", None, None))
        self.assertEqual(self.storage.get_ad(second)["title"], "Changed")
        self.assertTrue(self.storage.delete_ad(third))
        self.assertFalse(self.storage.delete_ad(third))

    def test_ads_rotate_fairly_and_only_when_enabled(self):
        first = self.storage.create_ad("First", "Body")
        second = self.storage.create_ad("Second", "Body")
        self.assertTrue(self.storage.set_ad_enabled(first, True))
        self.assertTrue(self.storage.set_ad_enabled(second, True))
        self.assertEqual(self.storage.next_ad()["ad_id"], first)
        self.assertEqual(self.storage.next_ad()["ad_id"], second)
        self.assertEqual(self.storage.next_ad()["ad_id"], first)
        self.assertTrue(self.storage.set_ad_enabled(first, False))
        self.assertEqual(self.storage.next_ad()["ad_id"], second)

    def test_rejected_payment_never_grants_ad_free_entitlement(self):
        self.storage.upsert_user(12345, "fa")
        self.storage.create_payment_request("order-rejected", 12345, 50000, "تومان")
        self.assertTrue(
            self.storage.attach_payment_receipt("order-rejected", 12345, "receipt")
        )
        self.assertTrue(
            self.storage.review_payment_request("order-rejected", 900, False)
        )
        payment = self.storage.get_payment_request("order-rejected")
        self.assertEqual(payment["status"], "rejected")
        self.assertIsNone(payment["receipt_file_id"])
        self.assertFalse(self.storage.has_active_entitlement(12345))

    def test_stale_payment_review_expires_and_clears_receipt_reference(self):
        self.storage.upsert_user(12345, "fa")
        self.storage.create_payment_request("order-stale", 12345, 50000, "تومان")
        self.assertTrue(
            self.storage.attach_payment_receipt("order-stale", 12345, "receipt")
        )
        submitted_at = (datetime.now(timezone.utc) - timedelta(days=31)).isoformat(
            timespec="seconds"
        )
        with sqlite3.connect(self.db_path) as connection:
            connection.execute(
                "UPDATE payment_requests SET submitted_at = ? WHERE order_id = ?",
                (submitted_at, "order-stale"),
            )
        self.assertEqual(self.storage.expire_stale_pending_payments(), 1)
        payment = self.storage.get_payment_request("order-stale")
        self.assertEqual(payment["status"], "expired")
        self.assertIsNone(payment["receipt_file_id"])
        self.assertEqual(self.storage.pending_payment_count(), 0)

    def test_only_unexpired_entitlements_are_active(self):
        self.storage.upsert_user(12345, "fa")
        self.assertFalse(self.storage.has_active_entitlement(12345))
        with sqlite3.connect(self.db_path) as connection:
            connection.execute(
                """INSERT INTO entitlements
                   (telegram_id, status, starts_at, expires_at, updated_at)
                   VALUES (?, 'active', ?, ?, ?)""",
                (
                    12345,
                    "2026-01-01T00:00:00+00:00",
                    "2099-01-01T00:00:00+00:00",
                    "2026-01-01T00:00:00+00:00",
                ),
            )
        self.assertTrue(self.storage.has_active_entitlement(12345))

    def test_payment_requires_receipt_and_approval_activates_a_unique_plan(self):
        self.storage.upsert_user(12345, "fa")
        self.storage.upsert_user(54321, "en")
        self.storage.create_payment_request(
            "order-1", 12345, 50000, "تومان", duration_days=7
        )
        self.assertEqual(
            self.storage.open_payment_request(12345)["status"], "awaiting_receipt"
        )
        self.assertFalse(
            self.storage.review_payment_request("order-1", 900, True, "ref-1")
        )
        self.assertFalse(self.storage.attach_payment_receipt("order-1", 54321, "receipt"))
        self.assertTrue(self.storage.attach_payment_receipt("order-1", 12345, "receipt"))
        self.assertEqual(
            self.storage.open_payment_request(12345)["status"], "pending_review"
        )
        self.assertTrue(
            self.storage.review_payment_request("order-1", 900, True, "ref-1")
        )
        self.assertTrue(self.storage.has_active_entitlement(12345))
        payment = self.storage.get_payment_request("order-1")
        self.assertEqual(payment["status"], "approved")
        self.assertIsNone(payment["receipt_file_id"])
        with sqlite3.connect(self.db_path) as connection:
            dates = connection.execute(
                "SELECT starts_at, expires_at FROM entitlements WHERE telegram_id = ?",
                (12345,),
            ).fetchone()
        start = datetime.fromisoformat(dates[0])
        expiry = datetime.fromisoformat(dates[1])
        self.assertEqual((expiry - start).days, 7)
        self.storage.create_payment_request(
            "order-3", 12345, 50000, "تومان", duration_days=14
        )
        self.assertTrue(self.storage.attach_payment_receipt("order-3", 12345, "receipt-3"))
        self.assertTrue(
            self.storage.review_payment_request("order-3", 900, True, "ref-3")
        )
        with sqlite3.connect(self.db_path) as connection:
            extended = connection.execute(
                "SELECT expires_at FROM entitlements WHERE telegram_id = ?",
                (12345,),
            ).fetchone()[0]
        self.assertEqual(datetime.fromisoformat(extended) - expiry, timedelta(days=14))
        self.storage.create_payment_request("order-2", 54321, 50000, "تومان")
        self.assertTrue(self.storage.attach_payment_receipt("order-2", 54321, "receipt-2"))
        with self.assertRaises(ValueError):
            self.storage.review_payment_request("order-2", 900, True, "ref-1")

    def test_payment_plan_defaults_do_not_overwrite_creator_updates(self):
        self.storage.set_plan_default("price", "50000")
        self.storage.set_plan_setting("price", "75000")
        self.storage.set_plan_default("price", "90000")
        self.assertEqual(self.storage.get_plan_setting("price"), "75000")


if __name__ == "__main__":
    unittest.main()
