"""Business owner orders management handlers."""
from datetime import datetime

from aiogram import Router, F
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload

from database.models import Order, OrderItem, OrderStatus, EndUser, Product
from .helpers import get_current_business

router = Router()


@router.callback_query(F.data == "view_orders")
async def view_orders(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """Show orders list."""
    await state.clear()  # Clear any active FSM state
    
    # Get owner and business
    owner, business = await get_current_business(session, callback.from_user.id, state)
    
    # Get order statistics
    result = await session.execute(
        select(
            func.count(Order.id).label('total'),
            func.count(Order.id).filter(Order.status == OrderStatus.PENDING).label('pending'),
            func.count(Order.id).filter(Order.status == OrderStatus.PROCESSING).label('processing'),
            func.sum(Order.total_amount).label('total_revenue')
        ).where(Order.business_id == business.id)
    )
    stats = result.one()
    
    total_count = stats.total or 0
    pending_count = stats.pending or 0
    processing_count = stats.processing or 0
    total_revenue = stats.total_revenue or 0
    
    # Get recent orders
    result = await session.execute(
        select(Order, EndUser).join(
            EndUser, Order.end_user_id == EndUser.id
        ).where(
            Order.business_id == business.id
        ).order_by(Order.created_at.desc()).limit(15)
    )
    orders = result.all()
    
    text = f"📦 <b>Заказы: {business.name}</b>\n\n"
    text += f"📊 <b>Статистика:</b>\n"
    text += f"   Всего заказов: {total_count}\n"
    text += f"   Ожидают: {pending_count}\n"
    text += f"   В обработке: {processing_count}\n"
    text += f"   Выручка: {total_revenue:,.0f}₽\n\n"
    
    keyboard = []
    
    if orders:
        text += "<b>Последние заказы:</b>\n\n"
        
        status_emoji = {
            OrderStatus.PENDING: "🕐",
            OrderStatus.PAID: "💳",
            OrderStatus.PROCESSING: "📦",
            OrderStatus.SHIPPED: "🚚",
            OrderStatus.DELIVERED: "✅",
            OrderStatus.CANCELLED: "❌",
            OrderStatus.REFUNDED: "↩️"
        }
        
        for order, client in orders[:10]:  # Show only 10 in preview
            emoji = status_emoji.get(order.status, "•")
            name = client.first_name or f"@{client.username}" if client.username else "Клиент"
            date_str = order.created_at.strftime("%d.%m %H:%M")
            
            keyboard.append([
                InlineKeyboardButton(
                    text=f"{emoji} №{order.id} | {name} | {order.total_amount:,.0f}₽ | {date_str}",
                    callback_data=f"order_detail_{order.id}"
                )
            ])
        
        # Filter buttons
        keyboard.append([
            InlineKeyboardButton(text="🕐 Ожидают", callback_data="orders_filter_pending"),
            InlineKeyboardButton(text="📦 В обработке", callback_data="orders_filter_processing"),
        ])
        keyboard.append([
            InlineKeyboardButton(text="✅ Доставлены", callback_data="orders_filter_delivered"),
            InlineKeyboardButton(text="📋 Все заказы", callback_data="orders_filter_all"),
        ])
    else:
        text += "Пока нет заказов."
    
    keyboard.append([InlineKeyboardButton(text="🔙 Назад", callback_data="goto_dashboard")])
    
    await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard))
    await callback.answer()


@router.callback_query(F.data.startswith("orders_filter_"))
async def filter_orders(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """Filter orders by status."""
    filter_type = callback.data.replace("orders_filter_", "")
    
    # Get owner and business
    owner, business = await get_current_business(session, callback.from_user.id, state)
    
    # Build query based on filter
    if filter_type == "all":
        result = await session.execute(
            select(Order, EndUser).join(
                EndUser, Order.end_user_id == EndUser.id
            ).where(
                Order.business_id == business.id
            ).order_by(Order.created_at.desc()).limit(20)
        )
        title = "Все заказы"
    else:
        status_map = {
            "pending": OrderStatus.PENDING,
            "processing": OrderStatus.PROCESSING,
            "delivered": OrderStatus.DELIVERED,
        }
        status = status_map.get(filter_type, OrderStatus.PENDING)
        
        result = await session.execute(
            select(Order, EndUser).join(
                EndUser, Order.end_user_id == EndUser.id
            ).where(
                Order.business_id == business.id,
                Order.status == status
            ).order_by(Order.created_at.desc()).limit(20)
        )
        
        status_titles = {
            "pending": "Ожидают обработки",
            "processing": "В обработке",
            "delivered": "Доставленные",
        }
        title = status_titles.get(filter_type, "Заказы")
    
    orders = result.all()
    
    text = f"📦 <b>{title}: {business.name}</b>\n\n"
    
    keyboard = []
    
    if orders:
        status_emoji = {
            OrderStatus.PENDING: "🕐",
            OrderStatus.PAID: "💳",
            OrderStatus.PROCESSING: "📦",
            OrderStatus.SHIPPED: "🚚",
            OrderStatus.DELIVERED: "✅",
            OrderStatus.CANCELLED: "❌",
            OrderStatus.REFUNDED: "↩️"
        }
        
        for order, client in orders:
            emoji = status_emoji.get(order.status, "•")
            name = client.first_name or f"@{client.username}" if client.username else "Клиент"
            date_str = order.created_at.strftime("%d.%m %H:%M")
            
            keyboard.append([
                InlineKeyboardButton(
                    text=f"{emoji} №{order.id} | {name} | {order.total_amount:,.0f}₽ | {date_str}",
                    callback_data=f"order_detail_{order.id}"
                )
            ])
        
        text += f"Найдено: {len(orders)} заказов"
    else:
        text += "Заказов не найдено."
    
    keyboard.append([InlineKeyboardButton(text="🔙 К списку заказов", callback_data="view_orders")])
    
    await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard))
    await callback.answer()


@router.callback_query(F.data.startswith("order_detail_"))
async def show_order_detail(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """Show order details."""
    order_id = int(callback.data.replace("order_detail_", ""))
    
    # Get owner and business
    owner, business = await get_current_business(session, callback.from_user.id, state)
    
    # Get order with items
    result = await session.execute(
        select(Order, EndUser).join(
            EndUser, Order.end_user_id == EndUser.id
        ).where(
            Order.id == order_id,
            Order.business_id == business.id
        )
    )
    order_data = result.one_or_none()
    
    if not order_data:
        await callback.answer("❌ Заказ не найден", show_alert=True)
        return
    
    order, client = order_data
    
    # Get order items
    result = await session.execute(
        select(OrderItem, Product).join(
            Product, OrderItem.product_id == Product.id
        ).where(OrderItem.order_id == order_id)
    )
    items = result.all()
    
    # Format order info
    name = client.first_name or f"@{client.username}" if client.username else "Клиент"
    if client.phone:
        name += f" ({client.phone})"
    
    date_str = order.created_at.strftime("%d.%m.%Y в %H:%M")
    
    status_names = {
        OrderStatus.PENDING: "🕐 Ожидает обработки",
        OrderStatus.PAID: "💳 Оплачен",
        OrderStatus.PROCESSING: "📦 В обработке",
        OrderStatus.SHIPPED: "🚚 Отправлен",
        OrderStatus.DELIVERED: "✅ Доставлен",
        OrderStatus.CANCELLED: "❌ Отменен",
        OrderStatus.REFUNDED: "↩️ Возврат средств"
    }
    
    text = (
        f"📦 <b>Заказ №{order.id}</b>\n\n"
        f"<b>Клиент:</b> {name}\n"
        f"<b>Дата:</b> {date_str}\n"
        f"<b>Статус:</b> {status_names.get(order.status, order.status.value)}\n\n"
    )
    
    if order.shipping_address:
        text += f"📍 <b>Адрес доставки:</b>\n{order.shipping_address}\n\n"
    
    text += "<b>Состав заказа:</b>\n"
    for item, product in items:
        item_total = item.price * item.quantity
        text += f"• {product.name}\n"
        text += f"  {item.quantity} шт × {item.price:,.0f}₽ = {item_total:,.0f}₽\n"
    
    text += f"\n💰 <b>Итого:</b> {order.total_amount:,.0f}₽"
    
    # Status management buttons
    keyboard = []
    
    if order.status == OrderStatus.PENDING:
        keyboard.append([
            InlineKeyboardButton(text="✅ Подтвердить", callback_data=f"order_confirm_{order.id}"),
            InlineKeyboardButton(text="❌ Отменить", callback_data=f"order_cancel_{order.id}"),
        ])
    elif order.status == OrderStatus.PROCESSING:
        keyboard.append([
            InlineKeyboardButton(text="🚚 Отправлен", callback_data=f"order_ship_{order.id}"),
        ])
    elif order.status == OrderStatus.SHIPPED:
        keyboard.append([
            InlineKeyboardButton(text="✅ Доставлен", callback_data=f"order_deliver_{order.id}"),
        ])
    
    keyboard.append([InlineKeyboardButton(text="🔙 К списку заказов", callback_data="view_orders")])
    
    await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard))
    await callback.answer()


@router.callback_query(F.data.startswith("order_confirm_"))
async def confirm_order(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """Confirm order (move to processing)."""
    order_id = int(callback.data.replace("order_confirm_", ""))
    
    # Get owner and business
    owner, business = await get_current_business(session, callback.from_user.id, state)
    
    # Get order
    result = await session.execute(
        select(Order).where(
            Order.id == order_id,
            Order.business_id == business.id
        )
    )
    order = result.scalar_one_or_none()
    
    if not order:
        await callback.answer("❌ Заказ не найден", show_alert=True)
        return
    
    order.status = OrderStatus.PROCESSING
    await session.commit()
    
    await callback.answer("✅ Заказ подтвержден и взят в обработку")
    
    # Refresh order detail view
    await show_order_detail(callback, session, state)


@router.callback_query(F.data.startswith("order_ship_"))
async def ship_order(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """Mark order as shipped."""
    order_id = int(callback.data.replace("order_ship_", ""))
    
    # Get owner and business
    owner, business = await get_current_business(session, callback.from_user.id, state)
    
    # Get order
    result = await session.execute(
        select(Order).where(
            Order.id == order_id,
            Order.business_id == business.id
        )
    )
    order = result.scalar_one_or_none()
    
    if not order:
        await callback.answer("❌ Заказ не найден", show_alert=True)
        return
    
    order.status = OrderStatus.SHIPPED
    await session.commit()
    
    await callback.answer("✅ Заказ отмечен как отправленный")
    
    # Refresh order detail view
    await show_order_detail(callback, session, state)


@router.callback_query(F.data.startswith("order_deliver_"))
async def deliver_order(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """Mark order as delivered."""
    order_id = int(callback.data.replace("order_deliver_", ""))
    
    # Get owner and business
    owner, business = await get_current_business(session, callback.from_user.id, state)
    
    # Get order
    result = await session.execute(
        select(Order).where(
            Order.id == order_id,
            Order.business_id == business.id
        )
    )
    order = result.scalar_one_or_none()
    
    if not order:
        await callback.answer("❌ Заказ не найден", show_alert=True)
        return
    
    order.status = OrderStatus.DELIVERED
    await session.commit()
    
    await callback.answer("✅ Заказ отмечен как доставленный")
    
    # Refresh order detail view
    await show_order_detail(callback, session, state)


@router.callback_query(F.data.startswith("order_cancel_"))
async def cancel_order(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """Cancel order."""
    order_id = int(callback.data.replace("order_cancel_", ""))
    
    # Get owner and business
    owner, business = await get_current_business(session, callback.from_user.id, state)
    
    # Get order with items
    result = await session.execute(
        select(Order).where(
            Order.id == order_id,
            Order.business_id == business.id
        )
    )
    order = result.scalar_one_or_none()
    
    if not order:
        await callback.answer("❌ Заказ не найден", show_alert=True)
        return
    
    # Get order items to restore stock
    result = await session.execute(
        select(OrderItem, Product).join(
            Product, OrderItem.product_id == Product.id
        ).where(OrderItem.order_id == order_id)
    )
    items = result.all()
    
    # Restore stock
    for item, product in items:
        product.stock += item.quantity
    
    order.status = OrderStatus.CANCELLED
    await session.commit()
    
    await callback.answer("✅ Заказ отменен, товары возвращены на склад")
    
    # Refresh order detail view
    await show_order_detail(callback, session, state)

