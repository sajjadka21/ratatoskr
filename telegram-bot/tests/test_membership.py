import asyncio
import os
import sys
import unittest
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from core import channel_membership_state  # noqa: E402


class FakeBot:
    def __init__(self, result=None, error=None):
        self.result = result
        self.error = error
        self.calls = []

    async def get_chat_member(self, chat_id, user_id):
        self.calls.append((chat_id, user_id))
        if self.error:
            raise self.error
        return self.result


class MembershipStateTests(unittest.TestCase):
    def test_member_is_allowed(self):
        bot = FakeBot(SimpleNamespace(status="member"))
        state = asyncio.run(channel_membership_state(bot, "@channel", 123))
        self.assertEqual(state, "member")
        self.assertEqual(bot.calls, [("@channel", 123)])

    def test_non_member_is_denied(self):
        bot = FakeBot(SimpleNamespace(status="left"))
        self.assertEqual(asyncio.run(channel_membership_state(bot, "@channel", 123)), "not_member")

    def test_restricted_member_status_uses_is_member_flag(self):
        bot = FakeBot(SimpleNamespace(status="restricted", is_member=True))
        self.assertEqual(asyncio.run(channel_membership_state(bot, "@channel", 123)), "member")
        bot.result = SimpleNamespace(status="restricted", is_member=False)
        self.assertEqual(asyncio.run(channel_membership_state(bot, "@channel", 123)), "not_member")

    def test_api_error_fails_closed(self):
        bot = FakeBot(error=RuntimeError("temporary Telegram API failure"))
        self.assertEqual(asyncio.run(channel_membership_state(bot, "@channel", 123)), "unavailable")

    def test_missing_channel_is_not_configured_and_makes_no_request(self):
        bot = FakeBot(SimpleNamespace(status="member"))
        self.assertEqual(asyncio.run(channel_membership_state(bot, "", 123)), "not_configured")
        self.assertEqual(bot.calls, [])


if __name__ == "__main__":
    unittest.main()
