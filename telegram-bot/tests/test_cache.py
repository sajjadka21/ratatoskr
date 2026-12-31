import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from cache import MediaCache, UserStore, can_cache_media, connection  # noqa: E402


def test_cache_persists_message_and_scopes_chat(tmp_path):
    path = tmp_path / "cache.sqlite3"
    cache = MediaCache(str(path), -1001)
    cache.put("video|720", 42)

    reopened = MediaCache(str(path), -1001)
    assert reopened.get("video|720") == 42
    assert MediaCache(str(path), -1002).get("video|720") is None

    reopened.delete("video|720")
    assert reopened.get("video|720") is None


def test_user_store_persists_unique_ids(tmp_path):
    store = UserStore(str(tmp_path / "cache.sqlite3"))
    store.remember(1, 42, seen_at=100)
    store.remember(1, 42, seen_at=200)
    store.remember(1, 43, seen_at=300)

    reopened = UserStore(str(tmp_path / "cache.sqlite3"))
    assert reopened.user_ids(1) == [42, 43]


def test_user_store_creates_parent_directory(tmp_path):
    path = tmp_path / "nested" / "users.sqlite3"
    store = UserStore(str(path))
    store.remember(1, 7, seen_at=100)

    assert path.exists()
    assert store.user_ids(1) == [7]


def test_cookie_backed_downloads_bypass_shared_media_cache():
    assert can_cache_media(-1001, None)
    assert not can_cache_media(-1001, "/data/cookies.txt")
    assert not can_cache_media(None, None)


def test_user_counts_and_download_stats(tmp_path):
    store = UserStore(str(tmp_path / "cache.sqlite3"))
    store.remember(1, 1, seen_at=100)
    store.remember(1, 2, seen_at=500)
    store.remember(2, 2, seen_at=500)  # the same person on another bot counts once
    assert store.user_counts(active_since=400) == (2, 1)

    store.record_event("youtube", "video")
    store.record_event("youtube", "video")
    store.record_event("youtube", "video", "boom")
    store.record_event("tiktok", "video", "boom")
    store.record_event("youtube", "probe", "unreadable")  # not a download
    reopened = UserStore(str(tmp_path / "cache.sqlite3"))
    assert reopened.download_stats() == {"tiktok": (0, 1), "youtube": (2, 1)}


def test_default_format_persists_and_can_be_cleared(tmp_path):
    store = UserStore(str(tmp_path / "cache.sqlite3"))
    assert store.default_format(42) is None
    store.set_default_format(42, "720")
    store.set_default_format(42, "audio")
    assert UserStore(str(tmp_path / "cache.sqlite3")).default_format(42) == "audio"
    store.set_default_format(42, None)
    assert store.default_format(42) is None


def test_broadcast_messages_persist_until_forgotten(tmp_path):
    store = UserStore(str(tmp_path / "users.sqlite3"))
    first, second = store.new_broadcast(), store.new_broadcast()
    assert first != second
    store.add_broadcast_message(first, 7, 70)
    store.add_broadcast_message(second, 8, 80)
    store = UserStore(str(tmp_path / "users.sqlite3"))
    assert store.broadcast_messages(first) == [(7, 70)]
    store.forget_broadcast_messages(first)
    assert store.broadcast_messages(first) == [] and store.broadcast_messages(second) == [(8, 80)]


def test_file_links_persist_and_are_replaced(tmp_path):
    store = UserStore(str(tmp_path / "users.sqlite3"))
    assert store.file_link(1, "u1") is None
    store.put_file_link(1, "u1", -100, 5, "fid", "a.pdf", "https://temp.sh/a/a.pdf", 100)
    store.put_file_link(1, "u1", -100, 5, "fid", "a.pdf", "https://temp.sh/b/a.pdf", 200)
    row = UserStore(str(tmp_path / "users.sqlite3")).file_link(1, "u1")
    assert row["url"] == "https://temp.sh/b/a.pdf" and row["expires_at"] == 200 and row["message_id"] == 5


def test_users_and_file_links_belong_to_one_bot(tmp_path):
    store = UserStore(str(tmp_path / "users.sqlite3"))
    store.remember(1, 7)
    store.remember(2, 7)
    store.remember(2, 8)
    assert store.user_ids(1) == [7] and store.user_ids(2) == [7, 8] and store.user_ids(3) == []
    store.put_file_link(1, "u1", -100, 5, "fid-of-1", "a.pdf", "https://temp.sh/a", 100)
    assert store.file_link(2, "u1") is None
    store.put_file_link(2, "u1", -100, 6, "fid-of-2", "a.pdf", "https://temp.sh/b", 100)
    assert store.file_link(1, "u1")["file_id"] == "fid-of-1" and store.file_link(2, "u1")["file_id"] == "fid-of-2"


def test_data_from_the_single_bot_version_goes_to_the_first_bot(tmp_path):
    path = tmp_path / "users.sqlite3"
    with connection(path) as database:
        database.execute("CREATE TABLE users (user_id INTEGER PRIMARY KEY, first_seen INTEGER NOT NULL, last_seen INTEGER NOT NULL)")
        database.execute("INSERT INTO users VALUES (7, 1, 1), (8, 1, 1)")
        database.execute(
            "CREATE TABLE file_links (file_unique_id TEXT PRIMARY KEY, chat_id INTEGER NOT NULL, message_id INTEGER NOT NULL, "
            "file_id TEXT NOT NULL, file_name TEXT NOT NULL, url TEXT NOT NULL, expires_at INTEGER NOT NULL)"
        )
        database.execute("INSERT INTO file_links VALUES ('u1', -100, 5, 'fid', 'a.pdf', 'https://temp.sh/a', 100)")
    store = UserStore(str(path))
    store.adopt_legacy_data(1)
    store.remember(2, 9)
    store.adopt_legacy_data(1)  # every start; users of other bots stay theirs
    assert store.user_ids(1) == [7, 8] and store.user_ids(2) == [9]
    row = store.file_link(1, "u1")
    assert (row["chat_id"], row["message_id"], row["file_id"], row["url"], row["expires_at"]) == (-100, 5, "fid", "https://temp.sh/a", 100)


def test_a_start_records_the_time_offline_and_drops_old_commands(tmp_path, monkeypatch):
    now = [1000]
    monkeypatch.setattr("cache.time.time", lambda: now[0])
    store = UserStore(str(tmp_path / "cache.sqlite3"))

    def downtimes():
        with connection(store.path) as database:
            return database.execute("SELECT * FROM downtimes").fetchall()

    store.mark_started({})
    assert downtimes() == []  # nothing is known about the time before the first start
    now[0] = 1100
    store.telegram_reachable(False)
    store.telegram_reachable(False)
    now[0] = 1200
    store.beat({"queued": 1})
    store.send_command("restart")
    now[0] = 1500
    store.mark_started({})
    assert downtimes() == [("Telegram unreachable", 1100, 1200), ("bot offline", 1200, 1500)]
    assert store.take_commands() == []

    first = store.send_command("src", "tiktok")
    assert store.take_commands() == [(first, "src", "tiktok")] and store.take_commands() == []
    assert store.command_result(first) == ""
    store.finish_command(first, "done")
    assert store.command_result(first) == "done"
