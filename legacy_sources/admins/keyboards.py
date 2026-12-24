from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup, KeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder

ACCENT = "⚡"
def main_menu(lang="ru"):
    labels = {
        "ru": ["➕ Создать заявку", "📂 Мои заявки", "ℹ️ Помощь", "🌐 Язык"],
        "en": ["➕ Create ticket", "📂 My tickets", "ℹ️ Help", "🌐 Language"],
    }
    a, b, c, d = labels.get(lang, labels["ru"])
    return ReplyKeyboardMarkup(keyboard=[
        [KeyboardButton(text=a), KeyboardButton(text=b)],
        [KeyboardButton(text=c), KeyboardButton(text=d)]
    ], resize_keyboard=True)

def language_kb(lang="ru"):
    title = "Выберите язык:" if lang == "ru" else "Choose your language:"
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🇷🇺 Русский", callback_data="language:ru")],
        [InlineKeyboardButton(text="🇬🇧 English", callback_data="language:en")],
    ])


def operators_kb():
    b=InlineKeyboardBuilder()
    for op in ("ВТБ", "Газпром", "Альфа"):
        b.button(text=f"◈ {op}", callback_data=f"operator:{op}")
    b.adjust(1)
    b.button(text="↩️ Назад", callback_data="home")
    return b.as_markup()

def ticket_actions(ticket_id):
    b=InlineKeyboardBuilder()
    b.button(text="🟦 Нова", callback_data=f"status:{ticket_id}:new")
    b.button(text="🟨 В роботі", callback_data=f"status:{ticket_id}:active")
    b.button(text="🟩 Виконана", callback_data=f"status:{ticket_id}:done")
    b.button(text="🟥 Відхилена", callback_data=f"status:{ticket_id}:rejected")
    b.button(text="⚡ Пріоритет", callback_data=f"priority:{ticket_id}")
    b.button(text="✉️ Відповісти", callback_data=f"reply:{ticket_id}")
    b.button(text="📝 Внутрішня нотатка", callback_data=f"note:{ticket_id}")
    b.adjust(2,2,1,1,1)
    return b.as_markup()

def admin_menu():
    b=InlineKeyboardBuilder()
    items=[("📥 Усі заявки","adm:list:all"),("🆕 Нові","adm:list:new"),
           ("🔄 В роботі","adm:list:active"),("✅ Завершені","adm:list:done"),
           ("🔎 Пошук","adm:search"),("📊 Статистика","adm:stats"),
           ("👥 Користувачі","adm:users"),("📣 Розсилка","adm:broadcast"),
           ("📤 CSV експорт","adm:csv"),("🛡 Стан системи","adm:health")]
    for text,data in items: b.button(text=text,callback_data=data)
    b.adjust(2,2,2,2,2)
    return b.as_markup()


def seller_menu():
    """Limited panel for the seller role: tickets and operational statistics only."""
    b=InlineKeyboardBuilder()
    items=[
        ("📥 Усі заявки","adm:list:all"),
        ("🆕 Нові","adm:list:new"),
        ("🔄 В роботі","adm:list:active"),
        ("✅ Завершені","adm:list:done"),
        ("🔎 Пошук заявки","adm:search"),
        ("📊 Статистика","adm:stats"),
    ]
    for text,data in items:
        b.button(text=text,callback_data=data)
    b.adjust(2,2,2)
    return b.as_markup()
