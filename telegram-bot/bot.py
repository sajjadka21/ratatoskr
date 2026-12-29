"""Ratatosk Telegram bot: send a link, choose a quality, get the file.

Settings come from environment variables (see .env.example). The bot token is
never logged. The database stores Telegram IDs and safe job metadata; source
URLs and pending quality choices remain in memory only.
"""

from __future__ import annotations

import asyncio
import logging
import os
import re
import secrets
import shutil
import socket
import tempfile
import threading
import time
from contextlib import suppress
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import Request, urlopen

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
    Choice,
    channel_membership_state,
    decode_choice,
    extract_url,
    human_size,
    is_creator,
    is_public_http_url,
    offered_heights,
    parse_telegram_ids,
    parse_spotify_track,
    resolved_addresses_are_public,
    safe_filename,
    spotify_kind,
    spotify_search_query,
    video_format,
)
from messages import text
from storage import Storage

log = logging.getLogger("ratatosk-bot")

# Telegram's own servers accept 50 MB; a local Bot API server accepts 2 GB.
BOT_API_URL = os.environ.get("BOT_API_URL", "").strip().rstrip("/")
DEFAULT_UPLOAD_LIMIT_MB = "1950" if BOT_API_URL else "49"
UPLOAD_LIMIT = int(os.environ.get("UPLOAD_LIMIT_MB", DEFAULT_UPLOAD_LIMIT_MB)) * 1024 * 1024
TELEGRAM_TIMEOUT_SECONDS = max(
    60,
    int(os.environ.get("TELEGRAM_TIMEOUT_SECONDS", "3600" if BOT_API_URL else "600")),
)
MAX_MINUTES = int(os.environ.get("MAX_MINUTES", "90"))
MAX_CONCURRENT_DOWNLOADS = max(1, int(os.environ.get("MAX_CONCURRENT_DOWNLOADS", "1")))
MAX_METADATA_CONCURRENCY = max(1, int(os.environ.get("MAX_METADATA_CONCURRENCY", "4")))
MAX_DOWNLOAD_SECONDS = max(60, int(os.environ.get("MAX_DOWNLOAD_SECONDS", "3600")))
MAX_PENDING_CHOICES_PER_USER = 5
COOLDOWN_SECONDS = 5
PENDING_SECONDS = 600
ALLOWED = parse_telegram_ids(os.environ.get("ALLOWED_USER_IDS"))
CREATORS = parse_telegram_ids(os.environ.get("CREATOR_USER_IDS"))
REQUIRED_CHANNEL = os.environ.get("REQUIRED_CHANNEL", "").strip()
REQUIRED_CHANNEL_URL = os.environ.get("REQUIRED_CHANNEL_URL", "").strip()
DATABASE_PATH = os.environ.get(
    "DATABASE_PATH", str(Path(__file__).parent / "data" / "ratatosk.sqlite3")
)
# Optional, set by the person running the bot (never by users): a cookies
# file lets yt-dlp read sites that want a signed-in visitor.
COOKIES_FILE = os.environ.get("COOKIES_FILE") or None
PLAN_PRICE_DEFAULT = os.environ.get("PLAN_PRICE", "0").strip()
PLAN_CURRENCY_DEFAULT = os.environ.get("PLAN_CURRENCY", "تومان").strip() or "تومان"
PLAN_DURATION_DEFAULT = os.environ.get("PLAN_DURATION_DAYS", "30").strip()
PAYMENT_CARD_NUMBER = os.environ.get("PAYMENT_CARD_NUMBER", "").strip()
PAYMENT_CARD_NAME = os.environ.get("PAYMENT_CARD_NAME", "").strip()

busy_users: set[int] = set()
last_request: dict[int, float] = {}


def language(update: Update) -> str | None:
    user = update.effective_user
    return user.language_code if user else None


def channel_join_url() -> str | None:
    if REQUIRED_CHANNEL_URL.startswith("https://"):
        return REQUIRED_CHANNEL_URL
    if REQUIRED_CHANNEL.startswith("@"):
        return f"https://t.me/{REQUIRED_CHANNEL[1:]}"
    return None


def membership_keyboard(lang: str | None, include_join: bool) -> InlineKeyboardMarkup:
    rows = []
    join_url = channel_join_url()
    if include_join and join_url:
        rows.append([InlineKeyboardButton(text(lang, "join_button"), url=join_url)])
    rows.append(
        [InlineKeyboardButton(text(lang, "check_membership"), callback_data="membership:check")]
    )
    return InlineKeyboardMarkup(rows)


async def reject_access(
    update: Update,
    lang: str | None,
    key: str,
    include_join: bool = False,
) -> None:
    message = update.effective_message
    if not message:
        return
    markup = membership_keyboard(lang, include_join) if include_join else None
    await message.reply_text(text(lang, key), reply_markup=markup)


async def allowed(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    user = update.effective_user
    if ALLOWED and (not user or user.id not in ALLOWED):
        await reject_access(update, language(update), "not_allowed")
        return False
    if not user:
        return False
    if not REQUIRED_CHANNEL:
        await reject_access(update, language(update), "channel_not_configured")
        return False
    membership_state = await channel_membership_state(
        context.bot, REQUIRED_CHANNEL, user.id
    )
    if membership_state == "unavailable":
        await reject_access(
            update, language(update), "membership_check_failed", include_join=True
        )
        return False
    if membership_state == "not_configured":
        await reject_access(update, language(update), "channel_not_configured")
        return False
    if membership_state != "member":
        await reject_access(update, language(update), "join_required", include_join=True)
        return False
    context.bot_data["storage"].upsert_user(user.id, language(update))
    return True


async def on_membership_check(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    query = update.callback_query
    await query.answer()
    if await allowed(update, context):
        await query.edit_message_text(text(language(update), "membership_granted"))


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if await allowed(update, context) and update.effective_message:
        await update.effective_message.reply_text(text(language(update), "start"))
        await send_ad(
            context.bot,
            update.effective_chat.id,
            context.bot_data["storage"],
            update.effective_user.id,
            language(update),
        )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if await allowed(update, context) and update.effective_message:
        await update.effective_message.reply_text(
            text(language(update), "help", limit=human_size(UPLOAD_LIMIT))
        )


def admin_home_keyboard(lang: str | None) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(text(lang, "admin_summary_button"), callback_data="admin:stats"),
                InlineKeyboardButton(text(lang, "admin_manage_ads"), callback_data="admin:ads:page:0"),
            ],
            [
                InlineKeyboardButton(text(lang, "admin_payments_button"), callback_data="admin:payments:page:0"),
                InlineKeyboardButton(text(lang, "admin_plan_button"), callback_data="admin:plan"),
            ],
        ]
    )


def admin_plan_keyboard(lang: str | None) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(text(lang, "admin_set_price"), callback_data="admin:plan:set:price"),
                InlineKeyboardButton(text(lang, "admin_set_days"), callback_data="admin:plan:set:days"),
                InlineKeyboardButton(text(lang, "admin_set_currency"), callback_data="admin:plan:set:currency"),
            ],
            [InlineKeyboardButton(text(lang, "admin_back"), callback_data="admin:home")],
        ]
    )


async def creator_access(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    user = update.effective_user
    message = update.effective_message
    if not update.effective_chat or update.effective_chat.type != "private":
        if message:
            await message.reply_text(text(language(update), "admin_private"))
        return False
    if not user or not is_creator(user.id, CREATORS):
        if message:
            await message.reply_text(text(language(update), "admin_denied"))
        return False
    return True


async def send_ad(bot, chat_id: int, storage: Storage, user_id: int, lang: str | None) -> None:
    try:
        if storage.has_active_entitlement(user_id):
            return
        ad = storage.next_ad()
        if not ad:
            return
        markup = None
        button_url = ad.get("button_url")
        button_label = ad.get("button_label")
        if button_url and button_label:
            parts = urlparse(button_url)
            if (
                parts.scheme.lower() == "https"
                and not parts.username
                and not parts.password
                and is_public_http_url(button_url)
            ):
                markup = InlineKeyboardMarkup(
                    [[InlineKeyboardButton(button_label[:32], url=button_url)]]
                )
        await bot.send_message(
            chat_id=chat_id,
            text=f"📣 {ad['title']}\n\n{ad['body']}",
            reply_markup=markup,
        )
    except Exception:  # noqa: BLE001 - an ad must not affect the main bot flow
        log.info("ad delivery failed")


def _plan_amount(storage: Storage) -> tuple[int, str, int]:
    raw_amount = storage.get_plan_setting("price", PLAN_PRICE_DEFAULT) or "0"
    currency = storage.get_plan_setting("currency", PLAN_CURRENCY_DEFAULT) or PLAN_CURRENCY_DEFAULT
    raw_days = storage.get_plan_setting("duration_days", PLAN_DURATION_DEFAULT) or "30"
    try:
        amount = int(raw_amount)
        days = int(raw_days)
    except ValueError:
        return 0, currency, 0
    return amount, currency[:20], days


def _localized_digits(value: str, lang: str | None) -> str:
    if (lang or "").lower().startswith("fa"):
        return value.translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))
    return value


def _display_expiry(value: str, lang: str | None) -> str:
    try:
        expiry = datetime.fromisoformat(value).astimezone(timezone.utc)
        formatted = expiry.strftime("%Y-%m-%d %H:%M UTC")
    except ValueError:
        formatted = value
    return _localized_digits(formatted, lang)


def _payment_keyboard(order_id: str, lang: str | None) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton(text(lang, "admin_cancel"), callback_data=f"payment:cancel:{order_id}")]]
    )


async def clear_receipt_previews(
    context: ContextTypes.DEFAULT_TYPE, order_id: str
) -> None:
    previews = context.bot_data.setdefault("receipt_previews", {}).pop(order_id, [])
    for chat_id, message_id in previews:
        try:
            await context.bot.delete_message(chat_id=chat_id, message_id=message_id)
        except Exception:  # noqa: BLE001 - the file reference is still cleared in SQLite
            continue


async def premium_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await allowed(update, context) or not update.effective_message:
        return
    lang = language(update)
    if not update.effective_chat or update.effective_chat.type != "private":
        await update.effective_message.reply_text(text(lang, "premium_private"))
        return
    user_id = update.effective_user.id
    storage: Storage = context.bot_data["storage"]
    expiry = storage.entitlement_expiry(user_id)
    if expiry:
        await update.effective_message.reply_text(
            text(lang, "premium_active", expires=_display_expiry(expiry, lang))
        )
        return
    amount, currency, days = _plan_amount(storage)
    digits = re.sub(r"\D", "", PAYMENT_CARD_NUMBER)
    if amount <= 0 or not 1 <= days <= 3650 or len(digits) != 16 or not PAYMENT_CARD_NAME:
        await update.effective_message.reply_text(text(lang, "premium_unavailable"))
        return
    order = storage.open_payment_request(user_id)
    if order and order["status"] == "pending_review":
        await update.effective_message.reply_text(
            text(lang, "premium_review_pending", order_id=order["order_id"])
        )
        return
    if not order:
        order_id = secrets.token_hex(5).upper()
        storage.create_payment_request(order_id, user_id, amount, currency, duration_days=days)
        order = storage.get_payment_request(order_id)
    card_number = " ".join(digits[index : index + 4] for index in range(0, 16, 4))
    await update.effective_message.reply_text(
        text(
            lang,
            "premium_order",
            days=_localized_digits(str(order["duration_days"]), lang),
            amount=_localized_digits(f"{order['amount']:,}", lang),
            currency=order["currency"],
            card_name=PAYMENT_CARD_NAME,
            card_number=card_number,
            order_id=order["order_id"],
        ),
        reply_markup=_payment_keyboard(order["order_id"], lang),
        protect_content=True,
    )


async def payment_status_command(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    if not await allowed(update, context) or not update.effective_message:
        return
    lang = language(update)
    if not update.effective_chat or update.effective_chat.type != "private":
        await update.effective_message.reply_text(text(lang, "premium_private"))
        return
    storage: Storage = context.bot_data["storage"]
    expiry = storage.entitlement_expiry(update.effective_user.id)
    if expiry:
        await update.effective_message.reply_text(
            text(lang, "premium_active", expires=_display_expiry(expiry, lang))
        )
        return
    order = storage.open_payment_request(update.effective_user.id)
    if not order:
        await update.effective_message.reply_text(text(lang, "premium_status_none"))
    elif order["status"] == "pending_review":
        await update.effective_message.reply_text(
            text(lang, "premium_review_pending", order_id=order["order_id"])
        )
    else:
        await update.effective_message.reply_text(
            text(lang, "premium_waiting_receipt", order_id=order["order_id"]),
            reply_markup=_payment_keyboard(order["order_id"], lang),
        )


async def on_receipt(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await allowed(update, context) or not update.message:
        return
    lang = language(update)
    if not update.effective_chat or update.effective_chat.type != "private":
        await update.message.reply_text(text(lang, "premium_private"))
        return
    storage: Storage = context.bot_data["storage"]
    order = storage.open_payment_request(update.effective_user.id)
    if not order:
        await update.message.reply_text(text(lang, "premium_receipt_required"))
        return
    if order["status"] == "pending_review":
        await update.message.reply_text(
            text(lang, "premium_review_pending", order_id=order["order_id"])
        )
        return
    photo = max(update.message.photo, key=lambda item: item.file_size or 0)
    if photo.file_size and photo.file_size > 8 * 1024 * 1024:
        await update.message.reply_text(text(lang, "premium_photo_only"))
        return
    if not storage.attach_payment_receipt(
        order["order_id"], update.effective_user.id, photo.file_id
    ):
        await update.message.reply_text(text(lang, "premium_receipt_expired"))
        return
    await update.message.reply_text(
        text(lang, "premium_review_pending", order_id=order["order_id"])
    )
    for creator_id in CREATORS:
        try:
            creator_lang = storage.user_language(creator_id)
            await context.bot.send_message(
                chat_id=creator_id,
                text=text(creator_lang, "admin_payment_notify"),
                reply_markup=InlineKeyboardMarkup(
                    [[InlineKeyboardButton(text(creator_lang, "admin_payments_button"), callback_data="admin:payments:page:0")]]
                ),
            )
        except Exception:  # noqa: BLE001 - creator may not have opened the bot yet
            continue


async def on_payment_callback(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    query = update.callback_query
    await query.answer()
    if not await allowed(update, context):
        return
    parts = (query.data or "").split(":")
    if len(parts) != 3 or parts[:2] != ["payment", "cancel"]:
        return
    order = context.bot_data["storage"].get_payment_request(parts[2])
    if (
        not order
        or int(order["telegram_id"]) != update.effective_user.id
        or not context.bot_data["storage"].cancel_payment_request(
            parts[2], update.effective_user.id
        )
    ):
        await query.edit_message_text(text(language(update), "premium_receipt_expired"))
        return
    await query.edit_message_text(text(language(update), "premium_cancelled"))


async def on_admin(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await allowed(update, context) or not await creator_access(update, context):
        return
    context.user_data.pop("admin_ad_flow", None)
    context.user_data.pop("admin_plan_flow", None)
    context.user_data.pop("admin_payment_flow", None)
    storage: Storage = context.bot_data["storage"]
    summary = text(
        language(update),
        "admin_summary",
        users=storage.user_count(),
        jobs=storage.job_count(),
    )
    await update.effective_message.reply_text(
        f"{text(language(update), 'admin_title')}\n\n{summary}",
        reply_markup=admin_home_keyboard(language(update)),
    )


async def render_admin_ads(message, storage: Storage, lang: str | None, offset: int) -> None:
    page_size = 5
    count = storage.ad_count()
    ads = storage.list_ads(page_size, offset)
    body = [text(lang, "admin_ads", count=count)]
    keyboard = []
    if not ads:
        body.append(text(lang, "admin_ads_empty"))
    for ad in ads:
        status_key = "admin_enabled" if ad["enabled"] else "admin_disabled"
        body.append(
            text(
                lang,
                "admin_ad_status",
                title=ad["title"],
                status=text(lang, status_key),
                impressions=ad["impression_count"],
            )
        )
        ad_id = ad["ad_id"]
        toggle_key = "admin_turn_off" if ad["enabled"] else "admin_turn_on"
        keyboard.append(
            [
                InlineKeyboardButton(
                    text(lang, toggle_key), callback_data=f"admin:ad:toggle:{ad_id}"
                ),
                InlineKeyboardButton(
                    text(lang, "admin_edit"), callback_data=f"admin:ad:edit:{ad_id}"
                ),
                InlineKeyboardButton(
                    text(lang, "admin_delete"), callback_data=f"admin:ad:delete:{ad_id}"
                ),
            ]
        )
        keyboard.append(
            [
                InlineKeyboardButton(
                    text(lang, "admin_move_up"), callback_data=f"admin:ad:move:{ad_id}:-1"
                ),
                InlineKeyboardButton(
                    text(lang, "admin_move_down"), callback_data=f"admin:ad:move:{ad_id}:1"
                ),
            ]
        )
    nav = []
    if offset > 0:
        nav.append(
            InlineKeyboardButton(
                text(lang, "admin_previous"),
                callback_data=f"admin:ads:page:{max(0, offset - page_size)}",
            )
        )
    if offset + page_size < count:
        nav.append(
            InlineKeyboardButton(
                text(lang, "admin_next"), callback_data=f"admin:ads:page:{offset + page_size}"
            )
        )
    if nav:
        keyboard.append(nav)
    keyboard.append(
        [
            InlineKeyboardButton(text(lang, "admin_add_ad"), callback_data="admin:ad:add"),
            InlineKeyboardButton(text(lang, "admin_back"), callback_data="admin:home"),
        ]
    )
    await message.edit_text("\n\n".join(body), reply_markup=InlineKeyboardMarkup(keyboard))


async def render_admin_payments(
    message, storage: Storage, lang: str | None, offset: int
) -> None:
    page_size = 5
    storage.expire_stale_pending_payments()
    count = storage.pending_payment_count()
    orders = storage.list_pending_payments(page_size, offset)
    body = [text(lang, "admin_payments", count=count)]
    keyboard = []
    if not orders:
        body.append(text(lang, "admin_payments_empty"))
    for order in orders:
        body.append(
            text(
                lang,
                "admin_payment_row",
                order_id=order["order_id"],
                user_id=order["telegram_id"],
                amount=f"{order['amount']:,}",
                currency=order["currency"],
            )
        )
        keyboard.append(
            [
                InlineKeyboardButton(
                    text(lang, "admin_view_receipt"),
                    callback_data=f"admin:pay:view:{order['order_id']}",
                )
            ]
        )
    nav = []
    if offset > 0:
        nav.append(
            InlineKeyboardButton(
                text(lang, "admin_previous"),
                callback_data=f"admin:payments:page:{max(0, offset - page_size)}",
            )
        )
    if offset + page_size < count:
        nav.append(
            InlineKeyboardButton(
                text(lang, "admin_next"),
                callback_data=f"admin:payments:page:{offset + page_size}",
            )
        )
    if nav:
        keyboard.append(nav)
    keyboard.append(
        [InlineKeyboardButton(text(lang, "admin_back"), callback_data="admin:home")]
    )
    await message.edit_text("\n\n".join(body), reply_markup=InlineKeyboardMarkup(keyboard))


async def render_admin_plan(message, storage: Storage, lang: str | None) -> None:
    amount, currency, days = _plan_amount(storage)
    await message.edit_text(
        text(
            lang,
            "admin_plan",
            days=_localized_digits(str(days), lang),
            amount=_localized_digits(f"{amount:,}", lang) if amount else "—",
            currency=currency,
        ),
        reply_markup=admin_plan_keyboard(lang),
    )


async def begin_ad_flow(
    message,
    context: ContextTypes.DEFAULT_TYPE,
    mode: str,
    lang: str | None,
    ad_id: int | None = None,
) -> None:
    flow = {"mode": mode, "step": "title", "values": {}}
    if ad_id is not None:
        flow["ad_id"] = ad_id
    context.user_data["admin_ad_flow"] = flow
    await message.reply_text(
        f"{text(lang, 'admin_ad_title_prompt')}\n{text(lang, 'admin_flow_cancel')}"
    )


async def begin_plan_flow(
    message, context: ContextTypes.DEFAULT_TYPE, field: str, storage: Storage, lang: str | None
) -> None:
    if field == "price":
        _amount, currency, _days = _plan_amount(storage)
        prompt = text(lang, "admin_price_prompt", currency=currency)
    elif field == "days":
        prompt = text(lang, "admin_days_prompt")
    else:
        prompt = text(lang, "admin_currency_prompt")
    context.user_data.pop("admin_ad_flow", None)
    context.user_data.pop("admin_payment_flow", None)
    context.user_data["admin_plan_flow"] = {"field": field}
    await message.reply_text(f"{prompt}\n{text(lang, 'admin_flow_cancel')}")


async def handle_admin_ad_input(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> bool:
    ad_flow = context.user_data.get("admin_ad_flow")
    plan_flow = context.user_data.get("admin_plan_flow")
    payment_flow = context.user_data.get("admin_payment_flow")
    if not any((ad_flow, plan_flow, payment_flow)) or not update.message or not update.message.text:
        return False
    if not await creator_access(update, context):
        context.user_data.pop("admin_ad_flow", None)
        context.user_data.pop("admin_plan_flow", None)
        context.user_data.pop("admin_payment_flow", None)
        return True
    lang = language(update)
    value = update.message.text.strip()
    storage: Storage = context.bot_data["storage"]

    if payment_flow:
        if not 3 <= len(value) <= 100 or "\n" in value:
            await update.message.reply_text(text(lang, "admin_reference_invalid"))
            return True
        try:
            reviewed = storage.review_payment_request(
                payment_flow["order_id"],
                update.effective_user.id,
                True,
                transaction_reference=value,
            )
        except ValueError:
            await update.message.reply_text(text(lang, "admin_duplicate_reference"))
            return True
        if not reviewed:
            context.user_data.pop("admin_payment_flow", None)
            await update.message.reply_text(text(lang, "admin_ad_missing"))
            return True
        context.user_data.pop("admin_payment_flow", None)
        await clear_receipt_previews(context, payment_flow["order_id"])
        order = storage.get_payment_request(payment_flow["order_id"])
        if order:
            user_lang = storage.user_language(order["telegram_id"])
            expiry = storage.entitlement_expiry(order["telegram_id"])
            if expiry:
                try:
                    await context.bot.send_message(
                        chat_id=order["telegram_id"],
                        text=text(user_lang, "premium_approved", expires=_display_expiry(expiry, user_lang)),
                    )
                except Exception:  # noqa: BLE001 - plan stays active if the user blocked the bot
                    pass
        await update.message.reply_text(text(lang, "admin_payment_done"))
        return True

    if plan_flow:
        field = plan_flow["field"]
        if field == "currency":
            if not value or len(value) > 20 or "\n" in value:
                await update.message.reply_text(text(lang, "admin_value_invalid"))
                return True
            storage.set_plan_setting("currency", value)
        else:
            try:
                numeric_value = int(value)
            except ValueError:
                numeric_value = 0
            valid = (
                1 <= numeric_value <= 2_000_000_000
                if field == "price"
                else 1 <= numeric_value <= 3650
            )
            if not valid:
                await update.message.reply_text(text(lang, "admin_value_invalid"))
                return True
            key = "price" if field == "price" else "duration_days"
            storage.set_plan_setting(key, str(numeric_value))
        storage.audit_creator_action(
            update.effective_user.id, "plan_setting_updated", "plan_setting", field
        )
        context.user_data.pop("admin_plan_flow", None)
        await update.message.reply_text(text(lang, "admin_plan_saved"))
        return True

    flow = ad_flow
    step = flow["step"]
    if step == "title":
        if not value or len(value) > 80:
            await update.message.reply_text(text(lang, "admin_invalid_title"))
            return True
        flow["values"]["title"] = value
        flow["step"] = "body"
        await update.message.reply_text(text(lang, "admin_ad_body_prompt"))
        return True
    if step == "body":
        if not value or len(value) > 900:
            await update.message.reply_text(text(lang, "admin_invalid_body"))
            return True
        flow["values"]["body"] = value
        flow["step"] = "button_label"
        await update.message.reply_text(text(lang, "admin_ad_label_prompt"))
        return True
    if step == "button_label":
        if value == "-":
            flow["values"]["button_label"] = None
            flow["values"]["button_url"] = None
            await save_admin_ad(update, context, flow)
            return True
        if not value or len(value) > 32:
            await update.message.reply_text(text(lang, "admin_invalid_label"))
            return True
        flow["values"]["button_label"] = value
        flow["step"] = "button_url"
        await update.message.reply_text(text(lang, "admin_ad_url_prompt"))
        return True
    if step == "button_url":
        parts = urlparse(value)
        if (
            parts.scheme.lower() != "https"
            or parts.username
            or parts.password
            or not is_public_http_url(value)
        ):
            await update.message.reply_text(text(lang, "admin_invalid_url"))
            return True
        flow["values"]["button_url"] = value
        await save_admin_ad(update, context, flow)
        return True
    context.user_data.pop("admin_ad_flow", None)
    return False


async def save_admin_ad(update: Update, context: ContextTypes.DEFAULT_TYPE, flow: dict) -> None:
    storage: Storage = context.bot_data["storage"]
    values = flow["values"]
    if flow["mode"] == "add":
        ad_id = storage.create_ad(
            values["title"], values["body"], values.get("button_label"), values.get("button_url")
        )
        storage.audit_creator_action(
            update.effective_user.id, "ad_created", "ad", str(ad_id)
        )
        key = "admin_ad_saved"
    else:
        changed = storage.update_ad(
            flow["ad_id"], values["title"], values["body"],
            values.get("button_label"), values.get("button_url")
        )
        if changed:
            storage.audit_creator_action(
                update.effective_user.id, "ad_updated", "ad", str(flow["ad_id"])
            )
        key = "admin_ad_updated"
    context.user_data.pop("admin_ad_flow", None)
    await update.message.reply_text(
        text(language(update), key), reply_markup=admin_home_keyboard(language(update))
    )


async def cancel_admin_flow(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await allowed(update, context) or not await creator_access(update, context):
        return
    context.user_data.pop("admin_ad_flow", None)
    context.user_data.pop("admin_plan_flow", None)
    context.user_data.pop("admin_payment_flow", None)
    await update.effective_message.reply_text(text(language(update), "admin_cancelled"))


async def on_admin_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    if not await allowed(update, context) or not await creator_access(update, context):
        return
    storage: Storage = context.bot_data["storage"]
    lang = language(update)
    parts = (query.data or "").split(":")
    if parts == ["admin", "home"]:
        await query.edit_message_text(
            f"{text(lang, 'admin_title')}\n\n"
            + text(lang, "admin_summary", users=storage.user_count(), jobs=storage.job_count()),
            reply_markup=admin_home_keyboard(lang),
        )
    elif parts == ["admin", "stats"]:
        await query.edit_message_text(
            text(lang, "admin_summary", users=storage.user_count(), jobs=storage.job_count()),
            reply_markup=admin_home_keyboard(lang),
        )
    elif parts == ["admin", "plan"]:
        await render_admin_plan(query.message, storage, lang)
    elif len(parts) == 4 and parts[:3] == ["admin", "plan", "set"]:
        if parts[3] in {"price", "days", "currency"}:
            await begin_plan_flow(query.message, context, parts[3], storage, lang)
    elif len(parts) == 4 and parts[:3] == ["admin", "payments", "page"]:
        offset = max(0, int(parts[3]))
        await render_admin_payments(query.message, storage, lang, offset)
    elif len(parts) == 4 and parts[:3] == ["admin", "pay", "view"]:
        order = storage.get_payment_request(parts[3])
        if not order or order["status"] != "pending_review":
            await query.message.reply_text(text(lang, "admin_ad_missing"))
            return
        if order["receipt_file_id"]:
            try:
                preview = await context.bot.send_photo(
                    chat_id=update.effective_user.id,
                    photo=order["receipt_file_id"],
                    caption=text(
                        lang,
                        "admin_payment_row",
                        order_id=order["order_id"],
                        user_id=order["telegram_id"],
                        amount=f"{order['amount']:,}",
                        currency=order["currency"],
                    ),
                    protect_content=True,
                )
                context.bot_data.setdefault("receipt_previews", {}).setdefault(
                    order["order_id"], []
                ).append((update.effective_user.id, preview.message_id))
            except Exception:  # noqa: BLE001 - don't expose provider errors to chat
                await query.message.reply_text(text(lang, "admin_ad_missing"))
        controls = InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton(
                        text(lang, "admin_approve"),
                        callback_data=f"admin:pay:approve:{order['order_id']}",
                    ),
                    InlineKeyboardButton(
                        text(lang, "admin_reject"),
                        callback_data=f"admin:pay:reject:{order['order_id']}",
                    ),
                ],
                [InlineKeyboardButton(text(lang, "admin_back"), callback_data="admin:payments:page:0")],
            ]
        )
        await query.edit_message_text(
            text(
                lang,
                "admin_payment_review",
                order_id=order["order_id"],
                user_id=order["telegram_id"],
                amount=f"{order['amount']:,}",
                currency=order["currency"],
            ),
            reply_markup=controls,
        )
    elif len(parts) == 4 and parts[:3] == ["admin", "pay", "approve"]:
        order = storage.get_payment_request(parts[3])
        if not order or order["status"] != "pending_review":
            await query.message.reply_text(text(lang, "admin_ad_missing"))
            return
        context.user_data.pop("admin_ad_flow", None)
        context.user_data.pop("admin_plan_flow", None)
        context.user_data["admin_payment_flow"] = {"order_id": order["order_id"]}
        await query.message.reply_text(
            f"{text(lang, 'admin_reference_prompt')}\n{text(lang, 'admin_flow_cancel')}"
        )
    elif len(parts) == 4 and parts[:3] == ["admin", "pay", "reject"]:
        order = storage.get_payment_request(parts[3])
        if not order or not storage.review_payment_request(
            parts[3], update.effective_user.id, False
        ):
            await query.message.reply_text(text(lang, "admin_ad_missing"))
            return
        await clear_receipt_previews(context, order["order_id"])
        user_lang = storage.user_language(order["telegram_id"])
        try:
            await context.bot.send_message(
                chat_id=order["telegram_id"], text=text(user_lang, "premium_rejected")
            )
        except Exception:  # noqa: BLE001 - the recorded review remains valid
            pass
        await query.edit_message_text(text(lang, "admin_payment_done"))
    elif len(parts) == 4 and parts[:3] == ["admin", "ads", "page"]:
        offset = max(0, int(parts[3]))
        await render_admin_ads(query.message, storage, lang, offset)
    elif parts == ["admin", "ad", "add"]:
        await begin_ad_flow(query.message, context, "add", lang)
    elif len(parts) == 4 and parts[:2] == ["admin", "ad"]:
        action = parts[2]
        ad_id = int(parts[3])
        ad = storage.get_ad(ad_id)
        if not ad:
            await query.message.reply_text(text(lang, "admin_ad_missing"))
            return
        if action == "toggle":
            storage.set_ad_enabled(ad_id, not bool(ad["enabled"]))
            storage.audit_creator_action(
                update.effective_user.id,
                "ad_enabled" if not ad["enabled"] else "ad_disabled",
                "ad",
                str(ad_id),
            )
        elif action == "delete":
            if storage.delete_ad(ad_id):
                storage.audit_creator_action(
                    update.effective_user.id, "ad_deleted", "ad", str(ad_id)
                )
        elif action == "edit":
            await begin_ad_flow(query.message, context, "edit", lang, ad_id)
            return
        await render_admin_ads(query.message, storage, lang, 0)
    elif len(parts) == 5 and parts[:3] == ["admin", "ad", "move"]:
        ad_id = int(parts[3])
        direction = int(parts[4])
        if storage.move_ad(ad_id, direction):
            storage.audit_creator_action(
                update.effective_user.id, "ad_reordered", "ad", str(ad_id)
            )
        await render_admin_ads(query.message, storage, lang, 0)


async def resolves_publicly(url: str) -> bool:
    host = urlparse(url).hostname or ""
    try:
        infos = await asyncio.to_thread(socket.getaddrinfo, host, None)
    except OSError:
        return False
    return resolved_addresses_are_public(sorted({info[4][0] for info in infos}))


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
    return options


def cleanup_abandoned_downloads() -> int:
    """Remove only this bot's private temp directories left by a crash."""
    root = Path(tempfile.gettempdir()).resolve()
    if root == Path(root.anchor) or not root.is_dir():
        return 0
    removed = 0
    for candidate in root.glob("ratatosk-*"):
        try:
            if candidate.is_symlink() or not candidate.is_dir():
                continue
            if candidate.resolve().parent != root:
                continue
            shutil.rmtree(candidate)
            removed += 1
        except OSError:
            continue
    return removed


def probe(target: str) -> dict:
    with yt_dlp.YoutubeDL(base_options()) as ydl:
        info = ydl.extract_info(target, download=False)
    if info and info.get("entries"):
        info = next(iter(info["entries"]), None)
    return info or {}


def fetch_spotify(url: str) -> tuple[str, str] | None:
    request = Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; RatatoskBot)"})
    with urlopen(request, timeout=15) as response:  # noqa: S310 (public spotify host, checked)
        page = response.read(400_000).decode("utf-8", "replace")
    return parse_spotify_track(page)


async def on_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await allowed(update, context) or not update.message:
        return
    if await handle_admin_ad_input(update, context):
        return
    lang = language(update)
    user_id = update.effective_user.id
    url = extract_url(update.message.text or "")
    if not url:
        await update.message.reply_text(text(lang, "no_link"))
        return
    now = time.monotonic()
    for stale_user in [key for key, timestamp in last_request.items() if now - timestamp > 300]:
        last_request.pop(stale_user, None)
    if len(url) > 8192 or not is_public_http_url(url) or not await resolves_publicly(url):
        await update.message.reply_text(text(lang, "bad_link"))
        return
    if now - last_request.get(user_id, 0) < COOLDOWN_SECONDS:
        await update.message.reply_text(text(lang, "cooldown"))
        return
    if user_id in busy_users:
        await update.message.reply_text(text(lang, "busy"))
        return
    last_request[user_id] = now

    note = await update.message.reply_text(text(lang, "checking"))
    target = url
    spotify_name = None
    try:
        kind = spotify_kind(url)
        if kind:
            if kind != "track":
                await note.edit_text(text(lang, "spotify_only_tracks"))
                return
            probe_semaphore: asyncio.Semaphore = context.bot_data.setdefault(
                "metadata_semaphore", asyncio.Semaphore(MAX_METADATA_CONCURRENCY)
            )
            async with probe_semaphore:
                meta = await asyncio.to_thread(fetch_spotify, url)
            if not meta:
                await note.edit_text(text(lang, "spotify_none"))
                return
            spotify_name = f"{meta[1]} — {meta[0]}" if meta[1] else meta[0]
            target = spotify_search_query(meta[0], meta[1])
        probe_semaphore = context.bot_data.setdefault(
            "metadata_semaphore", asyncio.Semaphore(MAX_METADATA_CONCURRENCY)
        )
        async with probe_semaphore:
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
        expired = pending.pop(key)
        context.bot_data["storage"].transition_job(
            expired["job_id"], ("created",), "expired"
        )
    while len(pending) >= MAX_PENDING_CHOICES_PER_USER:
        oldest_key = min(pending, key=lambda key: pending[key]["at"])
        expired = pending.pop(oldest_key)
        context.bot_data["storage"].transition_job(
            expired["job_id"], ("created",), "expired"
        )
    job_id = secrets.token_urlsafe(8)
    title = info.get("title") or ""
    source_host = urlparse(url).hostname
    context.bot_data["storage"].create_job(
        job_id, user_id, source_host, title, status="created"
    )
    pending[token] = {
        "target": target,
        "at": time.monotonic(),
        "title": title,
        "job_id": job_id,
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


def download(
    target: str,
    choice: Choice,
    directory: str,
    cancel_event: threading.Event | None = None,
    on_progress=None,
) -> Path:
    options = base_options(directory)
    options["max_filesize"] = UPLOAD_LIMIT
    download_started = time.monotonic()
    last_progress_at = [0.0]
    last_percent = [-1]

    def progress_hook(update: dict) -> None:
        if time.monotonic() - download_started > MAX_DOWNLOAD_SECONDS:
            raise yt_dlp.utils.DownloadError("download time limit exceeded")
        if cancel_event and cancel_event.is_set():
            raise yt_dlp.utils.DownloadError("download cancelled")
        if update.get("status") != "downloading" or not on_progress:
            return
        total = update.get("total_bytes") or update.get("total_bytes_estimate")
        downloaded = update.get("downloaded_bytes")
        if not total or not downloaded:
            return
        percent = min(100, max(0, int(downloaded * 100 / total)))
        now = time.monotonic()
        if percent == last_percent[0] or now - last_progress_at[0] < 1.5:
            return
        last_percent[0] = percent
        last_progress_at[0] = now
        on_progress(percent)

    options["progress_hooks"] = [progress_hook]
    if choice.kind == "audio":
        options["format"] = "bestaudio[ext=m4a]/bestaudio/best"
    else:
        options["format"] = video_format(choice.height)
        options["merge_output_format"] = "mp4"
    with yt_dlp.YoutubeDL(options) as ydl:
        ydl.extract_info(target, download=True)
    ignored_suffixes = {".part", ".ytdl", ".json", ".jpg", ".jpeg", ".png", ".webp", ".vtt", ".srt"}
    files = sorted(Path(directory).iterdir(), key=lambda p: p.stat().st_size, reverse=True)
    files = [f for f in files if f.is_file() and f.suffix.lower() not in ignored_suffixes]
    if not files:
        raise RuntimeError("nothing downloaded")
    return files[0]


async def download_with_progress(
    target: str,
    choice: Choice,
    directory: str,
    query,
    lang: str | None,
) -> Path:
    loop = asyncio.get_running_loop()
    updates: asyncio.Queue[int] = asyncio.Queue(maxsize=1)
    cancel_event = threading.Event()

    def publish(percent: int) -> None:
        def replace_latest() -> None:
            if updates.full():
                with suppress(asyncio.QueueEmpty):
                    updates.get_nowait()
            with suppress(asyncio.QueueFull):
                updates.put_nowait(percent)

        with suppress(RuntimeError):
            loop.call_soon_threadsafe(replace_latest)

    async def report_progress() -> None:
        while True:
            percent = await updates.get()
            try:
                await query.edit_message_text(
                    text(lang, "downloading_progress", percent=percent)
                )
            except Exception:  # noqa: BLE001 - display failure must not stop a transfer
                return

    worker = asyncio.create_task(
        asyncio.to_thread(download, target, choice, directory, cancel_event, publish)
    )
    reporter = asyncio.create_task(report_progress())
    try:
        return await asyncio.shield(worker)
    except asyncio.CancelledError:
        # A worker thread cannot be force-stopped. Ask yt-dlp to stop, then wait
        # for it before the caller removes its temporary directory.
        cancel_event.set()
        with suppress(Exception, asyncio.CancelledError):
            await asyncio.shield(worker)
        raise
    finally:
        reporter.cancel()
        with suppress(asyncio.CancelledError):
            await reporter


async def on_choice(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    if not await allowed(update, context):
        return
    lang = language(update)
    user_id = update.effective_user.id
    decoded = decode_choice(query.data)
    pending = context.user_data.get("pending", {})
    entry = pending.get(decoded[1]) if decoded else None
    if not decoded or not entry or time.monotonic() - entry["at"] > PENDING_SECONDS:
        if decoded and entry:
            context.bot_data["storage"].transition_job(
                entry["job_id"], ("created",), "expired"
            )
            pending.pop(decoded[1], None)
        await query.edit_message_text(text(lang, "expired"))
        return
    if user_id in busy_users:
        await query.message.reply_text(text(lang, "busy"))
        return
    storage: Storage = context.bot_data["storage"]
    job = storage.get_job(entry["job_id"])
    if (
        not job
        or int(job["telegram_id"]) != user_id
        or not storage.transition_job(entry["job_id"], ("created",), "queued")
    ):
        pending.pop(decoded[1], None)
        await query.edit_message_text(text(lang, "expired"))
        return
    pending.pop(decoded[1], None)
    choice = decoded[0]
    busy_users.add(user_id)
    directory = None
    semaphore: asyncio.Semaphore = context.bot_data.setdefault(
        "download_semaphore", asyncio.Semaphore(MAX_CONCURRENT_DOWNLOADS)
    )
    try:
        await query.edit_message_text(text(lang, "queued"))
        async with semaphore:
            if not storage.transition_job(entry["job_id"], ("queued",), "downloading"):
                await query.edit_message_text(text(lang, "expired"))
                return
            directory = tempfile.mkdtemp(prefix="ratatosk-")
            await query.edit_message_text(text(lang, "downloading"))
            try:
                path = await download_with_progress(
                    entry["target"], choice, directory, query, lang
                )
            except Exception:  # noqa: BLE001 - do not expose extractor URLs or credentials
                storage.transition_job(
                    entry["job_id"], ("downloading",), "failed", "download_failed"
                )
                log.info("download failed job_id=%s", entry["job_id"])
                await query.edit_message_text(text(lang, "failed"))
                return
            if path.stat().st_size > UPLOAD_LIMIT:
                storage.transition_job(entry["job_id"], ("downloading",), "failed", "too_large")
                await query.edit_message_text(
                    text(lang, "too_big", limit=human_size(UPLOAD_LIMIT))
                )
                return
            if not storage.transition_job(entry["job_id"], ("downloading",), "uploading"):
                await query.edit_message_text(text(lang, "failed"))
                return
            await query.edit_message_text(text(lang, "uploading"))
            name = safe_filename(path.name)
            # Pass the shared absolute path instead of an open file handle.
            # python-telegram-bot turns this into file:// in local_mode, so the
            # Local Bot API Server reads the shared /bot-temp volume directly
            # instead of streaming a multipart copy through the bot container.
            if choice.kind == "audio":
                await query.message.reply_audio(
                    path, filename=name, title=entry["title"][:60] or None
                )
            else:
                await query.message.reply_video(
                    path, filename=name, supports_streaming=True
                )
            storage.transition_job(entry["job_id"], ("uploading",), "completed")
            await query.delete_message()
            await send_ad(
                context.bot,
                query.message.chat_id,
                storage,
                user_id,
                lang,
            )
    except asyncio.CancelledError:
        job = storage.get_job(entry["job_id"])
        if job and job["status"] in {"queued", "downloading", "uploading"}:
            storage.transition_job(entry["job_id"], (job["status"],), "interrupted")
        raise
    except Exception:  # noqa: BLE001
        job = storage.get_job(entry["job_id"])
        if job and job["status"] in {"queued", "downloading", "uploading"}:
            storage.transition_job(
                entry["job_id"], (job["status"],), "failed", "delivery_failed"
            )
        log.warning("delivery failed job_id=%s", entry["job_id"])
        try:
            await query.edit_message_text(text(lang, "failed"))
        except Exception:  # noqa: BLE001
            pass
    finally:
        busy_users.discard(user_id)
        if directory:
            shutil.rmtree(directory, ignore_errors=True)


def main() -> None:
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not token:
        raise SystemExit("Set TELEGRAM_BOT_TOKEN (from @BotFather).")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    # Libraries log request URLs, which contain the token; keep them quiet.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    cleaned_dirs = cleanup_abandoned_downloads()
    storage = Storage(DATABASE_PATH)
    storage.set_plan_default("price", PLAN_PRICE_DEFAULT if PLAN_PRICE_DEFAULT.isdecimal() else "0")
    storage.set_plan_default("currency", PLAN_CURRENCY_DEFAULT)
    storage.set_plan_default(
        "duration_days", PLAN_DURATION_DEFAULT if PLAN_DURATION_DEFAULT.isdecimal() else "30"
    )
    interrupted = storage.mark_inflight_interrupted()
    pruned_jobs = storage.prune_terminal_jobs()
    expired_payments = storage.expire_stale_pending_payments()
    if not REQUIRED_CHANNEL:
        log.warning("required channel is not configured; user actions will fail closed")
    if not CREATORS:
        log.warning("creator IDs are not configured")
    app_builder = (
        Application.builder()
        .token(token)
        .read_timeout(TELEGRAM_TIMEOUT_SECONDS)
        .write_timeout(TELEGRAM_TIMEOUT_SECONDS)
        .connect_timeout(30)
    )
    base_url = BOT_API_URL  # local Bot API server, for larger files
    if base_url:
        app_builder = (
            app_builder.base_url(f"{base_url}/bot")
            .base_file_url(f"{base_url}/file/bot")
            .local_mode(True)
        )
    app = app_builder.build()
    app.bot_data["storage"] = storage
    log.info(
        "storage ready schema_version=%s interrupted_jobs=%s pruned_jobs=%s expired_payment_receipts=%s cleaned_temp_dirs=%s",
        storage.schema_version,
        interrupted,
        pruned_jobs,
        expired_payments,
        cleaned_dirs,
    )
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("admin", on_admin))
    app.add_handler(CommandHandler("cancel", cancel_admin_flow))
    app.add_handler(CommandHandler("premium", premium_command))
    app.add_handler(CommandHandler("payment", payment_status_command))
    app.add_handler(CallbackQueryHandler(on_membership_check, pattern=r"^membership:check$"))
    app.add_handler(CallbackQueryHandler(on_admin_callback, pattern=r"^admin:"))
    app.add_handler(CallbackQueryHandler(on_payment_callback, pattern=r"^payment:"))
    app.add_handler(CallbackQueryHandler(on_choice, pattern=r"^[va]:[0-9]+:"))
    app.add_handler(MessageHandler(filters.PHOTO, on_receipt))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_message))
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
