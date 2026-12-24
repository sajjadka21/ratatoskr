import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from cache import MediaCache, UserStore, can_cache_media  # noqa: E402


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
    store.remember(42, seen_at=100)
    store.remember(42, seen_at=200)
    store.remember(43, seen_at=300)

    reopened = UserStore(str(tmp_path / "cache.sqlite3"))
    assert reopened.user_ids() == [42, 43]


def test_user_store_creates_parent_directory(tmp_path):
    path = tmp_path / "nested" / "users.sqlite3"
    store = UserStore(str(path))
    store.remember(7, seen_at=100)

    assert path.exists()
    assert store.user_ids() == [7]


def test_cookie_backed_downloads_bypass_shared_media_cache():
    assert can_cache_media(-1001, None)
    assert not can_cache_media(-1001, "/data/cookies.txt")
    assert not can_cache_media(None, None)


def test_user_counts_and_download_stats(tmp_path):
    store = UserStore(str(tmp_path / "cache.sqlite3"))
    store.remember(1, seen_at=100)
    store.remember(2, seen_at=500)
    assert store.user_counts(active_since=400) == (2, 1)

    store.record_download("youtube", True)
    store.record_download("youtube", True)
    store.record_download("youtube", False)
    store.record_download("tiktok", False)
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
    assert store.file_link("u1") is None
    store.put_file_link("u1", -100, 5, "fid", "a.pdf", "https://temp.sh/a/a.pdf", 100)
    store.put_file_link("u1", -100, 5, "fid", "a.pdf", "https://temp.sh/b/a.pdf", 200)
    row = UserStore(str(tmp_path / "users.sqlite3")).file_link("u1")
    assert row["url"] == "https://temp.sh/b/a.pdf" and row["expires_at"] == 200 and row["message_id"] == 5
