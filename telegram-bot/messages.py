"""Bot texts. Persian for Persian-language users, English for everyone else."""

FA = {
    "start": (
        "سلام! من ربات راتاتوسک هستم 🐿\n\n"
        "لینک یک ویدیو یا آهنگ را بفرستید (یوتیوب، اینستاگرام، اسپاتیفای، توییتر و بسیاری سایت‌های دیگر) "
        "تا کیفیتش را انتخاب کنید و فایل را برایتان بفرستم.\n\n"
        "راهنما: /help"
    ),
    "help": (
        "• لینک را بفرستید؛ کیفیت ویدیو یا «فقط صدا» را انتخاب کنید.\n"
        "• اسپاتیفای: آهنگ از روی نام و خواننده در یوتیوب پیدا و به صورت صدا فرستاده می‌شود "
        "(فایل خود اسپاتیفای نیست).\n"
        "• اینستاگرام: فقط پست‌ها و ریل‌های عمومی.\n"
        "• فایل‌های بزرگ‌تر از {limit} به‌خاطر محدودیت تلگرام فرستاده نمی‌شوند؛ کیفیت پایین‌تر بخواهید.\n"
        "• فقط محتوایی را دانلود کنید که حق دانلودش را دارید."
    ),
    "no_link": "یک لینک (http یا https) بفرستید.",
    "bad_link": "این لینک پذیرفته نشد.",
    "busy": "یک دانلود از شما در حال انجام است. کمی صبر کنید.",
    "cooldown": "لطفاً چند ثانیه بعد دوباره امتحان کنید.",
    "not_allowed": "این ربات خصوصی است.",
    "channel_not_configured": (
        "کانال اجباری هنوز برای ربات تنظیم نشده است. کمی بعد دوباره تلاش کنید."
    ),
    "join_required": (
        "برای استفاده از راتاتوسک، ابتدا عضو کانال ما شوید و بعد «بررسی عضویت» را بزنید."
    ),
    "join_button": "عضویت در کانال",
    "check_membership": "بررسی عضویت",
    "membership_check_failed": "فعلاً نتوانستم عضویت را بررسی کنم. چند لحظهٔ دیگر دوباره بزنید.",
    "membership_granted": "عضویت تأیید شد. حالا لینک را بفرستید.",
    "checking": "در حال بررسی لینک…",
    "queued": "در صف دانلود…",
    "cannot_read": "نتوانستم این لینک را بخوانم. ممکن است خصوصی، حذف‌شده یا محدود به برخی کشورها باشد.",
    "choose": "کیفیت را انتخاب کنید:",
    "video_btn": "🎬 {height}p",
    "best_btn": "🎬 بهترین کیفیت",
    "audio_btn": "🎵 فقط صدا",
    "too_long": "این ویدیو از {minutes} دقیقه بلندتر است و دانلود نمی‌شود.",
    "downloading": "در حال دانلود…",
    "downloading_progress": "در حال دانلود… {percent}٪",
    "uploading": "در حال ارسال…",
    "too_big": "فایل بزرگ‌تر از {limit} است و تلگرام اجازه‌ی ارسالش را نمی‌دهد. کیفیت پایین‌تر را امتحان کنید.",
    "failed": "دانلود انجام نشد.",
    "expired": "این انتخاب منقضی شده؛ لینک را دوباره بفرستید.",
    "spotify_only_tracks": "فقط لینک آهنگ اسپاتیفای پشتیبانی می‌شود.",
    "spotify_found": "🎵 {name}\n(از روی نام، صدا از یوتیوب پیدا شد؛ فایل خود اسپاتیفای نیست.)",
    "spotify_none": "اطلاعات این آهنگ خوانده نشد.",
    "admin_private": "پنل سازنده فقط در گفت‌وگوی خصوصی در دسترس است.",
    "admin_denied": "دسترسی سازنده برای حساب شما ثبت نشده است.",
    "admin_title": "پنل سازندهٔ راتاتوسک",
    "admin_summary": "کاربران ثبت‌شده: {users}\nکارهای ثبت‌شده: {jobs}",
    "admin_ads": "مدیریت تبلیغات ({count} مورد)",
    "admin_ads_empty": "هنوز تبلیغی ثبت نشده است.",
    "admin_ad_status": "{title} — {status} — نمایش: {impressions}",
    "admin_enabled": "فعال",
    "admin_disabled": "خاموش",
    "admin_add_ad": "افزودن تبلیغ",
    "admin_manage_ads": "تبلیغات",
    "admin_summary_button": "آمار",
    "admin_back": "بازگشت",
    "admin_next": "بعدی",
    "admin_previous": "قبلی",
    "admin_turn_on": "روشن کردن",
    "admin_turn_off": "خاموش کردن",
    "admin_edit": "ویرایش",
    "admin_delete": "حذف",
    "admin_move_up": "بالا",
    "admin_move_down": "پایین",
    "admin_flow_cancel": "لغو: /cancel",
    "admin_ad_title_prompt": "عنوان تبلیغ را بفرستید (حداکثر ۸۰ نویسه).",
    "admin_ad_body_prompt": "متن تبلیغ را بفرستید (حداکثر ۹۰۰ نویسه).",
    "admin_ad_label_prompt": "متن دکمه را بفرستید (حداکثر ۳۲ نویسه)، یا برای تبلیغ بدون دکمه «-» بفرستید.",
    "admin_ad_url_prompt": "نشانی HTTPS دکمه را بفرستید.",
    "admin_invalid_title": "عنوان باید بین ۱ تا ۸۰ نویسه باشد.",
    "admin_invalid_body": "متن باید بین ۱ تا ۹۰۰ نویسه باشد.",
    "admin_invalid_label": "متن دکمه باید حداکثر ۳۲ نویسه باشد؛ یا «-» بفرستید.",
    "admin_invalid_url": "فقط نشانی HTTPS عمومی پذیرفته می‌شود. دوباره بفرستید یا /cancel بزنید.",
    "admin_ad_saved": "تبلیغ ذخیره شد و فعلاً خاموش است. برای نمایش آن را روشن کنید.",
    "admin_ad_updated": "تبلیغ به‌روزرسانی شد.",
    "admin_ad_deleted": "تبلیغ حذف شد.",
    "admin_ad_missing": "این تبلیغ دیگر وجود ندارد.",
    "admin_cancelled": "عملیات لغو شد.",
    "admin_ad_sent": "تبلیغ",
    "premium_private": "خرید اشتراک فقط در گفت‌وگوی خصوصی انجام می‌شود.",
    "premium_unavailable": "فروش اشتراک هنوز تنظیم نشده است؛ اطلاعات پرداخت را مدیر تکمیل می‌کند.",
    "premium_active": "اشتراک بدون تبلیغ شما فعال است تا {expires}.",
    "premium_order": (
        "پلن بدون تبلیغ: {days} روز\nمبلغ: {amount} {currency}\n\n"
        "کارت به نام: {card_name}\nشماره کارت: {card_number}\n"
        "شناسه سفارش: {order_id}\n\nپس از واریز، تصویر رسید را همین‌جا به شکل عکس بفرستید. "
        "رسید به‌تنهایی اشتراک را فعال نمی‌کند؛ پس از بررسی و تطبیق واریز توسط سازنده فعال می‌شود."
    ),
    "premium_waiting_receipt": "برای سفارش {order_id} هنوز تصویر رسید دریافت نشده است.",
    "premium_review_pending": "رسید سفارش {order_id} دریافت شد و در انتظار بررسی سازنده است.",
    "premium_receipt_required": "برای ارسال رسید ابتدا /premium را بزنید و سفارش بسازید.",
    "premium_photo_only": "لطفاً تصویر رسید را به شکل عکس بفرستید، نه فایل یا متن.",
    "premium_receipt_expired": "این سفارش منقضی شده است؛ برای ساخت سفارش تازه /premium را بزنید.",
    "premium_cancelled": "سفارش پرداخت لغو شد.",
    "premium_approved": "واریز تأیید شد؛ اشتراک بدون تبلیغ شما تا {expires} فعال است.",
    "premium_rejected": "رسید تأیید نشد. اگر فکر می‌کنید اشتباهی شده، با سازنده تماس بگیرید.",
    "premium_status_none": "سفارش پرداخت باز ندارید. برای شروع /premium را بزنید.",
    "admin_payments": "رسیدهای منتظر بررسی ({count})",
    "admin_payments_empty": "رسید منتظری برای بررسی وجود ندارد.",
    "admin_payment_row": "سفارش {order_id} — کاربر {user_id} — {amount} {currency}",
    "admin_payment_review": "سفارش {order_id}\nکاربر تلگرام: {user_id}\nمبلغ ثبت‌شده: {amount} {currency}\n\nرسید را جداگانه برای تطبیق با گردش واقعی حساب باز کنید.",
    "admin_view_receipt": "دیدن رسید",
    "admin_approve": "تأیید و فعال‌سازی",
    "admin_reject": "رد رسید",
    "admin_reference_prompt": "پس از بررسی گردش واقعی حساب، شناسهٔ یکتای تراکنش بانکی را بفرستید. بدون این شناسه اشتراک فعال نمی‌شود.",
    "admin_duplicate_reference": "این شناسهٔ تراکنش قبلاً استفاده شده است. شناسهٔ درست را بفرستید یا /cancel بزنید.",
    "admin_reference_invalid": "شناسه باید بین ۳ تا ۱۰۰ نویسه باشد.",
    "admin_payment_done": "سفارش بررسی و ثبت شد.",
    "admin_plan": "تنظیم پلن: {days} روز، {amount} {currency}",
    "admin_set_price": "تغییر مبلغ",
    "admin_set_days": "تغییر مدت",
    "admin_set_currency": "تغییر واحد پول",
    "admin_price_prompt": "مبلغ پلن را به عدد صحیح وارد کنید (واحد: {currency}).",
    "admin_days_prompt": "مدت پلن را به روز وارد کنید (از ۱ تا ۳۶۵۰).",
    "admin_currency_prompt": "واحد پول را بفرستید (حداکثر ۲۰ نویسه؛ مثلاً تومان).",
    "admin_value_invalid": "مقدار واردشده معتبر نیست؛ دوباره امتحان کنید یا /cancel بزنید.",
    "admin_plan_saved": "تنظیم پلن ذخیره شد.",
    "admin_plan_button": "پلن بدون تبلیغ",
    "admin_payments_button": "رسیدهای پرداخت",
    "admin_payment_notify": "رسید تازه‌ای در انتظار بررسی است.",
    "admin_cancel": "لغو سفارش",
}

EN = {
    "start": (
        "Hi! I'm the Ratatosk bot 🐿\n\n"
        "Send me a link to a video or song (YouTube, Instagram, Spotify, Twitter and many more) "
        "and choose the quality.\n\nHelp: /help"
    ),
    "help": (
        "• Send a link, then pick a video quality or audio only.\n"
        "• Spotify: the song is found on YouTube by title and artist and sent as audio "
        "(it is not Spotify's own file).\n"
        "• Instagram: public posts and reels only.\n"
        "• Files over {limit} cannot be sent because of Telegram's limit; choose a lower quality.\n"
        "• Only download what you have the right to download."
    ),
    "no_link": "Send a link (http or https).",
    "bad_link": "That link was not accepted.",
    "busy": "You already have a download running. Please wait.",
    "cooldown": "Please try again in a few seconds.",
    "not_allowed": "This bot is private.",
    "channel_not_configured": (
        "The required channel has not been configured yet. Please try again later."
    ),
    "join_required": "Join our channel to use Ratatoskr, then tap “Check membership”.",
    "join_button": "Join the channel",
    "check_membership": "Check membership",
    "membership_check_failed": (
        "I could not check your membership right now. Please try again in a moment."
    ),
    "membership_granted": "Membership verified. You can send a link now.",
    "checking": "Checking the link…",
    "queued": "Waiting in the download queue…",
    "cannot_read": "I could not read this link. It may be private, removed or limited to some countries.",
    "choose": "Choose the quality:",
    "video_btn": "🎬 {height}p",
    "best_btn": "🎬 Best quality",
    "audio_btn": "🎵 Audio only",
    "too_long": "This video is longer than {minutes} minutes and will not be downloaded.",
    "downloading": "Downloading…",
    "downloading_progress": "Downloading… {percent}%",
    "uploading": "Sending…",
    "too_big": "The file is larger than {limit}, which Telegram does not allow. Try a lower quality.",
    "failed": "The download failed.",
    "expired": "That choice expired; send the link again.",
    "spotify_only_tracks": "Only Spotify track links are supported.",
    "spotify_found": "🎵 {name}\n(Audio found on YouTube by name; it is not Spotify's own file.)",
    "spotify_none": "I could not read this track.",
    "admin_private": "The creator panel is available in a private chat only.",
    "admin_denied": "Your account is not configured as a creator.",
    "admin_title": "Ratatoskr creator panel",
    "admin_summary": "Registered users: {users}\nRecorded jobs: {jobs}",
    "admin_ads": "Manage ads ({count})",
    "admin_ads_empty": "There are no ads yet.",
    "admin_ad_status": "{title} — {status} — shown: {impressions}",
    "admin_enabled": "Enabled",
    "admin_disabled": "Disabled",
    "admin_add_ad": "Add an ad",
    "admin_manage_ads": "Ads",
    "admin_summary_button": "Stats",
    "admin_back": "Back",
    "admin_next": "Next",
    "admin_previous": "Previous",
    "admin_turn_on": "Enable",
    "admin_turn_off": "Disable",
    "admin_edit": "Edit",
    "admin_delete": "Delete",
    "admin_move_up": "Up",
    "admin_move_down": "Down",
    "admin_flow_cancel": "Cancel: /cancel",
    "admin_ad_title_prompt": "Send the ad title (up to 80 characters).",
    "admin_ad_body_prompt": "Send the ad text (up to 900 characters).",
    "admin_ad_label_prompt": "Send the button label (up to 32 characters), or send “-” for no button.",
    "admin_ad_url_prompt": "Send an HTTPS button URL.",
    "admin_invalid_title": "The title must be 1 to 80 characters.",
    "admin_invalid_body": "The text must be 1 to 900 characters.",
    "admin_invalid_label": "The button label must be at most 32 characters, or send “-”.",
    "admin_invalid_url": "Only a public HTTPS URL is accepted. Send it again or /cancel.",
    "admin_ad_saved": "Ad saved and disabled. Enable it when you are ready to show it.",
    "admin_ad_updated": "Ad updated.",
    "admin_ad_deleted": "Ad deleted.",
    "admin_ad_missing": "This ad no longer exists.",
    "admin_cancelled": "Operation cancelled.",
    "admin_ad_sent": "Sponsored",
    "premium_private": "Plan purchases are available in a private chat only.",
    "premium_unavailable": "The ad-free plan is not configured yet. Please check back later.",
    "premium_active": "Your ad-free plan is active until {expires}.",
    "premium_order": (
        "Ad-free plan: {days} days\nAmount: {amount} {currency}\n\n"
        "Cardholder: {card_name}\nCard number: {card_number}\n"
        "Order ID: {order_id}\n\nAfter transferring, send a photo of the receipt here. "
        "A receipt alone does not activate the plan; the creator will verify the actual bank deposit."
    ),
    "premium_waiting_receipt": "Order {order_id} is waiting for a receipt photo.",
    "premium_review_pending": "Receipt for order {order_id} was received and is awaiting creator review.",
    "premium_receipt_required": "Start with /premium to create a payment order before sending a receipt.",
    "premium_photo_only": "Send the receipt as a photo, not as a document or text.",
    "premium_receipt_expired": "This order expired. Send /premium to create a new one.",
    "premium_cancelled": "The payment order was cancelled.",
    "premium_approved": "Payment verified. Your ad-free plan is active until {expires}.",
    "premium_rejected": "The receipt could not be verified. Contact the creator if you believe this is an error.",
    "premium_status_none": "You have no open payment order. Send /premium to start one.",
    "admin_payments": "Receipts awaiting review ({count})",
    "admin_payments_empty": "There are no receipts awaiting review.",
    "admin_payment_row": "Order {order_id} — user {user_id} — {amount} {currency}",
    "admin_payment_review": "Order {order_id}\nTelegram user: {user_id}\nReported amount: {amount} {currency}\n\nOpen the receipt separately and compare it with the actual bank account activity.",
    "admin_view_receipt": "View receipt",
    "admin_approve": "Verify and activate",
    "admin_reject": "Reject receipt",
    "admin_reference_prompt": "After checking the actual bank activity, send the unique bank transaction reference. The plan will not activate without it.",
    "admin_duplicate_reference": "This transaction reference was already used. Send the correct reference or /cancel.",
    "admin_reference_invalid": "The reference must be 3 to 100 characters.",
    "admin_payment_done": "The payment request was reviewed and recorded.",
    "admin_plan": "Plan settings: {days} days, {amount} {currency}",
    "admin_set_price": "Change price",
    "admin_set_days": "Change duration",
    "admin_set_currency": "Change currency",
    "admin_price_prompt": "Send the plan price as a whole number (currency: {currency}).",
    "admin_days_prompt": "Send the plan duration in days (1 to 3650).",
    "admin_currency_prompt": "Send the currency label (up to 20 characters, e.g. toman).",
    "admin_value_invalid": "That value is invalid. Try again or send /cancel.",
    "admin_plan_saved": "Plan settings saved.",
    "admin_plan_button": "Ad-free plan",
    "admin_payments_button": "Payment receipts",
    "admin_payment_notify": "A new receipt is waiting for review.",
    "admin_cancel": "Cancel order",
}


def text(language_code: str | None, key: str, **values) -> str:
    table = FA if (language_code or "").lower().startswith("fa") else EN
    return table[key].format(**values) if values else table[key]
