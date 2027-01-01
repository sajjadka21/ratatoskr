"""Pure helpers for the Ratatosk Telegram bot: no network, no Telegram, so
they can be tested on their own."""

from __future__ import annotations

import html as html_lib
import ipaddress
import json
import os
import re
from dataclasses import dataclass
from email.message import Message
from pathlib import PurePosixPath
from urllib.parse import unquote, urlparse

URL_RE = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)
TRAILING = ".,;:!?)]}»"

# Video heights offered, highest first.
HEIGHTS = (2160, 1440, 1080, 720, 480, 360, 240)


def extract_url(text: str) -> str | None:
    """The first web address in a message, without trailing punctuation."""
    match = URL_RE.search(text or "")
    if not match:
        return None
    return match.group(0).rstrip(TRAILING)


# Secrets that can end up in log text: proxy/site credentials in URLs, the bot
# token in Bot API URLs, signed query parameters, and cookie or auth headers.
SECRET_PATTERNS = (
    (re.compile(r"(?<=://)[^/\s@]+@"), "***@"),
    (re.compile(r"\d{5,}:[A-Za-z0-9_-]{30,}"), "***"),
    (re.compile(r"(?i)([?&][^=&\s]*(?:token|key|sig|auth|pass|secret|session|cookie|api)[^=&\s]*=)[^&\s]+"), r"\1***"),
    (re.compile(r"(?i)\b((?:set-)?cookie|(?:proxy-)?authorization)([\"']?\s*[:=]\s*)[^\n]+"), r"\1\2***"),
)


def redact(text: str) -> str:
    for pattern, replacement in SECRET_PATTERNS:
        text = pattern.sub(replacement, text)
    return text


def error_label(error: object) -> str:
    """The first line of an error for the statistics, so equal failures group together:
    without secrets, links, file paths and the media id that yt-dlp puts in front."""
    label = redact(re.sub(r"\x1b\[[\d;]*m", "", str(error))).strip() or type(error).__name__
    label = label.splitlines()[0].removeprefix("ERROR: ").split("; please report")[0]
    label = re.sub(r"^\[([^\]\s]+)\] (?:[^\s:]+|(?<=search\] ).*?): ", r"[\1] ", label)
    label = re.sub(r"""(['"])/.*?\1""", "<path>", URL_RE.sub("<link>", label))
    return label[:160]


def is_public_http_url(url: str) -> bool:
    """True for http(s) addresses that do not point inside the server's own
    network. Names are checked here; `resolves_publicly` checks what a name
    resolves to, because a public-looking name can point at a private address."""
    try:
        parts = urlparse(url)
    except ValueError:
        return False
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return False
    return is_public_host(parts.hostname)


def is_public_host(host: str) -> bool:
    host = host.lower().rstrip(".")
    if host == "localhost" or host.endswith((".local", ".internal", ".localhost", ".lan")):
        return False
    try:
        return is_public_ip(host)
    except ValueError:
        return "." in host  # a name, not an address


def is_public_ip(value: str) -> bool:
    """Raises ValueError when `value` is not an IP address."""
    address = ipaddress.ip_address(value)
    return not (
        address.is_private
        or address.is_loopback
        or address.is_link_local
        or address.is_multicast
        or address.is_reserved
        or address.is_unspecified
    )


def media_hosts(info: dict) -> set[str]:
    """Hosts yt-dlp would fetch for this media: the final page and every format
    URL. Redirects can land on hosts the user's link did not name."""
    formats = [info, *(info.get("formats") or []), *(info.get("requested_formats") or [])]
    urls = [info.get("webpage_url"), *(f.get(k) for f in formats for k in ("url", "manifest_url"))]
    hosts = set()
    for url in urls:
        try:
            host = urlparse(url).hostname if isinstance(url, str) else None
        except ValueError:
            host = "invalid"  # unparsable: fails is_public_host
        if host:
            hosts.add(host)
    return hosts


def resolved_addresses_are_public(addresses: list[str]) -> bool:
    return bool(addresses) and all(is_public_ip(a) for a in addresses)


# --- Spotify -------------------------------------------------------------

SPOTIFY_RE = re.compile(
    r"^https?://open\.spotify\.com/(?:intl-[a-z]{2}/)?(track|album|playlist|episode|show|artist)/([A-Za-z0-9]+)",
    re.IGNORECASE,
)


def spotify_kind(url: str) -> str | None:
    match = SPOTIFY_RE.match(url)
    return match.group(1).lower() if match else None


def _meta(page: str, prop: str) -> str | None:
    for pattern in (
        rf'<meta[^>]+property="{prop}"[^>]+content="([^"]*)"',
        rf'<meta[^>]+content="([^"]*)"[^>]+property="{prop}"',
    ):
        found = re.search(pattern, page, re.IGNORECASE)
        if found:
            return html_lib.unescape(found.group(1)).strip()
    return None


def parse_spotify_track(page: str) -> tuple[str, str] | None:
    """(title, artist) of a track from its public page's Open Graph tags.
    The description reads like "Artist · Song · 2020"."""
    title = _meta(page, "og:title")
    if not title:
        return None
    description = _meta(page, "og:description") or ""
    artist = ""
    parts = [p.strip() for p in re.split(r"\s+[·•]\s+", description) if p.strip()]
    if parts and parts[0].lower() != title.lower():
        artist = parts[0]
    return title, artist


def spotify_search_query(title: str, artist: str) -> str:
    words = " ".join(part for part in (artist.strip(), title.strip(), "audio") if part)
    return f"ytsearch1:{words}"


# --- profile pictures -----------------------------------------------------

PROFILE_RE = re.compile(
    r"^https?://(?:(?:www|m|mobile)\.)?(?:"
    r"(?:twitter|x)\.com/(\w{1,15})(?:/(?:photo|header_photo))?"
    r"|instagram\.com/([\w.]{1,30})"
    r")/?(?:[?#]|$)",
    re.IGNORECASE | re.ASCII,
)
# Pages of the sites themselves that look like a profile address.
NOT_PROFILES = {
    "about", "accounts", "compose", "direct", "download", "explore", "home", "i", "intent", "jobs", "login", "messages",
    "notifications", "p", "privacy", "reel", "reels", "search", "settings", "share", "signup", "stories", "tos", "tv",
}


def profile_name(url: str) -> str | None:
    """The account in a link to an Instagram or Twitter profile; None for any other link."""
    match = PROFILE_RE.match(url)
    name = match and (match.group(1) or match.group(2))
    return name if name and name.lower() not in NOT_PROFILES else None


def twitter_pictures(answer: dict) -> dict[str, str]:
    """Full-size avatar and banner addresses from Twitter's answer about an account;
    empty when it is missing or suspended."""
    user = (answer["data"].get("user_result_by_screen_name") or {}).get("result") or {}
    pictures = {kind: (user.get(kind) or {}).get("image_url") for kind in ("avatar", "banner")}
    # Without "_normal" (48 pixels) the address is the picture as it was uploaded.
    return {kind: re.sub(r"_normal(?=\.\w+$)", "", url) for kind, url in pictures.items() if url}


def instagram_pictures(page: str, name: str) -> dict[str, str]:
    """The largest avatar address in an account's story page; empty when the page does not show the account."""
    for escaped, plain in (("\\/", "/"), ("\\u0025", "%"), ("\\u0026", "&"), ("&amp;", "&")):
        page = page.replace(escaped, plain)
    user = re.search(rf'"profile_pic_url":"([^"]+)","username":"{re.escape(name)}"', page, re.IGNORECASE)
    if not user:
        return {}
    # Each size has its own signed address, so only the sizes on the page can be fetched.
    sizes = re.findall(re.escape(user.group(1).split("?")[0]) + r'\?[^"\s]*', page)
    return {"avatar": max(sizes, key=lambda url: int((re.findall(r"_s(\d+)x", url) or [0])[0]), default=user.group(1))}


# --- choices -------------------------------------------------------------

KIND_CODES = {"video": "v", "audio": "a", "gif": "g", "subs": "s"}
# Clips shorter than this are also offered as a GIF (a silent looping animation).
GIF_MAX_SECONDS = 15


@dataclass(frozen=True)
class Choice:
    kind: str  # "video", "audio", "gif" or "subs"
    height: int | None = None

    def encode(self, token: str) -> str:
        return f"{KIND_CODES[self.kind]}:{self.height or 0}:{token}"


def decode_choice(data: str) -> tuple[Choice, str] | None:
    parts = (data or "").split(":")
    kinds = {code: kind for kind, code in KIND_CODES.items()}
    if len(parts) != 3 or parts[0] not in kinds or not parts[1].isdigit():
        return None
    kind = kinds[parts[0]]
    return Choice(kind, (int(parts[1]) or None) if kind == "video" else None), parts[2]


# What a user can pick in /settings: always ask, or one format used without asking.
DEFAULT_FORMATS = ("ask", "best", "1080", "720", "480", "360", "audio")


def default_choice(saved: str | None, offered: list[Choice]) -> Choice | None:
    """The user's saved default as a choice for this link, or None to ask. A
    video height the link lacks is fine (video_format falls back to the best
    below it); a kind the link does not offer (video for a song) means ask."""
    if saved == "audio":
        choice = Choice("audio")
    elif saved == "best":
        choice = Choice("video")
    elif saved and saved.isdigit():
        choice = Choice("video", int(saved))
    else:
        return None
    return choice if any(c.kind == choice.kind for c in offered) else None


def offered_heights(available: list[int | None]) -> list[int]:
    """The video heights worth offering, from what the video has. Each height
    the video has is rounded down to a standard one (540 becomes 480); a
    height below every standard is kept as it is. At most four, highest
    first."""
    buckets: set[int] = set()
    for height in available:
        if not height:
            continue
        standard = next((s for s in HEIGHTS if s <= height), height)
        buckets.add(standard)
    return sorted(buckets, reverse=True)[:4]


def video_format(height: int | None) -> str:
    if not height:
        return "bv*+ba/b"
    return f"bv*[height<={height}]+ba/b[height<={height}]/b"


def human_size(size: int) -> str:
    value = float(size)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{size} B"


def clock(seconds: float) -> str:
    minutes, seconds = divmod(int(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02}:{seconds:02}" if hours else f"{minutes}:{seconds:02}"


def progress_text(done: int, total: float | None, speed: float | None, eta: float | None) -> str:
    """A bar and percentage when the size is known, then size, speed and time
    left; whatever is unknown is left out."""
    total = int(total or 0)  # yt-dlp's estimates are floats
    parts = [human_size(done) + (f" / {human_size(total)}" if total else "")]
    if speed:
        parts.append(f"{human_size(int(speed))}/s")
    if eta is not None:
        parts.append(f"⏱ {clock(eta)}")
    line = " · ".join(parts)
    if not total:
        return line
    filled = min(10, done * 10 // total)
    return f"{'▰' * filled}{'▱' * (10 - filled)} {min(100, done * 100 // total)}%\n{line}"


def media_identity(info: dict, target: str) -> str:
    """Stable yt-dlp identity, falling back to the requested target."""
    extractor = info.get("extractor_key") or info.get("extractor")
    media_id = info.get("id")
    if extractor and media_id:
        return f"{extractor}:{media_id}"
    return info.get("webpage_url") or info.get("original_url") or target


def media_cache_key(identity: str, choice: Choice) -> str:
    """Shared by all users: the cache is off whenever cookies are configured."""
    return f"{identity}|{choice.kind}:{choice.height or 0}"


def subtitle_track(info: dict, user_language: str | None) -> tuple[str, bool] | None:
    """The subtitle language to offer and whether it is an auto caption: the
    user's language, then English, then the video's own. Written subtitles in
    any language beat auto captions, which YouTube machine-translates."""
    wanted = [w for w in ((user_language or "").split("-")[0].lower(), "en", info.get("language")) if w]
    for auto in (False, True):
        tracks = [k for k in info.get("automatic_captions" if auto else "subtitles") or {} if k != "live_chat"]
        for want in wanted:
            for key in tracks:
                if key == want or key.startswith(want + "-"):
                    return key, auto
        if tracks and not auto:
            return tracks[0], False
    return None


def safe_filename(name: str, fallback: str = "file") -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", name).strip(" .")
    return cleaned[:120] or fallback


# Responses that are pages or stream manifests go to yt-dlp; anything else is a file.
NOT_FILES = (
    "text/html", "application/xhtml+xml", "application/vnd.apple.mpegurl",
    "application/x-mpegurl", "audio/mpegurl", "audio/x-mpegurl", "application/dash+xml",
)


def is_direct_file(content_type: str | None) -> bool:
    return (content_type or "").split(";")[0].strip().lower() not in NOT_FILES


def direct_file_name(url: str, content_disposition: str | None) -> str:
    """The server's suggested name (filename* included), else the URL's last path part."""
    header = Message()
    if content_disposition:
        header["content-disposition"] = content_disposition
    name = header.get_filename() or unquote(PurePosixPath(urlparse(url).path).name)
    return safe_filename(name)


# --- admin settings ------------------------------------------------------

# Sources the admin can switch off, by the sites' domains. Anything else is "other".
SOURCES = {
    "youtube": ("youtube.com", "youtu.be"),
    "instagram": ("instagram.com",),
    "twitter": ("twitter.com", "x.com"),
    "tiktok": ("tiktok.com",),
    "facebook": ("facebook.com", "fb.watch"),
    "soundcloud": ("soundcloud.com",),
    "spotify": ("spotify.com",),
    "other": (),
}

CHANNEL_RE = re.compile(r"^@?([A-Za-z][A-Za-z0-9_]{3,31})$")


def source_of(url: str) -> str:
    host = (urlparse(url).hostname or "").lower().rstrip(".")
    for name, domains in SOURCES.items():
        if any(host == d or host.endswith("." + d) for d in domains):
            return name
    return "other"


def normalize_channel(value: str) -> str | None:
    """'@name', 'name' or 't.me/name' as '@name'; None when it is not a public channel name."""
    value = re.sub(r"^(https?://)?t\.me/", "", (value or "").strip())
    match = CHANNEL_RE.match(value)
    return f"@{match.group(1)}" if match else None


def load_settings(path: str) -> dict:
    """Saved admin settings; defaults when the file is missing or unreadable."""
    settings = {"disabled_sources": [], "sponsors": [], "shorten": True, "paused": False}
    try:
        with open(path, encoding="utf-8") as handle:
            saved = json.load(handle)
    except (OSError, ValueError):
        return settings
    if isinstance(saved, dict):
        settings["disabled_sources"] = [s for s in saved.get("disabled_sources", []) if s in SOURCES]
        settings["sponsors"] = [c for c in map(normalize_channel, saved.get("sponsors", [])) if c]
        settings["shorten"] = saved.get("shorten") is not False
        settings["paused"] = saved.get("paused") is True
    return settings


def save_settings(path: str, settings: dict) -> None:
    temporary = f"{path}.tmp"
    with open(temporary, "w", encoding="utf-8") as handle:
        json.dump(settings, handle, indent=2)
    os.replace(temporary, path)  # atomic: a crash never leaves half a file


BUTTON_URL_RE = re.compile(r"^(https?://|tg://)\S+$", re.IGNORECASE)


def parse_buttons(value: str) -> list[list[tuple[str, str]]] | int:
    """'Label - https://link' per button, ' | ' between buttons, one row per line.
    Returns the rows of (label, url), or the 1-based number of the first bad line."""
    rows = []
    for number, line in enumerate(value.splitlines(), 1):
        if not line.strip():
            continue
        row = []
        for button in line.split(" | "):
            label, _, url = button.strip().rpartition(" - ")
            if not label.strip() or not BUTTON_URL_RE.match(url.strip()):
                return number
            row.append((label.strip(), url.strip()))
        rows.append(row)
    return rows or 1
