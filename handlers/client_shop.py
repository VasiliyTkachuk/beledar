"""Client shop handlers."""
from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from database.models import Product, Order, OrderItem, OrderStatus, EndUser, Business
from states import ClientShopStates

router = Router()

# Temporary cart storage (better to use Redis in production)
user_carts = {}


@router.message(F.text == "🛒 Корзина")
async def cart_button_handler(message: Message, state: FSMContext, session: AsyncSession):
    """Handle cart button from main menu."""
    user_id = message.from_user.id
    
    # Get business context
    data = await state.get_data()
    business_id = data.get('business_id')
    
    if not business_id:
        await message.answer("❌ Контекст бизнеса не найден")
        return
    
    if user_id not in user_carts or not user_carts[user_id]:
        # Get products count
        result = await session.execute(
            select(Product).where(
                Product.business_id == business_id,
                Product.is_active == True
            )
        )
        products = result.scalars().all()
        
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🛒 Перейти в магазин", callback_data="client_shop")],
        ])
        
        await message.answer(
            "🛒 <b>Корзина пуста</b>\n\n"
            f"{'Перейдите в магазин, чтобы добавить товары!' if products else 'К сожалению, товары пока недоступны.'}",
            reply_markup=keyboard
        )
        return
    
    # Get products
    product_ids = list(user_carts[user_id].keys())
    result = await session.execute(
        select(Product).where(Product.id.in_(product_ids))
    )
    products = {p.id: p for p in result.scalars().all()}
    
    # Calculate total
    total = 0
    text = "🛒 <b>Ваша корзина:</b>\n\n"
    
    keyboard = []
    
    for product_id, quantity in user_carts[user_id].items():
        if product_id in products:
            product = products[product_id]
            item_total = product.price * quantity
            total += item_total
            
            text += f"• <b>{product.name}</b>\n"
            text += f"  {quantity} шт × {product.price:,.0f}₽ = {item_total:,.0f}₽\n\n"
            
            keyboard.append([
                InlineKeyboardButton(text=f"➖ {product.name}", callback_data=f"remove_from_cart_{product_id}")
            ])
    
    text += f"💰 <b>Итого:</b> {total:,.0f}₽"
    
    keyboard.append([InlineKeyboardButton(text="✅ Оформить заказ", callback_data="checkout")])
    keyboard.append([InlineKeyboardButton(text="🗑 Очистить корзину", callback_data="clear_cart")])
    keyboard.append([InlineKeyboardButton(text="🛒 Продолжить покупки", callback_data="client_shop")])
    
    await message.answer(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard))


@router.message(F.text == "🛒 Магазин")
@router.callback_query(F.data == "client_shop")
async def start_shopping(update, state: FSMContext, session: AsyncSession):
    """Start shopping."""
    if isinstance(update, CallbackQuery):
        message = update.message
        callback = update
    else:
        message = update
        callback = None
    
    # Get business context
    data = await state.get_data()
    business_id = data.get('business_id')
    
    if not business_id:
        await message.answer("❌ Контекст бизнеса не найден")
        return
    
    # Get business
    result = await session.execute(
        select(Business).where(Business.id == business_id)
    )
    business = result.scalar_one_or_none()
    
    if not business:
        await message.answer("❌ Бизнес не найден")
        return
    
    # Get products for this business
    result = await session.execute(
        select(Product).where(
            Product.business_id == business_id,
            Product.is_active == True
        ).order_by(Product.category, Product.name)
    )
    products = result.scalars().all()
    
    if not products:
        text = (
            f"🛒 <b>Магазин: {business.name}</b>\n\n"
            "😔 К сожалению, товары пока недоступны."
        )
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔙 Назад", callback_data="client_main_menu")],
        ])
        
        if callback:
            await message.edit_text(text, reply_markup=keyboard)
            await callback.answer()
        else:
            await message.answer(text, reply_markup=keyboard)
        return
    
    # Group by category
    categories = {}
    for product in products:
        category = product.category or "Разное"
        if category not in categories:
            categories[category] = []
        categories[category].append(product)
    
    keyboard = []
    for category, cat_products in categories.items():
        keyboard.append([
            InlineKeyboardButton(
                text=f"📂 {category} ({len(cat_products)})",
                callback_data=f"shop_category_{category}"
            )
        ])
    
    # Add cart button if cart not empty
    user_id = message.from_user.id if not callback else callback.from_user.id
    if user_id in user_carts and user_carts[user_id]:
        items_count = sum(user_carts[user_id].values())
        keyboard.append([
            InlineKeyboardButton(text=f"🛒 Корзина ({items_count})", callback_data="view_cart")
        ])
    
    keyboard.append([InlineKeyboardButton(text="🔙 Назад", callback_data="client_main_menu")])
    
    text = (
        f"🛒 <b>Магазин: {business.name}</b>\n\n"
        "Выберите категорию товаров:"
    )
    
    if callback:
        await message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard))
        await callback.answer()
    else:
        await message.answer(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard))


@router.callback_query(F.data.startswith("shop_category_"))
async def show_category(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    """Show products in category."""
    category = callback.data.replace("shop_category_", "")
    
    # Get business context
    data = await state.get_data()
    business_id = data.get('business_id')
    
    # Get products in category
    if category == "Разное":
        result = await session.execute(
            select(Product).where(
                Product.business_id == business_id,
                Product.is_active == True,
                Product.category.is_(None)
            ).order_by(Product.name)
        )
    else:
        result = await session.execute(
            select(Product).where(
                Product.business_id == business_id,
                Product.is_active == True,
                Product.category == category
            ).order_by(Product.name)
        )
    
    products = result.scalars().all()
    
    keyboard = []
    for product in products:
        stock_text = f"✅ {product.stock} шт" if product.stock > 0 else "❌ Нет"
        keyboard.append([
            InlineKeyboardButton(
                text=f"{product.name} • {product.price:,.0f}₽ • {stock_text}",
                callback_data=f"shop_product_{product.id}"
            )
        ])
    
    keyboard.append([InlineKeyboardButton(text="🔙 К категориям", callback_data="client_shop")])
    
    await callback.message.edit_text(
        f"📂 <b>Категория: {category}</b>\n\n"
        "Выберите товар:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard)
    )
    await callback.answer()


@router.callback_query(F.data.startswith("shop_product_"))
async def show_product(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    """Show product details."""
    product_id = int(callback.data.replace("shop_product_", ""))
    
    # Get product
    result = await session.execute(
        select(Product).where(Product.id == product_id)
    )
    product = result.scalar_one_or_none()
    
    if not product:
        await callback.answer("❌ Товар не найден", show_alert=True)
        return
    
    # Format product info
    text = (
        f"🛍 <b>{product.name}</b>\n\n"
        f"💰 <b>Цена:</b> {product.price:,.0f}₽\n"
    )
    
    if product.description:
        text += f"\n📝 <b>Описание:</b>\n{product.description}\n"
    
    text += f"\n📦 <b>В наличии:</b> {product.stock} шт\n"
    
    if product.category:
        text += f"📂 <b>Категория:</b> {product.category}\n"
    
    # Buttons
    keyboard = []
    
    if product.stock > 0:
        keyboard.append([
            InlineKeyboardButton(text="➕ Добавить в корзину", callback_data=f"add_to_cart_{product.id}")
        ])
    
    # Check if already in cart
    user_id = callback.from_user.id
    if user_id in user_carts and product_id in user_carts[user_id]:
        quantity = user_carts[user_id][product_id]
        keyboard.append([
            InlineKeyboardButton(text=f"🛒 В корзине: {quantity} шт", callback_data=f"view_cart")
        ])
    
    category = product.category or "Разное"
    keyboard.append([InlineKeyboardButton(text="🔙 Назад", callback_data=f"shop_category_{category}")])
    
    await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard))
    await callback.answer()


@router.callback_query(F.data.startswith("add_to_cart_"))
async def add_to_cart(callback: CallbackQuery, session: AsyncSession):
    """Add product to cart."""
    product_id = int(callback.data.replace("add_to_cart_", ""))
    user_id = callback.from_user.id
    
    # Get product
    result = await session.execute(
        select(Product).where(Product.id == product_id)
    )
    product = result.scalar_one_or_none()
    
    if not product or product.stock <= 0:
        await callback.answer("❌ Товар недоступен", show_alert=True)
        return
    
    # Add to cart
    if user_id not in user_carts:
        user_carts[user_id] = {}
    
    current_qty = user_carts[user_id].get(product_id, 0)
    
    if current_qty < product.stock:
        user_carts[user_id][product_id] = current_qty + 1
        await callback.answer(f"✅ {product.name} добавлен в корзину!")
        
        # Update product view with new cart status
        await show_product(callback, None, session)
    else:
        await callback.answer("❌ Больше нет в наличии", show_alert=True)


@router.callback_query(F.data == "view_cart")
async def view_cart(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    """View shopping cart."""
    user_id = callback.from_user.id
    
    if user_id not in user_carts or not user_carts[user_id]:
        await callback.answer("🛒 Корзина пуста", show_alert=True)
        return
    
    # Get products
    product_ids = list(user_carts[user_id].keys())
    result = await session.execute(
        select(Product).where(Product.id.in_(product_ids))
    )
    products = {p.id: p for p in result.scalars().all()}
    
    # Calculate total
    total = 0
    text = "🛒 <b>Ваша корзина:</b>\n\n"
    
    keyboard = []
    
    for product_id, quantity in user_carts[user_id].items():
        if product_id in products:
            product = products[product_id]
            item_total = product.price * quantity
            total += item_total
            
            text += f"• <b>{product.name}</b>\n"
            text += f"  {quantity} шт × {product.price:,.0f}₽ = {item_total:,.0f}₽\n\n"
            
            keyboard.append([
                InlineKeyboardButton(text=f"➖ {product.name}", callback_data=f"remove_from_cart_{product_id}")
            ])
    
    text += f"💰 <b>Итого:</b> {total:,.0f}₽"
    
    keyboard.append([InlineKeyboardButton(text="✅ Оформить заказ", callback_data="checkout")])
    keyboard.append([InlineKeyboardButton(text="🗑 Очистить корзину", callback_data="clear_cart")])
    keyboard.append([InlineKeyboardButton(text="🔙 Продолжить покупки", callback_data="client_shop")])
    
    await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard))
    await callback.answer()


@router.callback_query(F.data.startswith("remove_from_cart_"))
async def remove_from_cart(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    """Remove one item from cart."""
    product_id = int(callback.data.replace("remove_from_cart_", ""))
    user_id = callback.from_user.id
    
    if user_id in user_carts and product_id in user_carts[user_id]:
        user_carts[user_id][product_id] -= 1
        
        if user_carts[user_id][product_id] <= 0:
            del user_carts[user_id][product_id]
        
        await callback.answer("✅ Удалено")
        
        # Refresh cart view
        if user_carts.get(user_id):
            await view_cart(callback, state, session)
        else:
            await callback.answer("🛒 Корзина пуста", show_alert=True)
            await start_shopping(callback, state, session)


@router.callback_query(F.data == "clear_cart")
async def clear_cart(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    """Clear cart."""
    user_id = callback.from_user.id
    
    if user_id in user_carts:
        user_carts[user_id] = {}
    
    await callback.answer("🗑 Корзина очищена")
    await start_shopping(callback, state, session)


@router.callback_query(F.data == "checkout")
async def checkout(callback: CallbackQuery, state: FSMContext):
    """Start checkout."""
    user_id = callback.from_user.id
    
    if user_id not in user_carts or not user_carts[user_id]:
        await callback.answer("❌ Корзина пуста", show_alert=True)
        return
    
    await state.set_state(ClientShopStates.entering_address)
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 Назад к корзине", callback_data="view_cart")],
    ])
    
    await callback.message.edit_text(
        "📦 <b>Оформление заказа</b>\n\n"
        "Укажите адрес доставки:",
        reply_markup=keyboard
    )
    await callback.answer()


@router.message(ClientShopStates.entering_address)
async def receive_address(message: Message, state: FSMContext, session: AsyncSession):
    """Receive delivery address."""
    user_id = message.from_user.id
    address = message.text.strip()
    
    data = await state.get_data()
    business_id = data.get('business_id')
    
    if not business_id:
        await message.answer("❌ Контекст бизнеса не найден")
        await state.clear()
        return
    
    if user_id not in user_carts or not user_carts[user_id]:
        await message.answer("❌ Корзина пуста")
        await state.clear()
        return
    
    # Get or create end user
    result = await session.execute(
        select(EndUser).where(
            EndUser.business_id == business_id,
            EndUser.telegram_id == user_id
        )
    )
    end_user = result.scalar_one_or_none()
    
    if not end_user:
        end_user = EndUser(
            business_id=business_id,
            telegram_id=user_id,
            username=message.from_user.username,
            first_name=message.from_user.first_name,
            last_name=message.from_user.last_name
        )
        session.add(end_user)
        await session.flush()
    
    # Get products
    product_ids = list(user_carts[user_id].keys())
    result = await session.execute(
        select(Product).where(Product.id.in_(product_ids))
    )
    products = {p.id: p for p in result.scalars().all()}
    
    # Calculate total
    total = sum(products[pid].price * qty for pid, qty in user_carts[user_id].items() if pid in products)
    
    # Create order
    order = Order(
        business_id=business_id,
        end_user_id=end_user.id,
        total_amount=total,
        status=OrderStatus.PENDING,
        shipping_address=address
    )
    session.add(order)
    await session.flush()
    
    # Create order items
    for product_id, quantity in user_carts[user_id].items():
        if product_id in products:
            product = products[product_id]
            order_item = OrderItem(
                order_id=order.id,
                product_id=product_id,
                quantity=quantity,
                price=product.price
            )
            session.add(order_item)
            
            # Update stock
            product.stock -= quantity
    
    await session.commit()
    
    # Clear cart
    user_carts[user_id] = {}
    
    # Get business
    result = await session.execute(
        select(Business).where(Business.id == business_id)
    )
    business = result.scalar_one()
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📦 Мои заказы", callback_data="my_orders")],
        [InlineKeyboardButton(text="🛒 Продолжить покупки", callback_data="client_shop")],
        [InlineKeyboardButton(text="🏠 Главное меню", callback_data="client_main_menu")],
    ])
    
    await message.answer(
        f"✅ <b>Заказ #{order.id} успешно оформлен!</b>\n\n"
        f"<b>{business.name}</b>\n\n"
        f"💰 <b>Сумма:</b> {total:,.0f}₽\n"
        f"📍 <b>Адрес доставки:</b> {address}\n\n"
        "Мы свяжемся с вами для подтверждения заказа.\n"
        "Спасибо за покупку! 🎉",
        reply_markup=keyboard
    )
    
    await state.clear()
    # Restore business context
    await state.update_data(business_id=business_id, is_client=True)


@router.message(F.text == "📝 Мои заказы")
@router.callback_query(F.data == "my_orders")
async def show_my_orders(update, state: FSMContext, session: AsyncSession):
    """Show user's orders."""
    if isinstance(update, CallbackQuery):
        message = update.message
        user_id = update.from_user.id
        callback = update
    else:
        message = update
        user_id = update.from_user.id
        callback = None
    
    # Get business context
    data = await state.get_data()
    business_id = data.get('business_id')
    
    if not business_id:
        await message.answer("❌ Контекст бизнеса не найден")
        return
    
    # Get end user
    result = await session.execute(
        select(EndUser).where(
            EndUser.business_id == business_id,
            EndUser.telegram_id == user_id
        )
    )
    end_user = result.scalar_one_or_none()
    
    if not end_user:
        text = "У вас пока нет заказов."
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🛒 Перейти в магазин", callback_data="client_shop")],
            [InlineKeyboardButton(text="🏠 Главное меню", callback_data="client_main_menu")],
        ])
        
        if callback:
            await message.edit_text(text, reply_markup=keyboard)
            await callback.answer()
        else:
            await message.answer(text, reply_markup=keyboard)
        return
    
    # Get orders
    result = await session.execute(
        select(Order).where(
            Order.end_user_id == end_user.id,
            Order.business_id == business_id
        ).order_by(Order.created_at.desc())
    )
    orders = result.scalars().all()
    
    if not orders:
        text = "У вас пока нет заказов."
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🛒 Перейти в магазин", callback_data="client_shop")],
            [InlineKeyboardButton(text="🏠 Главное меню", callback_data="client_main_menu")],
        ])
    else:
        text = "📦 <b>Ваши заказы:</b>\n\n"
        
        status_emoji = {
            OrderStatus.PENDING: "🕐",
            OrderStatus.PAID: "💳",
            OrderStatus.PROCESSING: "📦",
            OrderStatus.SHIPPED: "🚚",
            OrderStatus.DELIVERED: "✅",
            OrderStatus.CANCELLED: "❌",
            OrderStatus.REFUNDED: "↩️"
        }
        
        for order in orders[:10]:  # Show last 10
            emoji = status_emoji.get(order.status, "•")
            date_str = order.created_at.strftime("%d.%m.%Y")
            
            # Status translation
            status_names = {
                OrderStatus.PENDING: "Ожидает",
                OrderStatus.PAID: "Оплачен",
                OrderStatus.PROCESSING: "Обрабатывается",
                OrderStatus.SHIPPED: "Отправлен",
                OrderStatus.DELIVERED: "Доставлен",
                OrderStatus.CANCELLED: "Отменен",
                OrderStatus.REFUNDED: "Возврат"
            }
            
            text += (
                f"{emoji} <b>Заказ #{order.id}</b>\n"
                f"   Дата: {date_str}\n"
                f"   Сумма: {order.total_amount:,.0f}₽\n"
                f"   Статус: {status_names.get(order.status, order.status.value)}\n\n"
            )
        
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🛒 Новый заказ", callback_data="client_shop")],
            [InlineKeyboardButton(text="🏠 Главное меню", callback_data="client_main_menu")],
        ])
    
    if callback:
        await message.edit_text(text, reply_markup=keyboard)
        await callback.answer()
    else:
        await message.answer(text, reply_markup=keyboard)

