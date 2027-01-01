import asyncio
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from cache import connection  # noqa: E402

FILTERED = [(None, None, None, "", ("10.10.34.36", 0))]  # what filtered DNS answers
URL = "https://x.com/amirreza_gif/status/2130262988502237295/video/1"


def load_bot(tmp_path, monkeypatch):
    monkeypatch.setenv("CACHE_DB_PATH", str(tmp_path / "cache.sqlite3"))
    monkeypatch.setenv("STATE_FILE", str(tmp_path / "state.json"))
    import bot

    monkeypatch.setattr(bot.socket, "getaddrinfo", lambda *args: FILTERED)
    return bot


def test_behind_a_proxy_local_dns_answers_are_ignored(tmp_path, monkeypatch):
    bot = load_bot(tmp_path, monkeypatch)
    monkeypatch.setattr(bot, "PROXY_URL", "socks5h://proxy:1080")
    assert asyncio.run(bot.resolves_publicly(URL))


def test_without_a_proxy_private_answers_are_rejected(tmp_path, monkeypatch):
    bot = load_bot(tmp_path, monkeypatch)
    monkeypatch.setattr(bot, "PROXY_URL", None)
    assert not asyncio.run(bot.resolves_publicly(URL))


class FakeQuery:
    def __init__(self, data):
        self.data, self.answers, self.edits = data, [], []
        self.message = FakeMessage()

    async def answer(self, text=None):
        self.answers.append(text)

    async def edit_message_text(self, text):
        self.edits.append(text)


class FakeMessage:
    chat_id = 7

    def __init__(self):
        self.replies, self.deleted = [], False

    async def reply_text(self, text, **kwargs):
        self.replies.append(text)
        return self

    async def delete(self):
        self.deleted = True


class FakeUpdate:
    def __init__(self, query, user_id=7):
        self.callback_query = query
        self.effective_user = type("U", (), {"id": user_id, "language_code": "en"})()
        self.effective_message = query.message

    def get_bot(self):
        return type("B", (), {"id": 1})()


class FakeContext:
    def __init__(self):
        self.user_data = {}


def test_download_over_the_limit_raises_too_big(tmp_path, monkeypatch):
    bot = load_bot(tmp_path, monkeypatch)

    class SkippingYDL:
        def __init__(self, options):
            self.options = options

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def extract_info(self, target, download):
            self.options["logger"].debug("[download] File is larger than max-filesize (9 bytes > 1 bytes). Aborting.")
            (tmp_path / "dl" / "audio.f251.webm").write_bytes(b"x")  # the merge's other half

    (tmp_path / "dl").mkdir()
    monkeypatch.setattr(bot.yt_dlp, "YoutubeDL", SkippingYDL)
    try:
        bot.download("https://example.com/v", bot.Choice("video", 720), str(tmp_path / "dl"))
    except bot.TooBig:
        pass
    else:
        raise AssertionError("expected TooBig")


def test_download_with_nothing_and_no_size_skip_is_a_plain_failure(tmp_path, monkeypatch):
    bot = load_bot(tmp_path, monkeypatch)

    class EmptyYDL(dict):
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def extract_info(self, target, download):
            return None

    monkeypatch.setattr(bot.yt_dlp, "YoutubeDL", EmptyYDL)
    try:
        bot.download("https://example.com/v", bot.Choice("video", 720), str(tmp_path))
    except bot.TooBig:
        raise AssertionError("not a size skip")
    except RuntimeError:
        pass


def test_busy_user_gets_a_toast_and_keeps_the_choice(tmp_path, monkeypatch):
    bot = load_bot(tmp_path, monkeypatch)
    context = FakeContext()
    context.user_data["pending"] = {"tok": {"identity": "x", "at": bot.time.monotonic()}}
    query = FakeQuery("v:720:tok")
    bot.busy_users.add(7)
    try:
        asyncio.run(bot.on_choice(FakeUpdate(query), context))
    finally:
        bot.busy_users.discard(7)
    assert query.answers == [bot.text("en", "busy")]
    assert query.edits == []
    assert "tok" in context.user_data["pending"]


def test_unknown_choice_is_answered_once_and_marked_expired(tmp_path, monkeypatch):
    bot = load_bot(tmp_path, monkeypatch)
    query = FakeQuery("v:720:gone")
    asyncio.run(bot.on_choice(FakeUpdate(query), FakeContext()))
    assert query.answers == [None]
    assert query.edits == [bot.text("en", "expired")]


def test_joined_button_rechecks_then_handles_the_link(tmp_path, monkeypatch):
    bot = load_bot(tmp_path, monkeypatch)
    context = FakeContext()
    token = bot.remember_pending(context, {"link": URL, "at": bot.time.monotonic()})
    missing = [["@chan"]]
    handled = []

    async def fake_missing(context, user_id):
        return missing[0]

    async def fake_handle(context, user_id, lang, message, url):
        handled.append(url)

    monkeypatch.setattr(bot, "missing_sponsors", fake_missing)
    monkeypatch.setattr(bot, "handle_link", fake_handle)
    query = FakeQuery(f"j:{token}")
    asyncio.run(bot.on_joined(FakeUpdate(query), context))
    assert query.answers == [bot.text("en", "join_first")] and handled == []

    missing[0] = []
    query = FakeQuery(f"j:{token}")
    asyncio.run(bot.on_joined(FakeUpdate(query), context))
    assert query.answers == [None] and handled == [URL] and query.message.deleted

    query = FakeQuery(f"j:{token}")
    asyncio.run(bot.on_joined(FakeUpdate(query), context))
    assert query.edits == [bot.text("en", "expired")]


def test_media_on_a_private_host_is_rejected(tmp_path, monkeypatch):
    bot = load_bot(tmp_path, monkeypatch)
    monkeypatch.setattr(bot, "PROXY_URL", "socks5h://proxy:1080")
    assert asyncio.run(bot.media_is_public({"url": "https://cdn.example/a.mp4"}))
    assert not asyncio.run(bot.media_is_public({"webpage_url": "http://127.0.0.1/x"}))


def test_not_allowed_users_are_not_stored(tmp_path, monkeypatch):
    bot = load_bot(tmp_path, monkeypatch)
    monkeypatch.setattr(bot, "ALLOWED", {1})
    monkeypatch.setattr(bot, "USER_STORE", bot.UserStore(str(tmp_path / "users.sqlite3")))
    update = FakeUpdate(FakeQuery("x"), user_id=7)
    assert not asyncio.run(bot.allowed(update))
    assert bot.USER_STORE.user_ids(1) == []
    update = FakeUpdate(FakeQuery("x"), user_id=1)
    assert asyncio.run(bot.allowed(update))
    assert bot.USER_STORE.user_ids(1) == [1]


def test_error_handler_replies_in_private_and_never_raises(tmp_path, monkeypatch):
    bot = load_bot(tmp_path, monkeypatch)
    context = type("C", (), {"error": ValueError("boom")})()
    message = FakeMessage()
    update = bot.Update.de_json(
        {"update_id": 1, "message": {"message_id": 1, "date": 0, "chat": {"id": 7, "type": "private"}, "text": "x"}},
        None,
    )
    monkeypatch.setattr(bot.Update, "effective_message", property(lambda self: message))
    asyncio.run(bot.on_error(update, context))
    assert message.replies == [bot.text(None, "error")]

    async def broken(*args, **kwargs):
        raise RuntimeError("network down")

    message.reply_text = broken
    asyncio.run(bot.on_error(update, context))  # must not raise
    asyncio.run(bot.on_error(None, context))


def test_a_tap_answered_too_late_still_counts(tmp_path, monkeypatch):
    bot = load_bot(tmp_path, monkeypatch)
    monkeypatch.setattr(bot, "USER_STORE", bot.UserStore(str(tmp_path / "users.sqlite3")))

    class LateQuery(FakeQuery):
        error = "Query is too old and response timeout expired or query id is invalid"

        async def answer(self, text=None):
            raise bot.BadRequest(self.error)

        async def edit_message_text(self, text, reply_markup=None):
            self.edits.append(text)

    query = LateQuery("l:fa")
    asyncio.run(bot.on_language(FakeUpdate(query), None))
    assert query.edits == [bot.text("fa", "start")]

    query.error = "Something else"
    with pytest.raises(bot.BadRequest):
        asyncio.run(bot.answer(query))


def test_a_dropped_connection_logs_one_line_and_other_polling_errors_a_traceback(tmp_path, monkeypatch, caplog):
    bot = load_bot(tmp_path, monkeypatch)
    bot.on_polling_error(bot.NetworkError("Bad Gateway"))
    bot.on_polling_error(bot.Forbidden("no"))
    dropped, refused = caplog.records
    assert dropped.levelname == "WARNING" and not dropped.exc_info
    assert refused.levelname == "ERROR" and refused.exc_info


def test_table_aligns_columns():
    import bot

    assert bot.table([("a", 1, "x"), ("long", 100, "yy")]) == "<pre>a       1  x\nlong  100  yy</pre>"
    assert bot.table([("<x>", "&")]) == "<pre>&lt;x&gt;  &amp;</pre>"


class FakeAdminQuery(FakeQuery):
    async def answer(self, text=None):
        self.answers.append(text)

    async def edit_message_text(self, text, **kwargs):
        self.edits.append(text)


def test_admin_buttons_toggle_sources_and_remove_sponsors(tmp_path, monkeypatch):
    bot = load_bot(tmp_path, monkeypatch)
    monkeypatch.setattr(bot, "ADMINS", {7})
    monkeypatch.setattr(bot, "settings", {"disabled_sources": [], "sponsors": ["@chan"], "shorten": True, "paused": False})
    query = FakeAdminQuery("p:src:youtube")
    asyncio.run(bot.on_admin(FakeUpdate(query), FakeContext()))
    assert bot.settings["disabled_sources"] == ["youtube"] and query.answers == ["youtube is now off."]
    asyncio.run(bot.on_admin(FakeUpdate(FakeAdminQuery("p:src:youtube")), FakeContext()))
    assert bot.settings["disabled_sources"] == []
    query = FakeAdminQuery("p:rm:@chan")
    asyncio.run(bot.on_admin(FakeUpdate(query), FakeContext()))
    assert bot.settings["sponsors"] == [] and "@chan\n" not in query.edits[0]
    assert bot.load_settings(str(tmp_path / "state.json")) == bot.settings


def test_admin_buttons_ignore_non_admins_and_forged_data(tmp_path, monkeypatch):
    bot = load_bot(tmp_path, monkeypatch)
    monkeypatch.setattr(bot, "ADMINS", {1})
    monkeypatch.setattr(bot, "settings", {"disabled_sources": [], "sponsors": [], "shorten": True, "paused": False})
    query = FakeAdminQuery("p:src:youtube")
    asyncio.run(bot.on_admin(FakeUpdate(query, user_id=7), FakeContext()))
    assert bot.settings["disabled_sources"] == [] and query.answers == [None] and query.edits == []
    query = FakeAdminQuery("p:src:nope")
    asyncio.run(bot.on_admin(FakeUpdate(query, user_id=1), FakeContext()))
    assert bot.settings["disabled_sources"] == [] and query.answers == [None] and len(query.edits) == 1


def test_admin_callbacks_never_catch_download_choices(tmp_path, monkeypatch):
    bot = load_bot(tmp_path, monkeypatch)
    for choice in (bot.Choice("video", 720), bot.Choice("audio"), bot.Choice("gif")):
        assert not choice.encode("tok").startswith(("p:", "b:", "l:"))


class FakeChatMessage:
    chat_id = 7

    def __init__(self, message_id=1, text=None, forward_origin=None):
        self.message_id, self.text, self.forward_origin = message_id, text, forward_origin
        self.replies, self.edits = [], []

    async def reply_text(self, text, **kwargs):
        self.replies.append((text, kwargs.get("reply_markup")))
        return self

    async def edit_text(self, text, **kwargs):
        self.edits.append((text, kwargs.get("reply_markup")))


class FakeBroadcastQuery(FakeAdminQuery):
    def __init__(self, data, message):
        super().__init__(data)
        self.message, self.markups = message, []

    async def answer(self, text=None, show_alert=False):
        self.answers.append(text)

    async def edit_message_reply_markup(self, markup):
        self.markups.append(markup)


class FakeBot:
    id = 1

    def __init__(self, unreachable=()):
        self.unreachable, self.sent, self.deleted = set(unreachable), [], []

    async def copy_message(self, chat_id, from_chat_id, message_id, reply_markup=None):
        return await self.deliver(chat_id, ("copy", from_chat_id, message_id, reply_markup))

    async def forward_message(self, chat_id, from_chat_id, message_id):
        return await self.deliver(chat_id, ("forward", from_chat_id, message_id))

    async def deliver(self, chat_id, what):
        if chat_id in self.unreachable:
            from telegram.error import Forbidden

            raise Forbidden("bot was blocked by the user")
        self.sent.append((chat_id, what))
        return type("M", (), {"message_id": 100 + len(self.sent)})()

    async def delete_message(self, chat_id, message_id):
        self.deleted.append((chat_id, message_id))
        return True


class FakeApplication:
    def __init__(self):
        self.tasks = []

    def create_task(self, coroutine, **kwargs):
        self.tasks.append(coroutine)


class FakeBroadcastContext(FakeContext):
    def __init__(self, bot):
        super().__init__()
        self.bot, self.application = bot, FakeApplication()


def message_update(message, user_id=7):
    update = FakeUpdate(FakeQuery("x"), user_id)
    update.message = message
    return update


def run_tasks(context):
    while context.application.tasks:
        asyncio.run(context.application.tasks.pop(0))


def test_broadcast_with_buttons_is_sent_to_everyone_then_deleted(tmp_path, monkeypatch):
    bot = load_bot(tmp_path, monkeypatch)
    monkeypatch.setattr(bot, "ADMINS", {7})
    monkeypatch.setattr(bot, "BROADCAST_RATE", 10_000)
    monkeypatch.setattr(bot, "USER_STORE", bot.UserStore(str(tmp_path / "users.sqlite3")))
    for user_id in (7, 8, 9):
        bot.USER_STORE.remember(1, user_id)
    bot.USER_STORE.remember(2, 10)  # another bot's user
    context = FakeBroadcastContext(FakeBot(unreachable={9}))
    panel = FakeChatMessage()

    asyncio.run(bot.on_broadcast(FakeUpdate(FakeBroadcastQuery("b:new", panel)), context))
    assert panel.replies[0][0] == bot.BROADCAST_PROMPT
    try:
        asyncio.run(bot.on_broadcast_draft(message_update(FakeChatMessage(message_id=50)), context))
    except bot.ApplicationHandlerStop:
        pass
    asyncio.run(bot.on_broadcast(FakeUpdate(FakeBroadcastQuery("b:buttons", panel)), context))
    reply = FakeChatMessage(message_id=51, text="no link")
    try:
        asyncio.run(bot.on_broadcast_draft(message_update(reply), context))
    except bot.ApplicationHandlerStop:
        pass
    assert reply.replies[0][0].startswith("Line 1 is not a button") and context.user_data["broadcast"]["step"] == "buttons"
    reply = FakeChatMessage(message_id=52, text="Site - https://example.com")
    try:
        asyncio.run(bot.on_broadcast_draft(message_update(reply), context))
    except bot.ApplicationHandlerStop:
        pass
    assert "3 users with the buttons above" in reply.replies[0][0]

    status = FakeChatMessage()
    asyncio.run(bot.on_broadcast(FakeUpdate(FakeBroadcastQuery("b:send", status)), context))
    asyncio.run(bot.on_broadcast(FakeUpdate(FakeBroadcastQuery("b:send", status)), context))  # double tap
    run_tasks(context)
    preview, *sent = context.bot.sent  # the preview went to the admin when the buttons were set
    assert preview[0] == 7 and [chat for chat, _ in sent] == [7, 8]
    assert all(what[2] == 50 and what[3].inline_keyboard[0][0].url == "https://example.com" for _, what in sent)
    body, keyboard = status.edits[-1]
    assert "Delivered    2\nNot reached  1" in body
    delete_data = keyboard.inline_keyboard[0][0].callback_data

    query = FakeBroadcastQuery(delete_data, status)
    asyncio.run(bot.on_broadcast(FakeUpdate(query), context))
    confirm = query.markups[0].inline_keyboard[0][0].callback_data
    asyncio.run(bot.on_broadcast(FakeUpdate(FakeBroadcastQuery(confirm, status)), context))
    run_tasks(context)
    assert context.bot.deleted == [(7, 102), (8, 103)]
    assert "Deleted  2" in status.edits[-1][0]
    query = FakeBroadcastQuery(confirm, status)  # a second tap after deletion
    asyncio.run(bot.on_broadcast(FakeUpdate(query), context))
    assert query.answers == ["This is no longer available."] and context.application.tasks == []


def test_forwarded_broadcast_is_forwarded_and_others_pass_through(tmp_path, monkeypatch):
    bot = load_bot(tmp_path, monkeypatch)
    monkeypatch.setattr(bot, "ADMINS", {7})
    monkeypatch.setattr(bot, "BROADCAST_RATE", 10_000)
    monkeypatch.setattr(bot, "USER_STORE", bot.UserStore(str(tmp_path / "users.sqlite3")))
    bot.USER_STORE.remember(1, 8)
    context = FakeBroadcastContext(FakeBot())
    asyncio.run(bot.on_broadcast_draft(message_update(FakeChatMessage(text=URL)), context))  # not composing: no stop

    context.user_data["broadcast"] = {"step": "message"}
    forwarded = FakeChatMessage(message_id=60, forward_origin=object())
    try:
        asyncio.run(bot.on_broadcast_draft(message_update(forwarded), context))
    except bot.ApplicationHandlerStop:
        pass
    labels = [b.text for b in forwarded.replies[0][1].inline_keyboard[0]]
    assert "as a forward" in forwarded.replies[0][0] and not any("Buttons" in label for label in labels)
    asyncio.run(bot.on_broadcast(FakeUpdate(FakeBroadcastQuery("b:send", FakeChatMessage())), context))
    run_tasks(context)
    assert context.bot.sent == [(8, ("forward", 7, 60))]


def test_broadcast_buttons_ignore_non_admins(tmp_path, monkeypatch):
    bot = load_bot(tmp_path, monkeypatch)
    monkeypatch.setattr(bot, "ADMINS", {1})
    context = FakeBroadcastContext(FakeBot())
    context.user_data["broadcast"] = {"step": "ready", "forward": False, "rows": [], "chat_id": 7, "message_id": 1}
    query = FakeBroadcastQuery("b:send", FakeChatMessage())
    asyncio.run(bot.on_broadcast(FakeUpdate(query, user_id=7), context))
    assert query.answers == [None] and context.application.tasks == [] and "broadcast" in context.user_data


def test_paced_waits_out_flood_control_and_skips_blocked_chats(tmp_path, monkeypatch):
    bot = load_bot(tmp_path, monkeypatch)
    monkeypatch.setattr(bot, "BROADCAST_RATE", 10_000)
    calls = []

    async def flaky():
        calls.append(1)
        if len(calls) == 1:
            raise bot.RetryAfter(0)
        return "ok"

    assert asyncio.run(bot.paced(flaky)) == "ok" and len(calls) == 2
    assert asyncio.run(bot.paced(lambda: FakeBot({1}).deliver(1, None))) is None


def serve(bot, monkeypatch, handler):
    import httpx

    real = httpx.AsyncClient
    monkeypatch.setattr(bot, "PROXY_URL", "socks5h://proxy:1080")  # skip local DNS in tests
    monkeypatch.setattr(bot.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler), **{k: v for k, v in kw.items() if k != "proxy"}))


class FileBot:
    def __init__(self):
        self.documents = []

    async def send_document(self, chat_id, document, filename):
        self.documents.append((chat_id, filename, document.read()))


class FileNote(FakeMessage):
    def __init__(self):
        super().__init__()
        self.edits = []

    async def edit_text(self, text, **kwargs):
        self.edits.append(text)


def send(bot, url="https://files.example.com/a/report.pdf"):
    context, note = FakeContext(), FileNote()
    context.bot = FileBot()
    handled = asyncio.run(bot.send_direct_file(context, 7, "en", url, note))
    return handled, context.bot.documents, note


def test_direct_file_is_sent_as_a_document_after_a_redirect(tmp_path, monkeypatch):
    import httpx

    bot = load_bot(tmp_path, monkeypatch)
    serve(bot, monkeypatch, lambda r: httpx.Response(302, headers={"location": "/real.pdf"}) if r.url.path != "/real.pdf"
          else httpx.Response(200, headers={"content-type": "application/pdf"}, content=b"%PDF"))
    handled, documents, note = send(bot)
    assert handled and documents == [(7, "real.pdf", b"%PDF")] and note.deleted
    assert 7 not in bot.busy_users


def test_web_pages_go_on_to_yt_dlp(tmp_path, monkeypatch):
    import httpx

    bot = load_bot(tmp_path, monkeypatch)
    serve(bot, monkeypatch, lambda r: httpx.Response(200, headers={"content-type": "text/html"}, content=b"<html>"))
    assert send(bot)[0] is False
    serve(bot, monkeypatch, lambda r: httpx.Response(403))
    assert send(bot)[0] is False


def test_direct_file_too_big_for_telegram_becomes_a_link(tmp_path, monkeypatch):
    import httpx

    bot = load_bot(tmp_path, monkeypatch)
    monkeypatch.setattr(bot, "UPLOAD_LIMIT", 10)
    monkeypatch.setattr(bot, "upload_file", lambda path, progress=None: f"https://temp.sh/x/{path.name}")
    monkeypatch.setattr(bot, "XLGL_API_KEY", None)
    serve(bot, monkeypatch, lambda r: httpx.Response(200, headers={"content-type": "application/pdf"}, content=b"x" * 16))
    handled, documents, note = send(bot)
    assert handled and not documents and not note.deleted and "https://temp.sh/x/report.pdf" in note.edits[-1]


def test_download_too_big_for_telegram_becomes_a_link_or_says_why_not(tmp_path, monkeypatch):
    bot = load_bot(tmp_path, monkeypatch)
    monkeypatch.setattr(bot, "UPLOAD_LIMIT", 10)
    monkeypatch.setattr(bot, "MEDIA_CACHE", None)
    monkeypatch.setattr(bot, "XLGL_API_KEY", None)
    recorded = []
    monkeypatch.setattr(bot, "record_event", lambda source, kind, error=None, **measured: recorded.append((source, kind, error)))

    def fake_download(target, choice, directory, subtitles, progress):
        path = bot.Path(directory) / "clip.mp4"
        path.write_bytes(b"x" * 16)
        return path

    def broken(path, progress=None):
        raise RuntimeError("500 Internal Server Error")

    monkeypatch.setattr(bot, "download", fake_download)
    entry = {"identity": "Youtube:1", "target": "https://youtu.be/1", "source": "youtube", "title": "clip"}
    for upload, expected in ((lambda path, progress=None: "https://temp.sh/x/clip.mp4", "https://temp.sh/x/clip.mp4"), (broken, "link failed")):
        monkeypatch.setattr(bot, "upload_file", upload)
        note = FileNote()
        asyncio.run(bot.deliver(FakeContext(), 7, "en", entry, bot.Choice("video", 720), note))
        assert expected in note.edits[-1] and not note.deleted and 7 not in bot.busy_users
    assert recorded == [("youtube", "video", None), ("youtube", "video", bot.NO_HOST)]


def test_link_limit_leaves_room_to_merge(tmp_path, monkeypatch):
    bot = load_bot(tmp_path, monkeypatch)
    mb = 1024 * 1024
    for free, expected in ((1000 * mb, 400 * mb), (10**15, bot.LINK_LIMIT), (0, bot.UPLOAD_LIMIT)):
        monkeypatch.setattr(bot.shutil, "disk_usage", lambda path, free=free: type("U", (), {"free": free})())
        assert bot.link_limit(str(tmp_path)) == expected


def test_a_broken_status_never_fails_the_job(tmp_path, monkeypatch):
    bot = load_bot(tmp_path, monkeypatch)

    async def job():
        async with bot.showing(FileNote(), lambda: 1 / 0):
            await asyncio.sleep(0.01)
        return "done"

    assert asyncio.run(job()) == "done"


def test_direct_file_over_the_limit_is_refused_even_without_a_length(tmp_path, monkeypatch):
    import httpx

    bot = load_bot(tmp_path, monkeypatch)
    monkeypatch.setattr(bot, "link_limit", lambda directory: 10)

    async def chunks():
        yield b"x" * 8
        yield b"x" * 8

    serve(bot, monkeypatch, lambda r: httpx.Response(200, content=chunks()))
    handled, documents, note = send(bot)
    assert handled and not documents and "larger than" in note.edits[-1]


def test_direct_file_redirect_into_the_local_network_is_rejected(tmp_path, monkeypatch):
    import httpx

    bot = load_bot(tmp_path, monkeypatch)
    serve(bot, monkeypatch, lambda r: httpx.Response(302, headers={"location": "http://127.0.0.1/secret"}))
    handled, documents, note = send(bot)
    assert handled and not documents and note.edits[-1] == "That link was not accepted."


class LinkFile:
    def __init__(self, file_id, unique_id="u1", file_name="a.pdf"):
        self.file_id, self.file_unique_id, self.file_name, self.file_size = file_id, unique_id, file_name, 4


class LinkMessage(FileNote):
    def __init__(self, chat_id, message_id, file_id):
        super().__init__()
        self.chat_id, self.message_id, self.document = chat_id, message_id, LinkFile(file_id)
        self.effective_attachment = self.document
        self.forwarded = []

    async def forward(self, chat_id):
        self.forwarded.append(chat_id)
        return LinkMessage(chat_id, 900, "cache-fid")


class LinkBot:
    id = 1

    def __init__(self):
        self.fetched = []

    async def get_file(self, file_id):
        self.fetched.append(file_id)

        class File:
            async def download_to_drive(self, path):
                path.write_bytes(b"%PDF")

        return File()


def test_file_link_is_uploaded_reused_and_renewed_from_the_cache_group(tmp_path, monkeypatch):
    bot = load_bot(tmp_path, monkeypatch)
    monkeypatch.setattr(bot, "CACHE_CHAT_ID", -100)
    monkeypatch.setattr(bot, "USER_STORE", bot.UserStore(str(tmp_path / "users.sqlite3")))
    uploads = []
    monkeypatch.setattr(bot, "upload_file", lambda path, progress=None: uploads.append(path.read_bytes()) or f"https://temp.sh/{len(uploads)}/a.pdf")
    context = FakeContext()
    context.bot = LinkBot()

    message, note = LinkMessage(7, 1, "user-fid"), FileNote()
    asyncio.run(bot.send_file_link(context, 7, "en", "u1", note, message))
    assert message.forwarded == [-100] and context.bot.fetched == ["cache-fid"] and uploads == [b"%PDF"]
    assert "https://temp.sh/1/a.pdf" in note.edits[-1]
    row = bot.USER_STORE.file_link(1, "u1")
    assert (row["chat_id"], row["message_id"], row["file_name"]) == (-100, 900, "a.pdf")

    note = FileNote()  # the same file again while the link works
    asyncio.run(bot.send_file_link(context, 7, "en", "u1", note, LinkMessage(7, 2, "user-fid")))
    assert len(uploads) == 1 and "https://temp.sh/1/a.pdf" in note.edits[-1]

    bot.USER_STORE.put_file_link(1, "u1", -100, 900, "cache-fid", "a.pdf", row["url"], int(bot.time.time()))
    note = FileNote()  # expired: the button fetches the cache group's copy again
    asyncio.run(bot.send_file_link(context, 7, "en", "u1", note))
    assert context.bot.fetched == ["cache-fid", "cache-fid"] and "https://temp.sh/2/a.pdf" in note.edits[-1]
    assert bot.USER_STORE.file_link(1, "u1")["expires_at"] > bot.time.time() + 2 * 86400
    assert 7 not in bot.busy_users

    note = FileNote()
    asyncio.run(bot.send_file_link(context, 7, "en", "nope", note))
    assert note.edits == [bot.text("en", "link_unknown")]


def test_link_limit_defaults_to_4_gb_and_telegrams_own_refusal_is_explained(tmp_path, monkeypatch):
    bot = load_bot(tmp_path, monkeypatch)
    assert bot.human_size(bot.LINK_LIMIT) == "4.0 GB"
    monkeypatch.setattr(bot, "CACHE_CHAT_ID", None)
    monkeypatch.setattr(bot, "USER_STORE", bot.UserStore(str(tmp_path / "users.sqlite3")))

    class CloudBot:
        id = 1

        async def get_file(self, file_id):
            raise bot.BadRequest("File is too big")

    context, note = FakeContext(), FileNote()
    context.bot = CloudBot()
    asyncio.run(bot.send_file_link(context, 7, "en", "u1", note, LinkMessage(7, 1, "user-fid")))
    assert note.edits[-1] == bot.text("en", "link_refused")
    assert bot.USER_STORE.file_link(1, "u1") is None and 7 not in bot.busy_users


def test_queued_jobs_see_their_place_and_run_in_order(tmp_path, monkeypatch):
    bot = load_bot(tmp_path, monkeypatch)
    monkeypatch.setattr(bot, "PROGRESS_SECONDS", 0.01)

    class Note:
        def __init__(self):
            self.texts = []

        async def edit_text(self, body, **kwargs):
            self.texts.append(body)

    async def scenario():
        monkeypatch.setattr(bot, "download_slots", asyncio.Semaphore(1))
        first, second, third = Note(), Note(), Note()
        order = []

        async def job(note, name):
            async with bot.download_slot(note, "en") as waited:
                order.append((name, waited))
                await asyncio.sleep(0.05)

        await asyncio.gather(job(first, 1), job(second, 2), job(third, 3))
        assert order == [(1, False), (2, True), (3, True)]
        assert first.texts == []
        assert second.texts == [bot.text("en", "queued", position=1)]
        assert third.texts[:2] == [bot.text("en", "queued", position=2), bot.text("en", "queued", position=1)]
        assert bot.queue == [] and not bot.download_slots.locked()

    asyncio.run(scenario())


def test_download_status_adds_progress_once_bytes_arrive(tmp_path, monkeypatch):
    bot = load_bot(tmp_path, monkeypatch)
    assert bot.download_status("en", {}) == bot.text("en", "downloading")
    status = bot.download_status("en", {"downloaded_bytes": 512, "total_bytes_estimate": 1024, "eta": 1})
    assert status.endswith("▰▰▰▰▰▱▱▱▱▱ 50%\n512 B / 1.0 KB · ⏱ 0:01")


def test_upload_reports_progress_and_sends_the_whole_file(tmp_path, monkeypatch):
    bot = load_bot(tmp_path, monkeypatch)
    path = tmp_path / "clip.bin"
    path.write_bytes(b"x" * 300_000)
    sent = {}

    def handler(request):
        sent["body"] = request.read()
        return bot.httpx.Response(200, text="https://litter.catbox.moe/abc.bin")

    client = bot.httpx.Client(transport=bot.httpx.MockTransport(handler))
    monkeypatch.setattr(bot.httpx, "post", lambda url, proxy=None, **kwargs: client.post(url, **kwargs))
    progress = {}
    assert bot.upload_file(path, progress) == "https://litter.catbox.moe/abc.bin"
    assert sent["body"].count(b"x") == 300_000
    assert progress["downloaded_bytes"] == progress["total_bytes"] == 300_000
    assert bot.download_status("en", progress, "link_making").startswith(bot.text("en", "link_making") + "\n▰▰▰▰▰▰▰▰▰▰ 100%")


def test_upload_falls_back_to_the_next_host(tmp_path, monkeypatch):
    bot = load_bot(tmp_path, monkeypatch)
    path = tmp_path / "ویدیو.bin"
    path.write_bytes(b"x" * 1000)
    litterbox, gofile = "litterbox.catbox.moe", "upload.gofile.io"
    asked, answers = [], {
        litterbox: bot.httpx.Response(200, text="https://litter.catbox.moe/abc.bin"),
        gofile: bot.httpx.Response(200, json={"status": "ok", "data": {"downloadPage": "https://gofile.io/d/Xy12"}}),
    }

    def handler(request):
        body = request.read()
        asked.append(request.url.host)
        assert body.count(b"x" * 1000) == 1
        if request.url.host == litterbox:
            assert b'name="fileToUpload"' in body and b'name="time"\r\n\r\n72h\r\n' in body
            assert b'filename="file.bin"' in body  # it rejects names that are not ASCII
        else:
            assert "ویدیو.bin".encode() in body
        return answers[request.url.host]

    client = bot.httpx.Client(transport=bot.httpx.MockTransport(handler))
    monkeypatch.setattr(bot.httpx, "post", lambda url, proxy=None, **kwargs: client.post(url, **kwargs))
    assert bot.upload_file(path) == "https://litter.catbox.moe/abc.bin" and asked == [litterbox]
    for refusal in (bot.httpx.Response(500), bot.httpx.Response(200, text="File type not allowed")):
        answers[litterbox] = refusal
        asked.clear()
        assert bot.upload_file(path) == "https://gofile.io/d/Xy12" and asked == [litterbox, gofile]
    limited = list(bot.FILE_HOSTS["Litterbox"])
    limited[3] = 999  # over its limit: not even asked
    monkeypatch.setitem(bot.FILE_HOSTS, "Litterbox", limited)
    answers[gofile] = bot.httpx.Response(503)
    asked.clear()
    try:
        bot.upload_file(path)
    except RuntimeError as error:
        assert "no file host" in str(error) and asked == [gofile]
    else:
        raise AssertionError("expected a failure")


def test_links_are_shortened_only_with_a_key_and_while_on(tmp_path, monkeypatch):
    bot = load_bot(tmp_path, monkeypatch)
    monkeypatch.setattr(bot, "settings", {"disabled_sources": [], "sponsors": [], "shorten": True, "paused": False})
    asked = []
    answer = {"status": "success", "shortenedUrl": "https://xl.gl/Ab3"}

    def fake_get(url, params, **kwargs):
        asked.append(params)
        return bot.httpx.Response(200, json=answer)

    monkeypatch.setattr(bot.httpx, "get", fake_get)
    long_url = "https://temp.sh/abc/a.pdf"
    monkeypatch.setattr(bot, "XLGL_API_KEY", None)
    assert bot.shorten(long_url) == long_url and asked == []

    monkeypatch.setattr(bot, "XLGL_API_KEY", "k")
    assert bot.shorten(long_url) == "https://xl.gl/Ab3" and asked == [{"api": "k", "url": long_url}]
    answer = {"status": "error", "message": "Too many requests.", "shortenedUrl": ""}
    assert bot.shorten(long_url) == long_url
    answer = ["not", "an", "object"]
    assert bot.shorten(long_url) == long_url

    monkeypatch.setattr(bot, "ADMINS", {7})
    monkeypatch.setattr(bot, "STATE_FILE", str(tmp_path / "state.json"))
    query = FakeAdminQuery("p:short")
    asyncio.run(bot.on_admin(FakeUpdate(query), FakeContext()))
    assert bot.settings["shorten"] is False and query.answers == ["Short links are now off."]
    assert bot.load_settings(str(tmp_path / "state.json"))["shorten"] is False
    assert bot.shorten(long_url) == long_url and len(asked) == 3


def test_short_link_toggle_needs_a_key(tmp_path, monkeypatch):
    bot = load_bot(tmp_path, monkeypatch)
    monkeypatch.setattr(bot, "settings", {"disabled_sources": [], "sponsors": [], "shorten": True, "paused": False})
    monkeypatch.setattr(bot, "ADMINS", {7})
    monkeypatch.setattr(bot, "XLGL_API_KEY", None)
    asyncio.run(bot.on_admin(FakeUpdate(FakeAdminQuery("p:short")), FakeContext()))
    assert bot.settings["shorten"] is True
    assert "p:short" not in str(bot.admin_view()[1].to_dict())


def test_tokens_are_split_deduplicated_and_checked_without_showing_them(tmp_path, monkeypatch):
    bot = load_bot(tmp_path, monkeypatch)
    assert bot.parse_tokens("1:aa") == ["1:aa"]
    assert bot.parse_tokens(" 1:aa, 2:b-_b,\n1:aa,") == ["1:aa", "2:b-_b"]
    for value, expected in (("", "Set TELEGRAM_BOT_TOKEN"), (" , ", "Set TELEGRAM_BOT_TOKEN"), ("1:aa,secret", "Token 2 ")):
        try:
            bot.parse_tokens(value)
        except SystemExit as error:
            assert expected in str(error) and "secret" not in str(error)
        else:
            raise AssertionError("expected a refusal")


def test_a_bot_outside_the_cache_group_keeps_the_shared_entry(tmp_path, monkeypatch):
    from telegram.error import Forbidden

    bot = load_bot(tmp_path, monkeypatch)
    cache = bot.MediaCache(str(tmp_path / "media.sqlite3"), -100)
    monkeypatch.setattr(bot, "MEDIA_CACHE", cache)

    def failing_download(*args):
        raise RuntimeError("not needed here")

    monkeypatch.setattr(bot, "download", failing_download)
    entry = {"identity": "Youtube:1", "target": "https://youtu.be/1", "source": "youtube", "title": "clip"}
    choice = bot.Choice("audio")
    key = bot.media_cache_key(entry["identity"], choice)
    for error, kept in ((Forbidden("bot is not a member of the supergroup chat"), 42), (bot.BadRequest("Chat not found"), 42),
                        (bot.BadRequest("Message to copy not found"), None)):
        cache.put(key, 42)
        context = FakeContext()

        async def copy_message(error=error, **kwargs):
            raise error

        context.bot = type("B", (), {"copy_message": staticmethod(copy_message)})()
        asyncio.run(bot.deliver(context, 7, "en", entry, choice, FileNote()))
        assert cache.get(key) == kept


class FakeApp:
    """The parts of Application that run() uses, recording the calls."""

    def __init__(self, name, calls, error=None):
        self.name, self.calls, self.error = name, calls, error
        self.running, self.updater = False, self
        self.bot = type("B", (), {"username": name, "id": ord(name)})()

    async def initialize(self):
        if self.error:
            raise self.error

    async def start_polling(self, **kwargs):
        self.calls.append(("poll", self.name))

    async def start(self):
        self.running = True

    async def stop(self):  # the updater's and then the application's
        self.calls.append(("stop", self.name))

    async def shutdown(self):
        self.calls.append(("shutdown", self.name))


def test_bots_run_together_and_a_rejected_token_stops_only_its_own_bot(tmp_path, monkeypatch, caplog):
    import signal

    bot = load_bot(tmp_path, monkeypatch)
    calls = []

    async def no_commands(app):
        pass

    monkeypatch.setattr(bot, "set_commands", no_commands)

    async def scenario(apps):
        asyncio.get_running_loop().call_later(0.05, os.kill, os.getpid(), signal.SIGTERM)
        await bot.run(apps)

    rejected = bot.InvalidToken("The token `2:secret` was rejected by the server.")
    asyncio.run(scenario([FakeApp("a", calls), FakeApp("b", calls, rejected), FakeApp("c", calls)]))
    assert calls[:2] == [("poll", "a"), ("poll", "c")]
    assert calls[-3:] == [("shutdown", "a"), ("stop", "c"), ("shutdown", "c")]
    assert "rejected token 2" in caplog.text and "secret" not in caplog.text

    try:
        asyncio.run(bot.run([FakeApp("b", calls, rejected)]))
    except SystemExit as error:
        assert "rejected every token" in str(error)
    else:
        raise AssertionError("expected an exit when no bot can run")


def test_every_language_has_the_same_texts_and_placeholders():
    from string import Formatter

    from messages import EN, LANGUAGES, TEXTS

    def fields(value):
        return {name for _, name, _, _ in Formatter().parse(value) if name}

    assert TEXTS.keys() == LANGUAGES.keys()
    for table in TEXTS.values():
        assert table.keys() == EN.keys()
        assert all(fields(table[key]) == fields(EN[key]) for key in EN)


def test_picked_language_wins_over_telegrams_and_persists(tmp_path, monkeypatch):
    bot = load_bot(tmp_path, monkeypatch)
    path = str(tmp_path / "users.sqlite3")
    monkeypatch.setattr(bot, "USER_STORE", bot.UserStore(path))
    query = FakeQuery("l:ru")
    shown = []

    async def edit_message_text(body, reply_markup=None):
        shown.append((body, [b.text for b in reply_markup.inline_keyboard[0]]))

    query.edit_message_text = edit_message_text
    update = FakeUpdate(query)
    assert bot.language(update) == "en"  # what Telegram reports, until a pick
    asyncio.run(bot.on_language(update, FakeContext()))
    assert shown == [(bot.text("ru", "start"), ["English", "فارسی", "✅ Русский"])]
    monkeypatch.setattr(bot, "USER_STORE", bot.UserStore(path))  # after a restart
    assert bot.language(update) == "ru"
    assert bot.language(FakeUpdate(FakeQuery("x"), user_id=8)) == "en"

    query.data = "l:xx"  # callback data is user input
    asyncio.run(bot.on_language(update, FakeContext()))
    assert len(shown) == 1 and bot.language(update) == "ru"


def test_text_falls_back_to_english_for_unsupported_languages():
    import bot

    assert bot.text("ru-RU", "failed") == bot.text("ru", "failed") != bot.text("en", "failed")
    assert bot.text("fa-IR", "failed") == bot.text("fa", "failed") != bot.text("en", "failed")
    assert bot.text("de", "failed") == bot.text(None, "failed") == bot.text("en", "failed")


def test_every_button_reaches_its_own_handler(tmp_path, monkeypatch):
    bot = load_bot(tmp_path, monkeypatch)
    app = bot.build_app("1:aa")

    def handler_of(data):
        update = bot.Update.de_json(
            {"update_id": 1, "callback_query": {"id": "1", "chat_instance": "1", "data": data,
                                                "from": {"id": 7, "is_bot": False, "first_name": "u"}}}, app.bot)
        return next(h.callback for h in app.handlers[0] if h.check_update(update))

    for kind in ("video", "audio", "gif", "subs"):
        assert handler_of(bot.Choice(kind).encode("t-_k")) is bot.on_choice, kind
    for value in bot.DEFAULT_FORMATS:
        assert handler_of(f"s:{value}") is bot.on_setting
    for data, callback in (("l:ru", bot.on_language), ("j:t-_k", bot.on_joined), ("p:src:youtube", bot.on_admin),
                           ("b:del:1", bot.on_broadcast), ("f:u1", bot.on_file_link)):
        assert handler_of(data) is callback


def rows(bot, sql):
    with connection(bot.USER_STORE.path) as database:
        return database.execute(sql).fetchall()


def test_deliveries_are_measured_and_failures_keep_a_label(tmp_path, monkeypatch):
    bot = load_bot(tmp_path, monkeypatch)
    monkeypatch.setattr(bot, "USER_STORE", bot.UserStore(str(tmp_path / "users.sqlite3")))
    monkeypatch.setattr(bot, "MEDIA_CACHE", None)

    def fake_download(target, choice, directory, subtitles, progress):
        for size in (600, 400):  # video, then audio
            bot.progress_hook(progress, {"status": "finished", "downloaded_bytes": size, "elapsed": 0.5})
        path = bot.Path(directory) / "clip.mp4"
        path.write_bytes(b"x")
        return path

    async def fake_send(*args):
        pass

    def broken(*args):
        raise RuntimeError("ERROR: [youtube] abc: Video unavailable")

    monkeypatch.setattr(bot, "send_file", fake_send)
    entry = {"identity": "Youtube:1", "target": "https://youtu.be/1", "source": "youtube", "title": "clip"}
    for download in (fake_download, broken):
        monkeypatch.setattr(bot, "download", download)
        note = FileNote()
        asyncio.run(bot.deliver(FakeContext() if download is broken else with_bot(FakeContext()), 7, "en", entry, bot.Choice("video"), note))
    assert rows(bot, "SELECT user_id, source, kind, error, cached, bytes, transfer_seconds FROM events") == [
        (7, "youtube", "video", None, 0, 1000, 1.0), (7, "youtube", "video", "[youtube] Video unavailable", 0, 0, 0)]
    assert rows(bot, "SELECT min(seconds) > 0 FROM events") == [(1,)]
    assert bot.USER_STORE.download_stats() == {"youtube": (1, 1)}


def with_bot(context):
    context.bot = FakeBot()
    return context


def test_a_paused_bot_refuses_links_and_keeps_offered_choices(tmp_path, monkeypatch):
    bot = load_bot(tmp_path, monkeypatch)
    monkeypatch.setattr(bot, "PROXY_URL", "socks5h://proxy:1080")
    monkeypatch.setitem(bot.settings, "paused", True)
    message = FakeMessage()
    asyncio.run(bot.handle_link(FakeContext(), 7, "en", message, URL))
    assert message.replies == [bot.text("en", "paused")]
    context, query = FakeContext(), FakeQuery("v:720:tok")
    context.user_data["pending"] = {"tok": {"identity": "x", "at": bot.time.monotonic()}}
    asyncio.run(bot.on_choice(FakeUpdate(query), context))
    assert query.answers == [bot.text("en", "paused")] and "tok" in context.user_data["pending"]


def test_a_crash_while_reading_a_link_logs_a_traceback_and_a_refused_link_does_not(tmp_path, monkeypatch, caplog):
    bot = load_bot(tmp_path, monkeypatch)
    monkeypatch.setattr(bot, "PROXY_URL", "socks5h://proxy:1080")
    monkeypatch.setattr(bot, "USER_STORE", bot.UserStore(str(tmp_path / "users.sqlite3")))

    async def not_a_file(*args):
        return False

    monkeypatch.setattr(bot, "send_direct_file", not_a_file)
    for error, traced in ((AttributeError("no items"), True), (bot.yt_dlp.utils.DownloadError("gone"), False)):
        def broken(target, error=error):
            raise error

        monkeypatch.setattr(bot, "probe", broken)
        monkeypatch.setattr(bot, "last_request", {})
        caplog.clear()
        message = FakeMessage()
        message.edit_text = message.reply_text
        asyncio.run(bot.handle_link(FakeContext(), 7, "en", message, URL))
        assert message.replies[-1] == bot.text("en", "cannot_read")
        record = next(r for r in caplog.records if r.getMessage().startswith("probe failed"))
        assert bool(record.exc_info) is traced


def test_tui_commands_change_settings_and_restart_ends_the_run(tmp_path, monkeypatch):
    bot = load_bot(tmp_path, monkeypatch)
    monkeypatch.setattr(bot, "USER_STORE", bot.UserStore(str(tmp_path / "users.sqlite3")))
    monkeypatch.setattr(bot, "STATE_FILE", str(tmp_path / "state.json"))
    monkeypatch.setattr(bot, "settings", {"disabled_sources": [], "sponsors": [], "shorten": True, "paused": False})

    async def no_commands(app):
        pass

    monkeypatch.setattr(bot, "set_commands", no_commands)
    calls = []
    app = FakeApp("a", calls)

    async def get_chat_member(channel, user_id, **kwargs):
        assert user_id == app.bot.id
        return type("M", (), {"status": "administrator" if channel == "@mine" else "member"})()

    app.bot.get_chat_member = get_chat_member
    store = bot.USER_STORE
    store.send_command("restart")  # left from an earlier run: must not restart this one

    async def scenario():
        sent = {}
        running = asyncio.create_task(bot.run([app]))
        while not app.running:
            await asyncio.sleep(0.01)
        await asyncio.sleep(0.1)
        for action, value in (("pause", ""), ("src", "tiktok"), ("src", "nope"), ("sponsor", "@mine"), ("sponsor", "@other"), ("restart", "")):
            sent[action, value] = store.send_command(action, value)
        restart = await asyncio.wait_for(running, 20)
        return restart, {key: store.command_result(i) for key, i in sent.items()}

    restart, answers = asyncio.run(scenario())
    assert restart is True and ("shutdown", "a") in calls
    assert answers["pause", ""] == "Downloads are now paused." and answers["src", "nope"] == "Nothing to change."
    assert answers["sponsor", "@mine"] == "Added @mine." and "admin of @other first" in answers["sponsor", "@other"]
    assert answers["restart", ""].startswith("Restarting")
    saved = bot.load_settings(str(tmp_path / "state.json"))
    assert saved == {"disabled_sources": ["tiktok"], "sponsors": ["@mine"], "shorten": True, "paused": True}


def test_only_network_failures_count_as_telegram_being_unreachable(tmp_path, monkeypatch):
    bot = load_bot(tmp_path, monkeypatch)
    monkeypatch.setattr(bot, "USER_STORE", bot.UserStore(str(tmp_path / "users.sqlite3")))
    monkeypatch.setattr(bot, "TELEGRAM_CHECK_SECONDS", 0)
    answers = [bot.InvalidToken("x"), bot.NetworkError("down"), bot.NetworkError("down"), None]
    seen = []

    class Checked:
        async def get_me(self, **kwargs):
            seen.append(rows(bot, "SELECT kind, ended_at IS NULL FROM downtimes"))
            if not answers:
                raise asyncio.CancelledError
            answer = answers.pop(0)
            if answer:
                raise answer

    try:
        asyncio.run(bot.watch_telegram(Checked()))
    except asyncio.CancelledError:
        pass
    down = ("Telegram unreachable", 1)
    assert seen == [[], [], [down], [down], [("Telegram unreachable", 0)]]


class ProfileBot(FileBot):
    async def send_document(self, chat_id, document, filename):
        self.documents.append((chat_id, filename, document))


def send_profile_link(bot, url):
    context, note = with_bot(FakeContext()), FileNote()
    context.bot = ProfileBot()
    bot.last_request.clear()
    asyncio.run(bot.handle_link(context, 7, "en", note, url))
    assert 7 not in bot.busy_users
    return context.bot.documents, note


def test_a_profile_link_sends_its_pictures_or_says_why_not(tmp_path, monkeypatch):
    bot = load_bot(tmp_path, monkeypatch)
    monkeypatch.setattr(bot, "PROXY_URL", "socks5h://proxy:1080")
    monkeypatch.setattr(bot, "USER_STORE", bot.UserStore(str(tmp_path / "users.sqlite3")))
    monkeypatch.setattr(bot, "fetch_profile", lambda source, name: [(f"{name}_avatar.jpg", b"abc"), (f"{name}_banner.jpg", b"de")])
    documents, note = send_profile_link(bot, "https://x.com/nasa")
    assert documents == [(7, "nasa_avatar.jpg", b"abc"), (7, "nasa_banner.jpg", b"de")] and note.deleted

    async def refused(*args, **kwargs):
        raise bot.BadRequest("nope")

    with monkeypatch.context() as patch:
        patch.setattr(ProfileBot, "send_document", refused)
        _, note = send_profile_link(bot, "https://x.com/nasa")
    assert note.edits == [bot.text("en", "failed")] and not note.deleted

    def missing(source, name):
        raise bot.yt_dlp.utils.ExtractorError("no profile picture found", expected=True)

    monkeypatch.setattr(bot, "fetch_profile", missing)
    documents, note = send_profile_link(bot, "https://www.instagram.com/nobody/")
    assert not documents and note.edits == [bot.text("en", "cannot_read")]
    assert rows(bot, "SELECT source, kind, error, bytes FROM events") == [
        ("twitter", "profile", None, 5), ("twitter", "profile", "nope", 5), ("instagram", "probe", "no profile picture found", 0)]


def test_profile_pictures_are_fetched_through_yt_dlp(tmp_path, monkeypatch):
    from email.message import Message

    bot = load_bot(tmp_path, monkeypatch)
    page = b'"profile_pic_url":"https:\\/\\/cdn.example\\/n.jpg?stp=a_s150x150","username":"nasa"'
    user = {"avatar": {"image_url": "https://pbs.twimg.com/a_normal.png"}, "banner": {"image_url": "https://pbs.twimg.com/b"}}
    bodies = {
        "https://www.instagram.com/stories/nasa/": ("text/html", page), "https://cdn.example/n.jpg?stp=a_s150x150": ("image/jpeg", b"ig"),
        "https://pbs.twimg.com/a.png": ("image/png", b"av"), "https://pbs.twimg.com/b": ("image/jpeg", b"ba"),
    }

    class FakeYDL:
        answer = {"data": {"user_result_by_screen_name": {"result": user}}}

        def __init__(self, options):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def get_info_extractor(self, key):
            return type("IE", (), {"_call_api": lambda *args, **kwargs: FakeYDL.answer})()

        def urlopen(self, request):
            kind, body = bodies[getattr(request, "url", request)]
            headers = Message()
            headers["content-type"] = kind
            return type("R", (), {"headers": headers, "read": lambda self: body})()

    monkeypatch.setattr(bot.yt_dlp, "YoutubeDL", FakeYDL)
    assert bot.fetch_profile("instagram", "nasa") == [("nasa_avatar.jpg", b"ig")]
    assert bot.fetch_profile("twitter", "nasa") == [("nasa_avatar.png", b"av"), ("nasa_banner.jpg", b"ba")]
    FakeYDL.answer = {"data": {}}
    with pytest.raises(bot.yt_dlp.utils.ExtractorError):
        bot.fetch_profile("twitter", "nasa")
