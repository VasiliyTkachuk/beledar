"""Employee management handlers."""
from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from database.models import Employee, Service, EmployeeService
from states import EmployeeManagementStates
from .helpers import get_current_business
from .constants import MENU_BUTTON_TEXTS
from .limits import check_employee_limit

router = Router()


@router.callback_query(F.data == "manage_employees")
async def manage_employees(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """Show employees management."""
    await state.clear()
    
    # Get owner and business
    owner, business = await get_current_business(session, callback.from_user.id, state)
    
    # Get employees with eager loading of services
    from sqlalchemy.orm import selectinload
    result = await session.execute(
        select(Employee).where(
            Employee.business_id == business.id
        ).options(selectinload(Employee.services)).order_by(Employee.sort_order, Employee.name)
    )
    employees = result.scalars().all()
    
    text = f"👥 <b>Работники: {business.name}</b>\n\n"
    
    keyboard = []
    for employee in employees:
        active = "✅" if employee.is_active else "❌"
        
        # Count assigned services (now loaded eagerly)
        services_count = len(employee.services)
        
        keyboard.append([
            InlineKeyboardButton(
                text=f"{active} {employee.name} ({services_count} услуг)",
                callback_data=f"employee_info_{employee.id}"
            )
        ])
    
    keyboard.append([InlineKeyboardButton(text="➕ Добавить работника", callback_data="add_employee")])
    keyboard.append([InlineKeyboardButton(text="🔙 Назад", callback_data="goto_dashboard")])
    
    if not employees:
        text += (
            "У вас пока нет работников.\n\n"
            "💡 <b>Зачем нужны работники?</b>\n"
            "• Клиенты смогут выбирать конкретного мастера\n"
            "• Несколько записей на одно время к разным мастерам\n"
            "• Контроль занятости каждого работника\n\n"
            "Добавьте первого работника!"
        )
    else:
        text += f"Всего работников: {len(employees)}\n"
        text += f"Активных: {sum(1 for e in employees if e.is_active)}"
    
    await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard))
    await callback.answer()


@router.callback_query(F.data == "add_employee")
async def add_employee_start(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    """Start adding employee."""
    # Get current business
    owner, business = await get_current_business(session, callback.from_user.id, state)
    
    if not business:
        await callback.answer("❌ Бизнес не найден", show_alert=True)
        return
    
    # Check employee limit
    can_add, limit_message = await check_employee_limit(session, business.id)
    
    if not can_add:
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="⬆️ Улучшить тариф", callback_data="upgrade_subscription")],
            [InlineKeyboardButton(text="🔙 Назад", callback_data="manage_employees")],
        ])
        await callback.message.edit_text(limit_message, reply_markup=keyboard)
        await callback.answer()
        return
    
    await state.set_state(EmployeeManagementStates.entering_name)
    
    await callback.message.edit_text(
        "➕ <b>Добавление работника</b>\n\n"
        "Шаг 1/2: Введите имя работника:\n"
        "Например: Иван Петров"
    )
    await callback.answer()


@router.message(EmployeeManagementStates.entering_name)
async def receive_employee_name(message: Message, state: FSMContext, session: AsyncSession):
    """Receive employee name."""
    if message.text and message.text in MENU_BUTTON_TEXTS:
        await state.clear()
        return
    
    name = message.text.strip()
    
    if len(name) < 2:
        await message.answer("❌ Имя должно быть не менее 2 символов. Попробуйте еще раз:")
        return
    
    if len(name) > 100:
        await message.answer("❌ Имя слишком длинное (макс. 100 символов). Попробуйте еще раз:")
        return
    
    # Get owner and business
    owner, business = await get_current_business(session, message.from_user.id, state)
    
    # Create employee
    employee = Employee(
        business_id=business.id,
        name=name,
        is_active=True
    )
    session.add(employee)
    await session.commit()
    await session.refresh(employee)
    
    await state.clear()
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⚙️ Настроить", callback_data=f"employee_info_{employee.id}")],
        [InlineKeyboardButton(text="👥 К списку работников", callback_data="manage_employees")],
    ])
    
    await message.answer(
        f"✅ <b>Работник добавлен!</b>\n\n"
        f"Имя: {name}\n\n"
        f"Теперь привяжите услуги к этому работнику.",
        reply_markup=keyboard
    )


@router.callback_query(F.data.startswith("employee_info_"))
async def show_employee_info(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """Show employee details."""
    employee_id = int(callback.data.split("_")[-1])
    
    # Get employee with services (eager loading)
    from sqlalchemy.orm import selectinload
    result = await session.execute(
        select(Employee).where(Employee.id == employee_id).options(selectinload(Employee.services))
    )
    employee = result.scalar_one_or_none()
    
    if not employee:
        await callback.answer("❌ Работник не найден", show_alert=True)
        return
    
    # Count appointments
    from database.models import Appointment
    from datetime import datetime
    result = await session.execute(
        select(Appointment).where(
            Appointment.employee_id == employee_id,
            Appointment.appointment_date >= datetime.utcnow()
        )
    )
    upcoming_appointments = len(result.scalars().all())
    
    active_status = "✅ Активен" if employee.is_active else "❌ Неактивен"
    
    text = (
        f"👤 <b>{employee.name}</b>\n\n"
        f"<b>Статус:</b> {active_status}\n"
    )
    
    if employee.phone:
        text += f"<b>Телефон:</b> {employee.phone}\n"
    
    if employee.description:
        text += f"<b>Описание:</b> {employee.description}\n"
    
    text += f"\n<b>Услуги:</b> {len(employee.services)}\n"
    text += f"<b>Предстоящих записей:</b> {upcoming_appointments}\n"
    
    if employee.services:
        text += "\n<b>Оказывает услуги:</b>\n"
        for service in employee.services[:5]:  # Show first 5
            text += f"• {service.name}\n"
        if len(employee.services) > 5:
            text += f"... и еще {len(employee.services) - 5}\n"
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📝 Изменить имя", callback_data=f"edit_employee_name_{employee_id}")],
        [InlineKeyboardButton(text="📞 Изменить телефон", callback_data=f"edit_employee_phone_{employee_id}")],
        [InlineKeyboardButton(text="📄 Изменить описание", callback_data=f"edit_employee_desc_{employee_id}")],
        [InlineKeyboardButton(text="🔧 Управление услугами", callback_data=f"employee_services_{employee_id}")],
        [
            InlineKeyboardButton(
                text="❌ Деактивировать" if employee.is_active else "✅ Активировать",
                callback_data=f"toggle_employee_{employee_id}"
            )
        ],
        [InlineKeyboardButton(text="🗑 Удалить работника", callback_data=f"delete_employee_{employee_id}")],
        [InlineKeyboardButton(text="🔙 К списку", callback_data="manage_employees")],
    ])
    
    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


@router.callback_query(F.data.startswith("edit_employee_name_"))
async def edit_employee_name_start(callback: CallbackQuery, state: FSMContext):
    """Start editing employee name."""
    employee_id = int(callback.data.split("_")[-1])
    
    await state.set_state(EmployeeManagementStates.editing_name)
    await state.update_data(employee_id=employee_id)
    
    await callback.message.edit_text(
        "📝 <b>Изменение имени работника</b>\n\n"
        "Введите новое имя:"
    )
    await callback.answer()


@router.message(EmployeeManagementStates.editing_name)
async def save_employee_name(message: Message, state: FSMContext, session: AsyncSession):
    """Save edited employee name."""
    if message.text and message.text in MENU_BUTTON_TEXTS:
        await state.clear()
        return
    
    data = await state.get_data()
    employee_id = data.get('employee_id')
    new_name = message.text.strip()
    
    if len(new_name) < 2 or len(new_name) > 100:
        await message.answer("❌ Имя должно быть от 2 до 100 символов. Попробуйте еще раз:")
        return
    
    # Get employee
    result = await session.execute(
        select(Employee).where(Employee.id == employee_id)
    )
    employee = result.scalar_one_or_none()
    
    if not employee:
        await message.answer("❌ Работник не найден")
        await state.clear()
        return
    
    employee.name = new_name
    await session.commit()
    await state.clear()
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="👤 К карточке работника", callback_data=f"employee_info_{employee_id}")],
    ])
    
    await message.answer(
        f"✅ <b>Имя обновлено!</b>\n\n"
        f"Новое имя: {new_name}",
        reply_markup=keyboard
    )


@router.callback_query(F.data.startswith("edit_employee_phone_"))
async def edit_employee_phone_start(callback: CallbackQuery, state: FSMContext):
    """Start editing employee phone."""
    employee_id = int(callback.data.split("_")[-1])
    
    await state.set_state(EmployeeManagementStates.editing_phone)
    await state.update_data(employee_id=employee_id)
    
    await callback.message.edit_text(
        "📞 <b>Изменение телефона работника</b>\n\n"
        "Введите новый телефон:"
    )
    await callback.answer()


@router.message(EmployeeManagementStates.editing_phone)
async def save_employee_phone(message: Message, state: FSMContext, session: AsyncSession):
    """Save edited employee phone."""
    if message.text and message.text in MENU_BUTTON_TEXTS:
        await state.clear()
        return
    
    data = await state.get_data()
    employee_id = data.get('employee_id')
    new_phone = message.text.strip()
    
    # Get employee
    result = await session.execute(
        select(Employee).where(Employee.id == employee_id)
    )
    employee = result.scalar_one_or_none()
    
    if not employee:
        await message.answer("❌ Работник не найден")
        await state.clear()
        return
    
    employee.phone = new_phone
    await session.commit()
    await state.clear()
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="👤 К карточке работника", callback_data=f"employee_info_{employee_id}")],
    ])
    
    await message.answer(
        f"✅ <b>Телефон обновлен!</b>\n\n"
        f"Новый телефон: {new_phone}",
        reply_markup=keyboard
    )


@router.callback_query(F.data.startswith("edit_employee_desc_"))
async def edit_employee_desc_start(callback: CallbackQuery, state: FSMContext):
    """Start editing employee description."""
    employee_id = int(callback.data.split("_")[-1])
    
    await state.set_state(EmployeeManagementStates.editing_description)
    await state.update_data(employee_id=employee_id)
    
    await callback.message.edit_text(
        "📄 <b>Изменение описания работника</b>\n\n"
        "Введите описание (специализация, опыт и т.д.):"
    )
    await callback.answer()


@router.message(EmployeeManagementStates.editing_description)
async def save_employee_desc(message: Message, state: FSMContext, session: AsyncSession):
    """Save edited employee description."""
    if message.text and message.text in MENU_BUTTON_TEXTS:
        await state.clear()
        return
    
    data = await state.get_data()
    employee_id = data.get('employee_id')
    new_desc = message.text.strip()
    
    # Get employee
    result = await session.execute(
        select(Employee).where(Employee.id == employee_id)
    )
    employee = result.scalar_one_or_none()
    
    if not employee:
        await message.answer("❌ Работник не найден")
        await state.clear()
        return
    
    employee.description = new_desc
    await session.commit()
    await state.clear()
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="👤 К карточке работника", callback_data=f"employee_info_{employee_id}")],
    ])
    
    await message.answer(
        f"✅ <b>Описание обновлено!</b>",
        reply_markup=keyboard
    )


@router.callback_query(F.data.startswith("employee_services_"))
async def manage_employee_services(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """Manage services assigned to employee."""
    employee_id = int(callback.data.split("_")[-1])
    
    # Get employee with services (eager loading)
    from sqlalchemy.orm import selectinload
    result = await session.execute(
        select(Employee).where(Employee.id == employee_id).options(selectinload(Employee.services))
    )
    employee = result.scalar_one_or_none()
    
    if not employee:
        await callback.answer("❌ Работник не найден", show_alert=True)
        return
    
    # Get all business services
    result = await session.execute(
        select(Service).where(
            Service.business_id == employee.business_id
        ).order_by(Service.name)
    )
    all_services = result.scalars().all()
    
    # Get assigned service IDs
    assigned_service_ids = {s.id for s in employee.services}
    
    text = (
        f"🔧 <b>Услуги работника: {employee.name}</b>\n\n"
        f"Отметьте услуги, которые может оказывать этот работник:\n"
    )
    
    keyboard = []
    for service in all_services:
        is_assigned = service.id in assigned_service_ids
        checkbox = "✅" if is_assigned else "☐"
        
        keyboard.append([
            InlineKeyboardButton(
                text=f"{checkbox} {service.name}",
                callback_data=f"toggle_emp_service_{employee_id}_{service.id}"
            )
        ])
    
    if not all_services:
        text += "\n❌ У бизнеса еще нет услуг.\nСначала создайте услуги."
    
    keyboard.append([InlineKeyboardButton(text="🔙 К работнику", callback_data=f"employee_info_{employee_id}")])
    
    await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard))
    await callback.answer()


@router.callback_query(F.data.startswith("toggle_emp_service_"))
async def toggle_employee_service(callback: CallbackQuery, session: AsyncSession):
    """Toggle service assignment for employee."""
    parts = callback.data.split("_")
    employee_id = int(parts[3])
    service_id = int(parts[4])
    
    # Check if already assigned
    result = await session.execute(
        select(EmployeeService).where(
            EmployeeService.employee_id == employee_id,
            EmployeeService.service_id == service_id
        )
    )
    existing = result.scalar_one_or_none()
    
    if existing:
        # Remove assignment
        await session.delete(existing)
        await session.commit()
        await callback.answer("✅ Услуга удалена")
    else:
        # Add assignment
        assignment = EmployeeService(
            employee_id=employee_id,
            service_id=service_id
        )
        session.add(assignment)
        await session.commit()
        await callback.answer("✅ Услуга добавлена")
    
    # Refresh the page
    await manage_employee_services(callback, session, None)


@router.callback_query(F.data.startswith("toggle_employee_"))
async def toggle_employee_status(callback: CallbackQuery, session: AsyncSession):
    """Toggle employee active status."""
    employee_id = int(callback.data.split("_")[-1])
    
    result = await session.execute(
        select(Employee).where(Employee.id == employee_id)
    )
    employee = result.scalar_one_or_none()
    
    if not employee:
        await callback.answer("❌ Работник не найден", show_alert=True)
        return
    
    employee.is_active = not employee.is_active
    await session.commit()
    
    status_text = "активирован" if employee.is_active else "деактивирован"
    await callback.answer(f"✅ Работник {status_text}")
    
    # Refresh the page
    await show_employee_info(callback, session, None)


@router.callback_query(F.data.startswith("delete_employee_"))
async def confirm_delete_employee(callback: CallbackQuery):
    """Confirm employee deletion."""
    employee_id = int(callback.data.split("_")[-1])
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Да, удалить", callback_data=f"confirm_delete_emp_{employee_id}")],
        [InlineKeyboardButton(text="❌ Отмена", callback_data=f"employee_info_{employee_id}")],
    ])
    
    await callback.message.edit_text(
        "🗑 <b>Удаление работника</b>\n\n"
        "⚠️ <b>ВНИМАНИЕ!</b>\n"
        "Удаление работника приведет к:\n"
        "• Удалению связи с услугами\n"
        "• Записи без мастера останутся в системе\n\n"
        "Вы уверены?",
        reply_markup=keyboard
    )
    await callback.answer()


@router.callback_query(F.data.startswith("confirm_delete_emp_"))
async def delete_employee(callback: CallbackQuery, session: AsyncSession):
    """Delete employee."""
    employee_id = int(callback.data.split("_")[-1])
    
    result = await session.execute(
        select(Employee).where(Employee.id == employee_id)
    )
    employee = result.scalar_one_or_none()
    
    if not employee:
        await callback.answer("❌ Работник не найден", show_alert=True)
        return
    
    employee_name = employee.name
    await session.delete(employee)
    await session.commit()
    
    await callback.answer(f"✅ Работник {employee_name} удален")
    
    # Return to employees list
    from aiogram.fsm.context import FSMContext
    await manage_employees(callback, session, None)

