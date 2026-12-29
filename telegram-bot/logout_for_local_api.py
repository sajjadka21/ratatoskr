"""One-time account handoff before switching this bot to its local Bot API."""

from __future__ import annotations

import asyncio
import logging
import os

from telegram import Bot


async def main() -> None:
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not token:
        raise SystemExit("TELEGRAM_BOT_TOKEN is not configured")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    async with Bot(token) as bot:
        await bot.log_out()
    print("Bot session released from the official API; start the local deployment now.")


if __name__ == "__main__":
    asyncio.run(main())
