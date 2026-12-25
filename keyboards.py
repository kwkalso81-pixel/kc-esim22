from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton

def main_menu(lang="ru"):
    labels = {
        "ru": ["✍️ Создать заявку", "📦 Мои заявки", "🌐 Язык", "⭐ VIP статус", "💬 Поддержка", "ℹ️ О нас", "📊 О сервисе"],
        "en": ["✍️ Create request", "📦 My requests", "🌐 Language", "⭐ VIP status", "💬 Support", "ℹ️ About us", "📊 Service info"]
    }[lang]
    return ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text=labels[0]),KeyboardButton(text=labels[1])],
        [KeyboardButton(text=labels[2]),KeyboardButton(text=labels[3])],
        [KeyboardButton(text=labels[4]),KeyboardButton(text=labels[5])],
        [KeyboardButton(text=labels[6])]], resize_keyboard=True)

def operators_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="◈ ВТБ",callback_data="operator:ВТБ")],
        [InlineKeyboardButton(text="◈ Газпром",callback_data="operator:Газпром")],
        [InlineKeyboardButton(text="◈ Альфа",callback_data="operator:Альфа")],
         [InlineKeyboardButton(text="◈ Ростелеком",callback_data="operator:Ростелеком")],
        [InlineKeyboardButton(text="↩️ Назад",callback_data="home")]])

def language_kb():
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Русский",callback_data="lang:ru"),
        InlineKeyboardButton(text="English",callback_data="lang:en")]])

def admin_menu():
    # Three-column compact dashboard matching the supplied reference.
    items = [
        ("📋 Заявки", "adm:list:all"), ("📊 Статистика", "adm:analytics"), ("👥 Пользователи", "adm:users"),
        ("📣 Рассылки", "adm:broadcast"), ("🛡 Блокировки", "adm:users"), ("⭐ VIP-клиенты", "adm:vip_users"),
        ("🗄 Архив", "adm:archive"), ("📄 Экспорт CSV", "adm:csv"), ("⚙️ Настройки", "adm:settings"),
        ("📜 Журнал действий", "adm:audit"), ("💾 Резервные копии", "adm:backup"), ("💬 Шаблоны ответов", "adm:templates_manage"),
        ("🔎 Поиск заявок", "adm:search"), ("🕒 Планировщик", "adm:schedule"), ("🟢 Состояние системы", "adm:health"),
        ("🆕 Новые", "adm:list:new"), ("🔄 В работе", "adm:list:active"), ("✅ Выполненные", "adm:list:done"),
    ]
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=a, callback_data=b) for a, b in items[i:i+3]]
        for i in range(0, len(items), 3)
    ])

def ticket_actions(tid, archived=False):
    rows = [
        [InlineKeyboardButton(text="🟦 Новая",callback_data=f"status:{tid}:Новая"),
         InlineKeyboardButton(text="🟨 В работе",callback_data=f"status:{tid}:В работе")],
        [InlineKeyboardButton(text="🟩 Выполнена",callback_data=f"status:{tid}:Выполнена"),
         InlineKeyboardButton(text="🟥 Отклонена",callback_data=f"status:{tid}:Отклонена")],
        [InlineKeyboardButton(text="⚡ Приоритет",callback_data=f"priority:{tid}:Ваш QR код в приоритете")],
         InlineKeyboardButton(text="✉️ Ответить",callback_data=f"reply:{tid}")],
        [InlineKeyboardButton(text="📝 Заметка",callback_data=f"note:{tid}"),
         InlineKeyboardButton(text="🧾 История",callback_data=f"history:{tid}")],
        [InlineKeyboardButton(text="🗄 Архивировать" if not archived else "↩️ Восстановить",
                              callback_data=f"archive:{tid}:{0 if not archived else 1}"),
         InlineKeyboardButton(text="🔗 Объединить",callback_data=f"merge:{tid}")]
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)
