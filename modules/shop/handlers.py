"""Shop and cart handlers."""
from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from database.models import Product, Order, OrderItem, OrderStatus, EndUser
from states import ShopStates

router = Router()

# Temporary cart storage (better to use Redis in production)
user_carts = {}


@router.callback_query(F.data == "products_list")
async def show_products(callback: CallbackQuery, session: AsyncSession):
    """Show list of available products."""
    result = await session.execute(
        select(Product).where(Product.is_active == True)
    )
    products = result.scalars().all()
    
    if not products:
        await callback.message.answer(
            "😔 К сожалению, товары пока недоступны.\n"
            "Попробуйте позже или свяжитесь с поддержкой."
        )
        await callback.answer()
        return
    
    # Group by category
    categories = {}
    for product in products:
        category = product.category or "Другое"
        if category not in categories:
            categories[category] = []
        categories[category].append(product)
    
    keyboard = []
    for category in categories.keys():
        keyboard.append([
            InlineKeyboardButton(
                text=f"📂 {category} ({len(categories[category])})",
                callback_data=f"category_{category}"
            )
        ])
    keyboard.append([InlineKeyboardButton(text="🔙 Назад", callback_data="main_menu")])
    
    await callback.message.edit_text(
        "🛒 <b>Каталог товаров</b>\n\n"
        "Выберите категорию:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard)
    )
    await callback.answer()


@router.callback_query(F.data.startswith("category_"))
async def show_category(callback: CallbackQuery, session: AsyncSession):
    """Show products in category."""
    category = callback.data.split("_", 1)[1]
    
    result = await session.execute(
        select(Product).where(
            Product.is_active == True,
            Product.category == category if category != "Другое" else Product.category == None
        )
    )
    products = result.scalars().all()
    
    keyboard = []
    for product in products:
        stock_info = f"✅ В наличии: {product.stock}" if product.stock > 0 else "❌ Нет в наличии"
        keyboard.append([
            InlineKeyboardButton(
                text=f"{product.name} - {product.price}₽",
                callback_data=f"product_{product.id}"
            )
        ])
    keyboard.append([InlineKeyboardButton(text="🔙 К категориям", callback_data="products_list")])
    
    await callback.message.edit_text(
        f"📂 <b>Категория: {category}</b>\n\n"
        "Выберите товар:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard)
    )
    await callback.answer()


@router.callback_query(F.data.startswith("product_"))
async def show_product(callback: CallbackQuery, session: AsyncSession):
    """Show product details."""
    product_id = int(callback.data.split("_")[1])
    
    result = await session.execute(
        select(Product).where(Product.id == product_id)
    )
    product = result.scalar_one_or_none()
    
    if not product:
        await callback.answer("❌ Товар не найден", show_alert=True)
        return
    
    keyboard = []
    if product.stock > 0:
        keyboard.append([
            InlineKeyboardButton(text="🛒 Добавить в корзину", callback_data=f"add_to_cart_{product_id}")
        ])
    keyboard.append([
        InlineKeyboardButton(text="🔙 Назад", callback_data=f"category_{product.category or 'Другое'}")
    ])
    
    text = (
        f"📦 <b>{product.name}</b>\n\n"
        f"{product.description or 'Описание отсутствует'}\n\n"
        f"<b>Цена:</b> {product.price}₽\n"
        f"<b>В наличии:</b> {product.stock} шт.\n"
    )
    
    await callback.message.edit_text(
        text,
        reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard)
    )
    await callback.answer()


@router.callback_query(F.data.startswith("add_to_cart_"))
async def add_to_cart(callback: CallbackQuery, session: AsyncSession):
    """Add product to cart."""
    product_id = int(callback.data.split("_")[-1])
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
    
    if product_id in user_carts[user_id]:
        if user_carts[user_id][product_id] < product.stock:
            user_carts[user_id][product_id] += 1
        else:
            await callback.answer("❌ Больше нет в наличии", show_alert=True)
            return
    else:
        user_carts[user_id][product_id] = 1
    
    await callback.answer(f"✅ {product.name} добавлен в корзину!", show_alert=True)
    
    # Update message to show added state
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ Еще один", callback_data=f"add_to_cart_{product_id}")],
        [InlineKeyboardButton(text="🛒 Перейти в корзину", callback_data="cart")],
        [InlineKeyboardButton(text="🔙 Продолжить покупки", callback_data=f"category_{product.category or 'Другое'}")],
    ])
    
    await callback.message.edit_reply_markup(reply_markup=keyboard)


@router.callback_query(F.data == "cart")
async def show_cart(callback: CallbackQuery, session: AsyncSession):
    """Show shopping cart."""
    user_id = callback.from_user.id
    
    if user_id not in user_carts or not user_carts[user_id]:
        await callback.message.edit_text(
            "🛒 <b>Ваша корзина пуста</b>\n\n"
            "Добавьте товары из каталога!",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🛍 К каталогу", callback_data="products_list")]
            ])
        )
        await callback.answer()
        return
    
    # Get products info
    cart_items = user_carts[user_id]
    product_ids = list(cart_items.keys())
    
    result = await session.execute(
        select(Product).where(Product.id.in_(product_ids))
    )
    products = {p.id: p for p in result.scalars().all()}
    
    text = "🛒 <b>Ваша корзина:</b>\n\n"
    total = 0
    
    keyboard = []
    for product_id, quantity in cart_items.items():
        product = products.get(product_id)
        if product:
            subtotal = product.price * quantity
            total += subtotal
            text += f"• <b>{product.name}</b>\n  {quantity} x {product.price}₽ = {subtotal}₽\n"
            keyboard.append([
                InlineKeyboardButton(text=f"➖ {product.name}", callback_data=f"remove_{product_id}"),
                InlineKeyboardButton(text=f"➕", callback_data=f"add_to_cart_{product_id}")
            ])
    
    text += f"\n<b>Итого: {total}₽</b>"
    
    keyboard.append([InlineKeyboardButton(text="✅ Оформить заказ", callback_data="checkout")])
    keyboard.append([InlineKeyboardButton(text="🗑 Очистить корзину", callback_data="clear_cart")])
    keyboard.append([InlineKeyboardButton(text="🛍 Продолжить покупки", callback_data="products_list")])
    
    await callback.message.edit_text(
        text,
        reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard)
    )
    await callback.answer()


@router.callback_query(F.data.startswith("remove_"))
async def remove_from_cart(callback: CallbackQuery, session: AsyncSession):
    """Remove item from cart."""
    product_id = int(callback.data.split("_")[1])
    user_id = callback.from_user.id
    
    if user_id in user_carts and product_id in user_carts[user_id]:
        user_carts[user_id][product_id] -= 1
        if user_carts[user_id][product_id] <= 0:
            del user_carts[user_id][product_id]
        
        await callback.answer("✅ Товар удален из корзины")
        await show_cart(callback, session)
    else:
        await callback.answer("❌ Товар не найден в корзине", show_alert=True)


@router.callback_query(F.data == "clear_cart")
async def clear_cart(callback: CallbackQuery):
    """Clear shopping cart."""
    user_id = callback.from_user.id
    if user_id in user_carts:
        user_carts[user_id] = {}
    
    await callback.message.edit_text(
        "🗑 <b>Корзина очищена</b>",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🛍 К каталогу", callback_data="products_list")]
        ])
    )
    await callback.answer()


@router.callback_query(F.data == "checkout")
async def checkout(callback: CallbackQuery, state: FSMContext):
    """Start checkout process."""
    user_id = callback.from_user.id
    
    if user_id not in user_carts or not user_carts[user_id]:
        await callback.answer("❌ Корзина пуста", show_alert=True)
        return
    
    await state.set_state(ShopStates.entering_address)
    
    await callback.message.edit_text(
        "📦 <b>Оформление заказа</b>\n\n"
        "Укажите адрес доставки:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="❌ Отменить", callback_data="cart")]
        ])
    )
    await callback.answer()


@router.message(ShopStates.entering_address)
async def receive_address(message: Message, state: FSMContext, session: AsyncSession):
    """Receive delivery address and create order."""
    user_id = message.from_user.id
    address = message.text
    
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
    cart_items = user_carts[user_id]
    product_ids = list(cart_items.keys())
    
    result = await session.execute(
        select(Product).where(Product.id.in_(product_ids))
    )
    products = {p.id: p for p in result.scalars().all()}
    
    # Calculate total
    total = sum(products[pid].price * qty for pid, qty in cart_items.items() if pid in products)
    
    # Create order
    order = Order(
        business_id=business_id,
        end_user_id=end_user.id,
        total_amount=total,
        status=OrderStatus.PENDING,
        shipping_address=address
    )
    session.add(order)
    await session.flush()  # Get order ID
    
    # Create order items
    for product_id, quantity in cart_items.items():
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
    
    await message.answer(
        f"✅ <b>Заказ №{order.id} успешно оформлен!</b>\n\n"
        f"<b>Сумма:</b> {total}₽\n"
        f"<b>Адрес доставки:</b> {address}\n\n"
        "Мы свяжемся с вами для подтверждения заказа.\n"
        "Спасибо за покупку!"
    )
    
    await state.clear()


@router.callback_query(F.data == "my_orders")
async def show_my_orders(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    """Show user's orders."""
    data = await state.get_data()
    business_id = data.get('business_id')
    
    if not business_id:
        await callback.answer("❌ Контекст бизнеса не найден", show_alert=True)
        return
    
    # Get end user
    result = await session.execute(
        select(EndUser).where(
            EndUser.business_id == business_id,
            EndUser.telegram_id == callback.from_user.id
        )
    )
    end_user = result.scalar_one_or_none()
    
    if not end_user:
        await callback.message.answer(
            "📦 У вас пока нет заказов.\n"
            "Посетите наш магазин!"
        )
        await callback.answer()
        return
    
    # Get orders
    result = await session.execute(
        select(Order)
        .where(
            Order.end_user_id == end_user.id,
            Order.business_id == business_id
        )
        .order_by(Order.created_at.desc())
    )
    orders = result.scalars().all()
    
    if not orders:
        await callback.message.answer(
            "📦 У вас пока нет заказов.\n"
            "Посетите наш магазин!"
        )
        await callback.answer()
        return
    
    text = "📦 <b>Ваши заказы:</b>\n\n"
    
    status_emoji = {
        OrderStatus.PENDING: "🕐",
        OrderStatus.PAID: "💳",
        OrderStatus.PROCESSING: "📦",
        OrderStatus.SHIPPED: "🚚",
        OrderStatus.DELIVERED: "✅",
        OrderStatus.CANCELLED: "❌"
    }
    
    for order in orders[:10]:  # Show last 10
        text += (
            f"{status_emoji.get(order.status, '•')} <b>Заказ #{order.id}</b>\n"
            f"   Сумма: {order.total_amount}₽\n"
            f"   Статус: {order.status.value}\n"
            f"   Дата: {order.created_at.strftime('%d.%m.%Y')}\n\n"
        )
    
    await callback.message.answer(text)
    await callback.answer()
