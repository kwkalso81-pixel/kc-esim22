import asyncio, csv, html, io, json, os, random, shutil, sqlite3, tempfile, sqlalchemy
from datetime import datetime, timedelta, timezone
from aiogram import Router, F
from aiogram.filters import Command, CommandStart
from aiogram.fsm.state import StatesGroup, State
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, CallbackQuery, BufferedInputFile, InlineKeyboardMarkup, InlineKeyboardButton, FSInputFile, ReplyKeyboardRemove, MenuButtonWebApp, WebAppInfo
from config import settings
from database import Session, register_user, language_of, engine, init_db
from models import User, Ticket, TicketReply
from keyboards import *
from services import *

router=Router()
def admin(uid): return uid in settings.admins

def esc(x):
    # Экранирование пользовательского текста: бот шлёт сообщения в HTML-режиме,
    # иначе «<» в тексте заявки рвёт разметку и Telegram отклоняет сообщение.
    return html.escape(str(x or ""))
# ── Экономика: кошелёк выплат, серверный баланс монеток, ежедневка, колесо, магазин, топ недели ──
WALLET_FILE="data/payouts.json"
COINS_SRV="data/coins_server.json"
WEEK_FILE="data/coins_week.json"
REFS_FILE="data/refs.json"
REF_BONUS=10.0
SHOP_ITEMS={"payout10":{"title":"Бонус к выплате $10","coins":30000000}}
DAILY_BASE=100; DAILY_STEP=50; DAILY_MAX=500
WHEEL_PRIZES=[(45,50),(30,100),(15,200),(7,500),(2,1000),(1,10000)]
# ── Промокоды и «счастливый час» ──
PROMOS_FILE="data/promos.json"
CLIENT_REMIND_HOURS=2  # через сколько часов после создания заявки клиенту сообщают, что очередь большая
CLIENT_REMIND_FILE="data/client_reminders.json"
HH_START=20; HH_END=22  # окно по МСК: сдаваемые монетки удваиваются
def promos_load(): return _jf(PROMOS_FILE,{})
def promos_save(d): _jsave(PROMOS_FILE,d)
def hh_active():
    msk=datetime.now(timezone(timedelta(hours=3)))
    return HH_START<=msk.hour<HH_END
def promo_redeem(uid,name,code):
    code=(code or "").strip().upper()
    p=promos_load(); e=p.get(code)
    if not e: return False,"🎟 Промокод не найден или уже закончился."
    if int(e.get("uses",0))<=0: return False,"🎟 Промокод больше не действует."
    if str(uid) in (e.get("used_by") or {}): return False,"🎟 Вы уже активировали этот промокод."
    e.setdefault("used_by",{})[str(uid)]=True
    e["uses"]=int(e["uses"])-1; promos_save(p)
    coins_add(uid,name,int(e.get("coins",0)))
    return True,f"🎟 Промокод активирован: +{fmt(e.get('coins',0))} 🪙\n💰 Баланс: {fmt(coins_avail(uid))} 🪙"

def _jf(path,default):
    try:
        with open(path) as f: return json.load(f)
    except Exception: return default
def _jsave(path,d):
    os.makedirs("data",exist_ok=True)
    with open(path,"w") as f: json.dump(d,f,ensure_ascii=False)
def fmt(n): return f"{int(n):,}".replace(","," ")

def wallet_load(): return _jf(WALLET_FILE,{})
def wallet_save(d): _jsave(WALLET_FILE,d)
def payout_add(uid,amount_usd,note,kind="bonus"):
    w=wallet_load(); e=w.setdefault(str(uid),{"pending":[],"paid":[]})
    e["pending"].append({"date":datetime.now().strftime("%d.%m.%Y %H:%M"),"amount":float(amount_usd),"note":note,"kind":kind})
    wallet_save(w)
def payout_paid(uid,amount_usd,note=""):
    w=wallet_load(); e=w.setdefault(str(uid),{"pending":[],"paid":[]})
    rest=float(amount_usd)
    for p in e["pending"]:
        if rest<=0: break
        take=min(float(p.get("amount",0)),rest)
        p["amount"]=round(float(p.get("amount",0))-take,2); rest-=take
    e["pending"]=[p for p in e["pending"] if p.get("amount",0)>0.001]
    e["paid"].append({"date":datetime.now().strftime("%d.%m.%Y %H:%M"),"amount":float(amount_usd),"note":note})
    wallet_save(w)

def week_key():
    d=datetime.now().isocalendar(); return f"{d[0]}-W{d[1]:02d}"
def srv_load(): return _jf(COINS_SRV,{})
def srv_save(d): _jsave(COINS_SRV,d)
def week_load():
    w=_jf(WEEK_FILE,{})
    if w.get("week")!=week_key(): w={"week":week_key(),"entries":{}}
    w.setdefault("entries",{}); return w
def coins_top(n=3):
    w=week_load()
    items=sorted(w["entries"].items(),key=lambda kv:kv[1].get("coins",0),reverse=True)[:n]
    return [{"name":v.get("name","?"),"coins":int(v.get("coins",0))} for _,v in items]
def coins_avail(uid):
    s=srv_load().get(str(uid),{})
    return max(0,int(s.get("total",0))-int(s.get("spent",0)))
def coins_add(uid,name,coins):
    if int(coins)<=0: return
    s=srv_load(); e=s.setdefault(str(uid),{"total":0,"spent":0,"last_daily":"","streak":0,"last_wheel":""})
    e["total"]=int(e.get("total",0))+int(coins); e["name"]=name[:64]
    srv_save(s)
    w=week_load(); en=w["entries"].setdefault(str(uid),{"coins":0,"name":name})
    en["coins"]=int(en.get("coins",0))+int(coins); en["name"]=name[:64]
    _jsave(WEEK_FILE,w)
def _user_name(from_user):
    return ((from_user.first_name or "").strip() or "Игрок")[:64]

def refs_load(): return _jf(REFS_FILE,{})
def refs_save(d): _jsave(REFS_FILE,d)
async def referral_check(bot,uid):
    # Реферальный бонус: приглашённый сдал первую заявку — пригласившему +$10 к выплате.
    r=refs_load(); e=r.get(str(uid))
    if not e or e.get("paid"): return
    e["paid"]=True; refs_save(r)
    ref=int(e.get("ref") or 0)
    payout_add(ref,REF_BONUS,f"Реферальный бонус: игрок {uid} сдал первую заявку",kind="referral")
    try:
        await bot.send_message(ref,f"🎉 Ваш приглашённый игрок сдал первую заявку — вам начислен бонус ${int(REF_BONUS)} к выплате!\n💰 Проверить: /my")
    except Exception: pass

async def _tickets_for(uid):
    async with Session() as s:
        items=(await s.scalars(sqlalchemy.select(Ticket).where(Ticket.user_id==uid,Ticket.is_archived==False).order_by(Ticket.id.desc()).limit(10))).all()
    return [{"id":t.id,"operator":t.operator,"status":t.status} for t in items]

def webapp_params(user_id, vip=False, tickets=None):
    # Данные для мини-приложения: VIP-флаг, админ-флаг, закрытые операторы, VIP-цены,
    # серверный баланс монеток, флаги ежедневки/колеса, топ-3 недели и список заявок.
    closed=[n for n,_ in OPERATORS if not ops_status().get(n,True)]
    vclosed=[n for n,_ in OPERATORS if not ops_status_vip().get(n,True)]
    today=datetime.now().strftime("%Y-%m-%d")
    s=srv_load().get(str(user_id),{})
    return {"vip":1 if vip else 0,"adm":1 if admin(user_id) else 0,
            "closed":closed,"vclosed":vclosed,"prices":VIP_PRICES,
            "coins":coins_avail(user_id),"daily":s.get("last_daily")==today,
            "streak":int(s.get("streak",0)),"wheel":s.get("last_wheel")==today,
            "top3":coins_top(),"tickets":tickets or [],"hh":hh_active(),
            "t":int(datetime.now().timestamp())}
async def app_url_for(user_id):
    vip=False
    async with Session() as s:
        u=await s.get(User,user_id)
        vip=bool(u and u.is_vip)
    return webapp_url(webapp_params(user_id,vip,tickets=await _tickets_for(user_id)))

async def sync_menu_button(bot,user_id):
    # Персональная кнопка меню (слева от поля ввода) с теми же параметрами,
    # что и у кнопки в чате: VIP-флаг, админ-флаг, закрытые операторы, VIP-цены.
    try:
        await bot.set_chat_menu_button(chat_id=user_id,
            menu_button=MenuButtonWebApp(text="📱 Приложение",
                web_app=WebAppInfo(url=webapp_url(webapp_params(user_id, await _is_vip(user_id), tickets=await _tickets_for(user_id))))))
    except Exception:
        pass

async def _is_vip(user_id):
    async with Session() as s:
        u=await s.get(User,user_id)
        return bool(u and u.is_vip)

class Flow(StatesGroup):
    description=State(); photos=State(); search=State(); reply=State(); note=State()
    broadcast=State(); user_action=State(); template_title=State(); template_body=State()
    schedule_body=State(); schedule_time=State(); merge=State(); template_edit_body=State(); review_comment=State(); restore=State(); customer_reply=State()

@router.message(Command("cancel"))
async def cancel(m:Message,state:FSMContext):
    await state.clear()
    lang=await language_of(m.from_user.id)
    await m.answer("Действие отменено.",reply_markup=main_menu(lang))

async def send_ticket(target,t):
    ps=await photos(t.id)
    _mark="⚡⚡ " if t.priority=="urgent" else ("⚡ " if t.priority=="high" else "")
    txt=(f"{_mark}<b>ЗАЯВКА #{t.id}</b>\nКлиент: <code>{t.user_id}</code>\nОператор: <b>{esc(t.operator)}</b>\n"
         f"Статус: {t.status}\nПриоритет: {t.priority}\nСоздана: {t.created_at}\n\n{esc(t.text)}")
    if t.internal_note: txt+=f"\n\n📝 Внутренняя заметка: {esc(t.internal_note)}"
    await target.answer(txt,reply_markup=ticket_actions(t.id,t.is_archived))
    for p in ps: await target.answer_photo(p.file_id)

@router.message(CommandStart())
async def start(m:Message,state:FSMContext):
    await state.clear()
    if await register_user(m.from_user): return await m.answer("⛔ Доступ ограничен.")
    # Реферальная ссылка: /start REF<id> — запоминаем пригласившего.
    try: _parts=(m.text or "").split()
    except Exception: _parts=[]
    if len(_parts)>1 and _parts[1].upper().startswith("REF") and _parts[1][3:].isdigit():
        _rid=int(_parts[1][3:])
        if _rid!=m.from_user.id:
            _r=refs_load()
            if str(m.from_user.id) not in _r:
                _r[str(m.from_user.id)]={"ref":_rid,"paid":False}; refs_save(_r)
    lang=await language_of(m.from_user.id)
    welcome=settings.welcome_text_ru if lang=="ru" else settings.welcome_text_en
    link=settings.start_link.lstrip("@")
    text=f"╔════════════════════╗\n  <b>KЦ / E-SIM CONTROL</b>\n╚════════════════════╝\n\n⚡ {welcome}\n\n⌁ <a href='https://t.me/{link}'>{settings.start_link}</a>"
    if settings.start_image_file_id:
        await m.answer_photo(settings.start_image_file_id,caption=text,reply_markup=reply_menu(lang,url=await app_url_for(m.from_user.id)))
    elif settings.start_image_path and os.path.exists(settings.start_image_path):
        await m.answer_photo(FSInputFile(settings.start_image_path),caption=text,reply_markup=reply_menu(lang,url=await app_url_for(m.from_user.id)))
    else:
        await m.answer(text,reply_markup=reply_menu(lang,url=await app_url_for(m.from_user.id)))
    await sync_menu_button(m.bot,m.from_user.id)

@router.message(F.text.in_({"🌐 Язык","🌐 Language","🌐 Язык: Русский ▼","🌐 Language: English ▼"}))
async def language_menu(m:Message): await m.answer("Выберите язык / Choose language:",reply_markup=language_kb())

@router.callback_query(F.data.startswith("lang:"))
async def language_set(c:CallbackQuery):
    lang=c.data.split(":")[1]
    if lang not in {"ru", "en"}: return await c.answer("Unsupported language", show_alert=True)
    async with Session() as s:
        u=await s.get(User,c.from_user.id)
        if u:u.language=lang;await s.commit()
    await c.message.answer("Язык сохранён." if lang=="ru" else "Language saved.",reply_markup=reply_menu(lang,url=await app_url_for(c.from_user.id)))
    await c.answer()

@router.message(F.text.in_({"➕ Создать заявку","➕ Create ticket","✍️ Создать заявку","✍️ Create request"}))
async def new_ticket(m:Message,state:FSMContext):
    if await register_user(m.from_user):return await m.answer("⛔")
    await state.set_state(Flow.description)
    async with Session() as s:
        u=await s.get(User,m.from_user.id)
    kb=operators_kb_vip() if (u and u.is_vip) else operators_kb()
    await m.answer("Выберите оператора. Затем пришлите фото QR кода — описание можно написать прямо в подписи к фото, и заявка уйдёт сразу. /cancel — отмена.",reply_markup=kb)
@router.callback_query(F.data=="home")
async def home(c:CallbackQuery,state:FSMContext):
    await state.clear(); lang=await language_of(c.from_user.id)
    await c.message.answer("Главное меню",reply_markup=main_menu(lang));await c.answer()
@router.callback_query(F.data.startswith("menu:"))
async def menu_cb(c:CallbackQuery,state:FSMContext):
    action=c.data.split(":",1)[1]
    lang=await language_of(c.from_user.id)
    if action=="create":
        if await register_user(c.from_user): return await c.message.answer("🚫")
        await state.set_state(Flow.description)
        async with Session() as s:
            u=await s.get(User,c.from_user.id)
        kb=operators_kb_vip() if (u and u.is_vip) else operators_kb()
        await c.message.answer("Выберите оператора. Затем пришлите фото QR кода — описание можно написать прямо в подписи к фото, и заявка уйдёт сразу." if lang=="ru" else "Choose an operator. Then send the QR code photo — you can put the description in the photo caption, and the ticket will be sent instantly.",reply_markup=kb)
    elif action=="orders":
        async with Session() as s:
            items=list(await s.scalars(sqlalchemy.select(Ticket).where(Ticket.user_id==c.from_user.id,Ticket.is_archived==False)))
            if not items: return await c.message.answer("Заявок пока нет." if lang=="ru" else "No tickets yet.")
            labels={"new":"🟦 Новая","active":"🟨 В работе","done":"🟩 Выполнена","rejected":"🟥 Отклонена"}
            en={"new":"New","active":"Active","done":"Done","rejected":"Rejected"}
        for t in items:
            rows=[]
            if t.status=="done" and t.rating is None:
                rows.append([InlineKeyboardButton(text=str(x)+"⭐",callback_data=f"rate:{t.id}:{x}") for x in range(1,6)])
            rows.append([InlineKeyboardButton(text="💬 Написать по заявке" if lang=="ru" else "💬 Reply to ticket",callback_data=f"clientreply:{t.id}")])
            kb=InlineKeyboardMarkup(inline_keyboard=rows)
            st=labels.get(t.status,t.status) if lang=="ru" else en.get(t.status,t.status)
            await c.message.answer(f"#{t.id} · {t.operator} · {st}",reply_markup=kb)
    elif action=="lang":
        await c.message.answer("Выберите язык / Choose language:",reply_markup=language_kb())
    elif action=="vip":
        async with Session() as s:
            u=await s.get(User,c.from_user.id)
        if not u: return await c.message.answer("Сначала нажмите /start" if lang=="ru" else "Please press /start first")
        if u.is_vip:
            msg="⭐ Ваш VIP-статус активен. Спасибо, что вы с КС e-SIM!" if lang=="ru" else "⭐ Your VIP status is active. Thank you for being with KC e-SIM!"
        else:
            msg="VIP-статус пока не активен. Напишите в поддержку, чтобы узнать условия." if lang=="ru" else "VIP status is not active yet. Contact support to learn the terms."
        await c.message.answer(msg)
    elif action=="support":
        await c.message.answer("Создайте заявку, выберите оператора, опишите вопрос и добавьте фотографии. /cancel — отмена." if lang=="ru" else "Create a request, choose an operator, describe your question and add photos. /cancel to cancel.")
    elif action=="about":
        text="КС e-SIM — сервис обработки заявок по eSIM. Мы помогаем клиентам и сопровождаем обращения по выбранным направлениям." if lang=="ru" else "KC e-SIM is an eSIM ticket service. We help customers and handle requests across selected directions."
        await c.message.answer(text)
    elif action=="service":
        ops_list=", ".join(n for n,_ in OPERATORS)
        text=f"Операторы: {ops_list}. Поддержка заявок и ответы администратора доступны через меню бота." if lang=="ru" else "Operators: VTB, Gazprom, Alfa and more. Ticket support and admin replies are available via the bot menu."
        await c.message.answer(text)
    await c.answer()
@router.callback_query(F.data.startswith("closed:"))
async def closed_operator(c:CallbackQuery):
    await c.answer("🚫 Этот оператор закрыт", show_alert=True)
@router.callback_query(F.data.startswith("optoggle:"))
async def optoggle_op(c:CallbackQuery):
    if not admin(c.from_user.id): return await c.answer("Нет доступа", show_alert=True)
    name=c.data.split(":",1)[1]
    st=ops_status(); st[name]=not st.get(name,True)
    os.makedirs("data",exist_ok=True)
    with open("data/operator_status.json","w") as f: json.dump(st,f)
    await sync_menu_button(c.bot,c.from_user.id)
    await c.message.edit_text("🛠 Управление операторами:\nНажмите на оператора, чтобы переключить.",reply_markup=ops_admin_kb())
    await c.answer(("🟢 "+name+" открыт") if st[name] else ("🔴 "+name+" закрыт"))
@router.callback_query(F.data.startswith("viptoggle:"))
async def viptoggle_op(c:CallbackQuery):
    if not admin(c.from_user.id): return await c.answer("Нет доступа", show_alert=True)
    name=c.data.split(":",1)[1]
    st=ops_status_vip(); st[name]=not st.get(name,True)
    os.makedirs("data",exist_ok=True)
    with open("data/vip_operator_status.json","w") as f: json.dump(st,f)
    txt="⭐ Управление VIP-кнопками:\nНажмите на оператора, чтобы переключить."
    kb=ops_vip_admin_kb()
    try:
        await c.message.edit_text(txt,reply_markup=kb)
    except Exception:
        try:
            await c.message.answer(txt,reply_markup=kb)
        except Exception: pass
    await sync_menu_button(c.bot,c.from_user.id)
    await c.answer(("🟢 "+name+" открыт для VIP") if st[name] else ("🔴 "+name+" закрыт для VIP"))
@router.callback_query(F.data.startswith("operator:"))
async def operator(c:CallbackQuery,state:FSMContext):
    op=c.data.split(":",1)[1]
    if op not in {name for name, icon in OPERATORS}: return await c.answer("Недопустимый оператор", show_alert=True)
    await state.update_data(operator=op,photos=[],ticket_id=None)
    await state.set_state(Flow.description)
    await c.message.answer(f"Оператор: {op}\nПришлите фото QR кода — описание можно добавить в подписи к фото, и заявка уйдёт сразу.")
    await c.answer()

@router.message(Flow.description,F.text)
async def description(m:Message,state:FSMContext):
    d=await state.get_data()
    if not d.get("operator"): return await m.answer("Сначала выберите оператора кнопкой «Создать заявку».")
    await state.update_data(description=m.text,ticket_id=None)
    await state.set_state(Flow.photos)
    await m.answer("✍️ Описание сохранено. Теперь пришлите фото QR кода — заявка отправится сразу.")
@router.message(Flow.description,F.photo)
async def photo_first(m:Message,state:FSMContext):
    d=await state.get_data()
    if not d.get("operator"): return await m.answer("Сначала выберите оператора кнопкой «Создать заявку».")
    cap=(m.caption or "").strip()
    stored=(d.get("description") or "").strip()
    if cap:
        # Фото с описанием в подписи — заявка отправляется сразу, без лишних шагов.
        body=(stored+"\n"+cap) if stored else cap
        vip=await _is_vip(m.from_user.id)
        tid=await create_ticket(m.from_user.id,d["operator"],body,[m.photo[-1].file_id],priority="high" if vip else "normal")
        for uid in settings.admins:
            try: await m.bot.send_message(uid,f"🆕 Новая заявка #{tid}{' ⚡VIP' if vip else ''}\nОператор: {d['operator']}\nКлиент: {m.from_user.id}")
            except Exception: pass
        lang=await language_of(m.from_user.id)
        await state.set_state(Flow.photos)
        await state.update_data(ticket_id=tid)
        await referral_check(m.bot,m.from_user.id)
        await m.answer(f"✅ Заявка #{tid} создана. Ещё фото — добавится к ней."+("\n⚡ VIP-приоритет: обработаем в первую очередь." if vip else ""),reply_markup=reply_menu(lang,url=await app_url_for(m.from_user.id)))
    else:
        await state.update_data(photos=[m.photo[-1].file_id])
        await state.set_state(Flow.photos)
        await m.answer("📎 Фото получено. Напишите описание заявки текстом — и заявка уйдёт сразу.")

@router.message(Flow.photos,F.photo)
async def photo(m:Message,state:FSMContext):
    d=await state.get_data()
    tid=d.get("ticket_id")
    if tid is None:
        if not d.get("operator"): return await m.answer("Сначала выберите оператора кнопкой «Создать заявку».")
        stored=(d.get("description") or "").strip()
        cap=(m.caption or "").strip()
        if cap and stored: body=stored+"\n"+cap
        elif cap: body=cap
        else: body=stored
        if not body:
            ph=list(d.get("photos") or [])
            if len(ph)>=settings.max_photos:
                return await m.answer(f"Максимум {settings.max_photos} фото. Напишите описание заявки текстом — и заявка уйдёт сразу.")
            ph.append(m.photo[-1].file_id)
            await state.update_data(photos=ph)
            return await m.answer("📎 Фото получено. Напишите описание заявки текстом — и заявка уйдёт сразу.")
        vip=await _is_vip(m.from_user.id)
        tid=await create_ticket(m.from_user.id,d["operator"],body,list(d.get("photos") or [])+[m.photo[-1].file_id],priority="high" if vip else "normal")
        for uid in settings.admins:
            try: await m.bot.send_message(uid,f"🆕 Новая заявка #{tid}{' ⚡VIP' if vip else ''}\nОператор: {d['operator']}\nКлиент: {m.from_user.id}")
            except Exception: pass
        lang=await language_of(m.from_user.id)
        await state.update_data(ticket_id=tid)
        await referral_check(m.bot,m.from_user.id)
        await m.answer(f"✅ Заявка #{tid} создана. Ещё фото — добавится к ней."+("\n⚡ VIP-приоритет: обработаем в первую очередь." if vip else ""),reply_markup=reply_menu(lang,url=await app_url_for(m.from_user.id)))
    elif len(await photos(tid))>=settings.max_photos:
        return await m.answer(f"К заявке #{tid} уже приложено {settings.max_photos} фото — максимум. Создайте новую заявку, если нужно ещё.")
    else:
        await add_photo(tid,m.photo[-1].file_id)
        await m.answer(f"📎 Фото добавлено к заявке #{tid}.")
@router.message(Flow.photos,F.text)
async def text_after_photo(m:Message,state:FSMContext):
    d=await state.get_data()
    tid=d.get("ticket_id")
    if tid:
        # Заявка уже создана (например, из мини-приложения) — текст идёт как сообщение к ней, а не как дубль заявки.
        await save_reply(tid,m.from_user.id,m.text,None)
        for uid in settings.admins:
            try: await m.bot.send_message(uid,f"💬 Клиент дописал к заявке #{tid}:\n{esc(m.text)}")
            except Exception: pass
        await state.clear()
        return await m.answer(f"💬 Текст добавлен к заявке #{tid}.")
    if not d.get("operator"): return await m.answer("Сначала выберите оператора кнопкой «Создать заявку».")
    if not (d.get("photos") or []):
        await state.update_data(description=m.text,ticket_id=None)
        return await m.answer("✍️ Описание сохранено. Пришлите фото QR кода — заявка отправится сразу.")
    vip=await _is_vip(m.from_user.id)
    tid=await create_ticket(m.from_user.id,d["operator"],m.text,list(d.get("photos") or []),priority="high" if vip else "normal")
    for uid in settings.admins:
        try: await m.bot.send_message(uid,f"🆕 Новая заявка #{tid}{' ⚡VIP' if vip else ''}\nОператор: {d.get('operator','')}\nКлиент: {m.from_user.id}")
        except Exception: pass
    lang=await language_of(m.from_user.id)
    await state.update_data(ticket_id=tid)
    await referral_check(m.bot,m.from_user.id)
    await m.answer(f"✅ Заявка #{tid} создана. Ещё фото — добавится к ней."+("\n⚡ VIP-приоритет: обработаем в первую очередь." if vip else ""),reply_markup=reply_menu(lang,url=await app_url_for(m.from_user.id)))
@router.message(F.web_app_data)
async def webapp_ticket(m:Message,state:FSMContext):
    try: d=json.loads(m.web_app_data.data)
    except Exception: return await m.answer("Не удалось прочитать данные из приложения.")
    if d.get("type")=="admintoggle":
        return await webapp_admintoggle(m,d)
    if d.get("type")=="submitcoins":
        return await webapp_submitcoins(m,d)
    if d.get("type")=="daily":
        return await webapp_daily(m,d)
    if d.get("type")=="wheel":
        return await webapp_wheel(m,d)
    if d.get("type")=="shopbuy":
        return await webapp_shopbuy(m,d)
    if d.get("type")=="promo":
        return await webapp_promo(m,d)
    if d.get("type")!="ticket": return await m.answer("Неизвестное действие из приложения.")
    op=str(d.get("operator") or "").strip()
    desc=str(d.get("description") or "").strip()
    tariff=str(d.get("tariff") or "").strip()
    phone=str(d.get("phone") or "").strip()
    if op not in {name for name, icon in OPERATORS}: return await m.answer("Неизвестный оператор, попробуйте ещё раз.")
    if not desc: return await m.answer("В приложении не заполнено описание заявки.")
    parts=[f"📱 Оператор: {esc(op)}"]
    if phone: parts.append(f"📞 Номер телефона: {esc(phone)}")
    if tariff: parts.append(f"💰 Стоимость тарифа: {esc(tariff)}")
    parts.append(f"📝 Описание: {esc(desc)}")
    vip=await _is_vip(m.from_user.id)
    tid=await create_ticket(m.from_user.id,op,"\n".join(parts),[],priority="high" if vip else "normal")
    for uid in settings.admins:
        try: await m.bot.send_message(uid,f"🆕 Новая заявка #{tid} (из мини-приложения){' ⚡VIP' if vip else ''}\nОператор: {op}\nКлиент: {m.from_user.id}")
        except Exception: pass
    lang=await language_of(m.from_user.id)
    await state.set_state(Flow.photos)
    await state.update_data(ticket_id=tid,operator=op)
    prio_note="\n⚡ VIP-приоритет: обработаем в первую очередь." if vip and lang=="ru" else ("\n⚡ VIP priority: we will handle it first." if vip else "")
    if lang=="ru":
        txt=f"✅ Заявка #{tid} создана через приложение.{prio_note}\nТеперь пришлите фото QR кода в чат — оно прикрепится к заявке."
    else:
        txt=f"✅ Ticket #{tid} created via the app.{prio_note}\nNow send the QR code photo in the chat — it will be attached."
    await m.answer(txt,reply_markup=reply_menu(lang,url=await app_url_for(m.from_user.id)))
    await referral_check(m.bot,m.from_user.id)
    await sync_menu_button(m.bot,m.from_user.id)
async def webapp_admintoggle(m:Message,d:dict):
    if not admin(m.from_user.id): return await m.answer("⛔ Нет доступа.")
    set_name=d.get("set")
    changes=d.get("changes")
    ops=d.get("ops")
    if set_name=="ops": path="data/operator_status.json"; label="Обычные операторы"; cur=ops_status()
    elif set_name=="vops": path="data/vip_operator_status.json"; label="VIP-операторы"; cur=ops_status_vip()
    else: return await m.answer("Неизвестный набор операторов.")
    names={n for n,_ in OPERATORS}
    if isinstance(changes,dict):
        # Точечное применение: меняем только те операторы, которые админ переключил в приложении.
        # Полный срез из приложения мог быть устаревшим (кнопка меню обновляется с задержкой),
        # поэтому нетронутым операторам оставляем актуальное состояние сервера.
        st=dict(cur)
        for k,v in changes.items():
            if k in names: st[k]=bool(v)
        for n in names: st.setdefault(n,True)
    elif isinstance(ops,dict):
        st={n:bool(ops.get(n,True)) for n in names}
    else: return await m.answer("Некорректные данные из приложения.")
    os.makedirs("data",exist_ok=True)
    with open(path,"w") as f: json.dump(st,f)
    await sync_menu_button(m.bot,m.from_user.id)
    closed=[n for n in names if not st[n]]
    lang=await language_of(m.from_user.id)
    txt=f"✅ {label}: обновлено из приложения." if lang=="ru" else f"✅ {label}: updated via the app."
    txt+="\n🔴 Закрытые: "+(", ".join(closed) if closed else ("нет" if lang=="ru" else "none"))
    await m.answer(txt,reply_markup=reply_menu(lang,url=await app_url_for(m.from_user.id)))
async def webapp_submitcoins(m:Message,d:dict):
    # Игрок «сдаёт» монетки из мини-приложения: переводим накопленное локально
    # на серверный баланс и показываем топ недели.
    try: sent=int(d.get("coins") or 0)
    except Exception: sent=0
    if sent<0: sent=0
    mult=2 if (sent>0 and hh_active()) else 1
    if sent>0: coins_add(m.from_user.id,_user_name(m.from_user),sent*mult)
    w=week_load()
    rk=sorted(w["entries"].items(),key=lambda kv:kv[1].get("coins",0),reverse=True)
    medals={1:"🥇",2:"🥈",3:"🥉"}
    lines=[]; place=None
    for i,(k,v) in enumerate(rk,1):
        if k==str(m.from_user.id): place=i
        if i<=3:
            who=esc(v.get("name","?"))+(" (вы)" if k==str(m.from_user.id) else "")
            lines.append(f'{medals.get(i,"")} {who} — {int(v.get("coins",0))} 🪙')
    avail=coins_avail(m.from_user.id)
    lang=await language_of(m.from_user.id)
    hh=("\n⚡ Счастливый час — монетки удвоены ×2!" if lang=="ru" else "\n⚡ Happy hour — coins doubled ×2!") if mult==2 else ""
    head=(f"🪙 Монетки переведены на сервер: +{fmt(sent*mult)} 🪙{hh}\n💰 Баланс: {fmt(avail)} 🪙\n\n🏆 Топ-3 недели:\n" if lang=="ru" else f"🪙 Coins transferred: +{fmt(sent*mult)} 🪙{hh}\n💰 Balance: {fmt(avail)} 🪙\n\n🏆 Top-3 of the week:\n")
    txt=head+("\n".join(lines) if lines else ("Пока пусто — вы первый!" if lang=="ru" else "Empty — you are the first!"))
    if place and place>3:
        txt+=f"\n\nВаше место за неделю: {place}. Играйте дальше и сдавайте монетки снова!" if lang=="ru" else f"\n\nYour place this week: {place}."
    await m.answer(txt,reply_markup=reply_menu(lang,url=await app_url_for(m.from_user.id)))
    await sync_menu_button(m.bot,m.from_user.id)
async def webapp_promo(m:Message,d:dict):
    # Активация промокода из мини-приложения.
    code=str(d.get("code") or "")
    ok,txt=promo_redeem(m.from_user.id,_user_name(m.from_user),code)
    if ok: await audit(m.from_user.id,"promo_redeem",code.strip().upper())
    lang=await language_of(m.from_user.id)
    await m.answer(txt,reply_markup=reply_menu(lang,url=await app_url_for(m.from_user.id)))
    await sync_menu_button(m.bot,m.from_user.id)
async def webapp_daily(m:Message,d:dict):
    s=srv_load(); e=s.setdefault(str(m.from_user.id),{"total":0,"spent":0,"last_daily":"","streak":0,"last_wheel":""})
    today=datetime.now().strftime("%Y-%m-%d")
    yesterday=(datetime.now()-timedelta(days=1)).strftime("%Y-%m-%d")
    lang=await language_of(m.from_user.id)
    if e.get("last_daily")==today:
        txt=(f"🎁 Ежедневный бонус уже получен сегодня (серия: {int(e.get('streak',0))} 🔥).\nЗавтра бонус будет больше — не теряйте серию!" if lang=="ru"
             else "🎁 Daily bonus already claimed today. Come back tomorrow!")
    else:
        streak=int(e.get("streak",0))+1 if e.get("last_daily")==yesterday else 1
        e["streak"]=streak; e["last_daily"]=today
        amount=min(DAILY_MAX,DAILY_BASE+(streak-1)*DAILY_STEP)
        srv_save(s)
        coins_add(m.from_user.id,_user_name(m.from_user),amount)
        txt=(f"🎁 Ежедневный бонус: +{fmt(amount)} 🪙\n🔥 Серия дней: {streak}. Каждый день подряд бонус растёт до {fmt(DAILY_MAX)} 🪙." if lang=="ru"
             else f"🎁 Daily bonus: +{fmt(amount)} 🪙 (streak: {streak})")
    await m.answer(txt,reply_markup=reply_menu(lang,url=await app_url_for(m.from_user.id)))
    await sync_menu_button(m.bot,m.from_user.id)
async def webapp_wheel(m:Message,d:dict):
    s=srv_load(); e=s.setdefault(str(m.from_user.id),{"total":0,"spent":0,"last_daily":"","streak":0,"last_wheel":""})
    today=datetime.now().strftime("%Y-%m-%d")
    lang=await language_of(m.from_user.id)
    if e.get("last_wheel")==today:
        txt="🎡 Сегодняшняя прокрутка уже использована. Возвращайтесь завтра!" if lang=="ru" else "🎡 Wheel already used today. Come back tomorrow!"
    else:
        e["last_wheel"]=today
        bag=[]
        for _wgt,amt in WHEEL_PRIZES: bag+=[amt]*_wgt
        amount=int(random.choice(bag))
        srv_save(s)
        coins_add(m.from_user.id,_user_name(m.from_user),amount)
        txt=(f"🎡 Колесо фортуны: +{fmt(amount)} 🪙!\nВозвращайтесь завтра — прокрутка бесплатная." if lang=="ru"
             else f"🎡 Wheel of fortune: +{fmt(amount)} 🪙!")
    await m.answer(txt,reply_markup=reply_menu(lang,url=await app_url_for(m.from_user.id)))
    await sync_menu_button(m.bot,m.from_user.id)
async def webapp_shopbuy(m:Message,d:dict):
    item=SHOP_ITEMS.get(str(d.get("item") or ""))
    if not item: return await m.answer("Такого товара нет.")
    lang=await language_of(m.from_user.id)
    avail=coins_avail(m.from_user.id); need=int(item["coins"])
    if avail<need:
        txt=(f"🛒 «{item['title']}» стоит {fmt(need)} 🪙.\nВаш баланс: {fmt(avail)} 🪙 — не хватает {fmt(need-avail)} 🪙.\nПродолжайте играть и сдавать монетки!" if lang=="ru"
             else f"🛒 Not enough coins: need {fmt(need)}, you have {fmt(avail)}.")
        return await m.answer(txt)
    s=srv_load(); e=s.setdefault(str(m.from_user.id),{"total":0,"spent":0,"last_daily":"","streak":0,"last_wheel":""})
    e["spent"]=int(e.get("spent",0))+need; srv_save(s)
    payout_add(m.from_user.id,10.0,f"Обмен {fmt(need)} монеток на {item['title']}",kind="shop")
    for uid in settings.admins:
        try: await m.bot.send_message(uid,f"🛒 Обмен монеток: {esc(_user_name(m.from_user))} ({m.from_user.id}) обменял {fmt(need)} 🪙 на «{item['title']}». Начислите бонус при следующей выплате.")
        except Exception: pass
    txt=(f"🎉 Обмен выполнен! «{item['title']}» добавлен к выплате.\n💰 Остаток: {fmt(avail-need)} 🪙\nАдминистрация уведомлена — бонус получите при следующей выплате." if lang=="ru"
         else f"🎉 Exchange done! «{item['title']}» added to your payout.")
    await m.answer(txt,reply_markup=reply_menu(lang,url=await app_url_for(m.from_user.id)))
    await sync_menu_button(m.bot,m.from_user.id)
@router.message(Command("my"))
async def my_wallet(m:Message):
    w=wallet_load().get(str(m.from_user.id)) or {"pending":[],"paid":[]}
    pend=w.get("pending",[]); paid=w.get("paid",[])
    sp=sum(float(p.get("amount",0)) for p in pend); totp=sum(float(p.get("amount",0)) for p in paid)
    lang=await language_of(m.from_user.id)
    lines=["💰 <b>Мой кошелёк</b>",""]
    lines.append("⏳ К выплате: $"+f"{sp:.2f}".rstrip("0").rstrip("."))
    for p in pend: lines.append(f"  • {esc(p.get('note',''))} — ${p.get('amount',0):g} ({p.get('date','')})")
    if not pend: lines.append("  • пока ничего. Играйте в приложении — 30 000 000 монеток = $10 к выплате!")
    lines.append("")
    lines.append("✅ Выплачено всего: $"+f"{totp:.2f}".rstrip("0").rstrip("."))
    for p in paid[-5:]: lines.append(f"  • {p.get('date','')} — ${p.get('amount',0):g} {esc(p.get('note',''))}")
    link=f"https://t.me/{settings.start_link.lstrip('@')}?start=REF{m.from_user.id}"
    kb=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="👥 Пригласить друга (бонус $10)",url=link)]])
    await m.answer("\n".join(lines),reply_markup=kb)
@router.message(Command("pay"))
async def pay_cmd(m:Message):
    if not admin(m.from_user.id): return await m.answer("⛔ Нет доступа.")
    parts=(m.text or "").split(maxsplit=3)
    if len(parts)<3:
        return await m.answer("Формат: /pay <ID> <сумма_долл> [комментарий]\nНапример: /pay 7782128805 10 бонус за заявку\nСумма снимается с «к выплате» пользователя.")
    try:
        uid=int(parts[1]); amount=float(parts[2].replace(",","."))
    except ValueError: return await m.answer("Некорректный ID или сумма.")
    note=parts[3] if len(parts)>3 else "Выплата администрацией"
    payout_paid(uid,amount,note)
    try: await m.bot.send_message(uid,f"💵 Вам выплачено ${amount:g}!\n💰 История: /my")
    except Exception: pass
    await m.answer(f"✅ Выплата ${amount:g} пользователю {uid} записана.")
# ── Промокоды: клиент активирует, админ создаёт ──
@router.message(Command("promo"))
async def promo_cmd(m:Message):
    parts=(m.text or "").split()
    if len(parts)!=2:
        if admin(m.from_user.id):
            return await m.answer("🎟 Промокоды.\nКлиент: /promo КОД — активировать.\nАдмин: /promonew КОД монетки [активаций] · /promolist · /promodel КОД")
        return await m.answer("Формат: /promo КОД — активировать промокод.")
    ok,txt=promo_redeem(m.from_user.id,_user_name(m.from_user),parts[1])
    if ok: await audit(m.from_user.id,"promo_redeem",parts[1].upper())
    await m.answer(txt)
@router.message(Command("promonew"))
async def promonew_cmd(m:Message):
    if not admin(m.from_user.id): return await m.answer("⛔ Нет доступа.")
    parts=(m.text or "").split()
    if len(parts)<3: return await m.answer("Формат: /promonew КОД монетки [активаций]\nНапример: /promonew WINTER500 500 10\nБез указания числа активаций — 3.")
    code=parts[1].upper()
    if not 3<=len(code)<=24: return await m.answer("Код промокода: 3–24 символа.")
    try: coins=int(parts[2]); uses=int(parts[3]) if len(parts)>3 else 3
    except ValueError: return await m.answer("Монетки и активации — целые числа.")
    if coins<=0 or not 1<=uses<=1000: return await m.answer("Монетки — больше нуля, активации — от 1 до 1000.")
    p=promos_load(); p[code]={"coins":coins,"uses":uses,"total":uses,"used_by":{}}; promos_save(p)
    await audit(m.from_user.id,"promo_new",f"{code} {coins}x{uses}")
    await m.answer(f"🎟 Промокод <code>{esc(code)}</code> создан: {fmt(coins)} 🪙, активаций: {uses}.\nКлиенты активируют командой /promo {esc(code)} или в приложении.")
@router.message(Command("promolist"))
async def promolist_cmd(m:Message):
    if not admin(m.from_user.id): return await m.answer("⛔ Нет доступа.")
    p=promos_load()
    if not p: return await m.answer("Промокодов пока нет. Создать: /promonew КОД монетки [активаций]")
    lines=[f"<code>{esc(k)}</code> — {fmt(v.get('coins',0))} 🪙 · осталось {int(v.get('uses',0))} из {int(v.get('total',v.get('uses',0)))} активаций" for k,v in p.items()]
    await m.answer("🎟 Промокоды:\n"+"\n".join(lines))
@router.message(Command("promodel"))
async def promodel_cmd(m:Message):
    if not admin(m.from_user.id): return await m.answer("⛔ Нет доступа.")
    parts=(m.text or "").split()
    if len(parts)!=2: return await m.answer("Формат: /promodel КОД")
    p=promos_load()
    if p.pop(parts[1].upper(),None) is None: return await m.answer("Такого промокода нет.")
    promos_save(p); await audit(m.from_user.id,"promo_del",parts[1].upper())
    await m.answer("Промокод удалён.")
@router.message(F.text.in_({"🏆 Топ недели","🏆 Weekly top"}))
async def weekly_top(m:Message):
    # Топ недели прямо в чате, без мини-приложения.
    w=week_load()
    rk=sorted(w["entries"].items(),key=lambda kv:kv[1].get("coins",0),reverse=True)
    medals={1:"🥇",2:"🥈",3:"🥉"}
    lines=[];place=None
    for i,(k,v) in enumerate(rk,1):
        if k==str(m.from_user.id): place=i
        if i<=10: lines.append(f"{medals.get(i,'🔹')} {esc(v.get('name','?'))} — {fmt(int(v.get('coins',0)))} 🪙")
    lang=await language_of(m.from_user.id)
    if lang=="ru":
        txt=("🏆 Топ недели пока пуст. Играйте в приложении 🎮 и сдавайте монетки — станьте первым!"
             if not lines else "🏆 Топ-10 недели:\n"+"\n".join(lines))
        if place: txt+=f"\n\nВаше место за неделю: {place}."
        txt+="\n\nТоп сбрасывается каждое воскресенье. Монетки копятся во вкладке 🎮 Игра."
    else:
        txt=("🏆 Weekly top is empty. Play in the app 🎮 and submit your coins!"
             if not lines else "🏆 Top-10 of the week:\n"+"\n".join(lines))
        if place: txt+=f"\n\nYour place this week: {place}."
        txt+="\n\nThe top resets every Sunday. Coins are earned in the 🎮 Game tab."
    await m.answer(txt)
@router.message(F.text.in_({"📂 Мои заявки","📂 My tickets","📦 Мои заявки","📦 My requests"}))
async def my_tickets(m:Message):
    async with Session() as s:
        items=list((await s.scalars(sqlalchemy.select(Ticket).where(Ticket.user_id==m.from_user.id,Ticket.is_archived==False).order_by(Ticket.id.desc()).limit(30))).all())
    if not items:return await m.answer("Заявок пока нет.")
    labels={"new":"🟦 Новая","active":"🟨 В работе","done":"🟩 Выполнена","rejected":"🟥 Отклонена"}
    for t in items:
        kb=None
        rows=[]
        if t.status=="done" and t.rating is None:
            rows.append([InlineKeyboardButton(text=str(x)+"⭐",callback_data=f"rate:{t.id}:{x}") for x in range(1,6)])
        rows.append([InlineKeyboardButton(text="💬 Написать по заявке",callback_data=f"clientreply:{t.id}")])
        kb=InlineKeyboardMarkup(inline_keyboard=rows)
        await m.answer(f"#{t.id} · {t.operator} · {labels.get(t.status,t.status)}",reply_markup=kb)

@router.callback_query(F.data.startswith("rate:"))
async def rate(c:CallbackQuery,state:FSMContext):
    _,tid,score=c.data.split(":")
    if not score.isdigit() or not 1 <= int(score) <= 5: return await c.answer("Недопустимая оценка", show_alert=True)
    t=await ticket(int(tid))
    if not t or t.user_id!=c.from_user.id or t.status!="done" or t.rating is not None:return await c.answer("Недоступно",show_alert=True)
    await add_rating(int(tid),int(score))
    await state.update_data(review_ticket_id=int(tid))
    await state.set_state(Flow.review_comment)
    await c.message.answer("Спасибо за оценку! Можете оставить комментарий или отправить /skip." if await language_of(c.from_user.id)=="ru" else "Thank you! You may leave a comment or send /skip.")
    await c.answer()

@router.message(Flow.review_comment)
async def review_comment_save(m:Message,state:FSMContext):
    d=await state.get_data(); comment=(m.text or "").strip()
    if comment!="/skip" and comment:
        await set_rating_comment(d["review_ticket_id"],m.from_user.id,comment)
    await state.clear()
    await m.answer("Спасибо за отзыв!" if await language_of(m.from_user.id)=="ru" else "Thank you for your feedback!")

@router.message(F.text.in_({"⭐ VIP статус","⭐ VIP status"}))
async def vip_status(m:Message):
    async with Session() as s:
        u=await s.get(User,m.from_user.id)
    if not u:
        return await m.answer("Сначала нажмите /start")
    if u.is_vip:
        msg="⭐ Ваш VIP-статус активен. Спасибо, что вы с KC e-SIM!" if u.language=="ru" else "⭐ Your VIP status is active. Thank you for choosing KC e-SIM!"
    else:
        msg="VIP-статус пока не активен. Напишите в поддержку, чтобы узнать условия." if u.language=="ru" else "VIP status is not active yet. Contact support to learn more."
    await m.answer(msg)

@router.message(F.text.in_({"ℹ️ О нас","ℹ️ About us"}))
async def about_us(m:Message):
    lang=await language_of(m.from_user.id)
    text="KC e-SIM — сервис обработки заявок по eSIM. Мы помогаем клиентам и сопровождаем обращения по выбранным направлениям." if lang=="ru" else "KC e-SIM is an eSIM request support service. We help customers and manage requests for the supported providers."
    await m.answer(text)

@router.message(F.text.in_({"📊 О сервисе","📊 Service info"}))
async def service_info(m:Message):
    lang=await language_of(m.from_user.id)
    ops_list=", ".join(n for n,_ in OPERATORS)
    text=f"Операторы: {ops_list}. Поддержка заявок и ответы администратора доступны через меню бота." if lang=="ru" else "Supported providers: VTB, Gazprom, Alfa. Request tracking and administrator replies are available in this bot."
    await m.answer(text)

@router.message(F.text.in_({"ℹ️ Помощь","ℹ️ Help","💬 Поддержка","💬 Support"}))
async def help_user(m:Message): await m.answer("Создайте заявку, выберите оператора, опишите вопрос и добавьте фотографии.\n/cancel — отмена.\n/promo КОД — активировать промокод.")

@router.callback_query(F.data.startswith("clientreply:"))
async def client_reply_start(c:CallbackQuery,state:FSMContext):
    tid=int(c.data.split(":",1)[1]); t=await ticket(tid)
    if not t or t.user_id!=c.from_user.id: return await c.answer("Недоступно",show_alert=True)
    await state.update_data(ticket_id=tid); await state.set_state(Flow.customer_reply)
    lang=await language_of(c.from_user.id)
    await c.message.answer(f"Отправьте ответ для заявки #{tid}:" if lang=="ru" else f"Send your reply for ticket #{tid}:")

@router.message(Flow.customer_reply)
async def client_reply_send(m:Message,state:FSMContext):
    d=await state.get_data(); t=await ticket(d.get("ticket_id",0))
    if not t or t.user_id!=m.from_user.id: await state.clear(); return await m.answer("Заявка не найдена.")
    body=m.text or m.caption or "[Фото]"; photo=m.photo[-1].file_id if m.photo else None
    await save_reply(t.id,m.from_user.id,body,photo)
    for aid in settings.admins:
        try:
            if photo: await m.bot.send_photo(aid,photo,caption=f"Клиент ответил в заявке #{t.id}:\n{esc(body)}")
            else: await m.bot.send_message(aid,f"Клиент ответил в заявке #{t.id}:\n{esc(body)}")
        except Exception: pass
    await state.clear(); await m.answer("Сообщение передано администраторам.")

@router.message(Command("admin"))
async def admin_panel(m:Message):
    if not admin(m.from_user.id):return
    await m.answer("🛡 Админ-режим: клиентские кнопки скрыты.",reply_markup=ReplyKeyboardRemove())
    await m.answer("╔════════════════════╗\n<b>KЦ / ADMIN CORE</b>\n╚════════════════════╝\nПолный доступ администратора.",reply_markup=admin_reply_kb())

@router.callback_query(F.data.startswith("adm:"))
async def admin_actions(c:CallbackQuery,state:FSMContext):
    if not admin(c.from_user.id):return await c.answer("Нет доступа",show_alert=True)
    action=c.data.split(":")[1]
    if action=="list":
        status=c.data.split(":")[2]
        for t in await list_tickets(status):await send_ticket(c.message,t)
    elif action=="archive":
        for t in await list_tickets("all",archived=True):await send_ticket(c.message,t)
    elif action=="search":
        await state.set_state(Flow.search);await c.message.answer("Введите ID заявки, Telegram ID или @username:")
    elif action=="vip_users":
        us=await users_by_segment("vip")
        if not us: await c.message.answer("VIP-клиентов пока нет.")
        for u in us[:100]:
            kb=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Карточка",callback_data=f"user:card:{u.id}"),InlineKeyboardButton(text="Снять VIP",callback_data=f"user:vip:{u.id}")]])
            await c.message.answer(f"⭐ {esc(u.full_name or 'Клиент')} · {u.id} · @{esc(u.username or '—')}",reply_markup=kb)
    elif action=="users":
        us=await users()
        for u in us[:50]:
            kb=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Блок/разблок",callback_data=f"user:block:{u.id}"),InlineKeyboardButton(text="VIP",callback_data=f"user:vip:{u.id}"),
            InlineKeyboardButton(text="Карточка",callback_data=f"user:card:{u.id}")]])
            await c.message.answer(f"{u.full_name or 'Клиент'} · {u.id} · @{u.username or '—'} · VIP={u.is_vip} · blocked={u.is_blocked}",reply_markup=kb)
    elif action=="analytics":
        total,day,w,month,ops,status,ratings,admin_rows,avg_response=await analytics()
        user_total,blocked_total,vip_total=await user_ticket_counts()
        txt=f"📊 АНАЛИТИКА\nПользователей: {user_total} · VIP: {vip_total} · Заблокировано: {blocked_total}\nВсего заявок: {total}\nСегодня: {day}\n7 дней: {w}\n30 дней: {month}\nСредняя оценка: {ratings[0] or '—'} ({ratings[1]} оценок)\n\nПо операторам:\n"
        txt+="\n".join(f"{op}: {n}" for op,n in ops)
        txt+="\n\nПо статусам:\n"+"\n".join(f"{st}: {n}" for st,n in status)
        txt+="\n\nОтветы администраторов:\n"+"\n".join(f"{aid}: {n}" for aid,n in admin_rows)
        txt+=f"\nСреднее время первого ответа: {avg_response:.1f} мин." if avg_response is not None else "\nСреднее время первого ответа: недостаточно данных."
        await c.message.answer(txt)
    elif action=="broadcast":
        await state.set_state(Flow.broadcast);await c.message.answer("Отправьте текст или фото с подписью для рассылки. Затем подтвердите /send_broadcast.")
    elif action=="templates":
        ts=await templates()
        txt="💬 Шаблоны быстрых ответов:\n"+("\n".join(f"{x.id}. {esc(x.title)}: {esc(x.body)}" for x in ts) if ts else "Пока нет.")
        await c.message.answer(txt+"\nДобавить: /addtemplate")
    elif action=="templates_manage":
        ts=await templates()
        if not ts: await c.message.answer("Шаблонов пока нет. Добавить: /addtemplate")
        for item in ts:
            kb=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Изменить текст",callback_data=f"template:edit:{item.id}"),InlineKeyboardButton(text="Удалить",callback_data=f"template:delete:{item.id}")]])
            await c.message.answer(f"#{item.id} · {esc(item.title)}\n{esc(item.body)}",reply_markup=kb)
    elif action=="schedule":
        rows=await scheduled_rows()
        if rows:
            await c.message.answer("Запланированные рассылки:\n"+"\n".join(f"#{x.id} · {x.send_at} UTC · {x.audience} · {'отправлена' if x.sent else 'ожидает'}" for x in rows))
        await state.set_state(Flow.schedule_body);await c.message.answer("Отправьте текст/фото рассылки для планирования.")
    elif action=="csv":
        import sqlalchemy
        async with Session() as s: rows=list((await s.scalars(sqlalchemy.select(Ticket).order_by(Ticket.id))).all())
        buf=io.StringIO();w=csv.writer(buf);w.writerow(["id","user_id","operator","status","priority","text","created_at","rating"])
        for t in rows:w.writerow([t.id,t.user_id,t.operator,t.status,t.priority,t.text,t.created_at,t.rating])
        await c.message.answer_document(BufferedInputFile(buf.getvalue().encode("utf-8-sig"),"tickets.csv"))
    elif action=="backup":
        path=await backup_database()
        await c.message.answer_document(BufferedInputFile.from_file(path)) if path else await c.message.answer("Для PostgreSQL настройте внешний backup.")
    elif action=="client":
        lang=await language_of(c.from_user.id)
        await c.message.answer("🔙 Клиентский режим включён.",reply_markup=reply_menu(lang,url=await app_url_for(c.from_user.id)))
        await c.answer()
    elif action=="ops":
        await c.message.answer("🛠 Управление операторами:\nНажмите на оператора, чтобы переключить.",reply_markup=ops_admin_kb())
    elif action=="optoggle":
        name=c.data.split(":",1)[1]
        st=ops_status(); st[name]=not st.get(name,True)
        os.makedirs("data",exist_ok=True)
        with open("data/operator_status.json","w") as f: json.dump(st,f)
        await sync_menu_button(c.bot,c.from_user.id)
        await c.message.edit_text("🛠 Управление операторами:\nНажмите на оператора, чтобы переключить.",reply_markup=ops_admin_kb())
        await c.answer(("🟢 "+name+" открыт") if st[name] else ("🔴 "+name+" закрыт"))
    elif action=="vipops":
        await c.message.answer("⭐ Управление VIP-кнопками:\nНажмите на оператора, чтобы переключить.",reply_markup=ops_vip_admin_kb())
    elif action=="viptoggle":
        name=c.data.split(":",1)[1]
        st=ops_status_vip(); st[name]=not st.get(name,True)
        os.makedirs("data",exist_ok=True)
        with open("data/vip_operator_status.json","w") as f: json.dump(st,f)
        await sync_menu_button(c.bot,c.from_user.id)
        await c.message.edit_text("⭐ Управление VIP-кнопками:\nНажмите на оператора, чтобы переключить.",reply_markup=ops_vip_admin_kb())
        await c.answer(("🟢 "+name+" открыт для VIP") if st[name] else ("🔴 "+name+" закрыт для VIP"))
    elif action=="settings":
        ops_list=", ".join(n for n,_ in OPERATORS)
        await c.message.answer(f"⚙️ Настройки системы\nАдминистраторы: {', '.join(map(str,sorted(settings.admins)))} (SUPERADMIN)\nОператоры: {ops_list}\nЯзыки: ru (по умолчанию), en\nМаксимум фото на заявку: {settings.max_photos}\nНапоминания: каждые {settings.reminder_hours} ч\nДля изменения секретов и параметров используйте переменные окружения .env.")
    elif action=="restore":
        await state.set_state(Flow.restore)
        await c.message.answer("Отправьте файл резервной копии SQLite (.db). Текущая база будет сохранена в backups перед восстановлением.")
    elif action=="health":
        ev=await health_rows()
        await c.message.answer("Система работает. Последние события:\n"+("\n".join(f"{x.level}: {x.message}" for x in ev) if ev else "Ошибок пока нет."))
    elif action=="audit":
        rows=await audit_rows()
        await c.message.answer("Журнал действий:\n"+("\n".join(f"{x.created_at} · {x.admin_id} · {x.action} · {x.details}" for x in rows) if rows else "Пусто."))
    await c.answer()

@router.callback_query(F.data.startswith("template:delete:"))
async def template_delete(c:CallbackQuery):
    if not admin(c.from_user.id): return await c.answer("Нет доступа",show_alert=True)
    tid=int(c.data.rsplit(":",1)[1]); ok=await delete_template(tid)
    await audit(c.from_user.id,"template_delete",str(tid))
    await c.answer("Удалено" if ok else "Не найдено",show_alert=True)

@router.callback_query(F.data.startswith("template:edit:"))
async def template_edit_start(c:CallbackQuery,state:FSMContext):
    if not admin(c.from_user.id): return await c.answer("Нет доступа",show_alert=True)
    tid=int(c.data.rsplit(":",1)[1]); await state.update_data(template_id=tid)
    await state.set_state(Flow.template_edit_body)
    await c.message.answer(f"Отправьте новый текст шаблона #{tid}:")
    await c.answer()

@router.message(Flow.template_edit_body)
async def template_edit_save(m:Message,state:FSMContext):
    if not admin(m.from_user.id): return await state.clear()
    d=await state.get_data(); ok=await update_template(d["template_id"],body=m.text or "")
    await audit(m.from_user.id,"template_edit",str(d["template_id"]))
    await state.clear(); await m.answer("Шаблон обновлён." if ok else "Шаблон не найден.")

@router.message(Flow.search)
async def search_results(m:Message,state:FSMContext):
    if not admin(m.from_user.id): return await state.clear()
    await state.clear()
    for t in await search((m.text or "").strip()):await send_ticket(m,t)

@router.callback_query(F.data.startswith("status:"))
async def status(c:CallbackQuery):
    if not admin(c.from_user.id):return await c.answer("Нет доступа",show_alert=True)
    try: _,tid,st=c.data.split(":"); tid=int(tid)
    except (ValueError, TypeError): return await c.answer("Некорректная команда", show_alert=True)
    if st not in {"new", "active", "done", "rejected"}: return await c.answer("Недопустимый статус", show_alert=True)
    uid=await set_status(tid,st,c.from_user.id)
    if uid:
        try:
           lang=await language_of(uid)
           names={"new": ("QR код, принят на проверку", "New"), "active": ("QR код принят в работу", "Active"), "done": ("Работа по QR коду выполнена", "Done"), "rejected": ("QR не скан", "Rejected"), "cancelled": ("Отменена", "Cancelled")}
           ru_st, en_st = names.get(st, (st, st))
           msg=f"Статус заявки #{tid}: {ru_st}" if lang=="ru" else f"Ticket #{tid} status: {en_st}"
           await c.bot.send_message(uid,msg)
           if st=="done":
               kb=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=f"{i}⭐",callback_data=f"rate:{tid}:{i}") for i in range(1,6)]])
               await c.bot.send_message(uid,"Оцените обслуживание / Rate the service:",reply_markup=kb)        
        except Exception:pass
        await audit(c.from_user.id,"status",f"{tid}:{st}")
    await c.answer("Обновлено" if uid else "Заявка не найдена",show_alert=not bool(uid))
@router.callback_query(F.data.startswith("priority:"))
async def priority(c:CallbackQuery):
    if not admin(c.from_user.id):return await c.answer("Нет доступа",show_alert=True)
    parts=c.data.split(":",2)
    tid=int(parts[1]); note=parts[2] if len(parts)>2 else ""
    p=await set_priority(tid)
    await audit(c.from_user.id,"priority",f"{tid}:{p}")
    if p and note:
        t=await ticket(tid)
        if t:
            try:
                lang=await language_of(t.user_id)
                await c.bot.send_message(t.user_id, f"⚡ Ваш QR код в приоритете (заявка #{tid})." if lang=="ru" else f"⚡ Your QR code is prioritized (ticket #{tid}).")
            except Exception:pass
    await c.answer(("Обновлено: "+str(p)) if p else "Заявка не найдена",show_alert=not bool(p))
@router.callback_query(F.data.startswith("reply:"))
async def reply_start(c:CallbackQuery,state:FSMContext):
    if not admin(c.from_user.id):return await c.answer("Нет доступа",show_alert=True)
    tid=int(c.data.split(":")[1]);await state.update_data(ticket_id=tid);await state.set_state(Flow.reply)
    await c.message.answer(f"Отправьте ответ для заявки #{tid} (текст или фото):");await c.answer()
@router.message(Flow.reply)
async def reply_send(m:Message,state:FSMContext):
    if not admin(m.from_user.id):return
    d=await state.get_data();t=await ticket(d["ticket_id"])
    if not t:await state.clear();return await m.answer("Заявка не найдена.")
    body=m.text or m.caption
    try:
        if m.photo:await m.bot.send_photo(t.user_id,m.photo[-1].file_id,caption=esc(body) or f"Ответ по заявке #{t.id}")
        else:await m.bot.send_message(t.user_id,f"Ответ по заявке #{t.id}:\n\n{esc(body)}")
        await save_reply(t.id,m.from_user.id,body,m.photo[-1].file_id if m.photo else None)
        await audit(m.from_user.id,"reply",str(t.id));await m.answer("Ответ отправлен.")
    except Exception as e:await m.answer(f"Ошибка отправки: {e}")
    await state.clear()

@router.callback_query(F.data.startswith("note:"))
async def note_start(c:CallbackQuery,state:FSMContext):
    if not admin(c.from_user.id):return await c.answer("Нет доступа",show_alert=True)
    tid=int(c.data.split(":")[1]);await state.update_data(ticket_id=tid);await state.set_state(Flow.note);await c.message.answer("Введите внутреннюю заметку:");await c.answer()

@router.message(Flow.note)
async def note_save(m:Message,state:FSMContext):
    if not admin(m.from_user.id): return await state.clear()
    d=await state.get_data();await set_note(d["ticket_id"],m.text or "");await audit(m.from_user.id,"note",str(d["ticket_id"]));await state.clear();await m.answer("Заметка сохранена.")

@router.callback_query(F.data.startswith("history:"))
async def history(c:CallbackQuery):
    if not admin(c.from_user.id):return await c.answer("Нет доступа",show_alert=True)
    tid=int(c.data.split(":")[1]); rs=await replies(tid); hs=await status_history(tid)
    body="История переписки:\n"+("\n".join(f"{r.created_at} · {r.author_id}: {esc(r.body or '[Фото]')}" for r in rs) if rs else "Ответов пока нет.")
    body+="\n\nИстория статусов:\n"+("\n".join(f"{h.created_at}: {h.old_status} → {h.new_status} · admin {h.admin_id}" for h in hs) if hs else "Изменений статуса пока нет.")
    await c.message.answer(body)
    await c.answer()

@router.callback_query(F.data.startswith("archive:"))
async def archive(c:CallbackQuery):
    if not admin(c.from_user.id):return await c.answer("Нет доступа",show_alert=True)
    _,tid,restore=c.data.split(":")
    async with Session() as s:
        t=await s.get(Ticket,int(tid))
        if t:t.is_archived=(restore=="0");await s.commit()
    await audit(c.from_user.id,"archive",f"{tid}:{restore}");await c.answer("Готово")

@router.callback_query(F.data.startswith("merge:"))
async def merge_start(c:CallbackQuery,state:FSMContext):
    if not admin(c.from_user.id):return await c.answer("Нет доступа",show_alert=True)
    tid=int(c.data.split(":")[1]);await state.update_data(source_id=tid);await state.set_state(Flow.merge)
    await c.message.answer(f"Введите номер заявки, в которую объединить #{tid}:");await c.answer()

@router.message(Flow.merge)
async def merge_finish(m:Message,state:FSMContext):
    if not admin(m.from_user.id): return await state.clear()
    d=await state.get_data()
    try:ok=await merge_tickets(d["source_id"],int(m.text))
    except:ok=False
    await audit(m.from_user.id,"merge",f"{d['source_id']}->{m.text}");await state.clear();await m.answer("Объединено." if ok else "Не удалось объединить.")

@router.callback_query(F.data.startswith("user:card:"))
async def user_card(c:CallbackQuery):
    if not admin(c.from_user.id): return await c.answer("Нет доступа",show_alert=True)
    uid=int(c.data.split(":")[2])
    async with Session() as s:
        u=await s.get(User,uid)
        import sqlalchemy
        ts=list((await s.scalars(sqlalchemy.select(Ticket).where(Ticket.user_id==uid).order_by(Ticket.id.desc()).limit(30))).all())
    if not u: return await c.answer("Клиент не найден",show_alert=True)
    body=f"👤 КАРТОЧКА КЛИЕНТА\nID: {uid}\nUsername: @{esc(u.username or '—')}\nИмя: {esc(u.full_name or '—')}\nЯзык: {u.language}\nVIP: {u.is_vip}\nБлокировка: {u.is_blocked}\nДата регистрации: {u.created_at}\nЗаявок: {len(ts)}"
    body+="\n\nПоследние заявки:\n"+"\n".join(f"#{t.id} · {esc(t.operator)} · {t.status}" for t in ts)
    await c.message.answer(body); await c.answer()

@router.callback_query(F.data.startswith("user:"))
async def user_manage(c:CallbackQuery):
    if not admin(c.from_user.id):return await c.answer("Нет доступа",show_alert=True)
    _,act,uid=c.data.split(":");uid=int(uid)
    if act=="block":
        async with Session() as s:
            u=await s.get(User,uid)
            if not u: return await c.answer("Клиент не найден",show_alert=True)
            u.is_blocked=not u.is_blocked;await s.commit();value=u.is_blocked
        await audit(c.from_user.id,"block",f"{uid}:{value}");await c.answer("Заблокирован" if value else "Разблокирован")
    elif act=="vip":
        async with Session() as s:
            u=await s.get(User,uid)
            if not u: return await c.answer("Клиент не найден",show_alert=True)
            u.is_vip=not u.is_vip;await s.commit();value=u.is_vip
        await audit(c.from_user.id,"vip",f"{uid}:{value}");await c.answer("VIP обновлён")
        if u:
            try:
                lang2=await language_of(uid)
                msg=("⭐ Вам выдан VIP-статус! Спасибо, что вы с КС e-SIM." if value else "⭐ VIP-статус снят.") if lang2=="ru" else ("⭐ You have been granted VIP status. Thank you for being with KC e-SIM!" if value else "⭐ VIP status removed.")
                await c.bot.send_message(uid,msg)
            except Exception:pass
            await sync_menu_button(c.bot,uid)

@router.callback_query(F.data.startswith("audience:"))
async def broadcast_audience(c:CallbackQuery,state:FSMContext):
    if not admin(c.from_user.id): return await c.answer("Нет доступа",show_alert=True)
    audience=c.data.split(":",1)[1]
    if audience not in {"all","vip","ru","en"}: return await c.answer("Недопустимая аудитория",show_alert=True)
    await state.update_data(broadcast_audience=audience)
    labels={"all":"Все пользователи","vip":"VIP-клиенты","ru":"Русскоязычные","en":"English"}
    await c.answer(f"Аудитория: {labels[audience]}",show_alert=True)

@router.message(Command("send_broadcast"))
async def broadcast_send(m:Message,state:FSMContext):
    if not admin(m.from_user.id):return
    d=await state.get_data()
    if not d.get("broadcast_body") and not d.get("broadcast_photo"):return await m.answer("Сначала подготовьте рассылку через панель.")
    audience=d.get("broadcast_audience","all")
    from sqlalchemy import select
    async with Session() as s:
        q=select(User).where(User.is_blocked==False)
        if audience=="vip": q=q.where(User.is_vip==True)
        elif audience in {"ru","en"}: q=q.where(User.language==audience)
        us=list((await s.scalars(q)).all())
    ok=0;fail=0
    for u in us:
        try:
            if d.get("broadcast_photo"):await m.bot.send_photo(u.id,d["broadcast_photo"],caption=esc(d.get("broadcast_body")))
            else:await m.bot.send_message(u.id,esc(d["broadcast_body"]))
            ok+=1
        except:fail+=1
        await asyncio.sleep(settings.broadcast_delay)
    await audit(m.from_user.id,"broadcast",f"audience={audience}; sent={ok}; failed={fail}");await state.clear();await m.answer(f"Готово. Отправлено: {ok}, ошибок: {fail}")

@router.message(Flow.broadcast)
async def broadcast_prepare(m:Message,state:FSMContext):
    if not admin(m.from_user.id):return
    await state.update_data(broadcast_body=m.text or m.caption,broadcast_photo=m.photo[-1].file_id if m.photo else None,broadcast_audience="all")
    kb=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Все",callback_data="audience:all"),InlineKeyboardButton(text="VIP",callback_data="audience:vip")],[InlineKeyboardButton(text="Русский",callback_data="audience:ru"),InlineKeyboardButton(text="English",callback_data="audience:en")]])
    await m.answer("Предпросмотр готов. Выберите аудиторию и отправьте /send_broadcast для подтверждения, /cancel для отмены.",reply_markup=kb)

@router.message(Command("addtemplate"))
async def addtemplate_cmd(m:Message,state:FSMContext):
    if not admin(m.from_user.id):return
    await state.set_state(Flow.template_title);await m.answer("Введите название шаблона:")

@router.message(Flow.template_title)
async def template_title(m:Message,state:FSMContext):
    if not admin(m.from_user.id): return await state.clear()
    await state.update_data(template_title=m.text);await state.set_state(Flow.template_body);await m.answer("Введите текст шаблона:")

@router.message(Flow.template_body)
async def template_body(m:Message,state:FSMContext):
    if not admin(m.from_user.id): return await state.clear()
    d=await state.get_data();await add_template(d["template_title"],m.text);await state.clear();await m.answer("Шаблон добавлен.")

@router.message(Flow.schedule_body)
async def schedule_body(m:Message,state:FSMContext):
    if not admin(m.from_user.id): return await state.clear()
    await state.update_data(schedule_body=m.text or m.caption,schedule_photo=m.photo[-1].file_id if m.photo else None)
    await state.set_state(Flow.schedule_time)
    kb=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Все",callback_data="scheduleaud:all"),InlineKeyboardButton(text="VIP",callback_data="scheduleaud:vip")],[InlineKeyboardButton(text="Русский",callback_data="scheduleaud:ru"),InlineKeyboardButton(text="English",callback_data="scheduleaud:en")]])
    await state.update_data(schedule_audience="all")
    await m.answer("Выберите аудиторию, затем укажите время отправки в формате YYYY-MM-DD HH:MM (UTC):",reply_markup=kb)

@router.callback_query(F.data.startswith("scheduleaud:"))
async def schedule_audience(c:CallbackQuery,state:FSMContext):
    if not admin(c.from_user.id): return await c.answer("Нет доступа",show_alert=True)
    audience=c.data.split(":",1)[1]
    if audience not in {"all","vip","ru","en"}: return await c.answer("Недопустимая аудитория",show_alert=True)
    await state.update_data(schedule_audience=audience)
    await c.answer("Аудитория обновлена",show_alert=True)

@router.message(Flow.schedule_time)
async def schedule_time(m:Message,state:FSMContext):
    if not admin(m.from_user.id): return await state.clear()
    d=await state.get_data()
    try:dt=datetime.strptime(m.text,"%Y-%m-%d %H:%M")
    except:return await m.answer("Неверный формат. YYYY-MM-DD HH:MM")
    await schedule(d.get("schedule_body"),d.get("schedule_photo"),d.get("schedule_audience","all"),dt,m.from_user.id)
    await state.clear();await m.answer("Рассылка запланирована.")

@router.message(Command("block"))
async def block_cmd(m:Message):
    if not admin(m.from_user.id):return
    try:uid=int(m.text.split()[1])
    except:return await m.answer("Формат: /block ID")
    await set_flag(uid,"is_blocked",True);await audit(m.from_user.id,"block",str(uid));await m.answer("Пользователь заблокирован.")

@router.message(Command("unblock"))
async def unblock_cmd(m:Message):
    if not admin(m.from_user.id):return
    try:uid=int(m.text.split()[1])
    except:return await m.answer("Формат: /unblock ID")
    await set_flag(uid,"is_blocked",False);await audit(m.from_user.id,"unblock",str(uid));await m.answer("Пользователь разблокирован.")

@router.message(Command("vip"))
async def vip_cmd(m:Message):
    if not admin(m.from_user.id):return
    try:uid=int(m.text.split()[1])
    except:return await m.answer("Формат: /vip ID")
    async with Session() as s:
        u=await s.get(User,uid)
        if not u:return await m.answer("Пользователь не найден.")
        u.is_vip=not u.is_vip;await s.commit();value=u.is_vip
    await audit(m.from_user.id,"vip",str(uid));await m.answer("VIP переключён.")
    try:
        lang2=await language_of(uid)
        msg=("⭐ Вам выдан VIP-статус! Спасибо, что вы с КС e-SIM." if value else "⭐ VIP-статус снят.") if lang2=="ru" else ("⭐ You have been granted VIP status. Thank you for being with KC e-SIM!" if value else "⭐ VIP status removed.")
        await m.bot.send_message(uid,msg)
    except Exception:pass
    await sync_menu_button(m.bot,uid)

@router.message(Flow.restore, F.document)
async def restore_database(m:Message,state:FSMContext):
    if not admin(m.from_user.id): return await state.clear()
    name=(m.document.file_name or "").lower()
    if not name.endswith((".db", ".sqlite", ".sqlite3")):
        return await m.answer("Нужен файл SQLite с расширением .db, .sqlite или .sqlite3.")
    tmp_path=None
    try:
        fd,tmp_path=tempfile.mkstemp(suffix=".db"); os.close(fd)
        await m.bot.download(m.document,file=tmp_path)
        con=sqlite3.connect(tmp_path)
        check=con.execute("PRAGMA integrity_check").fetchone()[0]
        tables={r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        con.close()
        if check!="ok" or "users" not in tables or "tickets" not in tables:
            raise ValueError("Файл не является корректной базой KC e-SIM.")
        await backup_database()
        url=settings.database_url
        if not url.startswith("sqlite"):
            raise ValueError("Восстановление файлом поддерживается только для SQLite.")
        db_path=url.split("///",1)[1]
        os.makedirs(os.path.dirname(db_path) or ".",exist_ok=True)
        await engine.dispose()
        shutil.copy2(tmp_path,db_path)
        await init_db()
        await audit(m.from_user.id,"database_restore",m.document.file_name or "backup.db")
        await m.answer("База восстановлена. Схема проверена, текущая база заранее сохранена в backups.")
    except Exception as exc:
        await event("ERROR",f"database restore failed: {exc}")
        await m.answer(f"Не удалось восстановить базу: {exc}")
    finally:
        if tmp_path and os.path.exists(tmp_path): os.remove(tmp_path)
        await state.clear()

@router.message(Flow.restore)
async def restore_expect_file(m:Message):
    if not admin(m.from_user.id): return
    await m.answer("Отправьте файл резервной копии как документ или /cancel для отмены.")

async def client_reminder_pass(bot):
    # Авто-сообщение клиенту: заявка ещё не взята в работу дольше 2 часов — «очередь большая, скоро возьмут».
    cutoff2=datetime.utcnow()-timedelta(hours=CLIENT_REMIND_HOURS)
    cutoff_old=datetime.utcnow()-timedelta(hours=settings.reminder_hours)
    first=not os.path.exists(CLIENT_REMIND_FILE)
    rem={} if first else _jf(CLIENT_REMIND_FILE,{})
    marked=False
    async with Session() as s:
        stale2=list((await s.scalars(sqlalchemy.select(Ticket).join(User,User.id==Ticket.user_id).where(
            Ticket.status=="new",Ticket.is_archived==False,Ticket.created_at<=cutoff2,User.is_blocked==False
        ).limit(100))).all())
        for t in stale2:
            if str(t.id) in rem: continue
            rem[str(t.id)]=datetime.now().strftime("%d.%m.%Y %H:%M"); marked=True
            # Первый запуск после обновления: совсем старые заявки помечаем молча, чтобы не заваливать клиентов сообщениями за прошлое.
            if first and t.created_at<=cutoff_old: continue
            try:
                lang=await language_of(t.user_id)
                msg=(f"⏳ Очередь сейчас большая — ваша заявка #{t.id} принята и скоро будет взята в работу. Спасибо за терпение!"
                     if lang=="ru" else
                     f"⏳ The queue is busy right now — your ticket #{t.id} has been accepted and will be picked up soon. Thank you for your patience!")
                await bot.send_message(t.user_id,msg)
            except Exception: pass
    if marked: _jsave(CLIENT_REMIND_FILE,rem)
async def background(bot):
    while True:
        try:
            # One-time reminder for tickets still new/active without an admin reply.
            from datetime import timedelta
            import sqlalchemy
            cutoff=datetime.utcnow()-timedelta(hours=settings.reminder_hours)
            async with Session() as s:
                stale=list((await s.scalars(sqlalchemy.select(Ticket).where(
                    Ticket.status.in_(["new","active"]), Ticket.is_archived==False,
                    Ticket.reminder_sent==False, Ticket.created_at<=cutoff
                ).limit(100))).all())
                for t in stale:
                    for aid in settings.admins:
                        try: await bot.send_message(aid,f"⏰ Напоминание: заявка #{t.id} ожидает ответа более {settings.reminder_hours} ч.\nКлиент: {t.user_id} · {t.operator}")
                        except Exception: pass
                    t.reminder_sent=True
                await s.commit()
            await client_reminder_pass(bot)
            for b in await due_broadcasts():
                from sqlalchemy import select
                async with Session() as s:
                    q=select(User).where(User.is_blocked==False)
                    if b.audience=="vip": q=q.where(User.is_vip==True)
                    elif b.audience in {"ru","en"}: q=q.where(User.language==b.audience)
                    us=list((await s.scalars(q)).all())
                for u in us:
                    try:
                        if b.photo_file_id:await bot.send_photo(u.id,b.photo_file_id,caption=esc(b.body))
                        else:await bot.send_message(u.id,esc(b.body) or "")
                    except:pass
                    await asyncio.sleep(settings.broadcast_delay)
                await mark_sent(b.id);await audit(b.created_by,"scheduled_broadcast",str(b.id))
        except Exception as e:
            await event("ERROR",str(e))
        await asyncio.sleep(30)
class _FakeMsg:
    def __init__(self,m): self._m=m
    async def edit_text(self,text,reply_markup=None,**k):
        return await self._m.answer(text,reply_markup=reply_markup,**k)
    async def edit_reply_markup(self,*a,**k): pass
    def __getattr__(self,n): return getattr(self._m,n)
class _FakeC:
    def __init__(self,m,data):
        self.data=data
        self._m=m
        self._msg=_FakeMsg(m)
    @property
    def message(self): return self._msg
    def __getattr__(self,n): return getattr(self._m,n)
    async def answer(self,*a,**k): pass
@router.message(F.text)
async def admin_reply_tap(m:Message,state:FSMContext):
    if not admin(m.from_user.id): return
    cb=None
    for a,b in ADMIN_ITEMS:
        if a==m.text: cb=b; break
    if cb is None: return
    await admin_actions(_FakeC(m,cb), state)
