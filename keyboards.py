from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton
def main_menu(lang="ru"):
    labels = {
    "ru": {"create": "✍️ Создать заявку", "orders": "📦 Мои заявки",
           "lang": "🌐 Язык: Русский ▼", "vip": "⭐ VIP статус",
           "support": "💬 Поддержка", "about": "ℹ️ О нас", "service": "📊 О сервисе"},
    "en": {"create": "✍️ Create request", "orders": "📦 My requests",
           "lang": "🌐 Language: English ▼", "vip": "⭐ VIP status",
           "support": "💬 Support", "about": "ℹ️ About us", "service": "📊 Service info"}
}[lang]
    return InlineKeyboardMarkup(inline_keyboard=[
    [InlineKeyboardButton(text=labels["create"], callback_data="menu:create"),
     InlineKeyboardButton(text=labels["orders"], callback_data="menu:orders")],
    [InlineKeyboardButton(text=labels["lang"], callback_data="menu:lang"),
     InlineKeyboardButton(text=labels["vip"], callback_data="menu:vip")],
    [InlineKeyboardButton(text=labels["support"], callback_data="menu:support"),
     InlineKeyboardButton(text=labels["about"], callback_data="menu:about")],
    [InlineKeyboardButton(text=labels["service"], callback_data="menu:service")],
])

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
        [InlineKeyboardButton(text="🟦 Новая",callback_data=f"status:{tid}:new"),
         InlineKeyboardButton(text="🟨 В работе",callback_data=f"status:{tid}:active")],
        [InlineKeyboardButton(text="🟩 Выполнена",callback_data=f"status:{tid}:done"),
         InlineKeyboardButton(text="🟥 Отклонена",callback_data=f"status:{tid}:rejected")],
        [InlineKeyboardButton(text="⚡ Приоритет",callback_data=f"priority:{tid}:Ваш QR код в приоритете"),
         InlineKeyboardButton(text="✉️ Ответить",callback_data=f"reply:{tid}")],        
        [InlineKeyboardButton(text="📝 Заметка",callback_data=f"note:{tid}"),
         InlineKeyboardButton(text="🧾 История",callback_data=f"history:{tid}")],
        [InlineKeyboardButton(text="🗄 Архивировать" if not archived else "↩️ Восстановить",
                              callback_data=f"archive:{tid}:{0 if not archived else 1}"),
         InlineKeyboardButton(text="🔗 Объединить",callback_data=f"merge:{tid}")]
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)
def reply_menu(lang="ru"):
    t = {"ru": {"create": "✍️ Создать заявку", "orders": "📦 Мои заявки",
               "lang": "🌐 Язык: Русский ▼", "vip": "⭐ VIP статус",
               "support": "💬 Поддержка", "about": "ℹ️ О нас", "service": "📊 О сервисе"},
         "en": {"create": "✍️ Create request", "orders": "📦 My requests",
               "lang": "🌐 Language: English ▼", "vip": "⭐ VIP status",
               "support": "💬 Support", "about": "ℹ️ About us", "service": "📊 Service info"}}[lang]
    return ReplyKeyboardMarkup(keyboard=[
        [KeyboardButton(text=t["create"]), KeyboardButton(text=t["orders"])],
        [KeyboardButton(text=t["lang"]), KeyboardButton(text=t["vip"])],
        [KeyboardButton(text=t["support"]), KeyboardButton(text=t["about"])],
        [KeyboardButton(text=t["service"])],
    ], resize_keyboard=True)
