from aiogram import Router, F
from aiogram.filters import CommandStart, Command
from aiogram.fsm.state import StatesGroup, State
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, CallbackQuery, InputMediaPhoto
from config import settings
from database import register_user
from keyboards import main_menu, operators_kb
from services.tickets import create_ticket, user_tickets

router=Router()

class NewTicket(StatesGroup):
    operator=State(); description=State(); photos=State()

@router.message(CommandStart())
async def start(m:Message,state:FSMContext):
    await state.clear()
    blocked=await register_user(m.from_user)
    if blocked: return await m.answer("⛔ Доступ до бота обмежено.")
    await m.answer(
        "╔════════════════════╗\n"
        "   **KЦ / E-SIM CONTROL**\n"
        "╚════════════════════╝\n\n"
        "⚡ Вітаємо в центрі прийому заявок.\n"
        "Оберіть дію в меню нижче.\n\n"
        f'⌁ Інформація: <a href="https://t.me/{settings.start_link.lstrip("@")}">{settings.start_link}</a>',
        reply_markup=main_menu(), parse_mode="HTML"
    )

@router.message(F.text=="➕ Створити заявку")
async def new_ticket(m:Message,state:FSMContext):
    if await register_user(m.from_user): return await m.answer("⛔ Доступ обмежено.")
    await state.set_state(NewTicket.operator)
    await m.answer("◈ ОБЕРІТЬ ОПЕРАТОРА",reply_markup=operators_kb())

@router.callback_query(F.data.startswith("operator:"))
async def choose_operator(c:CallbackQuery,state:FSMContext):
    op=c.data.split(":",1)[1]
    await state.update_data(operator=op)
    await state.set_state(NewTicket.description)
    await c.message.edit_text(f"⚡ Оператор: **{op}**\n\nНадішліть опис заявки одним повідомленням.",parse_mode="Markdown")
    await c.answer()

@router.message(NewTicket.description,F.text)
async def ticket_description(m:Message,state:FSMContext):
    await state.update_data(description=m.text,photos=[])
    await state.set_state(NewTicket.photos)
    await m.answer(f"📎 Надішліть фото (до {settings.max_photos}) або напишіть /done щоб створити заявку.")

@router.message(NewTicket.photos,F.photo)
async def ticket_photo(m:Message,state:FSMContext):
    data=await state.get_data(); photos=data.get("photos",[])
    if len(photos)>=settings.max_photos: return await m.answer("Досягнуто ліміт фото. Напишіть /done.")
    photos.append(m.photo[-1].file_id); await state.update_data(photos=photos)
    await m.answer(f"Фото додано: {len(photos)}/{settings.max_photos}. Ще фото або /done.")

@router.message(NewTicket.photos,Command("done"))
async def finish_ticket(m:Message,state:FSMContext):
    d=await state.get_data()
    tid=await create_ticket(m.from_user.id,d["operator"],d["description"],d.get("photos",[]))
    await state.clear()
    await m.answer(f"✅ Заявку **#{tid}** створено.\nСтатус: Нова.",parse_mode="Markdown",reply_markup=main_menu())

@router.message(F.text=="📂 Мої заявки")
async def my_tickets(m:Message):
    if await register_user(m.from_user): return await m.answer("⛔ Доступ обмежено.")
    items=await user_tickets(m.from_user.id)
    if not items:return await m.answer("Поки що у вас немає заявок.",reply_markup=main_menu())
    labels={"new":"🟦 Нова","active":"🟨 В роботі","done":"🟩 Виконана","rejected":"🟥 Відхилена"}
    text="📂 **ВАШІ ЗАЯВКИ**\n\n"+"\n".join(f"#{t.id} · {t.operator} · {labels.get(t.status,t.status)}" for t in items)
    await m.answer(text,parse_mode="Markdown",reply_markup=main_menu())

@router.message(F.text=="ℹ️ Допомога")
async def help_user(m:Message):
    await m.answer("⚡ Створіть заявку, оберіть оператора та опишіть питання. Фото можна додати окремими повідомленнями.",reply_markup=main_menu())

@router.message(Command("cancel"))
async def cancel(m:Message,state:FSMContext):
    await state.clear(); await m.answer("Дію скасовано.",reply_markup=main_menu())
