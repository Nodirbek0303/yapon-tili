"""Yapon tili test Telegram botini ishga tushirish nuqtasi."""

from __future__ import annotations

import asyncio
import logging
import os

from telegram import BotCommand, Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from bot.config import BOT_TOKEN, DATABASE_PATH, QUESTIONS_PATH
from bot.db import Database
from bot.handlers import (
    callback_router,
    help_command,
    kana_command,
    mistakes_command,
    quick_command,
    quiz_poll_command,
    start_command,
    stats_command,
    test_command,
    top_command,
)
from bot.quiz_engine import QuestionBank

logging.basicConfig(
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    level=logging.INFO,
)
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)


async def _start_health_server(port: int) -> asyncio.AbstractServer:
    """Cloud hostinglar (Render/Koyeb/Railway) uchun oddiy HTTP healthcheck server."""

    async def handle_client(
        reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        try:
            await reader.read(1024)
            body = b'{"status":"ok","bot":"yapon_test_bot"}'
            response = (
                b"HTTP/1.1 200 OK\r\n"
                b"Content-Type: application/json\r\n"
                + f"Content-Length: {len(body)}\r\n".encode("ascii")
                + b"Connection: close\r\n\r\n"
                + body
            )
            writer.write(response)
            await writer.drain()
        finally:
            writer.close()

    server = await asyncio.start_server(handle_client, "0.0.0.0", port)
    logger.info("Healthcheck HTTP server port %d da ishga tushdi", port)
    return server


async def post_init(application: Application) -> None:
    """Bot ishga tushganda Telegram menyu komandalarini ro'yxatdan o'tkazadi."""
    commands = [
        BotCommand("start", "Bosh menyu"),
        BotCommand("test", "Daraja va bo'lim tanlab test boshlash"),
        BotCommand("quick", "Tezkor 10 talik aralash test"),
        BotCommand("quiz", "Telegram Viktorina (Poll) savoli"),
        BotCommand("mistakes", "Xatolar ustida ishlash"),
        BotCommand("kana", "Hiragana, Katakana va qo'llanma"),
        BotCommand("stats", "Shaxsiy statistika va unvon"),
        BotCommand("top", "Top-10 reyting"),
        BotCommand("help", "Yordam"),
    ]
    try:
        await application.bot.set_my_commands(commands)
        await application.bot.set_my_name("🇯🇵 Yapon tili Test")
        await application.bot.set_my_short_description(
            "🇯🇵 Yapon tili (Kana, JLPT N5, N4, N3) bo'yicha interaktiv test va mashq boti."
        )
        await application.bot.set_my_description(
            "🇯🇵 Yapon tilini noldan boshlab interaktiv testlar orqali o'rganing!\n\n"
            "• 120 ta savol (Hiragana, Katakana, Lug'at, Iboralar, Grammatika, O'qish)\n"
            "• Har bir javobdan keyin o'zbekcha izoh va o'qilishi\n"
            "• Xatolar ustida ishlash, XP tizimi va Reyting\n\n"
            "Boshlash uchun /start bosing!"
        )
    except Exception as exc:
        logger.warning("Bot profilini yangilashda ogohlantirish: %s", exc)
    me = await application.bot.get_me()
    logger.info("Bot ishga tushdi: @%s (%s)", me.username, me.first_name)

    port_str = os.getenv("PORT", "").strip()
    if port_str.isdigit():
        application.bot_data["health_server"] = await _start_health_server(int(port_str))


async def post_shutdown(application: Application) -> None:
    server = application.bot_data.pop("health_server", None)
    if server is not None:
        server.close()
        await server.wait_closed()


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    logger.exception("Yangilanishni qayta ishlashda xato yuz berdi: %s", context.error)


def build_application() -> Application:
    if not BOT_TOKEN:
        raise RuntimeError(
            "BOT_TOKEN topilmadi! .env faylida BOT_TOKEN=... qiymatini ko'rsating."
        )

    db = Database(DATABASE_PATH)
    bank = QuestionBank(QUESTIONS_PATH)
    logger.info("Savollar bazasi yuklandi: %d ta savol", len(bank.questions))

    app = (
        Application.builder()
        .token(BOT_TOKEN)
        .post_init(post_init)
        .post_shutdown(post_shutdown)
        .build()
    )
    app.bot_data["db"] = db
    app.bot_data["bank"] = bank
    app.bot_data["sessions"] = {}

    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(CommandHandler("test", test_command))
    app.add_handler(CommandHandler("quick", quick_command))
    app.add_handler(CommandHandler("quiz", quiz_poll_command))
    app.add_handler(CommandHandler("mistakes", mistakes_command))
    app.add_handler(CommandHandler("kana", kana_command))
    app.add_handler(CommandHandler("stats", stats_command))
    app.add_handler(CommandHandler("top", top_command))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, start_command))
    app.add_handler(CallbackQueryHandler(callback_router))
    app.add_error_handler(error_handler)
    return app


def main() -> None:
    app = build_application()
    app.run_polling(allowed_updates=Update.ALL_TYPES, drop_pending_updates=True)


if __name__ == "__main__":
    main()
