"""Ratatosk Telegram bot: send a link, choose a quality, get the file.

Settings come from environment variables (see .env.example). The bot token is
never logged; pending choices live in memory for ten minutes and user IDs live
in the persistent SQLite database.
"""

from __future__ import annotations

import asyncio
import html
import io
import json
import logging
import mimetypes
import os
import re
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import AsyncExitStack, asynccontextmanager, suppress
from datetime import timedelta
from functools import partial
from pathlib import Path
from urllib.parse import urlparse

import httpx
import yt_dlp
from yt_dlp.networking import Request
from yt_dlp.networking.impersonate import ImpersonateTarget
from telegram import BotCommand, InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.error import BadRequest, Forbidden, InvalidToken, NetworkError, RetryAfter, TelegramError
from telegram.ext import (
    Application,
    ApplicationHandlerStop,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from core import (
    DEFAULT_FORMATS,
    GIF_MAX_SECONDS,
    SOURCES,
    Choice,
    clock,
    decode_choice,
    default_choice,
    direct_file_name,
    error_label,
    extract_url,
    human_size,
    instagram_pictures,
    is_direct_file,
    is_public_host,
    is_public_http_url,
    media_cache_key,
    media_hosts,
    media_identity,
    load_settings,
    normalize_channel,
    offered_heights,
    parse_buttons,
    parse_spotify_track,
    profile_name,
    progress_text,
    redact,
    resolved_addresses_are_public,
    safe_filename,
    save_settings,
    source_of,
    spotify_kind,
    spotify_search_query,
    subtitle_track,
    twitter_pictures,
    video_format,
)
from messages import LANGUAGES, TEXTS, text
from cache import MediaCache, UserStore, can_cache_media

log = logging.getLogger("ratatosk-bot")
ytdlp_log = logging.getLogger("ratatosk-bot.yt-dlp")
# DEBUG adds yt-dlp's own messages and tracebacks; libraries stay at INFO.
LOG_LEVEL = os.environ.get("LOG_LEVEL", "INFO").upper()

# Telegram's own servers accept 50 MB; a local Bot API server accepts 2 GB.
UPLOAD_LIMIT = int(os.environ.get("UPLOAD_LIMIT_MB", "49")) * 1024 * 1024
MAX_MINUTES = int(os.environ.get("MAX_MINUTES", "90"))
COOLDOWN_SECONDS = 5
PENDING_SECONDS = 600
ALLOWED = {
    int(value) for value in os.environ.get("ALLOWED_USER_IDS", "").replace(" ", "").split(",") if value
}
# Optional, set by the person running the bot (never by users): a cookies
# file lets yt-dlp read sites that want a signed-in visitor.
COOKIES_FILE = os.environ.get("COOKIES_FILE") or None
# Optional: send all traffic (Telegram, sites, Spotify) through this proxy,
# e.g. http://host:3128 or socks5://host:1080.
PROXY_URL = os.environ.get("PROXY_URL") or None
# Optional: an xl.gl API token; download links are then shortened (admins can turn it off).
XLGL_API_KEY = os.environ.get("XLGL_API_KEY") or None
ADMINS = {
    int(value) for value in os.environ.get("ADMIN_USER_IDS", "").replace(" ", "").split(",") if value
}
# Admin settings (disabled sources, sponsor channels) survive restarts here.
STATE_FILE = os.environ.get("STATE_FILE", "state.json")
settings = load_settings(STATE_FILE)

# Optional private-group cache. The group must allow forwarding and contain the bot.
CACHE_CHAT_ID = int(os.environ["CACHE_CHAT_ID"]) if os.environ.get("CACHE_CHAT_ID") else None
CACHE_DB_PATH = os.environ.get("CACHE_DB_PATH", "cache.sqlite3")
USER_STORE = UserStore(CACHE_DB_PATH)
MEDIA_CACHE = MediaCache(CACHE_DB_PATH, CACHE_CHAT_ID) if can_cache_media(CACHE_CHAT_ID, COOKIES_FILE) else None

# Downloads and uploads that run at once; the rest wait in a queue.
MAX_DOWNLOADS = max(1, int(os.environ.get("MAX_DOWNLOADS", "3")))
download_slots = asyncio.Semaphore(MAX_DOWNLOADS)
queue: list[object] = []  # a ticket per waiting job, oldest first, for queue positions
PROGRESS_SECONDS = 3  # how often status messages are refreshed; Telegram limits edits

busy_users: set[int] = set()
last_request: dict[int, float] = {}
started_at = time.time()


def language(update: Update) -> str | None:
    """The language the user picked, else the one their Telegram app reports."""
    user = update.effective_user
    return (USER_STORE.language(user.id) or user.language_code) if user else None


async def allowed(update: Update) -> bool:
    user = update.effective_user
    if ALLOWED and (not user or (user.id not in ALLOWED and user.id not in ADMINS)):
        log.info("user %s is not allowed", user.id if user else None)
        if update.effective_message:
            await update.effective_message.reply_text(text(language(update), "not_allowed"))
        return False
    if user:
        USER_STORE.remember(update.get_bot().id, user.id)
    return True


async def answer(query, *args, **kwargs) -> None:
    """Answer a button tap. Telegram refuses a late answer (after an outage, say); the tap itself still counts."""
    try:
        await query.answer(*args, **kwargs)
    except BadRequest as error:
        if "query is too old" not in str(error).lower():
            raise
        log.info("a button tap was answered too late")


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if await allowed(update):
        lang = language(update)
        await update.message.reply_text(text(lang, "start"), reply_markup=language_keyboard(lang))


def language_keyboard(lang: str | None) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[
        InlineKeyboardButton(("✅ " if text(lang, "language") == text(code, "language") else "") + name, callback_data=f"l:{code}")
        for code, name in LANGUAGES.items()
    ]])


async def language_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if await allowed(update):
        lang = language(update)
        await update.message.reply_text(text(lang, "language"), reply_markup=language_keyboard(lang))


async def on_language(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """A language button: save it and show the welcome message in that language."""
    query = update.callback_query
    await answer(query)
    if not await allowed(update):
        return
    value = query.data[2:]
    if value not in LANGUAGES:
        return
    USER_STORE.set_language(update.effective_user.id, value)
    log.info("user %s set language %s", update.effective_user.id, value)
    try:
        await query.edit_message_text(text(value, "start"), reply_markup=language_keyboard(value))
    except BadRequest as error:
        if "not modified" not in str(error).lower():  # the language already shown
            raise


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if await allowed(update):
        await update.message.reply_text(
            text(language(update), "help", limit=human_size(UPLOAD_LIMIT))
        )


async def resolves_publicly(url: str) -> bool:
    return await host_resolves_publicly(urlparse(url).hostname or "")


async def host_resolves_publicly(host: str) -> bool:
    if PROXY_URL:
        # The proxy resolves names, and local DNS may be missing or filtered (Iran
        # answers 10.10.34.36 for blocked sites), so local answers mean nothing.
        # The name itself was already checked by is_public_http_url.
        log.debug("skipping local DNS check for %s: the proxy resolves names", host)
        return True
    try:
        infos = await asyncio.to_thread(socket.getaddrinfo, host, None)
    except OSError as error:
        log.info("DNS lookup for %s failed (%s); rejecting", host, error)
        return False
    addresses = sorted({info[4][0] for info in infos})
    public = resolved_addresses_are_public(addresses)
    log.log(logging.DEBUG if public else logging.INFO, "%s resolves to %s (%s)", host, addresses, "public" if public else "NOT public")
    return public


async def media_is_public(info: dict) -> bool:
    """Redirects and format URLs must not lead into the server's own network either."""
    hosts = media_hosts(info)
    if not all(is_public_host(h) for h in hosts):
        log.info("rejected media: a host in %s is not public", sorted(hosts))
        return False
    return all(await asyncio.gather(*(host_resolves_publicly(h) for h in hosts)))


async def missing_sponsors(context: ContextTypes.DEFAULT_TYPE, user_id: int) -> list[str]:
    """Sponsor channels the user has not joined. A channel the bot cannot
    check (bot not an admin there, channel gone) is skipped, not enforced."""
    missing = []
    for channel in settings["sponsors"]:
        try:
            member = await context.bot.get_chat_member(channel, user_id)
        except Exception:  # noqa: BLE001
            log.warning("cannot check membership of %s; is the bot an admin there?", channel)
            continue
        if member.status in ("left", "kicked"):
            missing.append(channel)
    log.debug("user %s sponsor check: missing %s", user_id, missing)
    return missing


OVER_LIMIT, NO_HOST = "the file is over the size limit", "no file host took the file"


class TooBig(Exception):
    """The file is over link_limit(), given as the argument."""


class YtdlpLogger:
    """Sends yt-dlp's output to the bot log instead of the terminal."""

    too_big = False

    def debug(self, message: str) -> None:
        # yt-dlp skips a file over max_filesize without raising; this line is the only sign.
        if "larger than max-filesize" in message:
            self.too_big = True
        ytdlp_log.debug(message)

    info = debug

    def warning(self, message: str) -> None:
        ytdlp_log.warning(message)

    def error(self, message: str) -> None:
        # yt-dlp raises right after; the caller logs that failure at WARNING.
        ytdlp_log.debug(message)


def base_options(directory: str | None = None) -> dict:
    options: dict = {
        "quiet": True,
        "logger": YtdlpLogger(),
        "noprogress": True,
        "noplaylist": True,
        "playlist_items": "1",
        "socket_timeout": 30,
        "retries": 3,
        "restrictfilenames": False,
    }
    if directory:
        options["outtmpl"] = os.path.join(directory, "%(title).80s [%(id)s].%(ext)s")
    if COOKIES_FILE and os.path.exists(COOKIES_FILE):
        options["cookiefile"] = COOKIES_FILE
    if PROXY_URL:
        options["proxy"] = PROXY_URL
    return options


def probe(target: str) -> dict:
    started = time.monotonic()
    with yt_dlp.YoutubeDL(base_options()) as ydl:
        info = ydl.extract_info(target, download=False)
    if info and info.get("entries"):
        info = next(iter(info["entries"]), None)
    info = info or {}
    log.info(
        "probed %s in %.1fs: %s duration=%ss formats=%d",
        target, time.monotonic() - started, media_identity(info, target),
        info.get("duration"), len(info.get("formats") or []),
    )
    return info


def fetch_spotify(url: str) -> tuple[str, str] | None:
    response = httpx.get(
        url,
        headers={"User-Agent": "Mozilla/5.0 (compatible; RatatoskBot)"},
        proxy=PROXY_URL,
        timeout=15,
        follow_redirects=True,
    )
    log.debug("spotify page %s: HTTP %s, %d bytes", url, response.status_code, len(response.content))
    response.raise_for_status()
    page = response.content[:400_000].decode("utf-8", "replace")
    meta = parse_spotify_track(page)
    log.info("spotify track %s: %s", url, meta)
    return meta


# The query Twitter's own site uses for a profile page. Twitter changes the id now and then; if profile
# links start failing, copy the new one from the UserByScreenName request x.com makes in a browser.
TWITTER_PROFILE_QUERY = "gFItwaarqCVk6mXBeVywRA/UserByScreenName"


def fetch_profile(source: str, name: str) -> list[tuple[str, bytes]]:
    """(file name, content) of an account's avatar and, on Twitter, its banner."""
    with yt_dlp.YoutubeDL(base_options()) as ydl:
        if source == "twitter":
            variables = {
                "screenName": name,
                "withIdentity": True,  # without it the pictures are left out
                "__relay_internal__pv__xclientsfeaturesappviewercansendmoneyrelayprovider": False,
                "__relay_internal__pv__xclientsfeaturesappviewerisloggedinrelayprovider": False,
            }
            # yt-dlp's own Twitter client brings the guest token (or the cookies) along.
            urls = twitter_pictures(ydl.get_info_extractor("Twitter")._call_api(
                TWITTER_PROFILE_QUERY, name, query={"variables": json.dumps(variables)}, graphql=True
            ))
        else:
            # The profile page itself wants a login; the story page shows the picture without one.
            request = Request(f"https://www.instagram.com/stories/{name}/", extensions={"impersonate": ImpersonateTarget()})
            urls = instagram_pictures(ydl.urlopen(request).read().decode("utf-8", "replace"), name)
        if not urls:
            raise yt_dlp.utils.ExtractorError("no profile picture found", expected=True)
        files = []
        for kind, url in urls.items():
            response = ydl.urlopen(url)
            extension = mimetypes.guess_extension(response.headers.get_content_type()) or ".jpg"
            files.append((f"{name}_{kind}{extension}", response.read()))
    return files


async def send_profile(context: ContextTypes.DEFAULT_TYPE, user_id: int, lang: str | None, source: str, name: str, note) -> None:
    """Send an account's pictures as documents, because Telegram shrinks photos.
    Raises when they cannot be fetched."""
    busy_users.add(user_id)
    job = Job(user_id, source, "profile")
    try:
        started = time.monotonic()
        files = await asyncio.to_thread(fetch_profile, source, name)
        job.fetched(sum(len(content) for _, content in files), started)
        try:
            for filename, content in files:
                await context.bot.send_document(chat_id=note.chat_id, document=content, filename=filename)
        except TelegramError as error:
            log.warning("sending the pictures of %s profile %s failed: %s", source, name, error)
            job.done(error)
            await note.edit_text(text(lang, "failed"))
            return
        log.info("delivered %d pictures of %s profile %s to user %s", len(files), source, name, user_id)
        job.done()
    finally:
        busy_users.discard(user_id)
    with suppress(TelegramError):  # the pictures are already delivered
        await note.delete()


async def on_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await allowed(update) or not update.message:
        return
    user_id = update.effective_user.id
    url = extract_url(update.message.text or "")
    if not url:
        log.debug("user %s sent a message without a link", user_id)
        await update.message.reply_text(text(language(update), "no_link"))
        return
    log.info("user %s sent %s", user_id, url)
    await handle_link(context, user_id, language(update), update.message, url)


def remember_pending(context: ContextTypes.DEFAULT_TYPE, entry: dict) -> str:
    """Store `entry` under a short token for button callbacks, dropping expired ones."""
    token = secrets.token_urlsafe(6)
    pending = context.user_data.setdefault("pending", {})
    for key in [k for k, v in pending.items() if time.monotonic() - v["at"] > PENDING_SECONDS]:
        del pending[key]
    pending[token] = entry
    return token


async def handle_link(context: ContextTypes.DEFAULT_TYPE, user_id: int, lang: str | None, message, url: str) -> None:
    """Check `url` and offer the choices, replying to `message`."""
    if not is_public_http_url(url):
        log.info("rejected %s: not a public http(s) address", url)
        await message.reply_text(text(lang, "bad_link"))
        return
    if not await resolves_publicly(url):
        log.info("rejected %s: its name does not resolve to public addresses", url)
        await message.reply_text(text(lang, "bad_link"))
        return
    if settings["paused"]:
        await message.reply_text(text(lang, "paused"))
        return
    if source_of(url) in settings["disabled_sources"]:
        log.info("rejected %s: source %s is switched off", url, source_of(url))
        await message.reply_text(text(lang, "source_off"))
        return
    if user_id not in ADMINS:
        missing = await missing_sponsors(context, user_id)
        if missing:
            log.info("user %s has not joined sponsors %s", user_id, missing)
            token = remember_pending(context, {"link": url, "at": time.monotonic()})
            rows = [[InlineKeyboardButton(c, url=f"https://t.me/{c[1:]}")] for c in missing]
            rows.append([InlineKeyboardButton(text(lang, "joined_btn"), callback_data=f"j:{token}")])
            await message.reply_text(text(lang, "join_first"), reply_markup=InlineKeyboardMarkup(rows))
            return
    if time.monotonic() - last_request.get(user_id, 0) < COOLDOWN_SECONDS:
        log.info("user %s is in cooldown", user_id)
        await message.reply_text(text(lang, "cooldown"))
        return
    if user_id in busy_users:
        log.info("user %s already has a download running", user_id)
        await message.reply_text(text(lang, "busy"))
        return
    last_request[user_id] = time.monotonic()

    note = await message.reply_text(text(lang, "checking"))
    target = url
    spotify_name = None
    try:
        kind = spotify_kind(url)
        if kind:
            if kind != "track":
                log.info("rejected %s: spotify %s, only tracks are supported", url, kind)
                await note.edit_text(text(lang, "spotify_only_tracks"))
                return
            meta = await asyncio.to_thread(fetch_spotify, url)
            if not meta:
                record_event("spotify", "probe", "no track details on the Spotify page", user_id=user_id)
                await note.edit_text(text(lang, "spotify_none"))
                return
            spotify_name = f"{meta[1]} — {meta[0]}" if meta[1] else meta[0]
            target = spotify_search_query(meta[0], meta[1])
        elif name := profile_name(url):
            await send_profile(context, user_id, lang, source_of(url), name, note)
            return
        elif await send_direct_file(context, user_id, lang, url, note):
            return
        info = await asyncio.to_thread(probe, target)
    except Exception as error:  # noqa: BLE001 - any failure reads as "cannot read"
        # An error that is not yt-dlp's or the network's own is a crash, and its message alone does not say where.
        crashed = not isinstance(error, (yt_dlp.utils.YoutubeDLError, httpx.HTTPError))
        log.warning("probe failed for %s: %s", target, error, exc_info=crashed or log.isEnabledFor(logging.DEBUG))
        record_event(source_of(url), "probe", error, user_id=user_id)
        await note.edit_text(text(lang, "cannot_read"))
        return
    if not info:
        log.info("probe of %s found nothing", target)
        record_event(source_of(url), "probe", "nothing found at the link", user_id=user_id)
        await note.edit_text(text(lang, "cannot_read"))
        return
    if not await media_is_public(info):
        await note.edit_text(text(lang, "bad_link"))
        return
    duration = info.get("duration") or 0
    if duration and duration > MAX_MINUTES * 60:
        log.info("rejected %s: %ss is over %s minutes", target, duration, MAX_MINUTES)
        await note.edit_text(text(lang, "too_long", minutes=MAX_MINUTES))
        return

    entry = {
        "target": target,
        "identity": media_identity(info, target),
        "at": time.monotonic(),
        "title": info.get("title") or "",
        "source": source_of(url),
        "subtitles": subtitle_track(info, lang) if source_of(url) == "youtube" else None,
    }

    if spotify_name:
        choices = [Choice("audio")]
        heading = text(lang, "spotify_found", name=spotify_name)
    else:
        heights = offered_heights([f.get("height") for f in info.get("formats", [])])
        choices = [Choice("video", h) for h in heights]
        if not choices and any(f.get("vcodec") not in (None, "none") for f in info.get("formats", [])):
            choices = [Choice("video", None)]
        if choices and 0 < duration < GIF_MAX_SECONDS:
            choices.append(Choice("gif"))
        choices.append(Choice("audio"))
        if entry["subtitles"]:
            choices.append(Choice("subs"))
        heading = f"{info.get('title') or ''}\n\n{text(lang, 'choose')}".strip()

    choice = default_choice(USER_STORE.default_format(user_id), choices)
    if choice:
        log.info("user %s default %s for %s", user_id, choice, entry["identity"])
        await deliver(context, user_id, lang, entry, choice, note)
        return

    token = remember_pending(context, entry)
    log.debug("user %s offered %s for %s (token %s)", user_id, choices, target, token)
    rows = [[InlineKeyboardButton(label(lang, c), callback_data=c.encode(token))] for c in choices]
    await note.edit_text(heading, reply_markup=InlineKeyboardMarkup(rows))


@asynccontextmanager
async def showing(note, render):
    """Keep `note` showing render() while the block runs, refreshed every few seconds."""

    async def refresh() -> None:
        shown = None
        while True:
            try:
                body = render()
                if body != shown:
                    await note.edit_text(body)
                    shown = body
            except Exception as error:  # noqa: BLE001 - progress is best effort
                log.debug("status update failed: %s", error)
            await asyncio.sleep(PROGRESS_SECONDS)

    task = asyncio.create_task(refresh())
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


@asynccontextmanager
async def download_slot(note, lang: str | None):
    """Hold one of the MAX_DOWNLOADS slots, showing the place in the queue while
    waiting for it. Yields whether it had to wait."""
    waited = download_slots.locked()
    if waited:
        ticket = object()
        queue.append(ticket)
        try:
            async with showing(note, lambda: text(lang, "queued", position=queue.index(ticket) + 1)):
                await download_slots.acquire()
        finally:
            queue.remove(ticket)
    else:
        await download_slots.acquire()
    try:
        yield waited
    finally:
        download_slots.release()


def download_status(lang: str | None, progress: dict, key: str = "downloading") -> str:
    """The `key` message; `progress` holds yt-dlp progress-hook fields."""
    body = text(lang, key)
    if progress.get("downloaded_bytes"):
        total = progress.get("total_bytes") or progress.get("total_bytes_estimate")
        body += "\n" + progress_text(progress["downloaded_bytes"], total, progress.get("speed"), progress.get("eta"))
    return body


def progress_hook(progress: dict, status: dict) -> None:
    """yt-dlp's progress hook: keep `status` for the message, and add up the finished
    transfers (video and audio come separately) for the download speed."""
    progress.update(status)
    if status.get("status") == "finished" and status.get("elapsed"):
        size = status.get("downloaded_bytes") or status.get("total_bytes") or 0
        progress["fetched"] = progress.get("fetched", 0) + size
        progress["fetch_seconds"] = progress.get("fetch_seconds", 0) + status["elapsed"]


class Job:
    """One delivery, measured for the statistics and saved by done()."""

    def __init__(self, user_id: int, source: str, kind: str):
        self.user_id, self.source, self.kind = user_id, source, kind
        self.started, self.waited, self.cached, self.progress = time.monotonic(), 0.0, False, {}

    async def take_slot(self, slot: AsyncExitStack, note, lang: str | None) -> bool:
        """Put a download slot on `slot`, timing the queue. Whether it had to wait."""
        asked = time.monotonic()
        waited = await slot.enter_async_context(download_slot(note, lang))
        self.waited = time.monotonic() - asked
        return waited

    def fetched(self, size: int, started: float) -> None:
        self.progress.update(fetched=size, fetch_seconds=time.monotonic() - started)

    def done(self, error: object = None) -> None:
        record_event(
            self.source, self.kind, error, user_id=self.user_id, cached=self.cached,
            size=self.progress.get("fetched", 0), transfer=self.progress.get("fetch_seconds", 0),
            waited=self.waited, seconds=time.monotonic() - self.started,
        )


def track(progress: dict, done: int, total: int, started: float) -> None:
    """Fill `progress` the way a yt-dlp progress hook does, from the bytes done so far."""
    speed = done / max(time.monotonic() - started, 0.001)
    eta = (total - done) / speed if total > done else None
    progress.update(downloaded_bytes=done, total_bytes=total, speed=speed, eta=eta)


class CountingFile(io.FileIO):
    """A file that records how much of it has been read, so an upload can show progress."""

    def __init__(self, path: Path, progress: dict):
        super().__init__(path)
        self.progress, self.size, self.started = progress, os.fstat(self.fileno()).st_size, time.monotonic()

    def read(self, size: int = -1) -> bytes:
        chunk = super().read(size)
        track(self.progress, self.tell(), self.size, self.started)
        return chunk


def upload_status(lang: str | None, path: Path):
    # shortcut: elapsed time only, because python-telegram-bot reads the whole file before sending.
    size, started = human_size(path.stat().st_size), time.monotonic()
    return lambda: text(lang, "uploading", size=size, elapsed=clock(time.monotonic() - started))


class BadLink(Exception):
    """A redirect led to an address inside the server's own network."""


async def send_direct_file(context: ContextTypes.DEFAULT_TYPE, user_id: int, lang: str | None, url: str, note) -> bool:
    """Download `url` and send it as a document when it is a file, not a web page.
    False for pages and for links that fail before any file shows up, so yt-dlp can try them."""
    directory = tempfile.mkdtemp(prefix="ratatosk-")
    busy_users.add(user_id)
    job = Job(user_id, source_of(url), "file")
    found = False
    slot = AsyncExitStack()  # a download slot, taken once the link turns out to be a file
    has_slot = False
    try:
        async with httpx.AsyncClient(
            proxy=PROXY_URL, timeout=30, headers={"User-Agent": "Mozilla/5.0 (compatible; RatatoskBot)"}
        ) as client:
            for _ in range(6):
                async with client.stream("GET", url) as response:
                    if response.is_redirect:
                        # Followed by hand so every hop gets the same public-address check.
                        url = str(response.url.join(response.headers.get("location", "")))
                        if not is_public_http_url(url) or not await resolves_publicly(url):
                            raise BadLink(url)
                        continue
                    if not response.is_success or not is_direct_file(response.headers.get("content-type")):
                        log.debug("%s is not a direct file (HTTP %s, %s)", url, response.status_code, response.headers.get("content-type"))
                        return False
                    found = True
                    size = int(response.headers.get("content-length") or 0)
                    limit = link_limit(directory)
                    if size > limit:
                        raise TooBig(limit)
                    if not has_slot:
                        has_slot = True
                        queued = download_slots.locked()
                        if queued:
                            await response.aclose()  # not held open while waiting in the queue
                        await job.take_slot(slot, note, lang)
                        if queued:
                            continue  # ask again now that it is our turn
                    path = Path(directory) / direct_file_name(url, response.headers.get("content-disposition"))
                    log.info("downloading direct file %s (%s)", url, human_size(size) if size else "unknown size")
                    written = 0
                    progress: dict = {}
                    started = time.monotonic()
                    async with showing(note, partial(download_status, lang, progress)):
                        with path.open("wb") as handle:
                            async for chunk in response.aiter_bytes():
                                written += len(chunk)
                                if written > limit:  # Content-Length can be missing or wrong
                                    raise TooBig(limit)
                                handle.write(chunk)
                                track(progress, written, size, started)
                    job.fetched(written, started)
                    break
            else:
                return False  # too many redirects; let yt-dlp have a go
        if written > UPLOAD_LIMIT:
            job.done(None if await send_as_link(note, lang, path) else NO_HOST)
            return True
        async with showing(note, upload_status(lang, path)):
            with path.open("rb") as handle:
                await context.bot.send_document(chat_id=note.chat_id, document=handle, filename=path.name)
        log.info("delivered direct file %s (%s) to user %s", path.name, human_size(written), user_id)
        job.done()
        await note.delete()
    except BadLink as error:
        log.info("rejected %s: redirect to a non-public address %s", url, error)
        await note.edit_text(text(lang, "bad_link"))
    except TooBig as error:
        log.info("direct file %s is over the link limit", url)
        job.done(OVER_LIMIT)
        await note.edit_text(text(lang, "file_too_big", limit=human_size(error.args[0])))
    except Exception as error:  # noqa: BLE001
        if not found:
            log.debug("direct file check of %s failed: %r", url, error)
            return False
        log.warning("direct file %s failed: %s", url, error, exc_info=log.isEnabledFor(logging.DEBUG))
        job.done(error)
        try:
            await note.edit_text(text(lang, "failed"))
        except Exception:  # noqa: BLE001
            pass
    finally:
        await slot.aclose()
        shutil.rmtree(directory, ignore_errors=True)
        busy_users.discard(user_id)
    return True


LINK_SECONDS = 3 * 86400  # Litterbox is asked to keep files this long; Gofile keeps them longer
# Tried in order: host -> (upload address, file field, other fields, largest file or None, start of its links).
FILE_HOSTS = {
    "Litterbox": (
        "https://litterbox.catbox.moe/resources/internals/api.php", "fileToUpload",
        {"reqtype": "fileupload", "time": f"{LINK_SECONDS // 3600}h"}, 1000**3, "https://litter.catbox.moe/",
    ),
    "Gofile": ("https://upload.gofile.io/uploadfile", "file", {}, None, "https://gofile.io/d/"),
}
LINK_MARGIN = 3600  # a link about to expire is renewed instead of handed out
LINK_LIMIT = int(os.environ.get("LINK_LIMIT_MB", "4096")) * 1024 * 1024
CLOUD_API_LIMIT = 20 * 1024 * 1024  # Telegram's own cap on bot downloads without a local Bot API server
FILES = filters.Document.ALL | filters.VIDEO | filters.AUDIO | filters.PHOTO | filters.VOICE | filters.ANIMATION


def link_limit(directory: str) -> int:
    """The largest file to download into `directory`; over UPLOAD_LIMIT it goes out as a link.
    Merging needs room for the video and audio twice, hence 40% of the free space."""
    return max(UPLOAD_LIMIT, min(LINK_LIMIT, shutil.disk_usage(directory).free * 2 // 5))


def attachment_of(message):
    """The file in a message; the largest size of a photo."""
    attachment = message.effective_attachment
    return attachment[-1] if isinstance(attachment, (list, tuple)) else attachment


def attachment_name(attachment) -> str:
    extension = mimetypes.guess_extension(getattr(attachment, "mime_type", None) or "image/jpeg") or ""
    return safe_filename(getattr(attachment, "file_name", None) or f"{attachment.file_unique_id}{extension}")


def upload_to(host: str, path: Path, progress: dict) -> str:
    endpoint, field, fields, max_size, link_start = FILE_HOSTS[host]
    if max_size and path.stat().st_size > max_size:
        raise RuntimeError(f"file is over its {human_size(max_size)} limit")
    # Litterbox answers 500 to names that are not ASCII, and renames every file anyway.
    name = f"file{path.suffix}" if host == "Litterbox" else path.name
    # httpx streams the file in chunks, so the bytes read are the bytes sent.
    with CountingFile(path, progress) as handle:
        response = httpx.post(endpoint, data=fields, files={field: (name, handle)}, proxy=PROXY_URL, timeout=600)
    response.raise_for_status()
    link = re.search(re.escape(link_start) + r"[\w./-]+", response.text)  # plain text or inside JSON
    if not link:
        raise RuntimeError(f"no link in its answer: {response.text[:100]!r}")
    return link.group(0)


def upload_file(path: Path, progress: dict | None = None) -> str:
    """A download link from the first of FILE_HOSTS that takes the file."""
    for host in FILE_HOSTS:
        try:
            url = upload_to(host, path, {} if progress is None else progress)
        except Exception as error:  # noqa: BLE001 - the next host may work
            log.warning("%s upload of %s failed: %s", host, path.name, error)
        else:
            log.info("uploaded %s to %s", path.name, host)
            return url
    raise RuntimeError(NO_HOST)


def shorten(url: str) -> str:
    """The xl.gl short link for `url`; `url` itself when shortening is off or fails."""
    if not (XLGL_API_KEY and settings["shorten"]):
        return url
    try:
        response = httpx.get("https://xl.gl/api", params={"api": XLGL_API_KEY, "url": url}, proxy=PROXY_URL, timeout=15)
        answer = response.json()
        short = answer.get("shortenedUrl") or ""
        if answer.get("status") == "success" and short.startswith("https://xl.gl/"):
            return short
        log.warning("xl.gl did not shorten the link: %s", answer.get("message"))
    except Exception as error:  # noqa: BLE001 - the long link still works
        log.warning("xl.gl failed: %s", error)
    return url


async def temp_link(note, lang: str | None, path: Path) -> tuple[str, int]:
    """Upload `path` to a file host, showing progress in `note`: the link and when it expires."""
    progress: dict = {}
    async with showing(note, partial(download_status, lang, progress, "link_making")):
        url = await asyncio.to_thread(upload_file, path, progress)
    return url, int(time.time()) + LINK_SECONDS


def expiry_text(expires_at: int) -> str:
    return time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(expires_at))


async def send_as_link(note, lang: str | None, path: Path) -> bool:
    """Turn `note` into a download link to a file too big for Telegram. False when every host fails."""
    size = human_size(path.stat().st_size)
    try:
        url, expires_at = await temp_link(note, lang, path)
    except Exception as error:  # noqa: BLE001
        log.warning("making a link to %s (%s) failed: %s", path.name, size, error, exc_info=log.isEnabledFor(logging.DEBUG))
        await note.edit_text(text(lang, "big_link_failed", size=size))
        return False
    url = await asyncio.to_thread(shorten, url)
    await note.edit_text(text(lang, "big_link", size=size, url=url, expires=expiry_text(expires_at)))
    log.info("sent %s (%s) as a download link", path.name, size)
    return True


async def on_file(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """A file sent to the bot: answer with a download link to it."""
    if not await allowed(update) or not update.message:
        return
    lang = language(update)
    user_id = update.effective_user.id
    if settings["paused"]:
        await update.message.reply_text(text(lang, "paused"))
        return
    if user_id in busy_users:
        await update.message.reply_text(text(lang, "busy"))
        return
    attachment = attachment_of(update.message)
    log.info("user %s sent file %s (%s)", user_id, attachment.file_unique_id, human_size(attachment.file_size or 0))
    if (attachment.file_size or 0) > LINK_LIMIT:
        await update.message.reply_text(text(lang, "link_too_big", limit=human_size(LINK_LIMIT)))
        return
    note = await update.message.reply_text(text(lang, "link_making"))
    await send_file_link(context, user_id, lang, attachment.file_unique_id, note, update.message)


async def on_file_link(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """The button under a link: the same link while it lasts, else a new upload."""
    query = update.callback_query
    if not await allowed(update):
        await answer(query)
        return
    lang = language(update)
    user_id = update.effective_user.id
    if settings["paused"] or user_id in busy_users:
        await answer(query, text(lang, "paused" if settings["paused"] else "busy"))
        return
    await answer(query)
    await send_file_link(context, user_id, lang, query.data[2:], query.message)


async def send_file_link(context: ContextTypes.DEFAULT_TYPE, user_id: int, lang: str | None, unique_id: str, note, message=None) -> None:
    """Show a working download link to the file in `note`. A new file is first
    forwarded to the cache group, the copy it is fetched from again once its link expires."""
    busy_users.add(user_id)
    directory = tempfile.mkdtemp(prefix="ratatosk-")
    slot = AsyncExitStack()
    job = Job(user_id, "upload", "link")
    try:
        row = USER_STORE.file_link(context.bot.id, unique_id)
        if row and row["expires_at"] - LINK_MARGIN > time.time():
            log.info("file %s: link still valid", unique_id)
            job.cached = True
        else:
            if not row:
                if message is None:  # a button for a file the database does not know
                    await note.edit_text(text(lang, "link_unknown"))
                    return
                source = message
                if CACHE_CHAT_ID:
                    try:
                        source = await message.forward(CACHE_CHAT_ID)
                    except Exception:  # noqa: BLE001 - still answer if the cache group fails
                        log.exception("forwarding file %s to the cache group failed", unique_id)
                attachment = attachment_of(source)
                row = {"chat_id": source.chat_id, "message_id": source.message_id,
                       "file_id": attachment.file_id, "file_name": attachment_name(attachment)}
            else:
                await note.edit_text(text(lang, "link_making"))
            if await job.take_slot(slot, note, lang):
                await note.edit_text(text(lang, "link_making"))
            path = Path(directory) / row["file_name"]
            started = time.monotonic()
            file = await context.bot.get_file(row["file_id"])
            await file.download_to_drive(path)
            job.fetched(path.stat().st_size, started)
            row["url"], row["expires_at"] = await temp_link(note, lang, path)
            USER_STORE.put_file_link(context.bot.id, unique_id, row["chat_id"], row["message_id"], row["file_id"],
                                     row["file_name"], row["url"], row["expires_at"])
            log.info("file %s turned into a link (%s)", unique_id, human_size(path.stat().st_size))
        expires = expiry_text(row["expires_at"])
        again = InlineKeyboardMarkup([[InlineKeyboardButton(text(lang, "link_again_btn"), callback_data=f"f:{unique_id}")]])
        try:
            url = await asyncio.to_thread(shorten, row["url"])
            await note.edit_text(text(lang, "file_link", url=url, expires=expires), reply_markup=again)
        except BadRequest as error:
            if "not modified" not in str(error).lower():  # the button under a link that still works
                raise
        job.done()
    except Exception as error:  # noqa: BLE001
        log.warning("file link for %s failed: %s", unique_id, error, exc_info=log.isEnabledFor(logging.DEBUG))
        job.done(error)
        refused = isinstance(error, BadRequest) and "file is too big" in str(error).lower()
        try:
            await note.edit_text(text(lang, "link_refused" if refused else "failed"))
        except Exception:  # noqa: BLE001
            pass
    finally:
        await slot.aclose()
        shutil.rmtree(directory, ignore_errors=True)
        busy_users.discard(user_id)


def label(lang: str | None, choice: Choice) -> str:
    if choice.kind == "audio":
        return text(lang, "audio_btn")
    if choice.kind == "gif":
        return text(lang, "gif_btn")
    if choice.kind == "subs":
        return text(lang, "subs_btn")
    return text(lang, "video_btn", height=choice.height) if choice.height else text(lang, "best_btn")


def download(
    target: str, choice: Choice, directory: str, subtitles: tuple[str, bool] | None = None, progress: dict | None = None
) -> Path:
    options = base_options(directory)
    limit = link_limit(directory)
    options["max_filesize"] = limit
    if progress is not None:
        options["progress_hooks"] = [partial(progress_hook, progress)]  # runs in the download thread; the bot reads it
    if choice.kind == "subs":
        language, auto = subtitles
        options.update({
            "skip_download": True,
            "writeautomaticsub" if auto else "writesubtitles": True,
            "subtitleslangs": [language],
            "postprocessors": [{"key": "FFmpegSubtitlesConvertor", "format": "srt", "when": "before_dl"}],
        })
    elif choice.kind == "audio":
        options["format"] = "bestaudio[ext=m4a]/bestaudio/best"
    elif choice.kind == "gif":
        options["format"] = "bv*[height<=480]/b[height<=480]/b"  # the sound is dropped anyway
    else:
        options["format"] = video_format(choice.height)
        options["merge_output_format"] = "mp4"
    log.info("downloading %s as %s (format %s)", target, choice, options.get("format", subtitles))
    started = time.monotonic()
    with yt_dlp.YoutubeDL(options) as ydl:
        ydl.extract_info(target, download=True)
    if options["logger"].too_big:  # a merge may leave only the other half behind
        raise TooBig(limit)
    files = sorted(Path(directory).iterdir(), key=lambda p: p.stat().st_size, reverse=True)
    log.debug("download folder holds %s", [(f.name, f.stat().st_size) for f in files])
    files = [f for f in files if f.suffix not in (".part", ".ytdl", ".json")]
    if not files:
        raise RuntimeError("nothing downloaded")
    log.info("downloaded %s in %.1fs: %s", target, time.monotonic() - started, human_size(files[0].stat().st_size))
    return to_gif(files[0]) if choice.kind == "gif" else files[0]


def to_gif(path: Path) -> Path:
    """Telegram shows a silent H.264 MP4 as a GIF; real .gif files are larger and
    Telegram converts them anyway."""
    out = path.with_suffix(".gif.mp4")
    subprocess.run(
        [
            "ffmpeg", "-v", "error", "-y", "-i", str(path), "-t", str(GIF_MAX_SECONDS), "-an",
            "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
            "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2", "-movflags", "+faststart", str(out),
        ],
        check=True, capture_output=True, timeout=120,
    )
    return out


async def send_file(context: ContextTypes.DEFAULT_TYPE, chat_id: int, path: Path, choice: Choice, title: str):
    name = safe_filename(path.name)
    with path.open("rb") as handle:
        if choice.kind == "audio":
            return await context.bot.send_audio(chat_id=chat_id, audio=handle, filename=name, title=title[:60] or None)
        if choice.kind == "gif":
            return await context.bot.send_animation(chat_id=chat_id, animation=handle, filename=name)
        if choice.kind == "subs":
            return await context.bot.send_document(chat_id=chat_id, document=handle, filename=name)
        return await context.bot.send_video(chat_id=chat_id, video=handle, filename=name, supports_streaming=True)


async def on_choice(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not await allowed(update):
        await answer(query)
        return
    lang = language(update)
    user_id = update.effective_user.id
    # Checked before taking the entry, so these buttons still work after the running download.
    if settings["paused"] or user_id in busy_users:
        await answer(query, text(lang, "paused" if settings["paused"] else "busy"))
        return
    decoded = decode_choice(query.data)
    pending = context.user_data.get("pending", {})
    entry = pending.get(decoded[1]) if decoded else None
    if not entry or "identity" not in entry or time.monotonic() - entry["at"] > PENDING_SECONDS:
        log.info("user %s pressed an expired or unknown choice", user_id)
        await answer(query)
        await query.edit_message_text(text(lang, "expired"))
        return
    await answer(query)
    # A second tap during the await above finds the entry gone and leaves the status alone.
    if pending.pop(decoded[1], None) is None:
        return
    choice = decoded[0]
    log.info("user %s chose %s for %s", user_id, choice, entry["identity"])
    await deliver(context, user_id, lang, entry, choice, query.message)


async def on_joined(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """The "I joined" button under the sponsor prompt: check again, then handle the link."""
    query = update.callback_query
    if not await allowed(update):
        await answer(query)
        return
    lang = language(update)
    user_id = update.effective_user.id
    entry = context.user_data.get("pending", {}).get(query.data[2:])
    if not entry or "link" not in entry or time.monotonic() - entry["at"] > PENDING_SECONDS:
        await answer(query)
        await query.edit_message_text(text(lang, "expired"))
        return
    if await missing_sponsors(context, user_id):
        await answer(query, text(lang, "join_first"))
        return
    await answer(query)
    if context.user_data["pending"].pop(query.data[2:], None) is None:
        return  # a second tap already took it
    await query.message.delete()
    await handle_link(context, user_id, lang, query.message, entry["link"])


async def deliver(context: ContextTypes.DEFAULT_TYPE, user_id: int, lang: str | None, entry: dict, choice: Choice, note) -> None:
    """Download `choice` and send it, using `note` (the bot's status message) for progress."""
    if user_id in busy_users:
        log.info("user %s already has a download running", user_id)
        await note.reply_text(text(lang, "busy"))
        return
    cache_key = media_cache_key(entry["identity"], choice)
    if choice.kind == "subs":  # the language depends on who asked
        cache_key += f":{entry['subtitles'][0]}"
    busy_users.add(user_id)
    job = Job(user_id, entry["source"], choice.kind)
    delivered = False
    try:
        if MEDIA_CACHE:
            try:
                message_id = MEDIA_CACHE.get(cache_key)
            except Exception:  # noqa: BLE001 - cache must not block downloads
                log.exception("cache lookup failed")
                message_id = None
            log.info("cache %s for %s", "hit" if message_id is not None else "miss", cache_key)
            if message_id is not None:
                try:
                    await context.bot.copy_message(
                        chat_id=user_id,
                        from_chat_id=MEDIA_CACHE.chat_id,
                        message_id=message_id,
                    )
                    delivered = job.cached = True
                    job.done()
                    await note.delete()
                    return
                except Exception as error:  # noqa: BLE001 - cache message may be deleted
                    log.warning("cache entry %s unavailable: %s", message_id, error)
                    # A bot missing from the cache group must not drop entries the other bots can use.
                    if not isinstance(error, Forbidden) and "chat not found" not in str(error).lower():
                        try:
                            MEDIA_CACHE.delete(cache_key)
                        except Exception:  # noqa: BLE001
                            log.exception("cache cleanup failed")

        directory = tempfile.mkdtemp(prefix="ratatosk-")
        slot = AsyncExitStack()
        try:
            await job.take_slot(slot, note, lang)
            try:
                async with showing(note, partial(download_status, lang, job.progress)):
                    path = await asyncio.to_thread(
                        download, entry["target"], choice, directory, entry.get("subtitles"), job.progress
                    )
            except TooBig as error:
                log.info("%s is over the link limit for %s", entry["target"], choice)
                job.done(OVER_LIMIT)
                await note.edit_text(text(lang, "too_big", limit=human_size(error.args[0])))
                return
            except Exception as error:  # noqa: BLE001
                log.warning("download of %s failed: %s", entry["target"], error, exc_info=log.isEnabledFor(logging.DEBUG))
                job.done(error)
                await note.edit_text(text(lang, "failed"))
                return
            if path.stat().st_size > UPLOAD_LIMIT:
                delivered = await send_as_link(note, lang, path)
                job.done(None if delivered else NO_HOST)
                return
            name = safe_filename(path.name)
            log.info("uploading %s (%s) to user %s", name, human_size(path.stat().st_size), user_id)
            started = time.monotonic()
            async with showing(note, upload_status(lang, path)):
                if MEDIA_CACHE:
                    try:
                        cached = await send_file(context, MEDIA_CACHE.chat_id, path, choice, entry["title"])
                        MEDIA_CACHE.put(cache_key, cached.message_id)
                        await context.bot.copy_message(
                            chat_id=user_id,
                            from_chat_id=MEDIA_CACHE.chat_id,
                            message_id=cached.message_id,
                        )
                    except Exception:  # noqa: BLE001 - still deliver if cache fails
                        log.exception("cache delivery failed")
                        await send_file(context, note.chat_id, path, choice, entry["title"])
                else:
                    await send_file(context, note.chat_id, path, choice, entry["title"])
            delivered = True
            log.info("delivered %s to user %s in %.1fs", name, user_id, time.monotonic() - started)
            job.done()
            await note.delete()
        finally:
            await slot.aclose()
            shutil.rmtree(directory, ignore_errors=True)
    except Exception as error:  # noqa: BLE001
        log.exception("sending failed")
        if delivered:  # only the cleanup after delivery failed
            return
        job.done(error)
        try:
            await note.edit_text(text(lang, "failed"))
        except Exception:  # noqa: BLE001
            pass
    finally:
        busy_users.discard(user_id)


def format_label(lang: str | None, value: str) -> str:
    if value == "ask":
        return text(lang, "ask_btn")
    if value == "audio":
        return label(lang, Choice("audio"))
    return label(lang, Choice("video", int(value) if value.isdigit() else None))


async def settings_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await allowed(update):
        return
    lang = language(update)
    current = USER_STORE.default_format(update.effective_user.id) or "ask"
    rows = [
        [InlineKeyboardButton(("✅ " if value == current else "") + format_label(lang, value), callback_data=f"s:{value}")]
        for value in DEFAULT_FORMATS
    ]
    await update.message.reply_text(text(lang, "settings"), reply_markup=InlineKeyboardMarkup(rows))


async def on_setting(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await answer(query)
    if not await allowed(update):
        return
    value = query.data[2:]
    if value not in DEFAULT_FORMATS:
        return
    lang = language(update)
    USER_STORE.set_default_format(update.effective_user.id, None if value == "ask" else value)
    log.info("user %s set default format %s", update.effective_user.id, value)
    await query.edit_message_text(text(lang, "settings_saved", choice=format_label(lang, value)))


def record_event(source: str, kind: str, error: object = None, **measured) -> None:
    try:
        USER_STORE.record_event(source, kind, None if error is None else error_label(error), **measured)
    except Exception:  # noqa: BLE001 - stats must not block delivery
        log.exception("recording statistics failed")


def save() -> str:
    try:
        save_settings(STATE_FILE, settings)
    except OSError:
        log.exception("saving settings failed")
        return "⚠️ Could not save; this change is lost on restart."
    return ""


def table(rows: list[tuple]) -> str:
    """Rows as a monospace block: numbers right-aligned, text left-aligned."""
    widths = [max(len(str(row[i])) for row in rows) for i in range(len(rows[0]))]
    lines = (
        "  ".join(str(v).rjust(w) if isinstance(v, int) else str(v).ljust(w) for v, w in zip(row, widths)).rstrip()
        for row in rows
    )
    return "<pre>" + html.escape("\n".join(lines)) + "</pre>"


def admin_view(notice: str = "") -> tuple[str, InlineKeyboardMarkup]:
    now = int(time.time())
    uptime = int(now - started_at)
    total_users, active_day = USER_STORE.user_counts(now - 86400)
    _, active_week = USER_STORE.user_counts(now - 7 * 86400)
    downloads = USER_STORE.download_stats()
    disabled = settings["disabled_sources"]
    sources = [(name, *downloads.get(name, (0, 0)), "off" if name in disabled else "on") for name in SOURCES]
    sponsors = settings["sponsors"]
    lines = [
        *([html.escape(notice), ""] if notice else []),
        "<b>🐿 Ratatosk admin</b>",
        "",
        "<b>⚙️ Status</b>",
        table([
            ("Uptime", f"{uptime // 86400}d {uptime % 86400 // 3600}h {uptime % 3600 // 60}m"),
            ("yt-dlp", yt_dlp.version.__version__),
            ("Downloads", "paused" if settings["paused"] else "on"),
            ("Running", len(busy_users)),
            ("Proxy", "on" if PROXY_URL else "off"),
            ("Short links", ("on" if settings["shorten"] else "off") if XLGL_API_KEY else "no key"),
            ("Upload limit", human_size(UPLOAD_LIMIT)),
            ("Access", f"{len(ALLOWED)} users" if ALLOWED else "everyone"),
        ]),
        "<b>👥 Users</b>",
        table([("Total", total_users), ("Active today", active_day), ("Active this week", active_week)]),
        "<b>📥 Downloads</b>",
        table([
            ("source", "ok", "failed", ""),
            *sources,
            ("total", sum(s[1] for s in sources), sum(s[2] for s in sources), ""),
        ]),
        "<b>📣 Sponsors</b>",
        html.escape(" ".join(sponsors)) if sponsors else "none",
        "",
        (
            "<i>Tap a source or short links to turn it on or off, a sponsor to remove it.\n"
            "Add a sponsor: /sponsor add @channel (the bot must be an admin there).</i>"
        ),
    ]
    toggles = [
        InlineKeyboardButton(f"{'🔴' if name in disabled else '🟢'} {name}", callback_data=f"p:src:{name}")
        for name in SOURCES
    ]
    keyboard = [toggles[i:i + 3] for i in range(0, len(toggles), 3)]
    if XLGL_API_KEY:
        state = "🟢" if settings["shorten"] else "🔴"
        keyboard.append([InlineKeyboardButton(f"{state} short links (xl.gl)", callback_data="p:short")])
    keyboard.append([InlineKeyboardButton("▶️ Resume downloads" if settings["paused"] else "⏸ Pause downloads", callback_data="p:pause")])
    keyboard += [[InlineKeyboardButton(f"✖ {c}", callback_data=f"p:rm:{c}")] for c in sponsors]
    keyboard.append([
        InlineKeyboardButton("📢 Broadcast", callback_data="b:new"),
        InlineKeyboardButton("🔄 Refresh", callback_data="p:ref"),
    ])
    return "\n".join(lines), InlineKeyboardMarkup(keyboard)


async def admin_panel(update: Update, context: ContextTypes.DEFAULT_TYPE, notice: str = "") -> None:
    body, keyboard = admin_view(notice)
    await update.message.reply_text(body, parse_mode=ParseMode.HTML, reply_markup=keyboard)


def change_setting(who: str, action: str, value: str) -> str:
    """Apply one admin change, from /admin or the TUI, and say what happened; '' when there is nothing to change."""
    if action == "src" and value in SOURCES:
        disabled = [s for s in settings["disabled_sources"] if s != value]
        if value not in settings["disabled_sources"]:
            disabled.append(value)
        settings["disabled_sources"] = disabled
        notice = f"{value} is now {'off' if value in disabled else 'on'}."
    elif action == "short" and XLGL_API_KEY:
        settings["shorten"] = not settings["shorten"]
        notice = f"Short links are now {'on' if settings['shorten'] else 'off'}."
    elif action == "pause":
        settings["paused"] = not settings["paused"]
        notice = f"Downloads are now {'paused' if settings['paused'] else 'on'}."
    elif action == "rm" and value in settings["sponsors"]:
        settings["sponsors"].remove(value)
        notice = f"Removed {value}."
    else:
        return ""
    log.info("%s changed a setting: %s", who, notice)
    return save() or notice


async def on_admin(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if update.effective_user.id not in ADMINS:  # callback_data is user input; the panel may be forwarded
        await answer(query)
        return
    action, _, value = query.data[2:].partition(":")
    notice = change_setting(f"admin {update.effective_user.id}", action, value)
    await answer(query, notice or None)
    body, keyboard = admin_view()
    try:
        await query.edit_message_text(body, parse_mode=ParseMode.HTML, reply_markup=keyboard)
    except BadRequest as error:
        if "not modified" not in str(error).lower():  # a double tap or an unchanged refresh
            raise


async def admin_sponsor(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    action = context.args[0].lower() if context.args else ""
    channel = normalize_channel(context.args[1]) if len(context.args) == 2 else None
    if action not in ("add", "remove") or not channel:
        await update.message.reply_text("Usage: /sponsor add|remove @channel")
        return
    if action == "remove":
        if channel not in settings["sponsors"]:
            await update.message.reply_text(f"{channel} is not a sponsor.")
            return
        settings["sponsors"].remove(channel)
        log.info("admin %s removed sponsor %s", update.effective_user.id, channel)
        await admin_panel(update, context, save() or f"✅ Removed {channel}.")
        return
    if channel in settings["sponsors"]:
        await update.message.reply_text(f"{channel} is already a sponsor.")
        return
    try:  # membership can only be checked where the bot is an admin
        await context.bot.get_chat_member(channel, update.effective_user.id)
    except Exception:  # noqa: BLE001
        await update.message.reply_text(
            f"Cannot check members of {channel}. Make the bot an admin of the channel first."
        )
        return
    settings["sponsors"].append(channel)
    log.info("admin %s added sponsor %s", update.effective_user.id, channel)
    await admin_panel(update, context, save() or f"✅ Added {channel}.")


BEAT_SECONDS = 5  # how often the TUI's view of the bot is refreshed
TELEGRAM_CHECK_SECONDS = 30


def live_status(apps: list[Application]) -> dict:
    """What the TUI shows about the running bot."""
    return {
        "settings": settings, "short_links": bool(XLGL_API_KEY), "yt_dlp": yt_dlp.version.__version__,
        "running": max(0, len(busy_users) - len(queue)), "queued": len(queue), "slots": MAX_DOWNLOADS,
        "bots": {str(app.bot.id): app.bot.username for app in apps},
    }


async def run_command(bot, action: str, value: str) -> str:
    """Do what the TUI asked for; the answer is shown there."""
    if action != "sponsor":
        return change_setting("TUI", action, value) or "Nothing to change."
    channel = normalize_channel(value)
    if not channel:
        return f"{value} is not a public channel name."
    if channel in settings["sponsors"]:
        return f"{channel} is already a sponsor."
    try:  # membership can only be checked where the bot is an admin
        member = await bot.get_chat_member(channel, bot.id, read_timeout=10, connect_timeout=10)
    except TelegramError:
        member = None
    if not member or member.status != "administrator":
        return f"Make the bot an admin of {channel} first."
    settings["sponsors"].append(channel)
    log.info("TUI added sponsor %s", channel)
    return save() or f"Added {channel}."


async def heartbeat(apps: list[Application]) -> None:
    """Report to the TUI and carry out its commands. Returns only when it asks for a restart.
    The database is used in threads, because a slow disk must not hold up the bots."""
    beat_at = 0.0
    while True:
        try:
            commands = await asyncio.to_thread(USER_STORE.take_commands)
            for command_id, action, value in commands:
                if action == "restart":
                    log.info("TUI asked for a restart")
                    await asyncio.to_thread(USER_STORE.finish_command, command_id, "Restarting once running downloads end.")
                    return
                result = await run_command(apps[0].bot, action, value)
                await asyncio.to_thread(USER_STORE.finish_command, command_id, result)
            if commands or time.monotonic() - beat_at >= BEAT_SECONDS:
                await asyncio.to_thread(USER_STORE.beat, live_status(apps))
                beat_at = time.monotonic()
        except Exception as error:  # noqa: BLE001 - the bots work without the TUI
            log.warning("heartbeat failed: %s", error)
        await asyncio.sleep(1)


async def watch_telegram(bot) -> None:
    """Record when Telegram cannot be reached. One bot is enough: they share the network."""
    while True:
        reachable = True
        try:
            await bot.get_me(read_timeout=10, connect_timeout=10)
        except NetworkError:
            reachable = False
        except Exception as error:  # noqa: BLE001 - an answer, even a refusal, means it is reachable
            log.debug("Telegram check: %s", error)
        try:
            await asyncio.to_thread(USER_STORE.telegram_reachable, reachable)
        except Exception as error:  # noqa: BLE001
            log.warning("recording Telegram's state failed: %s", error)
        await asyncio.sleep(TELEGRAM_CHECK_SECONDS if reachable else TELEGRAM_CHECK_SECONDS / 3)


BROADCAST_RATE = 25  # messages a second, under Telegram's ~30/s bulk limit
broadcast_lock = asyncio.Lock()  # one broadcast or deletion at a time shares the rate
BROADCAST_PROMPT = (
    "<b>📢 New broadcast</b>\n"
    "Send the message for all users of this bot: text, a photo, video or file with a caption, "
    "or forward a message here.\n"
    "<i>Albums are not supported; only one of their items would be sent.</i>"
)
BUTTONS_PROMPT = (
    "<b>➕ Buttons</b>\n"
    "One row per line, <code> | </code> between buttons in a row:\n"
    "<pre>Website - https://example.com\nChannel - https://t.me/name | Bot - https://t.me/name_bot</pre>"
)
CANCEL_KEYBOARD = InlineKeyboardMarkup([[InlineKeyboardButton("✖ Cancel", callback_data="b:cancel")]])


def button_markup(rows: list) -> InlineKeyboardMarkup | None:
    return InlineKeyboardMarkup([[InlineKeyboardButton(t, url=u) for t, u in row] for row in rows]) if rows else None


def delete_keyboard(broadcast_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[InlineKeyboardButton("🗑 Delete for everyone", callback_data=f"b:del:{broadcast_id}")]])


def broadcast_ready(draft: dict, bot_id: int) -> tuple[str, InlineKeyboardMarkup]:
    how = (
        "as a forward (buttons cannot be added to forwards)" if draft["forward"]
        else "with the buttons above" if draft["rows"] else "without buttons"
    )
    row = [InlineKeyboardButton("📨 Send", callback_data="b:send"), InlineKeyboardButton("✖ Cancel", callback_data="b:cancel")]
    if not draft["forward"]:
        row.insert(0, InlineKeyboardButton("✏️ Buttons" if draft["rows"] else "➕ Buttons", callback_data="b:buttons"))
    body = f"<b>📢 Ready</b>\nThis goes to {len(USER_STORE.user_ids(bot_id))} users {how}."
    return body, InlineKeyboardMarkup([row])


async def edit_quietly(message, body: str, reply_markup=None) -> None:
    try:
        await message.edit_text(body, parse_mode=ParseMode.HTML, reply_markup=reply_markup)
    except TelegramError as error:  # progress is optional; the work goes on
        log.debug("editing broadcast status failed: %s", error)


async def paced(call):
    """One broadcast API call, kept under the rate limit and waiting out flood
    control. None when the chat cannot be reached (blocked, deleted, too old)."""
    for _ in range(3):
        try:
            return await call()
        except RetryAfter as error:
            wait = error.retry_after
            await asyncio.sleep(wait.total_seconds() if isinstance(wait, timedelta) else wait)
        except TelegramError as error:  # not retried: a timed-out send may have arrived
            log.debug("broadcast call failed: %s", error)
            return None
        finally:
            await asyncio.sleep(1 / BROADCAST_RATE)
    return None


async def send_broadcast(bot, draft: dict, status) -> None:
    async with broadcast_lock:
        users = USER_STORE.user_ids(bot.id)
        broadcast_id = USER_STORE.new_broadcast()
        log.info("broadcast %s to %d users started", broadcast_id, len(users))
        markup, sent = button_markup(draft["rows"]), 0
        for done, user_id in enumerate(users, 1):
            if draft["forward"]:
                call = partial(bot.forward_message, user_id, draft["chat_id"], draft["message_id"])
            else:
                call = partial(bot.copy_message, user_id, draft["chat_id"], draft["message_id"], reply_markup=markup)
            result = await paced(call)
            if result:  # saved at once, so a crash still leaves it deletable
                USER_STORE.add_broadcast_message(broadcast_id, user_id, result.message_id)
                sent += 1
            if done % 200 == 0:
                await edit_quietly(status, f"📨 Sending… {done}/{len(users)}")
        log.info("broadcast %s delivered to %d of %d users", broadcast_id, sent, len(users))
    body = f"<b>✅ Broadcast #{broadcast_id} sent</b>\n" + table([("Delivered", sent), ("Not reached", len(users) - sent)])
    await edit_quietly(status, body, delete_keyboard(broadcast_id) if sent else None)


async def delete_broadcast(bot, broadcast_id: int, status) -> None:
    async with broadcast_lock:
        messages = USER_STORE.broadcast_messages(broadcast_id)
        deleted = 0
        for user_id, message_id in messages:
            deleted += bool(await paced(partial(bot.delete_message, user_id, message_id)))
        USER_STORE.forget_broadcast_messages(broadcast_id)
        log.info("broadcast %s deleted from %d of %d chats", broadcast_id, deleted, len(messages))
    body = f"<b>🗑 Broadcast #{broadcast_id} deleted</b>\n" + table([("Deleted", deleted), ("Failed", len(messages) - deleted)])
    if deleted < len(messages):
        body += "<i>Telegram lets bots delete messages only for 48 hours.</i>"
    await edit_quietly(status, body)


async def on_broadcast_draft(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """An admin's message while composing a broadcast; anything else goes on to the normal handlers."""
    draft = context.user_data.get("broadcast")
    if not draft or draft["step"] not in ("message", "buttons"):
        return
    message = update.message
    if draft["step"] == "message":
        draft.update(step="ready", chat_id=message.chat_id, message_id=message.message_id,
                     forward=message.forward_origin is not None, rows=[])
    else:
        rows = parse_buttons(message.text or "")
        if isinstance(rows, int):
            await message.reply_text(
                f"Line {rows} is not a button. Use <code>Label - https://link</code>.",
                parse_mode=ParseMode.HTML, reply_markup=CANCEL_KEYBOARD,
            )
            raise ApplicationHandlerStop
        try:  # the preview, which is also where Telegram rejects bad buttons
            await context.bot.copy_message(
                message.chat_id, draft["chat_id"], draft["message_id"], reply_markup=button_markup(rows)
            )
        except BadRequest as error:
            await message.reply_text(f"Telegram rejected these buttons: {error.message}", reply_markup=CANCEL_KEYBOARD)
            raise ApplicationHandlerStop from None
        draft.update(step="ready", rows=rows)
    body, keyboard = broadcast_ready(draft, context.bot.id)
    await message.reply_text(body, parse_mode=ParseMode.HTML, reply_markup=keyboard)
    raise ApplicationHandlerStop


async def on_broadcast(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if update.effective_user.id not in ADMINS:  # callback_data is user input
        await answer(query)
        return
    action, _, value = query.data[2:].partition(":")
    draft = context.user_data.get("broadcast")
    ready = bool(draft) and draft["step"] == "ready"
    broadcast_id = int(value) if value.isdigit() else None
    if action == "new":
        context.user_data["broadcast"] = {"step": "message"}
        await answer(query)
        await query.message.reply_text(BROADCAST_PROMPT, parse_mode=ParseMode.HTML, reply_markup=CANCEL_KEYBOARD)
    elif action == "cancel":
        context.user_data.pop("broadcast", None)
        await answer(query)
        await query.edit_message_text("Broadcast cancelled.")
    elif action == "buttons" and ready and not draft["forward"]:
        draft["step"] = "buttons"
        await answer(query)
        await query.message.reply_text(BUTTONS_PROMPT, parse_mode=ParseMode.HTML, reply_markup=CANCEL_KEYBOARD)
    elif action in ("send", "rm") and broadcast_lock.locked():
        await answer(query, "Another broadcast is still running. Try again when it ends.", show_alert=True)
    elif action == "send" and ready:
        del context.user_data["broadcast"]  # before any await, so a double tap sends once
        await answer(query)
        await query.edit_message_text("📨 Sending…")
        log.info("admin %s started a broadcast", update.effective_user.id)
        context.application.create_task(send_broadcast(context.bot, draft, query.message))
    elif action == "del" and broadcast_id:
        await answer(query)
        await query.edit_message_reply_markup(InlineKeyboardMarkup([[
            InlineKeyboardButton("⚠️ Yes, delete it", callback_data=f"b:rm:{broadcast_id}"),
            InlineKeyboardButton("Keep", callback_data=f"b:keep:{broadcast_id}"),
        ]]))
    elif action == "keep" and broadcast_id:
        await answer(query)
        await query.edit_message_reply_markup(delete_keyboard(broadcast_id))
    elif action == "rm" and broadcast_id and USER_STORE.broadcast_messages(broadcast_id):
        await answer(query)
        await query.edit_message_text("🗑 Deleting…")
        log.info("admin %s is deleting broadcast %s", update.effective_user.id, broadcast_id)
        context.application.create_task(delete_broadcast(context.bot, broadcast_id, query.message))
    else:
        await answer(query, "This is no longer available.")
        try:
            await query.edit_message_reply_markup(None)
        except BadRequest:  # already without buttons
            pass


async def cancel_broadcast(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    cancelled = context.user_data.pop("broadcast", None)
    await update.message.reply_text("Broadcast cancelled." if cancelled else "Nothing to cancel.")


class RedactSecrets(logging.Filter):
    """Last line of defence: scrub tokens, credentials and cookies from every
    record, including tracebacks, before it is written."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            record.msg, record.args = redact(record.getMessage()), None
            if record.exc_info and not record.exc_text:
                record.exc_text = redact(logging.Formatter().formatException(record.exc_info))
        except Exception:  # noqa: BLE001 - a bad record must not stop logging
            pass
        return True


def log_startup() -> None:
    proxy_scheme = urlparse(PROXY_URL).scheme if PROXY_URL else None
    log.info(
        "starting: log=%s yt-dlp=%s proxy=%s cookies=%s media-cache=%s local-bot-api=%s "
        "allowed=%s admins=%d upload-limit=%s max-minutes=%s short-links=%s",
        LOG_LEVEL, yt_dlp.version.__version__, proxy_scheme or "off", "on" if COOKIES_FILE else "off",
        "on" if MEDIA_CACHE else "off", "on" if os.environ.get("BOT_API_URL") else "off",
        len(ALLOWED) or "everyone", len(ADMINS), human_size(UPLOAD_LIMIT), MAX_MINUTES,
        "on" if XLGL_API_KEY else "off",
    )
    if proxy_scheme in ("socks5", "socks4"):
        log.warning(
            "PROXY_URL uses %s://, so names are resolved on this machine, not by the proxy; "
            "use %sh:// if local DNS is filtered", proxy_scheme, proxy_scheme,
        )
    if LINK_LIMIT > CLOUD_API_LIMIT and not os.environ.get("BOT_API_URL"):
        log.warning(
            "LINK_LIMIT_MB allows %s, but Telegram refuses bot downloads over %s without a local Bot API server; "
            "set BOT_API_URL", human_size(LINK_LIMIT), human_size(CLOUD_API_LIMIT),
        )
    if COOKIES_FILE and not os.path.exists(COOKIES_FILE):
        log.warning("COOKIES_FILE is set but the file does not exist; continuing without cookies")


async def on_error(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    try:
        log.error("handling an update failed", exc_info=context.error)
        record_event("bot", "bot", context.error)
        if isinstance(update, Update) and update.effective_message and update.effective_chat \
                and update.effective_chat.type == "private":
            await update.effective_message.reply_text(text(language(update), "error"))
    except Exception:  # noqa: BLE001 - the error handler must never raise
        log.debug("error reply failed", exc_info=True)


def on_polling_error(error: TelegramError) -> None:
    """A dropped connection is retried by the library, so it needs one line, not a traceback."""
    if isinstance(error, NetworkError) and not isinstance(error, BadRequest):
        log.warning("cannot reach Telegram, retrying: %s", error)
    else:
        log.error("polling for updates failed", exc_info=error)


async def set_commands(app: Application) -> None:
    for lang in (None, *TEXTS):  # None is the menu for every other language
        commands = [BotCommand(c, text(lang, f"cmd_{c}")) for c in ("start", "help", "settings", "language")]
        try:
            await app.bot.set_my_commands(commands, language_code=lang)
        except Exception as error:  # noqa: BLE001 - the menu is optional
            log.warning("setting the %s command menu failed: %s", lang or "default", error)


def parse_tokens(value: str) -> list[str]:
    """The comma-separated bot tokens, without repeats (two pollers on one token conflict)."""
    tokens = list(dict.fromkeys(token for token in re.split(r"[,\s]+", value) if token))
    if not tokens:
        raise SystemExit("Set TELEGRAM_BOT_TOKEN (from @BotFather).")
    for number, token in enumerate(tokens, 1):
        if not re.fullmatch(r"\d+:[\w-]+", token, re.ASCII):
            raise SystemExit(f"Token {number} in TELEGRAM_BOT_TOKEN is not a bot token.")
    return tokens


def main() -> None:
    tokens = parse_tokens(os.environ.get("TELEGRAM_BOT_TOKEN", ""))
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    log.setLevel(LOG_LEVEL)
    for handler in logging.getLogger().handlers:
        handler.addFilter(RedactSecrets())
    # Libraries log request URLs, which contain the token; keep them quiet.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    log_startup()
    USER_STORE.adopt_legacy_data(int(tokens[0].partition(":")[0]))
    if asyncio.run(run([build_app(token) for token in tokens])):
        # In place, not by exiting: this also works without Docker and keeps the TUI's container alive.
        os.execv(sys.executable, [sys.executable, *sys.argv])


def build_app(token: str) -> Application:
    builder = Application.builder().token(token).read_timeout(600).write_timeout(600).connect_timeout(30)
    base_url = os.environ.get("BOT_API_URL")  # a local Bot API server, for large files
    if base_url:
        builder = builder.base_url(f"{base_url}/bot").base_file_url(f"{base_url}/file/bot").local_mode(True)
    if PROXY_URL:
        builder = builder.proxy(PROXY_URL).get_updates_proxy(PROXY_URL)
    # One user's download must not hold up everyone else's updates.
    app = builder.concurrent_updates(True).build()
    private = filters.ChatType.PRIVATE
    app.add_handler(CommandHandler("start", start, filters=private))
    app.add_handler(CommandHandler("help", help_command, filters=private))
    # Not admins: the commands do nothing, as if they did not exist.
    admin_only = filters.User(user_id=ADMINS) & private
    app.add_handler(CommandHandler("admin", admin_panel, filters=admin_only))
    app.add_handler(CommandHandler("sponsor", admin_sponsor, filters=admin_only))
    app.add_handler(CommandHandler("cancel", cancel_broadcast, filters=admin_only))
    # Runs first; it lets the message through unless an admin is composing a broadcast.
    app.add_handler(MessageHandler(admin_only & ~filters.COMMAND, on_broadcast_draft), group=-1)
    app.add_handler(CommandHandler("settings", settings_menu, filters=private))
    app.add_handler(CommandHandler("language", language_menu, filters=private))
    # Without a second colon: "s:0:token" is a subtitles choice, for on_choice.
    app.add_handler(CallbackQueryHandler(on_setting, pattern=r"^s:[^:]*$"))
    app.add_handler(CallbackQueryHandler(on_language, pattern=r"^l:"))
    app.add_handler(CallbackQueryHandler(on_joined, pattern=r"^j:"))
    app.add_handler(CallbackQueryHandler(on_admin, pattern=r"^p:"))
    app.add_handler(CallbackQueryHandler(on_broadcast, pattern=r"^b:"))
    app.add_handler(CallbackQueryHandler(on_file_link, pattern=r"^f:"))
    app.add_handler(CallbackQueryHandler(on_choice))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND & private, on_message))
    app.add_handler(MessageHandler(FILES & private, on_file))
    app.add_error_handler(on_error)
    return app


async def run(apps: list[Application]) -> bool:
    """Serve every bot from this one process until a stop signal arrives. All of them share
    the event loop, and with it the download queue, the busy users and the broadcast lock.
    Returns whether the TUI asked for a restart."""
    stop, loop = asyncio.Event(), asyncio.get_running_loop()
    stop_signals = (signal.SIGINT, signal.SIGTERM, signal.SIGABRT)
    for name in stop_signals:
        loop.add_signal_handler(name, stop.set)
    running, tasks = [], []
    try:
        for number, app in enumerate(apps, 1):
            try:
                await app.initialize()
            except InvalidToken:  # its message contains the token
                log.error("Telegram rejected token %d in TELEGRAM_BOT_TOKEN; continuing without that bot", number)
                continue
            running.append(app)
            await set_commands(app)
            # Links sent while the bot was down are handled after a restart.
            await app.updater.start_polling(
                drop_pending_updates=False, allowed_updates=[Update.MESSAGE, Update.CALLBACK_QUERY],
                error_callback=on_polling_error,
            )
            await app.start()
            log.info("bot @%s is running", app.bot.username)
        if not running:
            raise SystemExit("Telegram rejected every token in TELEGRAM_BOT_TOKEN.")
        try:
            USER_STORE.mark_started(live_status(running))
        except Exception:  # noqa: BLE001 - statistics must not keep the bots down
            log.exception("recording the start failed")
        tasks = [asyncio.create_task(c) for c in (stop.wait(), heartbeat(running), watch_telegram(running[0].bot))]
        await asyncio.wait(tasks[:2], return_when=asyncio.FIRST_COMPLETED)
        return not stop.is_set()
    finally:
        for task in tasks:
            task.cancel()
        for name in stop_signals:  # a second signal ends the process without waiting for jobs
            loop.remove_signal_handler(name)
        for app in running:  # first stop taking work everywhere, then let running jobs finish
            if app.updater.running:
                await app.updater.stop()
        for app in running:
            if app.running:
                await app.stop()
            await app.shutdown()


if __name__ == "__main__":
    main()
