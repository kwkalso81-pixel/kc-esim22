from aiogram import Router, F
from aiogram.filters import CommandStart, Command
from aiogram.fsm.state import StatesGroup, State
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, CallbackQuery
from config import settings
from database import register_user, get_user_language, set_user_language
from keyboards import main_menu, operators_kb, language_kb
from services.tickets import create_ticket, user_tickets

router = Router()

TEXT = {
 "ru": {
  "welcome": "⚡ Добро пожаловать в центр приёма заявок.\\nВыберите действие в меню ниже.",
  "blocked": "⛔ Доступ к боту ограничен.",
  "create": "➕ Создать заявку", "mine": "📂 Мои заявки", "help_btn": "ℹ️ Помощь", "language": "🌐 Язык",
  "choose": "◈ ВЫБЕРИТЕ ОПЕРАТОРА", "describe": "Отправьте описание заявки одним сообщением.",
  "photos": "📎 Отправьте фото (до {n}) или напишите /done, чтобы создать заявку.",
  "limit": "Достигнут лимит фотографий. Напишите /done.",
  "added": "Фото добавлено: {n}/{max}. Можно отправить ещё или /done.",
  "created": "✅ Заявка **#{id}** создана.\\nСтатус: Новая.",
  "empty": "У вас пока нет заявок.", "my": "📂 **ВАШИ ЗАЯВКИ**",
  "help": "⚡ Создайте заявку, выберите оператора и опишите вопрос. Фотографии можно отправить отдельными сообщениями.",
  "cancel": "Действие отменено.", "lang_saved": "✅ Язык изменён на русский.",
  "status": {"new":"🟦 Новая","active":"🟨 В работе","done":"🟩 Выполнена","rejected":"🟥 Отклонена"},
  "start_link": "⌁ Информация:"
 },
 "en": {
  "welcome": "⚡ Welcome to the request center.\\nChoose an action from the menu below.",
  "blocked": "⛔ Access to this bot is restricted.",
  "create": "➕ Create ticket", "mine": "📂 My tickets", "help_btn": "ℹ️ Help", "language": "🌐 Language",
  "choose": "◈ CHOOSE AN OPERATOR", "describe": "Send your request description in one message.",
  "photos": "📎 Send photos (up to {n}) or type /done to create the ticket.",
  "limit": "Photo limit reached. Type /done.",
  "added": "Photo added: {n}/{max}. Send another or type /done.",
  "created": "✅ Ticket **#{id}** created.\\nStatus: New.",
  "empty": "You don't have any tickets yet.", "my": "📂 **YOUR TICKETS**",
  "help": "⚡ Create a ticket, choose an operator and describe your issue. You can send photos in separate messages.",
  "cancel": "Action cancelled.", "lang_saved": "✅ Language changed to English.",
  "status": {"new":"🟦 New","active":"🟨 In progress","done":"🟩 Completed","rejected":"🟥 Rejected"},
  "start_link": "⌁ Information:"
 }
}

class NewTicket(StatesGroup):
    operator = State()
    description = State()
    photos = State()

async def lang_of(user_id):
    return await get_user_language(user_id)

@router.message(CommandStart())
async def start(m: Message, state: FSMContext):
    await state.clear()
    blocked = await register_user(m.from_user)
    if blocked:
        return await m.answer("⛔ Доступ к боту ограничен.")
    lang = await lang_of(m.from_user.id)
    t = TEXT[lang]
    await m.answer(
        "╔════════════════════╗\\n   **KЦ / E-SIM CONTROL**\\n╚════════════════════╝\\n\\n"
        + t["welcome"] + "\\n\\n" + f'{t["start_link"]} <a href="https://t.me/{settings.start_link.lstrip("@")}">{settings.start_link}</a>',
        reply_markup=main_menu(lang), parse_mode="HTML"
    )

@router.message(Command("language"))
@router.message(F.text.in_({"🌐 Язык", "🌐 Language"}))
async def choose_language(m: Message):
    lang = await lang_of(m.from_user.id)
    prompt = "Выберите язык интерфейса:" if lang == "ru" else "Choose interface language:"
    await m.answer(prompt, reply_markup=language_kb(lang))

@router.callback_query(F.data.startswith("language:"))
async def save_language(c: CallbackQuery, state: FSMContext):
    lang = c.data.split(":", 1)[1]
    if lang not in {"ru", "en"}:
        return await c.answer("Unsupported language", show_alert=True)
    await set_user_language(c.from_user.id, lang)
    t = TEXT[lang]
    await c.answer("Language updated" if lang == "en" else "Язык обновлён")
    await c.message.answer(t["lang_saved"], reply_markup=main_menu(lang))

@router.message(F.text.in_({"➕ Создать заявку", "➕ Create ticket"}))
async def new_ticket(m: Message, state: FSMContext):
    if await register_user(m.from_user):
        return await m.answer(TEXT[await lang_of(m.from_user.id)]["blocked"])
    lang = await lang_of(m.from_user.id)
    await state.set_state(NewTicket.operator)
    await m.answer(TEXT[lang]["choose"], reply_markup=operators_kb())

@router.callback_query(F.data.startswith("operator:"))
async def choose_operator(c: CallbackQuery, state: FSMContext):
    op = c.data.split(":", 1)[1]
    await state.update_data(operator=op)
    await state.set_state(NewTicket.description)
    lang = await lang_of(c.from_user.id)
    msg = f"⚡ Operator: **{op}**\\n\\n{TEXT[lang]['describe']}" if lang == "en" else f"⚡ Оператор: **{op}**\\n\\n{TEXT[lang]['describe']}"
    await c.message.edit_text(msg, parse_mode="Markdown")
    await c.answer()

@router.message(NewTicket.description, F.text)
async def ticket_description(m: Message, state: FSMContext):
    await state.update_data(description=m.text, photos=[])
    await state.set_state(NewTicket.photos)
    lang = await lang_of(m.from_user.id)
    await m.answer(TEXT[lang]["photos"].format(n=settings.max_photos))

@router.message(NewTicket.photos, F.photo)
async def ticket_photo(m: Message, state: FSMContext):
    lang = await lang_of(m.from_user.id)
    data = await state.get_data()
    photos = data.get("photos", [])
    if len(photos) >= settings.max_photos:
        return await m.answer(TEXT[lang]["limit"])
    photos.append(m.photo[-1].file_id)
    await state.update_data(photos=photos)
    await m.answer(TEXT[lang]["added"].format(n=len(photos), max=settings.max_photos))

@router.message(NewTicket.photos, Command("done"))
async def finish_ticket(m: Message, state: FSMContext):
    data = await state.get_data()
    ticket_id = await create_ticket(m.from_user.id, data["operator"], data["description"], data.get("photos", []))
    await state.clear()
    lang = await lang_of(m.from_user.id)
    await m.answer(TEXT[lang]["created"].format(id=ticket_id), parse_mode="Markdown", reply_markup=main_menu(lang))

@router.message(F.text.in_({"📂 Мои заявки", "📂 My tickets"}))
async def my_tickets(m: Message):
    if await register_user(m.from_user):
        return await m.answer(TEXT[await lang_of(m.from_user.id)]["blocked"])
    lang = await lang_of(m.from_user.id)
    items = await user_tickets(m.from_user.id)
    if not items:
        return await m.answer(TEXT[lang]["empty"], reply_markup=main_menu(lang))
    labels = TEXT[lang]["status"]
    body = TEXT[lang]["my"] + "\\n\\n" + "\\n".join(
        f"#{ticket.id} · {ticket.operator} · {labels.get(ticket.status, ticket.status)}" for ticket in items
    )
    await m.answer(body, parse_mode="Markdown", reply_markup=main_menu(lang))

@router.message(F.text.in_({"ℹ️ Помощь", "ℹ️ Help"}))
async def help_user(m: Message):
    lang = await lang_of(m.from_user.id)
    await m.answer(TEXT[lang]["help"], reply_markup=main_menu(lang))

@router.message(Command("cancel"))
async def cancel(m: Message, state: FSMContext):
    await state.clear()
    lang = await lang_of(m.from_user.id)
    await m.answer(TEXT[lang]["cancel"], reply_markup=main_menu(lang))
