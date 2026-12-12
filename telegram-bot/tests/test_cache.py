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
