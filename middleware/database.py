"""Database middleware."""
from typing import Callable, Dict, Any, Awaitable
from aiogram import BaseMiddleware
from aiogram.types import Message, CallbackQuery
from sqlalchemy.ext.asyncio import AsyncSession

from database.engine import async_session_maker


class DatabaseMiddleware(BaseMiddleware):
    """Middleware for providing database session."""
    
    async def __call__(
        self,
        handler: Callable[[Message | CallbackQuery, Dict[str, Any]], Awaitable[Any]],
        event: Message | CallbackQuery,
        data: Dict[str, Any]
    ) -> Any:
        """Process event."""
        async with async_session_maker() as session:
            data["session"] = session
            return await handler(event, data)
