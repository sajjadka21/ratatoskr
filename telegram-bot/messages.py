"""Bot texts in every supported language; English for users of any other language."""

FA = {
    "start": (
        "سلام! من ربات راتاتوسک هستم 🐿\n\n"
        "لینک یک ویدیو یا آهنگ را بفرستید (یوتیوب، اینستاگرام، اسپاتیفای، توییتر و بسیاری سایت‌های دیگر) "
        "تا کیفیتش را انتخاب کنید و فایل را برایتان بفرستم.\n\n"
        "راهنما: /help · فرمت پیش‌فرض: /settings · زبان: /language"
    ),
    "help": (
        "• لینک را بفرستید؛ کیفیت ویدیو یا «فقط صدا» را انتخاب کنید.\n"
        "• با /settings یک فرمت پیش‌فرض بگذارید تا هر بار پرسیده نشود.\n"
        "• زبان ربات با /language عوض می‌شود.\n"
        "• ویدیوهای کوتاه‌تر از ۱۵ ثانیه را می‌توانید به صورت GIF هم بگیرید.\n"
        "• اسپاتیفای: آهنگ از روی نام و خواننده در یوتیوب پیدا و به صورت صدا فرستاده می‌شود "
        "(فایل خود اسپاتیفای نیست).\n"
        "• یوتیوب: اگر ویدیو زیرنویس داشته باشد، می‌توانید فایل زیرنویس (SRT) را هم بگیرید.\n"
        "• اینستاگرام: فقط پست‌ها و ریل‌های عمومی.\n"
        "• لینک یک پروفایل اینستاگرام یا توییتر را بفرستید تا عکس پروفایل (و بنر توییتر) را بگیرید.\n"
        "• لینک مستقیم یک فایل را بفرستید تا خود فایل را بفرستم.\n"
        "• یک فایل بفرستید تا لینک دانلودش را بگیرید (سه روز معتبر؛ بعد از آن با دکمه‌ی زیر لینک، لینک تازه بگیرید).\n"
        "• فایل‌های بزرگ‌تر از {limit} به‌خاطر محدودیت تلگرام به‌صورت لینک دانلود (سه روز معتبر) فرستاده می‌شوند.\n"
        "• فقط محتوایی را دانلود کنید که حق دانلودش را دارید."
    ),
    "no_link": "یک لینک (http یا https) بفرستید.",
    "bad_link": "این لینک پذیرفته نشد.",
    "busy": "یک دانلود از شما در حال انجام است. کمی صبر کنید.",
    "cooldown": "لطفاً چند ثانیه بعد دوباره امتحان کنید.",
    "not_allowed": "این ربات خصوصی است.",
    "checking": "⏳ در حال بررسی لینک…",
    "cannot_read": "نتوانستم این لینک را بخوانم. ممکن است خصوصی، حذف‌شده یا محدود به برخی کشورها باشد.",
    "choose": "کیفیت را انتخاب کنید:",
    "video_btn": "🎬 {height}p",
    "best_btn": "🎬 بهترین کیفیت",
    "audio_btn": "🎵 فقط صدا",
    "gif_btn": "🎞 GIF",
    "subs_btn": "📝 زیرنویس",
    "ask_btn": "❓ هر بار بپرس",
    "settings": "فرمت پیش‌فرض دانلود را انتخاب کنید. اگر لینکی این فرمت را نداشته باشد، باز هم پرسیده می‌شود.",
    "settings_saved": "ذخیره شد: {choice}\nتغییر با /settings",
    "language": "زبان را انتخاب کنید:",
    "too_long": "این ویدیو از {minutes} دقیقه بلندتر است و دانلود نمی‌شود.",
    "downloading": "⏳ در حال دانلود…",
    "uploading": "⏳ در حال ارسال {size}… ({elapsed})",
    "queued": "⏳ در صف دانلود هستید؛ نفر {position}.",
    "too_big": "فایل بزرگ‌تر از {limit} است و ربات نمی‌تواند آن را دانلود کند. کیفیت پایین‌تر را امتحان کنید.",
    "file_too_big": "فایل بزرگ‌تر از {limit} است و ربات نمی‌تواند آن را دانلود کند.",
    "big_link": "فایل ({size}) برای تلگرام بزرگ است؛ از این لینک دانلودش کنید:\n🔗 {url}\n\nاین لینک تا {expires} کار می‌کند.",
    "big_link_failed": "فایل ({size}) برای تلگرام بزرگ است و ساخت لینک دانلود هم انجام نشد. کمی بعد یا با کیفیت پایین‌تر امتحان کنید.",
    "failed": "دانلود انجام نشد.",
    "expired": "این انتخاب منقضی شده؛ لینک را دوباره بفرستید.",
    "spotify_only_tracks": "فقط لینک آهنگ اسپاتیفای پشتیبانی می‌شود.",
    "spotify_found": "🎵 {name}\n(از روی نام، صدا از یوتیوب پیدا شد؛ فایل خود اسپاتیفای نیست.)",
    "spotify_none": "اطلاعات این آهنگ خوانده نشد.",
    "source_off": "دانلود از این سایت فعلاً غیرفعال است.",
    "paused": "ربات موقتاً متوقف شده است. لطفاً بعداً دوباره امتحان کنید.",
    "join_first": "برای استفاده از ربات، اول در این کانال‌ها عضو شوید و بعد دکمه‌ی «عضو شدم» را بزنید:",
    "joined_btn": "✅ عضو شدم",
    "error": "مشکلی پیش آمد. لطفاً دوباره امتحان کنید.",
    "link_making": "⏳ در حال ساخت لینک دانلود…",
    "file_link": "🔗 {url}\n\nاین لینک تا {expires} کار می‌کند؛ بعد از آن با دکمه‌ی زیر لینک تازه بگیرید.",
    "link_again_btn": "🔄 دریافت لینک",
    "link_too_big": "فایل‌های بزرگ‌تر از {limit} را نمی‌توانم به لینک تبدیل کنم.",
    "link_refused": "این فایل برای ربات بیش از حد بزرگ است و تلگرام اجازه‌ی دریافتش را نداد.",
    "link_unknown": "این فایل دیگر در دسترس نیست؛ دوباره بفرستیدش.",
    "cmd_start": "شروع",
    "cmd_help": "راهنما",
    "cmd_settings": "فرمت پیش‌فرض دانلود",
    "cmd_language": "زبان",
}

EN = {
    "start": (
        "Hi! I'm the Ratatosk bot 🐿\n\n"
        "Send me a link to a video or song (YouTube, Instagram, Spotify, Twitter and many more) "
        "and choose the quality.\n\nHelp: /help · Default format: /settings · Language: /language"
    ),
    "help": (
        "• Send a link, then pick a video quality or audio only.\n"
        "• Set a default format with /settings so you are not asked each time.\n"
        "• Change the bot's language with /language.\n"
        "• Videos shorter than 15 seconds can also be sent as a GIF.\n"
        "• Spotify: the song is found on YouTube by title and artist and sent as audio "
        "(it is not Spotify's own file).\n"
        "• YouTube: when a video has subtitles, you can also get the subtitle file (SRT).\n"
        "• Instagram: public posts and reels only.\n"
        "• Send a link to an Instagram or Twitter profile to get its picture (and the Twitter banner).\n"
        "• Send a direct link to a file and I will send you the file itself.\n"
        "• Send a file and I will give you a download link to it (valid for 3 days; "
        "after that, the button under the link gets a new one).\n"
        "• Files over {limit}, Telegram's limit, come as a download link (valid for 3 days).\n"
        "• Only download what you have the right to download."
    ),
    "no_link": "Send a link (http or https).",
    "bad_link": "That link was not accepted.",
    "busy": "You already have a download running. Please wait.",
    "cooldown": "Please try again in a few seconds.",
    "not_allowed": "This bot is private.",
    "checking": "⏳ Checking the link…",
    "cannot_read": "I could not read this link. It may be private, removed or limited to some countries.",
    "choose": "Choose the quality:",
    "video_btn": "🎬 {height}p",
    "best_btn": "🎬 Best quality",
    "audio_btn": "🎵 Audio only",
    "gif_btn": "🎞 GIF",
    "subs_btn": "📝 Subtitles",
    "ask_btn": "❓ Ask every time",
    "settings": "Choose your default download format. When a link does not have it, I will ask.",
    "settings_saved": "Saved: {choice}\nChange it with /settings",
    "language": "Choose your language:",
    "too_long": "This video is longer than {minutes} minutes and will not be downloaded.",
    "downloading": "⏳ Downloading…",
    "uploading": "⏳ Sending {size}… ({elapsed})",
    "queued": "⏳ You are number {position} in the download queue.",
    "too_big": "The file is larger than {limit}, the most I can download. Try a lower quality.",
    "file_too_big": "The file is larger than {limit}, the most I can download.",
    "big_link": "The file ({size}) is too big for Telegram, so here is a download link:\n🔗 {url}\n\nThis link works until {expires}.",
    "big_link_failed": "The file ({size}) is too big for Telegram, and making a download link failed. Try again later or pick a lower quality.",
    "failed": "The download failed.",
    "expired": "That choice expired; send the link again.",
    "spotify_only_tracks": "Only Spotify track links are supported.",
    "spotify_found": "🎵 {name}\n(Audio found on YouTube by name; it is not Spotify's own file.)",
    "spotify_none": "I could not read this track.",
    "source_off": "Downloads from this site are turned off for now.",
    "paused": "The bot is paused for now. Please try again later.",
    "join_first": "To use the bot, first join these channels, then tap “I joined”:",
    "joined_btn": "✅ I joined",
    "error": "Something went wrong. Please try again.",
    "link_making": "⏳ Making a download link…",
    "file_link": "🔗 {url}\n\nThis link works until {expires}; after that, tap the button for a new one.",
    "link_again_btn": "🔄 Get the link",
    "link_too_big": "Files over {limit} cannot be turned into a link.",
    "link_refused": "Telegram did not let the bot fetch this file because it is too big.",
    "link_unknown": "I no longer have this file; please send it again.",
    "cmd_start": "Start",
    "cmd_help": "Help",
    "cmd_settings": "Default download format",
    "cmd_language": "Language",
}


RU = {
    "start": (
        "Привет! Я бот Ratatosk 🐿\n\n"
        "Пришлите ссылку на видео или песню (YouTube, Instagram, Spotify, Twitter и многие другие сайты) "
        "и выберите качество.\n\nСправка: /help · Формат по умолчанию: /settings · Язык: /language"
    ),
    "help": (
        "• Пришлите ссылку и выберите качество видео или только звук.\n"
        "• Задайте формат по умолчанию в /settings, чтобы бот не спрашивал каждый раз.\n"
        "• Язык бота меняется в /language.\n"
        "• Видео короче 15 секунд можно получить и как GIF.\n"
        "• Spotify: песня ищется на YouTube по названию и исполнителю и отправляется как аудио "
        "(это не файл самого Spotify).\n"
        "• YouTube: если у видео есть субтитры, можно получить и файл субтитров (SRT).\n"
        "• Instagram: только публичные посты и Reels.\n"
        "• Пришлите ссылку на профиль в Instagram или Twitter, чтобы получить его аватар (и баннер Twitter).\n"
        "• Пришлите прямую ссылку на файл, и я отправлю сам файл.\n"
        "• Пришлите файл, и я дам ссылку на его скачивание (действует 3 дня; "
        "потом кнопка под ссылкой выдаст новую).\n"
        "• Файлы больше {limit} (лимит Telegram) приходят ссылкой на скачивание (действует 3 дня).\n"
        "• Скачивайте только то, на что у вас есть права."
    ),
    "no_link": "Пришлите ссылку (http или https).",
    "bad_link": "Эта ссылка не принята.",
    "busy": "У вас уже идёт загрузка. Пожалуйста, подождите.",
    "cooldown": "Попробуйте ещё раз через несколько секунд.",
    "not_allowed": "Это закрытый бот.",
    "checking": "⏳ Проверяю ссылку…",
    "cannot_read": "Не удалось прочитать эту ссылку. Возможно, материал закрыт, удалён или доступен не во всех странах.",
    "choose": "Выберите качество:",
    "video_btn": "🎬 {height}p",
    "best_btn": "🎬 Лучшее качество",
    "audio_btn": "🎵 Только звук",
    "gif_btn": "🎞 GIF",
    "subs_btn": "📝 Субтитры",
    "ask_btn": "❓ Спрашивать каждый раз",
    "settings": "Выберите формат загрузки по умолчанию. Если у ссылки его нет, я спрошу.",
    "settings_saved": "Сохранено: {choice}\nИзменить: /settings",
    "language": "Выберите язык:",
    "too_long": "Это видео длиннее {minutes} мин., поэтому оно не будет загружено.",
    "downloading": "⏳ Скачиваю…",
    "uploading": "⏳ Отправляю {size}… ({elapsed})",
    "queued": "⏳ Ваше место в очереди на загрузку: {position}.",
    "too_big": "Файл больше {limit}, а это мой предел загрузки. Попробуйте качество пониже.",
    "file_too_big": "Файл больше {limit}, а это мой предел загрузки.",
    "big_link": "Файл ({size}) слишком большой для Telegram, поэтому вот ссылка на скачивание:\n🔗 {url}\n\nСсылка действует до {expires}.",
    "big_link_failed": "Файл ({size}) слишком большой для Telegram, а создать ссылку на скачивание не удалось. Попробуйте позже или выберите качество пониже.",
    "failed": "Не удалось скачать.",
    "expired": "Этот выбор устарел; пришлите ссылку ещё раз.",
    "spotify_only_tracks": "Из Spotify поддерживаются только ссылки на треки.",
    "spotify_found": "🎵 {name}\n(Звук найден на YouTube по названию; это не файл самого Spotify.)",
    "spotify_none": "Не удалось прочитать данные этого трека.",
    "source_off": "Загрузка с этого сайта временно отключена.",
    "paused": "Бот временно приостановлен. Попробуйте позже.",
    "join_first": "Чтобы пользоваться ботом, сначала подпишитесь на эти каналы, затем нажмите «Я подписался(-ась)»:",
    "joined_btn": "✅ Я подписался(-ась)",
    "error": "Что-то пошло не так. Попробуйте ещё раз.",
    "link_making": "⏳ Создаю ссылку на скачивание…",
    "file_link": "🔗 {url}\n\nСсылка действует до {expires}; потом нажмите кнопку, чтобы получить новую.",
    "link_again_btn": "🔄 Получить ссылку",
    "link_too_big": "Файлы больше {limit} нельзя превратить в ссылку.",
    "link_refused": "Telegram не дал боту скачать этот файл: он слишком большой.",
    "link_unknown": "Этого файла у меня больше нет; пришлите его ещё раз.",
    "cmd_start": "Начать",
    "cmd_help": "Справка",
    "cmd_settings": "Формат загрузки по умолчанию",
    "cmd_language": "Язык",
}

TEXTS = {"en": EN, "fa": FA, "ru": RU}
# Each name in its own language, so everyone can find theirs.
LANGUAGES = {"en": "English", "fa": "فارسی", "ru": "Русский"}


def text(language_code: str | None, key: str, **values) -> str:
    table = TEXTS.get((language_code or "").split("-")[0].lower(), EN)
    return table[key].format(**values) if values else table[key]
