"""Product management handlers for business owners."""
from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from database.models import Product
from states import ProductManagementStates
from .helpers import get_current_business, get_create_business_keyboard
from .limits import check_product_limit

router = Router()


@router.message(F.text == "🛒 Товары")
async def show_products_menu(message: Message, session: AsyncSession, state: FSMContext):
    """Show products management menu."""
    await state.clear()
    
    owner, business = await get_current_business(session, message.from_user.id, state)
    
    if not owner:
        await message.answer(
            "❌ <b>Вы не зарегистрированы</b>\n\n"
            "Для начала работы отправьте команду /start для регистрации.",
            reply_markup=get_create_business_keyboard()
        )
        return
    
    if not business:
        await message.answer(
            "❌ <b>У вас еще нет бизнеса</b>\n\n"
            "Создайте свой первый бизнес, чтобы начать!",
            reply_markup=get_create_business_keyboard()
        )
        return
    
    # Check if shop is available for this plan
    can_use, limit_message = await check_product_limit(session, business.id)
    
    if not can_use:
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="⬆️ Улучшить до PREMIUM", callback_data="upgrade_to_PREMIUM")],
            [InlineKeyboardButton(text="🔙 Назад", callback_data="goto_dashboard")],
        ])
        await message.answer(limit_message, reply_markup=keyboard)
        return
    
    # Get products count
    total_products = await session.scalar(
        select(func.count(Product.id)).where(Product.business_id == business.id)
    )
    
    active_products = await session.scalar(
        select(func.count(Product.id)).where(
            Product.business_id == business.id,
            Product.is_active == True
        )
    )
    
    text = (
        f"🛒 <b>Управление товарами</b>\n\n"
        f"<b>Бизнес:</b> {business.name}\n\n"
        f"📦 <b>Всего товаров:</b> {total_products}\n"
        f"✅ <b>Активных:</b> {active_products}\n\n"
        "Выберите действие:"
    )
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📋 Список товаров", callback_data="products_list_owner")],
        [InlineKeyboardButton(text="➕ Добавить товар", callback_data="add_product")],
        [InlineKeyboardButton(text="📊 Статистика продаж", callback_data="products_statistics")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="goto_dashboard")],
    ])
    
    await message.answer(text, reply_markup=keyboard)


@router.callback_query(F.data == "manage_products")
async def show_products_menu_callback(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """Show products management menu (callback version)."""
    await state.clear()
    
    owner, business = await get_current_business(session, callback.from_user.id, state)
    
    if not business:
        await callback.answer("❌ Бизнес не найден", show_alert=True)
        return
    
    # Get products count
    total_products = await session.scalar(
        select(func.count(Product.id)).where(Product.business_id == business.id)
    )
    
    active_products = await session.scalar(
        select(func.count(Product.id)).where(
            Product.business_id == business.id,
            Product.is_active == True
        )
    )
    
    text = (
        f"🛒 <b>Управление товарами</b>\n\n"
        f"<b>Бизнес:</b> {business.name}\n\n"
        f"📦 <b>Всего товаров:</b> {total_products}\n"
        f"✅ <b>Активных:</b> {active_products}\n\n"
        "Выберите действие:"
    )
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📋 Список товаров", callback_data="products_list_owner")],
        [InlineKeyboardButton(text="➕ Добавить товар", callback_data="add_product")],
        [InlineKeyboardButton(text="📊 Статистика продаж", callback_data="products_statistics")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="goto_dashboard")],
    ])
    
    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


@router.callback_query(F.data == "products_list_owner")
async def show_products_list(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """Show list of products for management."""
    owner, business = await get_current_business(session, callback.from_user.id, state)
    
    if not business:
        await callback.answer("❌ Бизнес не найден", show_alert=True)
        return
    
    # Get products
    result = await session.execute(
        select(Product).where(
            Product.business_id == business.id
        ).order_by(Product.sort_order, Product.created_at.desc())
    )
    products = result.scalars().all()
    
    if not products:
        text = (
            f"📦 <b>Товары</b>\n\n"
            f"<b>Бизнес:</b> {business.name}\n\n"
            "У вас пока нет товаров.\n\n"
            "Добавьте первый товар, чтобы начать продавать!"
        )
        
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="➕ Добавить товар", callback_data="add_product")],
            [InlineKeyboardButton(text="🔙 Назад", callback_data="manage_products")],
        ])
        
        await callback.message.edit_text(text, reply_markup=keyboard)
        await callback.answer()
        return
    
    # Group by category
    categories = {}
    for product in products:
        category = product.category or "Без категории"
        if category not in categories:
            categories[category] = []
        categories[category].append(product)
    
    text = (
        f"📦 <b>Товары</b>\n\n"
        f"<b>Бизнес:</b> {business.name}\n\n"
        f"Всего товаров: {len(products)}\n"
        f"Категорий: {len(categories)}\n\n"
        "Выберите категорию:"
    )
    
    keyboard = []
    for category, prods in categories.items():
        active_count = sum(1 for p in prods if p.is_active)
        keyboard.append([
            InlineKeyboardButton(
                text=f"📂 {category} ({active_count}/{len(prods)})",
                callback_data=f"prod_category_{category}"
            )
        ])
    
    keyboard.append([InlineKeyboardButton(text="➕ Добавить товар", callback_data="add_product")])
    keyboard.append([InlineKeyboardButton(text="🔙 Назад", callback_data="manage_products")])
    
    # Check if message has photo
    has_photo = callback.message.photo is not None and len(callback.message.photo) > 0
    
    try:
        if has_photo:
            # Delete photo message and send text message
            await callback.message.delete()
            await callback.bot.send_message(
                callback.from_user.id,
                text=text,
                reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard)
            )
        else:
            # Edit text message
            await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard))
    except:
        # Fallback: delete and send new
        try:
            await callback.message.delete()
        except:
            pass
        await callback.bot.send_message(
            callback.from_user.id,
            text=text,
            reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard)
        )
    
    await callback.answer()


@router.callback_query(F.data.startswith("prod_category_"))
async def show_category_products(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """Show products in category."""
    category = callback.data.replace("prod_category_", "")
    
    owner, business = await get_current_business(session, callback.from_user.id, state)
    
    if not business:
        await callback.answer("❌ Бизнес не найден", show_alert=True)
        return
    
    # Get products in category
    if category == "Без категории":
        result = await session.execute(
            select(Product).where(
                Product.business_id == business.id,
                Product.category.is_(None)
            ).order_by(Product.sort_order, Product.name)
        )
    else:
        result = await session.execute(
            select(Product).where(
                Product.business_id == business.id,
                Product.category == category
            ).order_by(Product.sort_order, Product.name)
        )
    
    products = result.scalars().all()
    
    text = (
        f"📂 <b>{category}</b>\n\n"
        f"Товаров в категории: {len(products)}\n\n"
    )
    
    keyboard = []
    for product in products:
        status_emoji = "✅" if product.is_active else "🔴"
        stock_text = f"({product.stock} шт.)" if product.stock > 0 else "(Нет в наличии)"
        
        keyboard.append([
            InlineKeyboardButton(
                text=f"{status_emoji} {product.name} - {product.price}₽ {stock_text}",
                callback_data=f"view_product_{product.id}"
            )
        ])
    
    keyboard.append([InlineKeyboardButton(text="🔙 К категориям", callback_data="products_list_owner")])
    
    # Check if message has photo
    has_photo = callback.message.photo is not None and len(callback.message.photo) > 0
    
    try:
        if has_photo:
            # Delete photo message and send text message
            await callback.message.delete()
            await callback.bot.send_message(
                callback.from_user.id,
                text=text,
                reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard)
            )
        else:
            # Edit text message
            await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard))
    except:
        # Fallback: delete and send new
        try:
            await callback.message.delete()
        except:
            pass
        await callback.bot.send_message(
            callback.from_user.id,
            text=text,
            reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard)
        )
    
    await callback.answer()


async def view_product_new_message(callback, session: AsyncSession, state: FSMContext, product_id: int):
    """View product details with new message (helper for toggle/delete operations)."""
    owner, business = await get_current_business(session, callback.from_user.id, state)
    
    if not business:
        return
    
    # Get product
    result = await session.execute(
        select(Product).where(
            Product.id == product_id,
            Product.business_id == business.id
        )
    )
    product = result.scalar_one_or_none()
    
    if not product:
        return
    
    # Format product info
    status = "✅ Активен" if product.is_active else "🔴 Неактивен"
    
    text = (
        f"📦 <b>{product.name}</b>\n\n"
        f"<b>Статус:</b> {status}\n"
        f"<b>Цена:</b> {product.price} {product.currency}\n"
        f"<b>Остаток:</b> {product.stock} шт.\n"
    )
    
    if product.category:
        text += f"<b>Категория:</b> {product.category}\n"
    
    if product.sku:
        text += f"<b>Артикул:</b> {product.sku}\n"
    
    if product.description:
        text += f"\n<b>Описание:</b>\n{product.description}\n"
    
    if product.characteristics:
        text += f"\n<b>Характеристики:</b>\n"
        for key, value in product.characteristics.items():
            text += f"• {key}: {value}\n"
    
    text += f"\n<i>Создан: {product.created_at.strftime('%d.%m.%Y %H:%M')}</i>"
    
    # Build keyboard
    keyboard = [
        [InlineKeyboardButton(text="✏️ Редактировать", callback_data=f"edit_product_menu_{product_id}")],
        [
            InlineKeyboardButton(
                text="🔴 Деактивировать" if product.is_active else "✅ Активировать",
                callback_data=f"toggle_product_{product_id}"
            )
        ],
        [InlineKeyboardButton(text="🗑 Удалить", callback_data=f"delete_product_confirm_{product_id}")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data=f"prod_category_{product.category or 'Без категории'}")]
    ]
    
    # Send photo if exists
    if product.photo_id:
        try:
            await callback.bot.send_photo(
                callback.from_user.id,
                photo=product.photo_id,
                caption=text,
                reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard)
            )
        except:
            await callback.message.answer(
                text,
                reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard)
            )
    else:
        await callback.message.answer(
            text,
            reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard)
        )


@router.callback_query(F.data.startswith("view_product_"))
async def view_product(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """View product details."""
    product_id = int(callback.data.replace("view_product_", ""))
    
    owner, business = await get_current_business(session, callback.from_user.id, state)
    
    if not business:
        await callback.answer("❌ Бизнес не найден", show_alert=True)
        return
    
    # Get product
    result = await session.execute(
        select(Product).where(
            Product.id == product_id,
            Product.business_id == business.id
        )
    )
    product = result.scalar_one_or_none()
    
    if not product:
        await callback.answer("❌ Товар не найден", show_alert=True)
        return
    
    # Format product info
    status = "✅ Активен" if product.is_active else "🔴 Неактивен"
    
    text = (
        f"📦 <b>{product.name}</b>\n\n"
        f"<b>Статус:</b> {status}\n"
        f"<b>Цена:</b> {product.price} {product.currency}\n"
        f"<b>Остаток:</b> {product.stock} шт.\n"
    )
    
    if product.category:
        text += f"<b>Категория:</b> {product.category}\n"
    
    if product.sku:
        text += f"<b>Артикул:</b> {product.sku}\n"
    
    if product.description:
        text += f"\n<b>Описание:</b>\n{product.description}\n"
    
    if product.characteristics:
        text += f"\n<b>Характеристики:</b>\n"
        for key, value in product.characteristics.items():
            text += f"• {key}: {value}\n"
    
    text += f"\n<i>Создан: {product.created_at.strftime('%d.%m.%Y %H:%M')}</i>"
    
    # Build keyboard
    keyboard = [
        [InlineKeyboardButton(text="✏️ Редактировать", callback_data=f"edit_product_menu_{product_id}")],
        [
            InlineKeyboardButton(
                text="🔴 Деактивировать" if product.is_active else "✅ Активировать",
                callback_data=f"toggle_product_{product_id}"
            )
        ],
        [InlineKeyboardButton(text="🗑 Удалить", callback_data=f"delete_product_confirm_{product_id}")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data=f"prod_category_{product.category or 'Без категории'}")]
    ]
    
    # Check if message has photo
    has_photo = callback.message.photo is not None and len(callback.message.photo) > 0
    
    # Send photo if exists
    if product.photo_id:
        try:
            if has_photo:
                # Edit caption if message already has photo
                await callback.message.edit_caption(
                    caption=text,
                    reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard)
                )
            else:
                # Delete text message and send new photo message
                await callback.message.delete()
                await callback.bot.send_photo(
                    callback.from_user.id,
                    photo=product.photo_id,
                    caption=text,
                    reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard)
                )
        except Exception as e:
            # Fallback: delete and send new message
            try:
                await callback.message.delete()
            except:
                pass
            await callback.bot.send_photo(
                callback.from_user.id,
                photo=product.photo_id,
                caption=text,
                reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard)
            )
    else:
        # No photo - use text message
        if has_photo:
            # Delete photo message and send text message
            await callback.message.delete()
            await callback.bot.send_message(
                callback.from_user.id,
                text=text,
                reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard)
            )
        else:
            # Edit text message
            await callback.message.edit_text(
                text,
                reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard)
            )
    
    await callback.answer()


# ============= ADD PRODUCT =============

@router.callback_query(F.data == "add_product")
async def start_add_product(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    """Start adding new product."""
    owner, business = await get_current_business(session, callback.from_user.id, state)
    
    if not business:
        await callback.answer("❌ Бизнес не найден", show_alert=True)
        return
    
    await state.update_data(business_id=business.id)
    await state.set_state(ProductManagementStates.entering_name)
    
    await callback.message.edit_text(
        "➕ <b>Добавление товара</b>\n\n"
        "Введите название товара:"
    )
    await callback.answer()


@router.message(ProductManagementStates.entering_name)
async def receive_product_name(message: Message, state: FSMContext):
    """Receive product name."""
    name = message.text.strip()
    
    if len(name) < 3:
        await message.answer("❌ Название должно быть не менее 3 символов. Попробуйте еще раз:")
        return
    
    if len(name) > 255:
        await message.answer("❌ Название слишком длинное (максимум 255 символов). Попробуйте еще раз:")
        return
    
    await state.update_data(name=name)
    await state.set_state(ProductManagementStates.entering_description)
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⏭ Пропустить", callback_data="skip_product_description")]
    ])
    
    await message.answer(
        "✅ Название сохранено!\n\n"
        "Теперь введите описание товара:",
        reply_markup=keyboard
    )


@router.callback_query(F.data == "skip_product_description", ProductManagementStates.entering_description)
async def skip_product_description(callback: CallbackQuery, state: FSMContext):
    """Skip product description."""
    await state.update_data(description=None)
    await state.set_state(ProductManagementStates.entering_price)
    
    await callback.message.edit_text(
        "✅ Описание пропущено!\n\n"
        "Введите цену товара (в рублях):\n\n"
        "<i>Например: 1500 или 1500.50</i>"
    )
    await callback.answer()


@router.message(ProductManagementStates.entering_description)
async def receive_product_description(message: Message, state: FSMContext):
    """Receive product description."""
    description = message.text.strip()
    
    if len(description) > 4000:
        await message.answer("❌ Описание слишком длинное (максимум 4000 символов). Попробуйте еще раз:")
        return
    
    await state.update_data(description=description)
    await state.set_state(ProductManagementStates.entering_price)
    
    await message.answer(
        "✅ Описание сохранено!\n\n"
        "Введите цену товара (в рублях):\n\n"
        "<i>Например: 1500 или 1500.50</i>"
    )


@router.message(ProductManagementStates.entering_price)
async def receive_product_price(message: Message, state: FSMContext):
    """Receive product price."""
    try:
        price = float(message.text.strip().replace(',', '.'))
        
        if price < 0:
            await message.answer("❌ Цена не может быть отрицательной. Попробуйте еще раз:")
            return
        
        if price > 10000000:
            await message.answer("❌ Цена слишком большая. Попробуйте еще раз:")
            return
        
    except ValueError:
        await message.answer("❌ Неверный формат цены. Введите число (например: 1500 или 1500.50):")
        return
    
    await state.update_data(price=price)
    await state.set_state(ProductManagementStates.entering_stock)
    
    await message.answer(
        f"✅ Цена сохранена: {price}₽\n\n"
        "Введите количество товара на складе:\n\n"
        "<i>Например: 10</i>"
    )


@router.message(ProductManagementStates.entering_stock)
async def receive_product_stock(message: Message, state: FSMContext):
    """Receive product stock."""
    try:
        stock = int(message.text.strip())
        
        if stock < 0:
            await message.answer("❌ Количество не может быть отрицательным. Попробуйте еще раз:")
            return
        
        if stock > 1000000:
            await message.answer("❌ Количество слишком большое. Попробуйте еще раз:")
            return
        
    except ValueError:
        await message.answer("❌ Неверный формат. Введите целое число (например: 10):")
        return
    
    await state.update_data(stock=stock)
    await state.set_state(ProductManagementStates.entering_category)
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⏭ Пропустить", callback_data="skip_product_category")]
    ])
    
    await message.answer(
        f"✅ Количество сохранено: {stock} шт.\n\n"
        "Введите категорию товара:\n\n"
        "<i>Например: Одежда, Электроника, Косметика</i>",
        reply_markup=keyboard
    )


@router.callback_query(F.data == "skip_product_category", ProductManagementStates.entering_category)
async def skip_product_category(callback: CallbackQuery, state: FSMContext):
    """Skip product category."""
    await state.update_data(category=None)
    await state.set_state(ProductManagementStates.uploading_photo)
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⏭ Пропустить", callback_data="skip_product_photo")]
    ])
    
    await callback.message.edit_text(
        "✅ Категория пропущена!\n\n"
        "Загрузите фото товара:\n\n"
        "<i>Отправьте одно изображение</i>",
        reply_markup=keyboard
    )
    await callback.answer()


@router.message(ProductManagementStates.entering_category)
async def receive_product_category(message: Message, state: FSMContext):
    """Receive product category."""
    category = message.text.strip()
    
    if len(category) > 100:
        await message.answer("❌ Название категории слишком длинное (максимум 100 символов). Попробуйте еще раз:")
        return
    
    await state.update_data(category=category)
    await state.set_state(ProductManagementStates.uploading_photo)
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⏭ Пропустить", callback_data="skip_product_photo")]
    ])
    
    await message.answer(
        "✅ Категория сохранена!\n\n"
        "Загрузите фото товара:\n\n"
        "<i>Отправьте одно изображение</i>",
        reply_markup=keyboard
    )


@router.callback_query(F.data == "skip_product_photo", ProductManagementStates.uploading_photo)
async def skip_product_photo_callback(callback: CallbackQuery, state: FSMContext):
    """Skip product photo via button."""
    await state.update_data(photo_id=None)
    await state.set_state(ProductManagementStates.entering_characteristics)
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⏭ Пропустить", callback_data="skip_product_characteristics")]
    ])
    
    await callback.message.edit_text(
        "✅ Фото пропущено!\n\n"
        "Добавьте характеристики товара (по желанию):\n\n"
        "<i>Формат: Название: Значение (каждая характеристика с новой строки)\n"
        "Например:\n"
        "Размер: L\n"
        "Цвет: Черный\n"
        "Материал: Хлопок</i>",
        reply_markup=keyboard
    )
    await callback.answer()


@router.message(ProductManagementStates.uploading_photo, F.photo)
async def receive_product_photo(message: Message, state: FSMContext):
    """Receive product photo."""
    # Get the largest photo
    photo = message.photo[-1]
    photo_id = photo.file_id
    
    await state.update_data(photo_id=photo_id)
    await state.set_state(ProductManagementStates.entering_characteristics)
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⏭ Пропустить", callback_data="skip_product_characteristics")]
    ])
    
    await message.answer(
        "✅ Фото сохранено!\n\n"
        "Добавьте характеристики товара (по желанию):\n\n"
        "<i>Формат: Название: Значение (каждая характеристика с новой строки)\n"
        "Например:\n"
        "Размер: L\n"
        "Цвет: Черный\n"
        "Материал: Хлопок</i>",
        reply_markup=keyboard
    )


@router.message(ProductManagementStates.uploading_photo)
async def invalid_photo(message: Message):
    """Handle invalid photo."""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⏭ Пропустить", callback_data="skip_product_photo")]
    ])
    
    await message.answer(
        "❌ Пожалуйста, отправьте фото или нажмите кнопку ниже, чтобы пропустить.",
        reply_markup=keyboard
    )


@router.callback_query(F.data == "skip_product_characteristics", ProductManagementStates.entering_characteristics)
async def skip_product_characteristics(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    """Skip product characteristics."""
    await state.update_data(characteristics=None)
    
    # Show confirmation
    data = await state.get_data()
    
    text = (
        "📋 <b>Подтвердите создание товара:</b>\n\n"
        f"<b>Название:</b> {data['name']}\n"
    )
    
    if data.get('description'):
        text += f"<b>Описание:</b> {data['description']}\n"
    
    text += (
        f"<b>Цена:</b> {data['price']}₽\n"
        f"<b>Количество:</b> {data['stock']} шт.\n"
    )
    
    if data.get('category'):
        text += f"<b>Категория:</b> {data['category']}\n"
    
    if data.get('photo_id'):
        text += "✅ <b>Фото:</b> Загружено\n"
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Создать товар", callback_data="confirm_add_product")],
        [InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_add_product")],
    ])
    
    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


@router.message(ProductManagementStates.entering_characteristics)
async def receive_product_characteristics(message: Message, state: FSMContext, session: AsyncSession):
    """Receive product characteristics."""
    # Parse characteristics
    characteristics = {}
    lines = message.text.strip().split('\n')
    
    for line in lines:
        if ':' in line:
            key, value = line.split(':', 1)
            characteristics[key.strip()] = value.strip()
    
    if not characteristics:
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="⏭ Пропустить", callback_data="skip_product_characteristics")]
        ])
        
        await message.answer(
            "❌ Неверный формат. Используйте формат: Название: Значение\n"
            "Или нажмите кнопку ниже, чтобы пропустить.",
            reply_markup=keyboard
        )
        return
    
    await state.update_data(characteristics=characteristics)
    
    # Show confirmation
    data = await state.get_data()
    
    text = (
        "📋 <b>Подтвердите создание товара:</b>\n\n"
        f"<b>Название:</b> {data['name']}\n"
    )
    
    if data.get('description'):
        text += f"<b>Описание:</b> {data['description']}\n"
    
    text += (
        f"<b>Цена:</b> {data['price']}₽\n"
        f"<b>Количество:</b> {data['stock']} шт.\n"
    )
    
    if data.get('category'):
        text += f"<b>Категория:</b> {data['category']}\n"
    
    if data.get('photo_id'):
        text += "✅ <b>Фото:</b> Загружено\n"
    
    if characteristics:
        text += "\n<b>Характеристики:</b>\n"
        for key, value in characteristics.items():
            text += f"• {key}: {value}\n"
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Создать товар", callback_data="confirm_add_product")],
        [InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_add_product")],
    ])
    
    await message.answer(text, reply_markup=keyboard)


@router.callback_query(F.data == "confirm_add_product")
async def confirm_add_product(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    """Confirm and create product."""
    data = await state.get_data()
    
    # Create product
    product = Product(
        business_id=data['business_id'],
        name=data['name'],
        description=data.get('description'),
        price=data['price'],
        stock=data['stock'],
        category=data.get('category'),
        photo_id=data.get('photo_id'),
        characteristics=data.get('characteristics'),
        is_active=True
    )
    
    session.add(product)
    await session.commit()
    
    await state.clear()
    
    await callback.message.edit_text(
        f"✅ <b>Товар создан!</b>\n\n"
        f"Товар «{product.name}» успешно добавлен в каталог."
    )
    
    # Show products menu
    await show_products_menu_callback(callback, session, state)


@router.callback_query(F.data == "cancel_add_product")
async def cancel_add_product(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    """Cancel adding product."""
    await state.clear()
    
    await callback.message.edit_text("❌ Создание товара отменено.")
    
    # Show products menu
    await show_products_menu_callback(callback, session, state)


# ============= EDIT PRODUCT =============

@router.callback_query(F.data.startswith("edit_product_menu_"))
async def show_edit_product_menu(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """Show product editing menu."""
    product_id = int(callback.data.replace("edit_product_menu_", ""))
    
    owner, business = await get_current_business(session, callback.from_user.id, state)
    
    if not business:
        await callback.answer("❌ Бизнес не найден", show_alert=True)
        return
    
    # Get product
    result = await session.execute(
        select(Product).where(
            Product.id == product_id,
            Product.business_id == business.id
        )
    )
    product = result.scalar_one_or_none()
    
    if not product:
        await callback.answer("❌ Товар не найден", show_alert=True)
        return
    
    await state.update_data(editing_product_id=product_id)
    
    text = (
        f"✏️ <b>Редактирование: {product.name}</b>\n\n"
        "Что вы хотите изменить?"
    )
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📝 Название", callback_data=f"edit_prod_name_{product_id}")],
        [InlineKeyboardButton(text="📄 Описание", callback_data=f"edit_prod_desc_{product_id}")],
        [InlineKeyboardButton(text="💰 Цена", callback_data=f"edit_prod_price_{product_id}")],
        [InlineKeyboardButton(text="📦 Количество", callback_data=f"edit_prod_stock_{product_id}")],
        [InlineKeyboardButton(text="📂 Категория", callback_data=f"edit_prod_category_{product_id}")],
        [InlineKeyboardButton(text="🖼 Фото", callback_data=f"edit_prod_photo_{product_id}")],
        [InlineKeyboardButton(text="⚙️ Характеристики", callback_data=f"edit_prod_chars_{product_id}")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data=f"view_product_{product_id}")],
    ])
    
    # Check if message has photo
    has_photo = callback.message.photo is not None and len(callback.message.photo) > 0
    
    try:
        if has_photo:
            # Delete photo message and send text message
            await callback.message.delete()
            await callback.bot.send_message(
                callback.from_user.id,
                text=text,
                reply_markup=keyboard
            )
        else:
            # Edit text message
            await callback.message.edit_text(text, reply_markup=keyboard)
    except:
        # Fallback
        try:
            await callback.message.delete()
        except:
            pass
        await callback.bot.send_message(
            callback.from_user.id,
            text=text,
            reply_markup=keyboard
        )
    
    await callback.answer()


# Edit name
@router.callback_query(F.data.startswith("edit_prod_name_"))
async def start_edit_product_name(callback: CallbackQuery, state: FSMContext):
    """Start editing product name."""
    product_id = int(callback.data.replace("edit_prod_name_", ""))
    
    await state.update_data(editing_product_id=product_id)
    await state.set_state(ProductManagementStates.editing_name)
    
    await callback.message.edit_text(
        "✏️ <b>Изменение названия</b>\n\n"
        "Введите новое название товара:"
    )
    await callback.answer()


@router.message(ProductManagementStates.editing_name)
async def receive_edited_name(message: Message, state: FSMContext, session: AsyncSession):
    """Receive edited product name."""
    name = message.text.strip()
    
    if len(name) < 3:
        await message.answer("❌ Название должно быть не менее 3 символов. Попробуйте еще раз:")
        return
    
    if len(name) > 255:
        await message.answer("❌ Название слишком длинное. Попробуйте еще раз:")
        return
    
    data = await state.get_data()
    product_id = data['editing_product_id']
    
    # Update product
    result = await session.execute(
        select(Product).where(Product.id == product_id)
    )
    product = result.scalar_one()
    
    product.name = name
    await session.commit()
    
    await state.clear()
    
    await message.answer(
        f"✅ Название изменено на: {name}",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📦 К товару", callback_data=f"view_product_{product_id}")]
        ])
    )


# Edit description
@router.callback_query(F.data.startswith("edit_prod_desc_"))
async def start_edit_product_description(callback: CallbackQuery, state: FSMContext):
    """Start editing product description."""
    product_id = int(callback.data.replace("edit_prod_desc_", ""))
    
    await state.update_data(editing_product_id=product_id)
    await state.set_state(ProductManagementStates.editing_description)
    
    await callback.message.edit_text(
        "✏️ <b>Изменение описания</b>\n\n"
        "Введите новое описание товара:\n\n"
        "<i>Или отправьте /skip чтобы удалить описание</i>"
    )
    await callback.answer()


@router.message(ProductManagementStates.editing_description)
async def receive_edited_description(message: Message, state: FSMContext, session: AsyncSession):
    """Receive edited product description."""
    if message.text == "/skip":
        description = None
    else:
        description = message.text.strip()
        
        if len(description) > 4000:
            await message.answer("❌ Описание слишком длинное. Попробуйте еще раз:")
            return
    
    data = await state.get_data()
    product_id = data['editing_product_id']
    
    # Update product
    result = await session.execute(
        select(Product).where(Product.id == product_id)
    )
    product = result.scalar_one()
    
    product.description = description
    await session.commit()
    
    await state.clear()
    
    await message.answer(
        "✅ Описание обновлено!",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📦 К товару", callback_data=f"view_product_{product_id}")]
        ])
    )


# Edit price
@router.callback_query(F.data.startswith("edit_prod_price_"))
async def start_edit_product_price(callback: CallbackQuery, state: FSMContext):
    """Start editing product price."""
    product_id = int(callback.data.replace("edit_prod_price_", ""))
    
    await state.update_data(editing_product_id=product_id)
    await state.set_state(ProductManagementStates.editing_price)
    
    await callback.message.edit_text(
        "✏️ <b>Изменение цены</b>\n\n"
        "Введите новую цену товара (в рублях):\n\n"
        "<i>Например: 1500 или 1500.50</i>"
    )
    await callback.answer()


@router.message(ProductManagementStates.editing_price)
async def receive_edited_price(message: Message, state: FSMContext, session: AsyncSession):
    """Receive edited product price."""
    try:
        price = float(message.text.strip().replace(',', '.'))
        
        if price < 0:
            await message.answer("❌ Цена не может быть отрицательной. Попробуйте еще раз:")
            return
        
        if price > 10000000:
            await message.answer("❌ Цена слишком большая. Попробуйте еще раз:")
            return
        
    except ValueError:
        await message.answer("❌ Неверный формат цены. Введите число:")
        return
    
    data = await state.get_data()
    product_id = data['editing_product_id']
    
    # Update product
    result = await session.execute(
        select(Product).where(Product.id == product_id)
    )
    product = result.scalar_one()
    
    product.price = price
    await session.commit()
    
    await state.clear()
    
    await message.answer(
        f"✅ Цена изменена на: {price}₽",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📦 К товару", callback_data=f"view_product_{product_id}")]
        ])
    )


# Edit stock
@router.callback_query(F.data.startswith("edit_prod_stock_"))
async def start_edit_product_stock(callback: CallbackQuery, state: FSMContext):
    """Start editing product stock."""
    product_id = int(callback.data.replace("edit_prod_stock_", ""))
    
    await state.update_data(editing_product_id=product_id)
    await state.set_state(ProductManagementStates.editing_stock)
    
    await callback.message.edit_text(
        "✏️ <b>Изменение количества</b>\n\n"
        "Введите новое количество товара на складе:\n\n"
        "<i>Например: 10</i>"
    )
    await callback.answer()


@router.message(ProductManagementStates.editing_stock)
async def receive_edited_stock(message: Message, state: FSMContext, session: AsyncSession):
    """Receive edited product stock."""
    try:
        stock = int(message.text.strip())
        
        if stock < 0:
            await message.answer("❌ Количество не может быть отрицательным. Попробуйте еще раз:")
            return
        
        if stock > 1000000:
            await message.answer("❌ Количество слишком большое. Попробуйте еще раз:")
            return
        
    except ValueError:
        await message.answer("❌ Неверный формат. Введите целое число:")
        return
    
    data = await state.get_data()
    product_id = data['editing_product_id']
    
    # Update product
    result = await session.execute(
        select(Product).where(Product.id == product_id)
    )
    product = result.scalar_one()
    
    product.stock = stock
    await session.commit()
    
    await state.clear()
    
    await message.answer(
        f"✅ Количество изменено на: {stock} шт.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📦 К товару", callback_data=f"view_product_{product_id}")]
        ])
    )


# Edit category
@router.callback_query(F.data.startswith("edit_prod_category_"))
async def start_edit_product_category(callback: CallbackQuery, state: FSMContext):
    """Start editing product category."""
    product_id = int(callback.data.replace("edit_prod_category_", ""))
    
    await state.update_data(editing_product_id=product_id)
    await state.set_state(ProductManagementStates.editing_category)
    
    await callback.message.edit_text(
        "✏️ <b>Изменение категории</b>\n\n"
        "Введите новую категорию товара:\n\n"
        "<i>Или отправьте /skip чтобы удалить категорию</i>"
    )
    await callback.answer()


@router.message(ProductManagementStates.editing_category)
async def receive_edited_category(message: Message, state: FSMContext, session: AsyncSession):
    """Receive edited product category."""
    if message.text == "/skip":
        category = None
    else:
        category = message.text.strip()
        
        if len(category) > 100:
            await message.answer("❌ Название категории слишком длинное. Попробуйте еще раз:")
            return
    
    data = await state.get_data()
    product_id = data['editing_product_id']
    
    # Update product
    result = await session.execute(
        select(Product).where(Product.id == product_id)
    )
    product = result.scalar_one()
    
    product.category = category
    await session.commit()
    
    await state.clear()
    
    await message.answer(
        f"✅ Категория изменена!",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📦 К товару", callback_data=f"view_product_{product_id}")]
        ])
    )


# Edit photo
@router.callback_query(F.data.startswith("edit_prod_photo_"))
async def start_edit_product_photo(callback: CallbackQuery, state: FSMContext):
    """Start editing product photo."""
    product_id = int(callback.data.replace("edit_prod_photo_", ""))
    
    await state.update_data(editing_product_id=product_id)
    await state.set_state(ProductManagementStates.editing_photo)
    
    await callback.message.edit_text(
        "✏️ <b>Изменение фото</b>\n\n"
        "Загрузите новое фото товара:\n\n"
        "<i>Или отправьте /skip чтобы удалить фото</i>"
    )
    await callback.answer()


@router.message(ProductManagementStates.editing_photo, F.photo)
async def receive_edited_photo(message: Message, state: FSMContext, session: AsyncSession):
    """Receive edited product photo."""
    photo = message.photo[-1]
    photo_id = photo.file_id
    
    data = await state.get_data()
    product_id = data['editing_product_id']
    
    # Update product
    result = await session.execute(
        select(Product).where(Product.id == product_id)
    )
    product = result.scalar_one()
    
    product.photo_id = photo_id
    await session.commit()
    
    await state.clear()
    
    await message.answer(
        "✅ Фото обновлено!",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📦 К товару", callback_data=f"view_product_{product_id}")]
        ])
    )


@router.message(ProductManagementStates.editing_photo, F.text == "/skip")
async def delete_product_photo(message: Message, state: FSMContext, session: AsyncSession):
    """Delete product photo."""
    data = await state.get_data()
    product_id = data['editing_product_id']
    
    # Update product
    result = await session.execute(
        select(Product).where(Product.id == product_id)
    )
    product = result.scalar_one()
    
    product.photo_id = None
    await session.commit()
    
    await state.clear()
    
    await message.answer(
        "✅ Фото удалено!",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📦 К товару", callback_data=f"view_product_{product_id}")]
        ])
    )


# Edit characteristics
@router.callback_query(F.data.startswith("edit_prod_chars_"))
async def start_edit_product_characteristics(callback: CallbackQuery, state: FSMContext):
    """Start editing product characteristics."""
    product_id = int(callback.data.replace("edit_prod_chars_", ""))
    
    await state.update_data(editing_product_id=product_id)
    await state.set_state(ProductManagementStates.editing_characteristics)
    
    await callback.message.edit_text(
        "✏️ <b>Изменение характеристик</b>\n\n"
        "Введите характеристики товара:\n\n"
        "<i>Формат: Название: Значение (каждая характеристика с новой строки)\n"
        "Например:\n"
        "Размер: L\n"
        "Цвет: Черный\n"
        "Материал: Хлопок\n\n"
        "Или отправьте /skip чтобы удалить все характеристики</i>"
    )
    await callback.answer()


@router.message(ProductManagementStates.editing_characteristics)
async def receive_edited_characteristics(message: Message, state: FSMContext, session: AsyncSession):
    """Receive edited product characteristics."""
    if message.text == "/skip":
        characteristics = None
    else:
        # Parse characteristics
        characteristics = {}
        lines = message.text.strip().split('\n')
        
        for line in lines:
            if ':' in line:
                key, value = line.split(':', 1)
                characteristics[key.strip()] = value.strip()
        
        if not characteristics:
            await message.answer(
                "❌ Неверный формат. Используйте формат: Название: Значение\n"
                "Или отправьте /skip чтобы удалить характеристики."
            )
            return
    
    data = await state.get_data()
    product_id = data['editing_product_id']
    
    # Update product
    result = await session.execute(
        select(Product).where(Product.id == product_id)
    )
    product = result.scalar_one()
    
    product.characteristics = characteristics
    await session.commit()
    
    await state.clear()
    
    await message.answer(
        "✅ Характеристики обновлены!",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📦 К товару", callback_data=f"view_product_{product_id}")]
        ])
    )


# ============= TOGGLE & DELETE PRODUCT =============

@router.callback_query(F.data.startswith("toggle_product_"))
async def toggle_product_status(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """Toggle product active status."""
    product_id = int(callback.data.replace("toggle_product_", ""))
    
    owner, business = await get_current_business(session, callback.from_user.id, state)
    
    if not business:
        await callback.answer("❌ Бизнес не найден", show_alert=True)
        return
    
    # Get product
    result = await session.execute(
        select(Product).where(
            Product.id == product_id,
            Product.business_id == business.id
        )
    )
    product = result.scalar_one_or_none()
    
    if not product:
        await callback.answer("❌ Товар не найден", show_alert=True)
        return
    
    # Toggle status
    product.is_active = not product.is_active
    await session.commit()
    
    status_text = "активирован" if product.is_active else "деактивирован"
    await callback.answer(f"✅ Товар {status_text}!", show_alert=True)
    
    # Refresh product view - create new callback with correct data
    from aiogram.types import CallbackQuery as CBQ
    
    # Delete old message and send new one
    await callback.message.delete()
    
    # Create a new message to reuse view_product logic
    fake_callback = type('obj', (object,), {
        'data': f"view_product_{product_id}",
        'from_user': callback.from_user,
        'message': type('obj', (object,), {
            'answer': callback.message.answer,
            'answer_photo': callback.message.answer_photo,
            'bot': callback.message.bot,
            'delete': callback.message.delete
        })(),
        'answer': callback.answer,
        'bot': callback.bot
    })()
    
    # Show product again with new message
    await view_product_new_message(fake_callback, session, state, product_id)


@router.callback_query(F.data.startswith("delete_product_confirm_"))
async def confirm_delete_product(callback: CallbackQuery):
    """Confirm product deletion."""
    product_id = int(callback.data.replace("delete_product_confirm_", ""))
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Да, удалить", callback_data=f"delete_product_{product_id}")],
        [InlineKeyboardButton(text="❌ Отмена", callback_data=f"view_product_{product_id}")],
    ])
    
    text = (
        "⚠️ <b>Удаление товара</b>\n\n"
        "Вы уверены, что хотите удалить этот товар?\n"
        "Это действие нельзя отменить!"
    )
    
    # Check if message has photo
    has_photo = callback.message.photo is not None and len(callback.message.photo) > 0
    
    try:
        if has_photo:
            # Delete photo message and send text message
            await callback.message.delete()
            await callback.bot.send_message(
                callback.from_user.id,
                text=text,
                reply_markup=keyboard
            )
        else:
            # Edit text message
            await callback.message.edit_text(
                text,
                reply_markup=keyboard
            )
    except:
        # Fallback: delete and send new
        try:
            await callback.message.delete()
        except:
            pass
        await callback.bot.send_message(
            callback.from_user.id,
            text=text,
            reply_markup=keyboard
        )
    
    await callback.answer()


@router.callback_query(F.data.startswith("delete_product_"))
async def delete_product(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """Delete product."""
    product_id = int(callback.data.replace("delete_product_", "").replace("confirm_", ""))
    
    owner, business = await get_current_business(session, callback.from_user.id, state)
    
    if not business:
        await callback.answer("❌ Бизнес не найден", show_alert=True)
        return
    
    # Get product
    result = await session.execute(
        select(Product).where(
            Product.id == product_id,
            Product.business_id == business.id
        )
    )
    product = result.scalar_one_or_none()
    
    if not product:
        await callback.answer("❌ Товар не найден", show_alert=True)
        return
    
    category = product.category or "Без категории"
    
    # Delete product
    await session.delete(product)
    await session.commit()
    
    await callback.message.edit_text(
        f"✅ Товар удален!"
    )
    await callback.answer("Товар удален!", show_alert=True)
    
    # Show category products
    await show_category_products(callback, session, state)


# ============= STATISTICS =============

@router.callback_query(F.data == "products_statistics")
async def show_products_statistics(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """Show products statistics."""
    owner, business = await get_current_business(session, callback.from_user.id, state)
    
    if not business:
        await callback.answer("❌ Бизнес не найден", show_alert=True)
        return
    
    # Get statistics
    total_products = await session.scalar(
        select(func.count(Product.id)).where(Product.business_id == business.id)
    )
    
    active_products = await session.scalar(
        select(func.count(Product.id)).where(
            Product.business_id == business.id,
            Product.is_active == True
        )
    )
    
    total_stock = await session.scalar(
        select(func.sum(Product.stock)).where(
            Product.business_id == business.id,
            Product.is_active == True
        )
    ) or 0
    
    # Total value
    result = await session.execute(
        select(func.sum(Product.price * Product.stock)).where(
            Product.business_id == business.id,
            Product.is_active == True
        )
    )
    total_value = result.scalar() or 0
    
    # Categories count
    result = await session.execute(
        select(func.count(func.distinct(Product.category))).where(
            Product.business_id == business.id
        )
    )
    categories_count = result.scalar() or 0
    
    text = (
        f"📊 <b>Статистика товаров</b>\n\n"
        f"<b>Бизнес:</b> {business.name}\n\n"
        f"📦 <b>Всего товаров:</b> {total_products}\n"
        f"✅ <b>Активных:</b> {active_products}\n"
        f"📂 <b>Категорий:</b> {categories_count}\n"
        f"🏪 <b>Всего на складе:</b> {int(total_stock)} ед.\n"
        f"💰 <b>Стоимость товаров:</b> {total_value:.2f}₽\n"
    )
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 Назад", callback_data="manage_products")],
    ])
    
    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()

