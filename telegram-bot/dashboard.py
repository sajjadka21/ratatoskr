#!/usr/bin/env python3
"""Admin TUI for the bot: statistics from its SQLite database, and controls.

Run it next to the bot: docker compose exec bot python dashboard.py
The bot stays the only owner of its settings: this app sends it commands through the database.
"""

from __future__ import annotations

import asyncio
import json
import math
import os
import time
from datetime import date, timedelta

from rich.text import Text
from textual.app import App
from textual.containers import Grid, Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Footer, Header, Input, OptionList, Static
from textual.widgets.option_list import Option

from cache import NOT_JOBS, UserStore, connection
from core import SOURCES, human_size

DB = os.environ.get("CACHE_DB_PATH", "cache.sqlite3")
OK, BAD, WARN, MAIN, SPEED, DIM = "#06d6a0", "#ef476f", "#ffd166", "#4cc9f0", "#9d4edd", "#6e7681"
PALETTE = [MAIN, "#f72585", WARN, OK, "#b5179e", "#ff9f1c", "#8ecae6", "#adb5bd"]
HEAT = ["#2d333b", "#0e4429", "#006d32", "#26a641", "#39d353"]
DAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]
PERIODS = [("1h", 3600), ("24h", 86400), ("7d", 7 * 86400), ("30d", 30 * 86400), ("all", None)]
STALE_SECONDS = 20  # without a sign of life for this long, the bot counts as down
REFRESH_SECONDS = 5
JOBS = f"kind NOT IN {NOT_JOBS}"
# Cache hits are instant copies; they would hide how long real downloads take.
TIMED = f"{JOBS} AND error IS NULL AND NOT cached"
DELIVERY_EDGES = (5, 10, 20, 30, 60, 120, 300, 600)


def percentile(values: list[float], share: float) -> float | None:
    """Nearest rank, so the answer is always a value that occurred."""
    return sorted(values)[max(0, math.ceil(share * len(values)) - 1)] if values else None


def span(seconds: float | None) -> str:
    if seconds is None:
        return "—"
    if seconds < 60:
        return f"{seconds:.1f}s" if seconds < 10 else f"{seconds:.0f}s"
    if seconds < 3600:
        return f"{seconds // 60:.0f}m {seconds % 60:.0f}s"
    if seconds < 86400:
        return f"{seconds // 3600:.0f}h {seconds % 3600 // 60:.0f}m"
    return f"{seconds // 86400:.0f}d {seconds % 86400 // 3600:.0f}h"


def rate(value: float | None) -> str:
    return "—" if value is None else f"{human_size(int(value))}/s"


def short_rate(value: float | None) -> str:
    """Bytes a second in few characters, for the columns of a chart."""
    return "" if not value else human_size(int(value)).replace(" ", "").replace("B", "").replace(".0", "")


def share_of(part: float, whole: float) -> str:
    return f"{part / whole:.1%}" if whole else "—"


def at(ts: float, form: str = "%m-%d %H:%M") -> str:
    return time.strftime(form, time.localtime(ts))


def overlap(downtimes: list[tuple], start: float, end: float) -> float:
    """Seconds of (kind, start, end) rows that fall between `start` and `end`."""
    return sum(max(0, min(e, end) - max(s, start)) for _, s, e in downtimes)


def bars(rows: list[tuple], width: int) -> Text:
    """rows: (label, [(value, color), ...], note) as stacked horizontal bars, scaled to the largest."""
    most = max((sum(v for v, _ in parts) for _, parts, _ in rows), default=0) or 1
    out = Text()
    for label, parts, note in rows:
        out.append(f"{label[:16]:<16} ")
        used = 0
        for value, color in parts:
            size = math.ceil(value / most * width) if value else 0  # a single failure stays visible
            size = min(size, width - used)
            out.append("█" * size, color)
            used += size
        out.append(" " * (width - used) + f" {sum(v for v, _ in parts):>6}  ")
        out.append(f"{note}\n", "dim")
    return out


def histogram(columns: list[tuple], width: int, color: str, form=str, height: int = 8) -> Text:
    """columns: (label, value) as vertical bars with eighth-block tops."""
    each = max(4, width // max(1, len(columns)))
    most = max((v or 0 for _, v in columns), default=0) or 1
    out = Text()
    for level in range(height, 0, -1):
        for _, value in columns:
            eighths = (value or 0) / most * height * 8 - (level - 1) * 8
            out.append(" ▁▂▃▄▅▆▇█"[max(0, min(8, math.ceil(eighths)))] * (each - 1) + " ", color)
        out.append("\n")
    for label, _ in columns:
        out.append(f"{label[:each - 1]:<{each}}", "dim")
    out.append("\n")
    for _, value in columns:
        out.append(f"{form(value or 0)[:each - 1]:<{each}}", "bold")
    return out


def heatmap(grid: list[list[int]]) -> Text:
    """7 weekday rows (Sun..Sat) of 24 hours."""
    most = max(map(max, grid)) or 1
    out = Text("     " + "".join(f"{h:02}    " for h in range(0, 24, 3)) + "\n", "dim")
    for name, row in zip(DAYS, grid):
        out.append(f"{name:<5}", "dim")
        for value in row:
            out.append("■ ", HEAT[math.ceil(value / most * 4)])
        out.append(f" {sum(row):>6}\n")
    return out


def columns(header: tuple, rows: list[tuple], styles: tuple = ()) -> Text:
    """A plain aligned table; `styles` colors the columns."""
    cells = [tuple(map(str, row)) for row in (header, *rows)]
    widths = [max(len(row[i]) for row in cells) for i in range(len(header))]
    out = Text()
    for number, row in enumerate(cells):
        for i, value in enumerate(row):
            out.append(f"{value:<{widths[i]}}  ", "dim" if not number else styles[i] if i < len(styles) else "")
        out.append("\n")
    return out


class Controls(ModalScreen):
    """Everything that can be switched, as a list; Enter applies the highlighted row."""

    BINDINGS = [("escape,m,q", "dismiss", "Close")]
    CSS = """
    Controls { align: center middle; }
    #box { width: 64; height: auto; max-height: 90%; border: round $accent; padding: 1 2; background: $surface; }
    #switches { height: auto; max-height: 20; margin-bottom: 1; }
    """

    def compose(self):
        with Vertical(id="box") as box:
            box.border_title = "Controls"
            yield OptionList(id="switches")
            sponsor = Input(placeholder="@channel, then Enter", id="sponsor")
            sponsor.border_title = "Add a sponsor channel"
            yield sponsor
            yield Static("Enter: switch or remove · Tab: sponsor field · Esc: close", classes="hint")
        yield Footer()

    def on_mount(self):
        self.show()

    def show(self):
        """Redraw from what the bot last reported, keeping the highlighted row."""
        status, switches = self.app.status, self.query_one("#switches", OptionList)
        settings = status.get("settings") or {}
        mark = lambda on: ("● on   ", OK) if on else ("○ off  ", BAD)
        rows = [("pause:", (mark(not settings.get("paused")), "Downloads"))]
        rows += [(f"src:{name}", (mark(name not in settings.get("disabled_sources", [])), name)) for name in SOURCES]
        if status.get("short_links"):
            rows.append(("short:", (mark(settings.get("shorten")), "Short links (xl.gl)")))
        rows += [(f"rm:{channel}", (("✖ remove  ", WARN), f"sponsor {channel}")) for channel in settings.get("sponsors", [])]
        place = switches.highlighted or 0
        switches.clear_options()
        switches.add_options([Option(Text.assemble(*parts), id=key) for key, parts in rows])
        switches.highlighted = min(place, len(rows) - 1)

    def on_option_list_option_selected(self, event):
        action, _, value = event.option.id.partition(":")
        self.app.send(action, value)

    def on_input_submitted(self, event):
        if event.value.strip():
            self.app.send("sponsor", event.value.strip())
            event.input.value = ""


class Dashboard(App):
    TITLE = "Ratatosk admin"
    BINDINGS = [("r", "refresh", "Refresh"), ("q", "quit", "Quit"), ("m", "controls", "Controls"),
                ("k", "pause", "Pause/resume"), ("x", "restart", "Restart bot"),
                ("p", "period(1)", "Period +"), ("P", "period(-1)", "Period -"),
                ("plus,equals_sign", "buckets(1)", "Buckets +"), ("minus", "buckets(-1)", "Buckets -")]
    CSS = """
    Grid { grid-size: 1; grid-gutter: 1; height: auto; padding: 0 1; margin-top: 1; }
    .wide Grid { grid-size: 2; }
    .kpis { height: 5; padding: 0 1; }
    .kpi, .card { border: round $primary; padding: 0 1; }
    .kpi { width: 1fr; height: 5; content-align: center middle; text-align: center; }
    .card { height: auto; min-height: 6; text-wrap: nowrap; text-overflow: ellipsis; }
    """
    KPIS = ("state", "users", "active", "queue", "downloads", "platform", "errors", "p95", "speed", "uptime")
    CARDS = {
        "platforms": "Platforms", "formats": "Formats", "usage": "Downloads over time", "failures": "Errors over time",
        "delivery": "Delivery time", "speeds": "Median download speed over time",
        "performance": "Performance by platform", "daily": "Active users per day (UTC)",
        "hours": "Downloads by weekday × hour", "top_users": "Most active users",
        "top_errors": "Most common errors", "last_errors": "Latest errors",
        "downtimes": "Downtimes", "bot": "Bot and settings",
    }
    period, buckets = 1, 12
    armed = False  # x was pressed once
    alive = False
    status: dict = {}

    def __init__(self, path: str = DB):
        super().__init__()
        self.store = UserStore(path)  # also adds tables that an older bot did not have

    def compose(self):
        self.boxes = {name: Static(id=name, classes="kpi") for name in self.KPIS}
        yield Header()
        with VerticalScroll():
            for row in (self.KPIS[:5], self.KPIS[5:]):
                yield Horizontal(*(self.boxes[name] for name in row), classes="kpis")
            for name, title in self.CARDS.items():
                self.boxes[name] = Static(id=name, classes="card")
                self.boxes[name].border_title = title
            yield Grid(*(self.boxes[name] for name in self.CARDS))
        yield Footer()

    def on_mount(self):
        self.action_refresh()
        self.set_interval(REFRESH_SECONDS, self.action_refresh)

    def on_resize(self):
        self.screen_stack[0].set_class(self.size.width >= 140, "wide")
        self.call_after_refresh(self.action_refresh)  # redraw once the cards have their new widths

    # --- controls ---------------------------------------------------------

    def action_controls(self):
        self.push_screen(Controls())

    def action_pause(self):
        self.send("pause")

    def action_restart(self):
        if not self.armed:
            self.armed = True
            self.set_timer(5, self.disarm)
            self.notify("Press x again to restart the bot. Running downloads finish first.", severity="warning")
            return
        self.armed = False
        self.send("restart")

    def disarm(self):
        self.armed = False

    def send(self, action: str, value: str = ""):
        if not self.alive:
            self.notify("The bot is not running, so it cannot take commands.", severity="error")
            return
        self.run_worker(self.deliver(action, value))

    async def deliver(self, action: str, value: str):
        try:
            command_id = await asyncio.to_thread(self.store.send_command, action, value)
            for _ in range(100):
                await asyncio.sleep(0.25)
                result = await asyncio.to_thread(self.store.command_result, command_id)
                if result:
                    break
            else:
                result = "The bot did not answer; check its log."
        except Exception as error:  # noqa: BLE001 - a locked database must not close the TUI
            result = f"Sending the command failed: {error}"
        self.notify(result, markup=False)
        await asyncio.sleep(0.5)  # the bot reports its new settings right after it answers
        self.action_refresh()

    def action_period(self, step: int):
        self.period = (self.period + step) % len(PERIODS)
        self.action_refresh()

    def action_buckets(self, step: int):
        self.buckets = max(4, min(40, self.buckets + step))
        self.action_refresh()

    # --- statistics -------------------------------------------------------

    def action_refresh(self):
        try:
            with connection(self.store.path) as database:
                self.draw(lambda sql, *values: database.execute(sql, values).fetchall())
        except Exception as error:  # noqa: BLE001 - try again at the next refresh
            self.notify(f"Reading the statistics failed: {error}", severity="error", markup=False)
        if isinstance(self.screen, Controls):
            self.screen.show()

    def kpi(self, name: str, value: str, label: str, note: str = "", color: str = ""):
        self.boxes[name].update(Text.assemble((f"{value}\n", f"bold {color}"), (f"{label}\n", "dim"), (note, "dim")))

    def inner(self, name: str) -> int:
        return max(40, self.boxes[name].size.width - 1)

    def draw(self, q):
        now = time.time()
        label, seconds = PERIODS[self.period]
        since = now - seconds if seconds else 0
        self.sub_title = f"period: {label} · times: {time.strftime('%Z')}"

        downtimes = self.draw_state(q, now, since)
        self.draw_users(q, now, since)
        self.draw_usage(q, now, since)
        self.draw_performance(q, since)
        self.draw_errors(q, since)

        rows = [d for d in downtimes if d[2] >= since]
        self.boxes["downtimes"].update(columns(
            ("from", "to", "lasted", "what"),
            [(at(s), "now" if e >= now else at(e), span(e - s), kind) for kind, s, e in reversed(rows[-10:])],
            ("", "", BAD, ""),
        ) if rows else Text("none in this period", OK))

    def draw_state(self, q, now: float, since: float) -> list[tuple]:
        """The bot's state, queue and uptime. Returns the downtimes, a current one included."""
        row = q("SELECT first_seen, started_at, seen_at, status FROM bot_status")
        if not row:
            self.alive, self.status = False, {}
            for name in ("state", "queue", "uptime"):
                self.kpi(name, "—", name.upper(), "no data from the bot yet")
            self.boxes["bot"].update("Start or update the bot; it reports here every few seconds.")
            return []
        first_seen, started_at, seen_at, status = row[0]
        self.alive, self.status = now - seen_at < STALE_SECONDS, json.loads(status)
        settings = self.status["settings"]
        downtimes = q(
            "SELECT kind, started_at, coalesce(ended_at, ?) FROM downtimes ORDER BY started_at", now if self.alive else seen_at
        )
        unreachable = self.alive and bool(q("SELECT 1 FROM downtimes WHERE ended_at IS NULL"))
        if not self.alive:
            downtimes.append(("bot offline", seen_at, now))
            self.kpi("state", "● DOWN", "BOT", f"for {span(now - seen_at)}", BAD)
        elif unreachable:
            self.kpi("state", "● NO TELEGRAM", "BOT", f"for {span(now - downtimes[-1][1])}", BAD)
        elif settings["paused"]:
            self.kpi("state", "● PAUSED", "BOT", "press k to resume", WARN)
        else:
            self.kpi("state", "● RUNNING", "BOT", f"up {span(now - started_at)}", OK)

        running, queued = (self.status["running"], self.status["queued"]) if self.alive else (0, 0)
        self.kpi("queue", f"{running}/{self.status['slots']}", "RUNNING NOW", f"{queued} waiting in the queue")
        start = max(since, first_seen)
        lost, count = overlap(downtimes, start, now), sum(e >= start for _, _, e in downtimes)
        up = 1 - lost / max(1, now - start)
        self.kpi("uptime", f"{math.floor(up * 1e4) / 100:.2f}%", "UPTIME", f"{count} downtime{'' if count == 1 else 's'} · {span(lost)}", OK if up >= 0.99 else WARN)

        members = dict(q("SELECT bot_id, count(*) FROM bot_users GROUP BY 1"))
        total = {source: (ok, failed) for source, ok, failed in q("SELECT source, ok, failed FROM download_stats")}
        off = settings["disabled_sources"]
        about = Text.assemble(*(
            f"@{name}  {members.get(int(bot_id), 0)} users\n" for bot_id, name in self.status["bots"].items()
        ))
        about.append(f"yt-dlp {self.status['yt_dlp']} · short links: ")
        about.append(("on" if settings["shorten"] else "off") if self.status["short_links"] else "no key")
        about.append(f" · sponsors: {' '.join(settings['sponsors']) or 'none'}\n\n")
        about.append_text(columns(
            ("site", "state", "ok, all time", "failed, all time"),
            [(name, "off" if name in off else "on", *total.get(name, (0, 0))) for name in SOURCES], ("", MAIN, OK, BAD),
        ))
        self.boxes["bot"].update(about)
        return downtimes

    def draw_users(self, q, now: float, since: float):
        seen = lambda days: q("SELECT count(*) FROM users WHERE last_seen >= ?", now - days * 86400)[0][0]
        total, new = q("SELECT count(*), coalesce(sum(first_seen >= ?), 0) FROM users", since)[0]
        self.kpi("users", str(total), "USERS", f"{new} new in this period")
        self.kpi("active", str(seen(1)), "ACTIVE, 24 HOURS", f"7d: {seen(7)} · 30d: {seen(30)}")

        today = int(now) // 86400
        active = dict(q("SELECT day, count(*) FROM user_days WHERE day > ? GROUP BY 1", today - self.buckets))
        days = range(today - self.buckets + 1, today + 1)
        self.boxes["daily"].update(histogram(
            [(f"{date(1970, 1, 1) + timedelta(d):%m-%d}", active.get(d, 0)) for d in days], self.inner("daily"), MAIN
        ))
        rows = q(f"SELECT user_id, count(*), sum(error IS NOT NULL), sum(bytes) FROM events WHERE {JOBS} AND ts >= ? "
                 "AND user_id IS NOT NULL GROUP BY 1 ORDER BY 2 DESC, 1 LIMIT 10", since)
        self.boxes["top_users"].update(columns(
            ("user id", "downloads", "failed", "data"), [(u, n, f, human_size(b)) for u, n, f, b in rows], ("", MAIN, BAD, "")
        ) if rows else "no downloads in this period")

    def draw_usage(self, q, now: float, since: float):
        rows = q(f"SELECT source, count(*), sum(error IS NOT NULL) FROM events WHERE {JOBS} AND ts >= ? "
                 "GROUP BY 1 ORDER BY 2 DESC, 1", since)
        total, failed = sum(r[1] for r in rows), sum(r[2] for r in rows)
        size, cached = q(f"SELECT coalesce(sum(bytes), 0), coalesce(sum(cached), 0) FROM events WHERE {JOBS} AND ts >= ?", since)[0]
        self.kpi("downloads", str(total), "DOWNLOADS", f"{human_size(size)} · {share_of(cached, total)} from cache")
        sites = [r for r in rows if r[0] != "upload"]  # files users sent to get a link are not from a site
        self.kpi("platform", sites[0][0] if sites else "—", "MOST USED PLATFORM",
                 f"{share_of(sites[0][1], total)} of downloads" if sites else "")
        name = lambda source: "files sent" if source == "upload" else source
        self.boxes["platforms"].update(
            bars([(name(s), [(n - f, OK), (f, BAD)], share_of(n, total)) for s, n, f in rows], self.inner("platforms") - 34)
            + Text.assemble(("\n█", OK), " delivered  ", ("█", BAD), " failed") if rows else "no downloads in this period")
        kinds = q(f"SELECT kind, count(*) FROM events WHERE {JOBS} AND ts >= ? GROUP BY 1 ORDER BY 2 DESC, 1", since)
        names = {"subs": "subtitles", "file": "direct file", "link": "file to link", "profile": "profile pictures"}
        self.boxes["formats"].update(
            bars([(names.get(k, k), [(n, PALETTE[i % len(PALETTE)])], share_of(n, total)) for i, (k, n) in enumerate(kinds)],
                 self.inner("formats") - 34) if kinds else "no downloads in this period")

        # Time buckets: the whole period, or for "all" from the first event.
        start = since or q("SELECT coalesce(min(ts), ?) FROM events", now - 3600)[0][0]
        step = max(1.0, (now - start) / self.buckets)
        form = "%H:%M" if step * self.buckets <= 2 * 86400 else "%m-%d"
        labels = [at(start + i * step, form) for i in range(self.buckets)]
        bucket = f"min({self.buckets - 1}, cast((ts - {start!r}) / {step!r} AS int))"
        for box, title, color, condition in (("usage", "Downloads", MAIN, JOBS), ("failures", "Errors", BAD, "error IS NOT NULL")):
            got = dict(q(f"SELECT {bucket}, count(*) FROM events WHERE {condition} AND ts >= ? GROUP BY 1", start))
            self.boxes[box].border_title = f"{title} over time ({span(step)} each)"
            self.boxes[box].update(histogram([(l, got.get(i, 0)) for i, l in enumerate(labels)], self.inner(box), color))
        speeds: dict[int, list[float]] = {}
        for i, speed in q(f"SELECT {bucket}, bytes / transfer_seconds FROM events WHERE transfer_seconds > 0 AND ts >= ?", start):
            speeds.setdefault(i, []).append(speed)
        self.boxes["speeds"].update(histogram(
            [(l, percentile(speeds.get(i, []), 0.5)) for i, l in enumerate(labels)], self.inner("speeds"), SPEED, short_rate))

        grid = [[0] * 24 for _ in DAYS]
        for day, hour, count in q(
            "SELECT cast(strftime('%w', ts, 'unixepoch', 'localtime') AS int), "
            f"cast(strftime('%H', ts, 'unixepoch', 'localtime') AS int), count(*) FROM events WHERE {JOBS} AND ts >= ? GROUP BY 1, 2", since
        ):
            grid[day][hour] = count
        self.boxes["hours"].update(heatmap(grid))

    def draw_performance(self, q, since: float):
        # shortcut: percentiles are computed here from every row; move them to SQL if "all" gets slow
        rows = q(f"SELECT source, seconds, wait_seconds, bytes, transfer_seconds FROM events WHERE {TIMED} AND ts >= ?", since)
        times, waits = [r[1] for r in rows], [r[2] for r in rows]
        speeds = [r[3] / r[4] for r in rows if r[4] > 0]
        self.kpi("p95", span(percentile(times, 0.95)), "P95 DELIVERY TIME", f"median {span(percentile(times, 0.5))}")
        self.kpi("speed", rate(percentile(speeds, 0.5)), "MEDIAN DOWNLOAD SPEED", f"slowest 5%: under {rate(percentile(speeds, 0.05))}")

        counts = [0] * (len(DELIVERY_EDGES) + 1)
        for value in times:
            counts[sum(value >= edge for edge in DELIVERY_EDGES)] += 1
        names = [f"<{span(e).replace('.0', '').replace(' 0s', '')}" for e in DELIVERY_EDGES] + ["more"]
        self.boxes["delivery"].border_title = (
            f"Delivery time · p50 {span(percentile(times, 0.5))} · p95 {span(percentile(times, 0.95))} · "
            f"p99 {span(percentile(times, 0.99))} · p95 queue wait {span(percentile(waits, 0.95))}")
        self.boxes["delivery"].update(
            histogram(list(zip(names, counts)), self.inner("delivery"), OK) if times else "no downloads in this period")

        table = []
        for source in sorted({r[0] for r in rows}, key=lambda s: -sum(r[0] == s for r in rows)):
            mine = [r for r in rows if r[0] == source]
            took, speed = [r[1] for r in mine], [r[3] / r[4] for r in mine if r[4] > 0]
            table.append(("files sent" if source == "upload" else source, len(mine), span(percentile(took, 0.5)),
                          span(percentile(took, 0.95)), rate(percentile(speed, 0.5))))
        self.boxes["performance"].update(columns(
            ("platform", "timed", "median", "p95", "speed"), table, ("", "", OK, WARN, SPEED)
        ) if table else "no downloads in this period")

    def draw_errors(self, q, since: float):
        kinds = dict(q("SELECT CASE WHEN kind IN ('probe', 'bot') THEN kind ELSE 'job' END, count(*) FROM events "
                       "WHERE error IS NOT NULL AND ts >= ? GROUP BY 1", since))
        tried = q("SELECT count(*) FROM events WHERE kind != 'bot' AND ts >= ?", since)[0][0]
        failed = kinds.get("job", 0) + kinds.get("probe", 0)
        self.kpi("errors", str(sum(kinds.values())), f"ERRORS · {share_of(failed, tried)} OF REQUESTS",
                 f"{kinds.get('job', 0)} downloads · {kinds.get('probe', 0)} links · {kinds.get('bot', 0)} bot", BAD if kinds else OK)
        rows = q("SELECT count(*), source, error FROM events WHERE error IS NOT NULL AND ts >= ? "
                 "GROUP BY 2, 3 ORDER BY 1 DESC, 2, 3 LIMIT 10", since)
        self.boxes["top_errors"].update(columns(("times", "where", "error"), rows, (BAD, MAIN)) if rows else Text("none in this period", OK))
        rows = q("SELECT ts, source, error FROM events WHERE error IS NOT NULL AND ts >= ? ORDER BY ts DESC, rowid DESC LIMIT 10", since)
        self.boxes["last_errors"].update(
            columns(("when", "where", "error"), [(at(ts), s, e) for ts, s, e in rows], (DIM, MAIN)) if rows else Text("none in this period", OK))


if __name__ == "__main__":
    if not os.path.exists(DB):
        raise SystemExit(f"No database at {DB}. Set CACHE_DB_PATH to the one the bot uses.")
    Dashboard().run()
