"""Main bot module."""
import asyncio
import sys
from loguru import logger
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.redis import RedisStorage
from redis.asyncio import Redis

from config import settings
from database.engine import init_db, close_db
from handlers import register_handlers
from middleware.logging import LoggingMiddleware
from middleware.database import DatabaseMiddleware


async def main():
    """Start the bot."""
    # Configure logger
    logger.remove()
    logger.add(
        sys.stderr,
        format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <cyan>{name}</cyan>:<cyan>{function}</cyan> - <level>{message}</level>",
        level="INFO" if not settings.DEBUG else "DEBUG"
    )
    logger.add(
        "logs/bot_{time}.log",
        rotation="1 day",
        retention="7 days",
        level="DEBUG"
    )
    
    logger.info("Starting bot...")
    
    # Initialize Redis for FSM storage
    try:
        redis = Redis.from_url(
            settings.redis_url,
            decode_responses=True
        )
        await redis.ping()
        logger.info("Redis connected successfully")
        storage = RedisStorage(redis=redis)
    except Exception as e:
        logger.warning(f"Redis connection failed: {e}. Using MemoryStorage instead")
        from aiogram.fsm.storage.memory import MemoryStorage
        storage = MemoryStorage()
    
    # Initialize bot and dispatcher
    bot = Bot(
        token=settings.BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML)
    )
    
    dp = Dispatcher(storage=storage)
    
    # Register middleware
    dp.message.middleware(LoggingMiddleware())
    dp.callback_query.middleware(LoggingMiddleware())
    dp.message.middleware(DatabaseMiddleware())
    dp.callback_query.middleware(DatabaseMiddleware())
    
    # Register handlers
    register_handlers(dp)
    
    # Initialize database
    await init_db()
    logger.info("Database initialized")
    
    try:
        # Start polling
        logger.info("Bot started successfully!")
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        # Cleanup
        await close_db()
        await bot.session.close()
        logger.info("Bot stopped")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logger.info("Bot stopped by user")
