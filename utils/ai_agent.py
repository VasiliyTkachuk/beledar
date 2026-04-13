"""AI Agent for business assistance using DeepSeek API."""
import aiohttp
from datetime import datetime, timedelta
from typing import Optional, Dict, Any
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from config import settings
from database.models import Business, Service, Appointment, Order, EndUser, Subscription, SubscriptionPlan


# AI Usage limits
AI_LIMITS = {
    SubscriptionPlan.PREMIUM: 50,  # 50 requests per month
    SubscriptionPlan.BASIC: 0,     # No AI access
    SubscriptionPlan.FREE: 0,      # No AI access
}


async def check_ai_access(session: AsyncSession, business_id: int) -> tuple[bool, str, Optional[int]]:
    """
    Check if business has access to AI and how many requests left.
    
    Returns:
        tuple: (has_access: bool, message: str, requests_left: Optional[int])
    """
    # Get subscription
    result = await session.execute(
        select(Subscription).where(Subscription.business_id == business_id)
    )
    subscription = result.scalar_one_or_none()
    
    if not subscription:
        return False, "❌ Подписка не найдена", None
    
    # Check if plan has AI access
    if subscription.plan != SubscriptionPlan.PREMIUM:
        return False, (
            "⚠️ <b>AI-помощник недоступен</b>\n\n"
            "AI-помощник доступен только на тарифе PREMIUM.\n\n"
            "💎 Улучшите тариф до PREMIUM (999₽/мес) для доступа к AI!"
        ), None
    
    # Count requests this month
    from database.models import AIRequest
    month_start = datetime.utcnow().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    
    result = await session.execute(
        select(func.count(AIRequest.id)).where(
            AIRequest.business_id == business_id,
            AIRequest.created_at >= month_start
        )
    )
    requests_this_month = result.scalar() or 0
    
    limit = AI_LIMITS[subscription.plan]
    requests_left = limit - requests_this_month
    
    if requests_left <= 0:
        return False, (
            f"⚠️ <b>Лимит AI-запросов исчерпан</b>\n\n"
            f"Вы использовали все {limit} запросов в этом месяце.\n"
            f"Лимит обновится 1-го числа следующего месяца."
        ), 0
    
    return True, "", requests_left


async def get_business_context(session: AsyncSession, business_id: int) -> str:
    """
    Get business context for AI prompt.
    
    Returns:
        str: Formatted business context
    """
    # Get business
    result = await session.execute(
        select(Business).where(Business.id == business_id)
    )
    business = result.scalar_one_or_none()
    
    if not business:
        return ""
    
    context = f"Бизнес: {business.name}\n"
    if business.description:
        context += f"Описание: {business.description}\n"
    context += f"Категория: {business.category}\n\n"
    
    # Get services
    result = await session.execute(
        select(Service).where(
            Service.business_id == business_id,
            Service.is_active == True
        ).order_by(Service.sort_order)
    )
    services = result.scalars().all()
    
    if services:
        context += "Услуги:\n"
        for service in services[:10]:  # Limit to 10 services
            context += f"- {service.name}: {service.price}₽"
            if service.duration:
                context += f" ({service.duration} мин)"
            context += "\n"
        context += "\n"
    
    # Get stats
    # Total appointments
    result = await session.execute(
        select(func.count(Appointment.id)).where(Appointment.business_id == business_id)
    )
    total_appointments = result.scalar() or 0
    
    # Total clients
    result = await session.execute(
        select(func.count(EndUser.id)).where(EndUser.business_id == business_id)
    )
    total_clients = result.scalar() or 0
    
    context += f"Статистика:\n"
    context += f"- Всего записей: {total_appointments}\n"
    context += f"- Клиентов: {total_clients}\n"
    
    return context


async def ask_ai(
    session: AsyncSession,
    business_id: int,
    user_question: str,
    conversation_history: list = None
) -> Dict[str, Any]:
    """
    Ask AI assistant a question about the business.
    
    Args:
        session: Database session
        business_id: Business ID
        user_question: User's question
        conversation_history: Previous messages (optional)
    
    Returns:
        dict: {
            'success': bool,
            'answer': str,
            'error': str (if success=False),
            'tokens_used': int,
            'requests_left': int
        }
    """
    # Check access
    has_access, error_message, requests_left = await check_ai_access(session, business_id)
    
    if not has_access:
        return {
            'success': False,
            'answer': '',
            'error': error_message,
            'tokens_used': 0,
            'requests_left': requests_left or 0
        }
    
    # Get business context
    business_context = await get_business_context(session, business_id)
    
    # Build system prompt
    system_prompt = f"""Ты - AI-помощник для владельца бизнеса. Твоя задача помогать с:
- Анализом статистики и данных бизнеса
- Советами по улучшению работы
- Ответами на вопросы о бизнесе
- Рекомендациями по ценообразованию и услугам
- Идеями для привлечения клиентов

Контекст бизнеса:
{business_context}

Отвечай кратко, по делу, на русском языке. Используй эмодзи для наглядности.
Если вопрос не связан с бизнесом, вежливо напомни, что ты помощник именно для бизнеса."""
    
    # Build messages
    messages = [
        {"role": "system", "content": system_prompt}
    ]
    
    # Add conversation history if exists
    if conversation_history:
        messages.extend(conversation_history[-6:])  # Last 3 exchanges (6 messages)
    
    # Add current question
    messages.append({"role": "user", "content": user_question})
    
    # Call DeepSeek API
    try:
        async with aiohttp.ClientSession() as http_session:
            async with http_session.post(
                "https://api.deepseek.com/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {settings.DEEPSEEK_API_KEY}",
                    "Content-Type": "application/json"
                },
                json={
                    "model": "deepseek-chat",
                    "messages": messages,
                    "max_tokens": 1000,
                    "temperature": 0.7,
                },
                timeout=aiohttp.ClientTimeout(total=30)
            ) as response:
                if response.status != 200:
                    error_text = await response.text()
                    return {
                        'success': False,
                        'answer': '',
                        'error': f"Ошибка API: {response.status}\n{error_text}",
                        'tokens_used': 0,
                        'requests_left': requests_left
                    }
                
                data = await response.json()
                
                answer = data['choices'][0]['message']['content']
                tokens_used = data.get('usage', {}).get('total_tokens', 0)
                
                # Save request to database
                from database.models import AIRequest
                ai_request = AIRequest(
                    business_id=business_id,
                    question=user_question[:500],  # Limit to 500 chars
                    answer=answer[:2000],  # Limit to 2000 chars
                    tokens_used=tokens_used,
                    model="deepseek-chat"
                )
                session.add(ai_request)
                await session.commit()
                
                return {
                    'success': True,
                    'answer': answer,
                    'error': '',
                    'tokens_used': tokens_used,
                    'requests_left': requests_left - 1
                }
                
    except aiohttp.ClientError as e:
        return {
            'success': False,
            'answer': '',
            'error': f"Ошибка соединения: {str(e)}",
            'tokens_used': 0,
            'requests_left': requests_left
        }
    except Exception as e:
        return {
            'success': False,
            'answer': '',
            'error': f"Неожиданная ошибка: {str(e)}",
            'tokens_used': 0,
            'requests_left': requests_left
        }


async def get_ai_usage_stats(session: AsyncSession, business_id: int) -> Dict[str, int]:
    """
    Get AI usage statistics for the current month.
    
    Returns:
        dict: {
            'used': int,
            'limit': int,
            'left': int
        }
    """
    from database.models import AIRequest
    
    # Get subscription
    result = await session.execute(
        select(Subscription).where(Subscription.business_id == business_id)
    )
    subscription = result.scalar_one_or_none()
    
    if not subscription or subscription.plan != SubscriptionPlan.PREMIUM:
        return {'used': 0, 'limit': 0, 'left': 0}
    
    limit = AI_LIMITS[subscription.plan]
    
    # Count requests this month
    month_start = datetime.utcnow().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    
    result = await session.execute(
        select(func.count(AIRequest.id)).where(
            AIRequest.business_id == business_id,
            AIRequest.created_at >= month_start
        )
    )
    used = result.scalar() or 0
    
    return {
        'used': used,
        'limit': limit,
        'left': max(0, limit - used)
    }

