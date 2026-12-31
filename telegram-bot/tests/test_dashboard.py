import asyncio
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import dashboard as d  # noqa: E402
from cache import UserStore, connection  # noqa: E402

STATUS = {
    "settings": {"disabled_sources": ["tiktok"], "sponsors": ["@chan"], "shorten": True, "paused": False},
    "short_links": True, "yt_dlp": "2026.1.1", "running": 2, "queued": 1, "slots": 3, "bots": {"1": "some_bot"},
}


def shown(app):
    return {name: f"{box.border_title or ''}\n{box.render()}" for name, box in app.boxes.items()}


def view(path, act=None, size=(180, 60)):
    """What every box shows, for each period; `act(app, pilot)` runs first."""

    async def scenario():
        app = d.Dashboard(str(path))
        async with app.run_test(size=size) as pilot:
            await pilot.pause()
            if act:
                await act(app, pilot)
            pages = {}
            for app.period, (label, _) in enumerate(d.PERIODS):
                app.action_refresh()
                pages[label] = shown(app)
            return pages

    return asyncio.run(scenario())


def uptime(page):
    return float(page["uptime"].split("%")[0])


def test_percentiles_use_the_nearest_rank():
    values = list(range(100, 0, -1))
    assert [d.percentile(values, p) for p in (0.05, 0.5, 0.95, 0.99)] == [5, 50, 95, 99]
    assert d.percentile([7], 0.95) == 7 and d.percentile([], 0.5) is None


def test_downtime_counts_only_inside_the_period():
    rows = [("a", 0, 10), ("b", 90, 200), ("c", 300, 400)]
    assert d.overlap(rows, 5, 100) == 5 + 10


def test_an_empty_database_and_a_narrow_terminal_still_draw(tmp_path):
    page = view(tmp_path / "x.sqlite3", size=(60, 20))["all"]
    assert "no data from the bot yet" in page["state"] and "no downloads" in page["platforms"] and "none" in page["top_errors"]


def test_statistics_match_what_happened(tmp_path):
    path = tmp_path / "x.sqlite3"
    store, now = UserStore(str(path)), int(time.time())
    store.mark_started(STATUS)
    store.remember(1, 1, now - 40 * 86400)
    store.remember(1, 2, now)
    with connection(path) as database:
        database.execute("UPDATE bot_status SET first_seen = ?, started_at = ?", (now - 1000, now - 500))
        database.execute("INSERT INTO downtimes VALUES ('bot offline', ?, ?)", (now - 600, now - 500))
        event = "INSERT INTO events VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?)"
        megabyte = 1024 * 1024
        database.executemany(event, [
            *[(now - 60, 2, "youtube", "video", None, 0, 10 * megabyte, 5, 20)] * 9,
            (now - 60, 2, "youtube", "video", None, 0, 10 * megabyte, 5, 90),
            (now - 60, 2, "youtube", "audio", None, 1, 0, 0, 0.1),  # from cache: not timed
            (now - 60, 2, "instagram", "video", "[Instagram] rate-limit", 0, 0, 0, 1),
            (now - 60, 2, "instagram", "probe", "[Instagram] rate-limit", 0, 0, 0, 0),
            (now - 60, None, "bot", "bot", "boom", 0, 0, 0, 0),
            (now - 3 * 86400, 1, "upload", "link", None, 0, 100, 1, 3),
        ])
    pages = view(path)
    day = pages["24h"]
    assert "RUNNING" in day["state"] and "2/3" in day["queue"] and "1 waiting" in day["queue"]
    assert "2\nUSERS\n1 new" in day["users"] and "1\nACTIVE" in day["active"]
    assert "12\nDOWNLOADS\n100.0 MB · 8.3% from cache" in day["downloads"] and "13\n" in pages["7d"]["downloads"]
    assert "youtube" in day["platform"] and "91.7%" in day["platform"]
    assert "3\nERRORS · 15.4%" in day["errors"] and "1 downloads · 1 links · 1 bot" in day["errors"]
    assert "1m 30s" in day["p95"] and "median 20s" in day["p95"] and "2.0 MB/s" in day["speed"]
    assert abs(uptime(day) - 90) < 0.5 and "1 downtime ·" in day["uptime"]
    assert "[Instagram] rate-limit" in day["top_errors"] and "1m 40s" in day["downtimes"]
    assert "files sent" in pages["7d"]["platforms"] and "files sent" not in day["platforms"]


def test_a_silent_bot_is_down_and_takes_no_commands(tmp_path):
    path = tmp_path / "x.sqlite3"
    store = UserStore(str(path))
    store.mark_started(STATUS)
    with connection(path) as database:
        database.execute("UPDATE bot_status SET first_seen = first_seen - 7200, seen_at = seen_at - 3600")

    async def act(app, pilot):
        await pilot.press("k")
        await pilot.pause()

    page = view(path, act)["24h"]
    assert "DOWN" in page["state"] and "1h 0m" in page["state"] and abs(uptime(page) - 50) < 0.5 and "0/3" in page["queue"]
    assert store.take_commands() == []


def test_keys_send_commands_and_restart_needs_two_presses(tmp_path):
    path = tmp_path / "x.sqlite3"
    store = UserStore(str(path))
    store.mark_started(STATUS)
    taken = []

    async def act(app, pilot):
        async def press(*keys):
            await pilot.press(*keys)
            for _ in range(100):
                await asyncio.sleep(0.02)
                rows = store.take_commands()
                if rows:
                    break
            for command_id, action, value in rows:
                taken.append((action, value))
                store.finish_command(command_id, "[ok]")

        await press("k")
        await press("m", "down", "enter")  # the first site
        await press("tab", *"@quick", "enter")  # q and k are plain letters here
        await pilot.press("escape", "x")
        await pilot.pause(0.2)
        assert store.take_commands() == []
        await press("x")

    view(path, act)
    assert taken == [("pause", ""), ("src", "youtube"), ("sponsor", "@quick"), ("restart", "")]
