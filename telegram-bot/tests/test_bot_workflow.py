import asyncio
import importlib
import os
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))


def _install_optional_dependency_stubs():
    telegram = types.ModuleType("telegram")

    class InlineKeyboardButton:
        def __init__(self, text, **kwargs):
            self.text = text
            self.kwargs = kwargs

    class InlineKeyboardMarkup:
        def __init__(self, keyboard):
            self.inline_keyboard = keyboard

    class Update:
        pass

    telegram.InlineKeyboardButton = InlineKeyboardButton
    telegram.InlineKeyboardMarkup = InlineKeyboardMarkup
    telegram.Update = Update
    telegram_ext = types.ModuleType("telegram.ext")
    telegram_ext.Application = object
    telegram_ext.CallbackQueryHandler = object
    telegram_ext.CommandHandler = object
    telegram_ext.ContextTypes = SimpleNamespace(DEFAULT_TYPE=object)
    telegram_ext.MessageHandler = object
    telegram_ext.filters = SimpleNamespace()
    telegram.ext = telegram_ext

    yt_dlp = types.ModuleType("yt_dlp")
    yt_dlp.utils = SimpleNamespace(DownloadError=RuntimeError)
    yt_dlp.YoutubeDL = object

    sys.modules.setdefault("telegram", telegram)
    sys.modules.setdefault("telegram.ext", telegram_ext)
    sys.modules.setdefault("yt_dlp", yt_dlp)


_install_optional_dependency_stubs()
bot = importlib.import_module("bot")
from core import Choice  # noqa: E402
from storage import Storage  # noqa: E402


class FakeMessage:
    chat_id = 123

    def __init__(self):
        self.video_count = 0
        self.audio_count = 0
        self.media_inputs = []
        self.replies = []

    async def reply_video(self, *args, **kwargs):
        self.video_count += 1
        self.media_inputs.append(args[0])

    async def reply_audio(self, *args, **kwargs):
        self.audio_count += 1
        self.media_inputs.append(args[0])

    async def reply_text(self, message, **kwargs):
        self.replies.append(message)


class FakeQuery:
    def __init__(self, data):
        self.data = data
        self.message = FakeMessage()
        self.edits = []
        self.answer_count = 0
        self.deleted = False

    async def answer(self):
        self.answer_count += 1

    async def edit_message_text(self, value, **kwargs):
        self.edits.append(value)

    async def delete_message(self):
        self.deleted = True


class FakeBot:
    async def get_chat_member(self, chat_id, user_id):
        return SimpleNamespace(status="member", is_member=True)

    async def send_message(self, **kwargs):
        return None


class DownloadWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.storage = Storage(Path(self.temp_dir.name) / "bot.sqlite3")
        self.storage.upsert_user(123, "fa")
        self.storage.create_job("job-id", 123, "video.example", "Example")
        self.token = "choice-token"
        self.context = SimpleNamespace(
            bot_data={"storage": self.storage},
            user_data={
                "pending": {
                    self.token: {
                        "job_id": "job-id",
                        "target": "https://video.example/watch/1",
                        "title": "Example",
                        "at": time.monotonic(),
                    }
                }
            },
            bot=FakeBot(),
        )
        self.user = SimpleNamespace(id=123, language_code="fa")
        self.chat = SimpleNamespace(type="private", id=123)
        self.old_channel = bot.REQUIRED_CHANNEL
        self.old_download = bot.download_with_progress
        self.old_send_ad = bot.send_ad
        bot.REQUIRED_CHANNEL = "@required"
        self.download_calls = 0

        async def fake_download(target, choice, directory, query, lang):
            self.download_calls += 1
            result = Path(directory) / "example.mp4"
            result.write_bytes(b"valid fixture")
            return result

        async def no_ad(*args, **kwargs):
            return None

        bot.download_with_progress = fake_download
        bot.send_ad = no_ad

    def tearDown(self):
        bot.REQUIRED_CHANNEL = self.old_channel
        bot.download_with_progress = self.old_download
        bot.send_ad = self.old_send_ad
        self.temp_dir.cleanup()

    def make_update(self):
        query = FakeQuery(Choice("video", 720).encode(self.token))
        update = SimpleNamespace(
            callback_query=query,
            effective_user=self.user,
            effective_chat=self.chat,
            effective_message=query.message,
        )
        return update, query

    def test_selected_quality_is_downloaded_once_and_job_finishes(self):
        update, query = self.make_update()
        asyncio.run(bot.on_choice(update, self.context))

        self.assertEqual(self.download_calls, 1)
        self.assertEqual(query.message.video_count, 1)
        self.assertIsInstance(query.message.media_inputs[0], Path)
        self.assertTrue(query.message.media_inputs[0].is_absolute())
        self.assertEqual(query.message.media_inputs[0].name, "example.mp4")
        self.assertTrue(query.deleted)
        self.assertEqual(self.storage.get_job("job-id")["status"], "completed")

        replay_update, replay_query = self.make_update()
        asyncio.run(bot.on_choice(replay_update, self.context))
        self.assertEqual(self.download_calls, 1)
        self.assertEqual(self.storage.get_job("job-id")["status"], "completed")
        self.assertIn("منقضی", replay_query.edits[-1])

    def test_job_owned_by_another_user_cannot_be_downloaded(self):
        update, query = self.make_update()
        update.effective_user = SimpleNamespace(id=456, language_code="fa")
        asyncio.run(bot.on_choice(update, self.context))
        self.assertEqual(self.download_calls, 0)
        self.assertEqual(self.storage.get_job("job-id")["status"], "created")
        self.assertIn("منقضی", query.edits[-1])


if __name__ == "__main__":
    unittest.main()
