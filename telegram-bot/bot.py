"""Ratatosk Telegram bot: send a link, choose a quality, get the file.

Settings come from environment variables (see .env.example). The bot token is
never logged; pending choices live in memory for ten minutes and user IDs live
in the persistent SQLite database.
"""

from __future__ import annotations

import asyncio
import logging
import os
import secrets
import shutil
import socket
import tempfile
import time
from pathlib import Path
from urllib.parse import urlparse

import httpx
import yt_dlp
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from core import (
    SOURCES,
    Choice,
    decode_choice,
    extract_url,
    human_size,
    is_public_http_url,
    media_cache_key,
    media_identity,
    load_settings,
    normalize_channel,
    offered_heights,
    parse_spotify_track,
    resolved_addresses_are_public,
    safe_filename,
    save_settings,
    source_of,
    spotify_kind,
    spotify_search_query,
    video_format,
)
from messages import text
from cache import MediaCache, UserStore, can_cache_media

log = logging.getLogger("ratatosk-bot")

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

busy_users: set[int] = set()
last_request: dict[int, float] = {}
started_at = time.time()


def language(update: Update) -> str | None:
    user = update.effective_user
    return user.language_code if user else None


async def allowed(update: Update) -> bool:
    user = update.effective_user
    if user:
        USER_STORE.remember(user.id)
    if ALLOWED and (not user or (user.id not in ALLOWED and user.id not in ADMINS)):
        if update.effective_message:
            await update.effective_message.reply_text(text(language(update), "not_allowed"))
        return False
    return True


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if await allowed(update):
        await update.message.reply_text(text(language(update), "start"))


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if await allowed(update):
        await update.message.reply_text(
            text(language(update), "help", limit=human_size(UPLOAD_LIMIT))
        )


async def resolves_publicly(url: str) -> bool:
    host = urlparse(url).hostname or ""
    try:
        infos = await asyncio.to_thread(socket.getaddrinfo, host, None)
    except OSError:
        # Behind a proxy the machine may have no DNS; the proxy resolves names
        # and the name itself was already checked by is_public_http_url.
        return PROXY_URL is not None
    return resolved_addresses_are_public(sorted({info[4][0] for info in infos}))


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
    return missing


def base_options(directory: str | None = None) -> dict:
    options: dict = {
        "quiet": True,
        "no_warnings": True,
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
    with yt_dlp.YoutubeDL(base_options()) as ydl:
        info = ydl.extract_info(target, download=False)
    if info and info.get("entries"):
        info = next(iter(info["entries"]), None)
    return info or {}


def fetch_spotify(url: str) -> tuple[str, str] | None:
    response = httpx.get(
        url,
        headers={"User-Agent": "Mozilla/5.0 (compatible; RatatoskBot)"},
        proxy=PROXY_URL,
        timeout=15,
        follow_redirects=True,
    )
    response.raise_for_status()
    page = response.content[:400_000].decode("utf-8", "replace")
    return parse_spotify_track(page)


async def on_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await allowed(update) or not update.message:
        return
    lang = language(update)
    user_id = update.effective_user.id
    url = extract_url(update.message.text or "")
    if not url:
        await update.message.reply_text(text(lang, "no_link"))
        return
    if not is_public_http_url(url) or not await resolves_publicly(url):
        await update.message.reply_text(text(lang, "bad_link"))
        return
    if source_of(url) in settings["disabled_sources"]:
        await update.message.reply_text(text(lang, "source_off"))
        return
    if user_id not in ADMINS:
        missing = await missing_sponsors(context, user_id)
        if missing:
            rows = [[InlineKeyboardButton(c, url=f"https://t.me/{c[1:]}")] for c in missing]
            await update.message.reply_text(text(lang, "join_first"), reply_markup=InlineKeyboardMarkup(rows))
            return
    if time.monotonic() - last_request.get(user_id, 0) < COOLDOWN_SECONDS:
        await update.message.reply_text(text(lang, "cooldown"))
        return
    if user_id in busy_users:
        await update.message.reply_text(text(lang, "busy"))
        return
    last_request[user_id] = time.monotonic()

    note = await update.message.reply_text(text(lang, "checking"))
    target = url
    spotify_name = None
    try:
        kind = spotify_kind(url)
        if kind:
            if kind != "track":
                await note.edit_text(text(lang, "spotify_only_tracks"))
                return
            meta = await asyncio.to_thread(fetch_spotify, url)
            if not meta:
                await note.edit_text(text(lang, "spotify_none"))
                return
            spotify_name = f"{meta[1]} — {meta[0]}" if meta[1] else meta[0]
            target = spotify_search_query(meta[0], meta[1])
        info = await asyncio.to_thread(probe, target)
    except Exception:  # noqa: BLE001 - any failure reads as "cannot read"
        log.info("probe failed for a link")
        await note.edit_text(text(lang, "cannot_read"))
        return
    if not info:
        await note.edit_text(text(lang, "cannot_read"))
        return
    duration = info.get("duration") or 0
    if duration and duration > MAX_MINUTES * 60:
        await note.edit_text(text(lang, "too_long", minutes=MAX_MINUTES))
        return

    token = secrets.token_urlsafe(6)
    pending = context.user_data.setdefault("pending", {})
    for key in [k for k, v in pending.items() if time.monotonic() - v["at"] > PENDING_SECONDS]:
        del pending[key]
    pending[token] = {
        "target": target,
        "identity": media_identity(info, target),
        "at": time.monotonic(),
        "title": info.get("title") or "",
        "source": source_of(url),
    }

    if spotify_name:
        choices = [Choice("audio")]
        heading = text(lang, "spotify_found", name=spotify_name)
    else:
        heights = offered_heights([f.get("height") for f in info.get("formats", [])])
        choices = [Choice("video", h) for h in heights]
        if not choices and any(f.get("vcodec") not in (None, "none") for f in info.get("formats", [])):
            choices = [Choice("video", None)]
        choices.append(Choice("audio"))
        heading = f"{info.get('title') or ''}\n\n{text(lang, 'choose')}".strip()

    def label(choice: Choice) -> str:
        if choice.kind == "audio":
            return text(lang, "audio_btn")
        return text(lang, "video_btn", height=choice.height) if choice.height else text(lang, "best_btn")

    rows = [[InlineKeyboardButton(label(c), callback_data=c.encode(token))] for c in choices]
    await note.edit_text(heading, reply_markup=InlineKeyboardMarkup(rows))


def download(target: str, choice: Choice, directory: str) -> Path:
    options = base_options(directory)
    options["max_filesize"] = UPLOAD_LIMIT
    if choice.kind == "audio":
        options["format"] = "bestaudio[ext=m4a]/bestaudio/best"
    else:
        options["format"] = video_format(choice.height)
        options["merge_output_format"] = "mp4"
    with yt_dlp.YoutubeDL(options) as ydl:
        ydl.extract_info(target, download=True)
    files = sorted(Path(directory).iterdir(), key=lambda p: p.stat().st_size, reverse=True)
    files = [f for f in files if f.suffix not in (".part", ".ytdl", ".json")]
    if not files:
        raise RuntimeError("nothing downloaded")
    return files[0]


async def on_choice(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    if not await allowed(update):
        return
    lang = language(update)
    user_id = update.effective_user.id
    decoded = decode_choice(query.data)
    pending = context.user_data.get("pending", {})
    entry = pending.pop(decoded[1], None) if decoded else None
    if not decoded or not entry or time.monotonic() - entry["at"] > PENDING_SECONDS:
        await query.edit_message_text(text(lang, "expired"))
        return
    if user_id in busy_users:
        await query.message.reply_text(text(lang, "busy"))
        return
    choice = decoded[0]
    cache_key = media_cache_key(entry["identity"], choice, user_id)
    busy_users.add(user_id)
    delivered = False
    try:
        if MEDIA_CACHE:
            try:
                message_id = MEDIA_CACHE.get(cache_key)
            except Exception:  # noqa: BLE001 - cache must not block downloads
                log.exception("cache lookup failed")
                message_id = None
            if message_id is not None:
                try:
                    await context.bot.forward_message(
                        chat_id=user_id,
                        from_chat_id=MEDIA_CACHE.chat_id,
                        message_id=message_id,
                    )
                    delivered = True
                    record_download(entry["source"], True)
                    await query.delete_message()
                    return
                except Exception:  # noqa: BLE001 - cache message may be deleted
                    log.info("cache entry unavailable")
                    try:
                        MEDIA_CACHE.delete(cache_key)
                    except Exception:  # noqa: BLE001
                        log.exception("cache cleanup failed")

        directory = tempfile.mkdtemp(prefix="ratatosk-")
        try:
            await query.edit_message_text(text(lang, "downloading"))
            try:
                path = await asyncio.to_thread(download, entry["target"], choice, directory)
            except Exception:  # noqa: BLE001
                log.info("download failed")
                record_download(entry["source"], False)
                await query.edit_message_text(text(lang, "too_big", limit=human_size(UPLOAD_LIMIT)) if choice.kind == "video" else text(lang, "failed"))
                return
            if path.stat().st_size > UPLOAD_LIMIT:
                record_download(entry["source"], False)
                await query.edit_message_text(text(lang, "too_big", limit=human_size(UPLOAD_LIMIT)))
                return
            await query.edit_message_text(text(lang, "uploading"))
            name = safe_filename(path.name)
            if MEDIA_CACHE:
                try:
                    with path.open("rb") as handle:
                        if choice.kind == "audio":
                            cached = await context.bot.send_audio(
                                chat_id=MEDIA_CACHE.chat_id,
                                audio=handle,
                                filename=name,
                                title=entry["title"][:60] or None,
                            )
                        else:
                            cached = await context.bot.send_video(
                                chat_id=MEDIA_CACHE.chat_id,
                                video=handle,
                                filename=name,
                                supports_streaming=True,
                            )
                    MEDIA_CACHE.put(cache_key, cached.message_id)
                    await context.bot.forward_message(
                        chat_id=user_id,
                        from_chat_id=MEDIA_CACHE.chat_id,
                        message_id=cached.message_id,
                    )
                except Exception:  # noqa: BLE001 - still deliver if cache fails
                    log.exception("cache delivery failed")
                    with path.open("rb") as handle:
                        if choice.kind == "audio":
                            await query.message.reply_audio(handle, filename=name, title=entry["title"][:60] or None)
                        else:
                            await query.message.reply_video(handle, filename=name, supports_streaming=True)
            else:
                with path.open("rb") as handle:
                    if choice.kind == "audio":
                        await query.message.reply_audio(handle, filename=name, title=entry["title"][:60] or None)
                    else:
                        await query.message.reply_video(handle, filename=name, supports_streaming=True)
            delivered = True
            record_download(entry["source"], True)
            await query.delete_message()
        finally:
            shutil.rmtree(directory, ignore_errors=True)
    except Exception:  # noqa: BLE001
        log.exception("sending failed")
        if delivered:  # only the cleanup after delivery failed
            return
        record_download(entry["source"], False)
        try:
            await query.edit_message_text(text(lang, "failed"))
        except Exception:  # noqa: BLE001
            pass
    finally:
        busy_users.discard(user_id)


def record_download(source: str, ok: bool) -> None:
    try:
        USER_STORE.record_download(source, ok)
    except Exception:  # noqa: BLE001 - stats must not block delivery
        log.exception("recording download stats failed")


ADMIN_HELP = (
    "Commands:\n"
    "/admin — this panel\n"
    "/source <name> on|off\n"
    "/sponsor add|remove @channel  (the bot must be an admin of the channel)"
)


def save() -> str:
    try:
        save_settings(STATE_FILE, settings)
    except OSError:
        log.exception("saving settings failed")
        return "\n⚠️ Could not save; this change is lost on restart."
    return ""


async def admin_panel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    now = int(time.time())
    uptime = int(now - started_at)
    total_users, active_day = USER_STORE.user_counts(now - 86400)
    _, active_week = USER_STORE.user_counts(now - 7 * 86400)
    downloads = USER_STORE.download_stats()
    ok_total = sum(ok for ok, _ in downloads.values())
    failed_total = sum(failed for _, failed in downloads.values())
    lines = [
        "🐿 Ratatosk admin",
        "",
        "⚙️ Status",
        f"Uptime: {uptime // 86400}d {uptime % 86400 // 3600}h {uptime % 3600 // 60}m",
        f"yt-dlp: {yt_dlp.version.__version__}",
        f"Running now: {len(busy_users)}",
        f"Proxy: {'on' if PROXY_URL else 'off'} · Upload limit: {human_size(UPLOAD_LIMIT)}",
        f"Access: {'only ' + str(len(ALLOWED)) + ' allowed users' if ALLOWED else 'everyone'}",
        "",
        "👥 Users",
        f"Total: {total_users}",
        f"Active: {active_day} today · {active_week} this week",
        "",
        f"📥 Downloads: ✅ {ok_total} · ❌ {failed_total}",
        *(f"{'🔴' if name in settings['disabled_sources'] else '🟢'} {name}: "
          f"✅ {downloads.get(name, (0, 0))[0]} · ❌ {downloads.get(name, (0, 0))[1]}"
          for name in SOURCES),
        "",
        f"📣 Sponsors: {' '.join(settings['sponsors']) or 'none'}",
        "",
        ADMIN_HELP,
    ]
    await update.message.reply_text("\n".join(lines))


async def admin_source(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    args = [a.lower() for a in context.args]
    if len(args) != 2 or args[0] not in SOURCES or args[1] not in ("on", "off"):
        await update.message.reply_text(f"Usage: /source <name> on|off\nNames: {', '.join(SOURCES)}")
        return
    name, state = args
    disabled = [s for s in settings["disabled_sources"] if s != name]
    if state == "off":
        disabled.append(name)
    settings["disabled_sources"] = disabled
    await update.message.reply_text(f"{name} is now {state}." + save())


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
        await update.message.reply_text(f"Removed {channel}." + save())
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
    await update.message.reply_text(f"Added {channel}." + save())


def main() -> None:
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not token:
        raise SystemExit("Set TELEGRAM_BOT_TOKEN (from @BotFather).")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    # Libraries log request URLs, which contain the token; keep them quiet.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    builder = Application.builder().token(token).read_timeout(600).write_timeout(600).connect_timeout(30)
    base_url = os.environ.get("BOT_API_URL")  # a local Bot API server, for 2 GB files
    if base_url:
        builder = builder.base_url(f"{base_url}/bot").base_file_url(f"{base_url}/file/bot").local_mode(True)
    if PROXY_URL:
        builder = builder.proxy(PROXY_URL).get_updates_proxy(PROXY_URL)
    app = builder.build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    # Not admins: the commands do nothing, as if they did not exist.
    admin_only = filters.User(user_id=ADMINS)
    app.add_handler(CommandHandler("admin", admin_panel, filters=admin_only))
    app.add_handler(CommandHandler("source", admin_source, filters=admin_only))
    app.add_handler(CommandHandler("sponsor", admin_sponsor, filters=admin_only))
    app.add_handler(CallbackQueryHandler(on_choice))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_message))
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
