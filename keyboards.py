import json
import urllib.parse as _up
from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo
# АДРЕС МИНИ-ПРИЛОЖЕНИЯ (GitHub Pages). После включения Pages проверьте ссылку и при необходимости замените.
WEBAPP_URL="https://kwkalso81-pixel.github.io/kc-esim22/"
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
OPERATORS = [
    ("АЛЬФА", "🅰️"), ("ВТБ", "🟦"), ("Газпром", "🔵"), ("Добросвязь", "🟪"),
    ("Ростелеком", "🟣"), ("Миранда", "🔶"), ("ТМобайл", "🟧"), ("Сбер", "🟩"),
    ("Теле2", "2️⃣"), ("МТС", "🟥"), ("Билайн", "🟨"), ("Мегафон", "💠"),
    ("7Телеком", "7️⃣"), ("Волна", "🌊"), ("ПСБ", "🏦"),
]

# ЦЕНЫ ДЛЯ VIP-КЛИЕНТОВ: меняйте числа в кавычках — они появятся на кнопках
VIP_PRICES = {
    "АЛЬФА": "75 $", "ВТБ": "60 $", "Газпром": "55 $", "Добросвязь": "40 $",
    "Ростелеком": "35 $", "Миранда": "40 $", "ТМобайл": "40 $", "Сбер": "50 $",
    "Теле2": "40 $", "МТС": "30 $", "Билайн": "30 $", "Мегафон": "30 $",
    "7Телеком": "30 $", "Волна": "45 $", "ПСБ": "35 $",
}

def webapp_url(params):
    # URL мини-приложения с параметрами: кто VIP, кто админ, закрытые операторы и VIP-цены
    return WEBAPP_URL + "?d=" + _up.quote(json.dumps(params, ensure_ascii=False))

def ops_status():
    try:
        with open("data/operator_status.json") as f: return json.load(f)
    except Exception: return {}

def operators_kb():
    st = ops_status()
    rows = []
    for i, (name, icon) in enumerate(OPERATORS):
        ok = st.get(name, True)
        mark = "🟢" if ok else "🔴"
        cb = f"operator:{name}" if ok else f"closed:{name}"
        if i // 2 >= len(rows): rows.append([])
        rows[i // 2].append(InlineKeyboardButton(text=f"{mark} {icon} {name}", callback_data=cb))
    rows.append([InlineKeyboardButton(text="↩️ Назад", callback_data="home")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def operators_kb_vip():
    st = ops_status_vip()
    rows = []
    for i, (name, icon) in enumerate(OPERATORS):
        ok = st.get(name, True)
        mark = "🟢" if ok else "🔴"
        cb = f"operator:{name}" if ok else f"closed:{name}"
        price = VIP_PRICES.get(name, "") if ok else ""
        label = f"{mark} {icon} {name} — {price}" if price else f"{mark} {icon} {name}"
        if i // 2 >= len(rows): rows.append([])
        rows[i // 2].append(InlineKeyboardButton(text=label, callback_data=cb))
    rows.append([InlineKeyboardButton(text="↩️ Назад", callback_data="home")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def ops_status_vip():
    try:
        with open("data/vip_operator_status.json") as f: return json.load(f)
    except Exception: return {}

def ops_vip_admin_kb():
    st = ops_status_vip()
    rows = []
    for i, (name, icon) in enumerate(OPERATORS):
        ok = st.get(name, True)
        price = VIP_PRICES.get(name, "")
        lbl = f"🟢 ОТКРЫТ {icon} {name} — {price}" if ok else f"🔴 ЗАКРЫТ {icon} {name} — {price}"
        if i // 2 >= len(rows): rows.append([])
        rows[i // 2].append(InlineKeyboardButton(text=lbl, callback_data=f"viptoggle:{name}"))
    rows.append([InlineKeyboardButton(text="🔄 Обновить", callback_data="adm:vipops")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def ops_admin_kb():
    st = ops_status()
    rows = []
    for i, (name, icon) in enumerate(OPERATORS):
        ok = st.get(name, True)
        lbl = f"🟢 ОТКРЫТ {icon} {name}" if ok else f"🔴 ЗАКРЫТ {icon} {name}"
        if i // 2 >= len(rows): rows.append([])
        rows[i // 2].append(InlineKeyboardButton(text=lbl, callback_data=f"optoggle:{name}"))
    rows.append([InlineKeyboardButton(text="🔄 Обновить", callback_data="adm:ops")])
    return InlineKeyboardMarkup(inline_keyboard=rows)
def language_kb():
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Русский",callback_data="lang:ru"),
        InlineKeyboardButton(text="English",callback_data="lang:en")]])

def admin_menu():
    # Three-column compact dashboard matching the supplied reference.
    items = [
        ("📋 Заявки", "adm:list:all"), ("📊 Статистика", "adm:analytics"), ("👥 Пользователи", "adm:users"),
        ("📣 Рассылки", "adm:broadcast"), ("🛡 Блокировки", "adm:users"), ("⭐ VIP-клиенты", "adm:vip_users"),
        ("🗄 Архив", "adm:archive"), ("📄 Экспорт CSV", "adm:csv"), ("⚙️ Настройки", "adm:settings"), ("✉️ Операторы", "adm:ops"), ("⭐ VIP-кнопки", "adm:vipops"),
        ("📜 Журнал действий", "adm:audit"), ("💾 Резервные копии", "adm:backup"), ("💬 Шаблоны ответов", "adm:templates_manage"),
        ("🔎 Поиск заявок", "adm:search"), ("🕒 Планировщик", "adm:schedule"), ("🟢 Состояние системы", "adm:health"),
        ("🆕 Новые", "adm:list:new"), ("🔄 В работе", "adm:list:active"), ("✅ Выполненные", "adm:list:done"), ("⬅️ Клиентский режим", "adm:client")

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
def reply_menu(lang="ru", url=None):
    t = {"ru": {"create": "✍️ Создать заявку", "orders": "📦 Мои заявки",
               "lang": "🌐 Язык: Русский ▼", "vip": "⭐ VIP статус",
               "support": "💬 Поддержка", "about": "ℹ️ О нас", "service": "📊 О сервисе", "top": "🏆 Топ недели", "app": "📱 Приложение"},
         "en": {"create": "✍️ Create request", "orders": "📦 My requests",
               "lang": "🌐 Language: English ▼", "vip": "⭐ VIP status",
               "support": "💬 Support", "about": "ℹ️ About us", "service": "📊 Service info", "top": "🏆 Weekly top", "app": "📱 App"}}[lang]
    return ReplyKeyboardMarkup(keyboard=[
        [KeyboardButton(text=t["app"], web_app=WebAppInfo(url=url or WEBAPP_URL))],
        [KeyboardButton(text=t["create"]), KeyboardButton(text=t["orders"])],
        [KeyboardButton(text=t["lang"]), KeyboardButton(text=t["vip"])],
        [KeyboardButton(text=t["support"]), KeyboardButton(text=t["about"])],
        [KeyboardButton(text=t["service"])],
        [KeyboardButton(text=t["top"])],
    ], resize_keyboard=True)
ADMIN_ITEMS=[
    ("📋 Заявки","adm:list:all"),("📊 Статистика","adm:analytics"),("👥 Пользователи","adm:users"),
    ("📣 Рассылки","adm:broadcast"),("🛡 Блокировки","adm:users"),("⭐ VIP-клиенты","adm:vip_users"),
    ("🗄 Архив","adm:archive"),("📄 Экспорт CSV","adm:csv"),("⚙️ Настройки","adm:settings"),("✉️ Операторы","adm:ops"),("⭐ VIP-кнопки","adm:vipops"),
    ("📜 Журнал действий","adm:audit"),("💾 Резервные копии","adm:backup"),("💬 Шаблоны ответов","adm:templates_manage"),
    ("🔎 Поиск заявок","adm:search"),("🕒 Планировщик","adm:schedule"),("🟢 Состояние системы","adm:health"),
    ("🆕 Новые","adm:list:new"),("🔄 В работе","adm:list:active"),("✅ Выполненные","adm:list:done"),("⬅️ Клиентский режим","adm:client")
]
def admin_reply_kb():
    rows=[ADMIN_ITEMS[i:i+3] for i in range(0,len(ADMIN_ITEMS),3)]
    return ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text=a) for a,b in r] for r in rows],resize_keyboard=True)