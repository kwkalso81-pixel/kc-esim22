import asyncio, csv, io
from aiogram import Router, F
from aiogram.filters import Command
from aiogram.fsm.state import StatesGroup, State
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, CallbackQuery, BufferedInputFile
from sqlalchemy import select
from config import settings
from database import Session
from models import User
from keyboards import admin_menu, seller_menu, ticket_actions
from services.tickets import *

router=Router()

def is_admin(user_id):
    """Full administrator permissions."""
    return user_id == settings.admin_id

def is_seller(user_id):
    """Seller account; cannot access system/user/broadcast administration."""
    return user_id == settings.seller_id and user_id != settings.admin_id

def is_staff(user_id):
    return is_admin(user_id) or is_seller(user_id)
def status_label(s): return {"new":"🟦 Нова","active":"🟨 В роботі","done":"🟩 Виконана","rejected":"🟥 Відхилена"}.get(s,s)

class AdminFlow(StatesGroup):
    search=State(); reply=State(); note=State(); broadcast=State(); block=State()

async def show_ticket(target, t):
    photos=await ticket_photos(t.id)
    text=(f"⚡ **ЗАЯВКА #{t.id}**\n\n"
          f"Клієнт: `{t.user_id}`\nОператор: **{t.operator}**\n"
          f"Статус: {status_label(t.status)}\nПріоритет: **{t.priority.upper()}**\n"
          f"Дата: {t.created_at}\n\n{t.text}")
    if t.internal_note:text+=f"\n\n📝 Нотатка: {t.internal_note}"
    await target.answer(text,parse_mode="Markdown",reply_markup=ticket_actions(t.id))
    for p in photos: await target.answer_photo(p.file_id)

@router.message(Command("admin"))
async def admin_start(m:Message):
    if not is_admin(m.from_user.id): return
    await m.answer("╔════════════════════╗\n  **KЦ / ADMIN CORE**\n╚════════════════════╝\n\nПанель керування системою.",parse_mode="Markdown",reply_markup=admin_menu())

@router.callback_query(F.data.startswith("adm:"))
async def admin_actions(c:CallbackQuery,state:FSMContext):
    if not is_staff(c.from_user.id):
        return await c.answer("Немає доступу",show_alert=True)
    action=c.data.split(":")[1]
    if is_seller(c.from_user.id) and action in {"users","broadcast","csv","health"}:
        return await c.answer("Ця функція доступна лише головному адміністратору.",show_alert=True)
    if action=="list":
        status=c.data.split(":")[2]
        items=await ticket_list(status)
        await c.message.answer(f"📥 Заявки ({status}):")
        for t in items: await show_ticket(c.message,t)
    elif action=="stats":
        total,new,active,done,users=await stats()
        await c.message.answer(f"📊 **СТАТИСТИКА**\n\nЗаявок: {total}\nНових: {new}\nВ роботі: {active}\nЗавершено: {done}\nКористувачів: {users}",parse_mode="Markdown")
    elif action=="search":
        await state.set_state(AdminFlow.search); await c.message.answer("Введіть номер заявки, Telegram ID або username:")
    elif action=="broadcast":
        await state.set_state(AdminFlow.broadcast); await c.message.answer("Надішліть текст розсилки. Підтвердження буде наступним кроком.")
    elif action=="users":
        users=await all_users()
        await c.message.answer(f"👥 У базі користувачів: {len(users)}\nДля блокування: /block ID\nДля розблокування: /unblock ID\nVIP: /vip ID")
    elif action=="csv":
        items=await ticket_list("all",5000)
        buf=io.StringIO(); w=csv.writer(buf); w.writerow(["id","user_id","operator","status","priority","text","created_at"])
        for t in items:w.writerow([t.id,t.user_id,t.operator,t.status,t.priority,t.text,t.created_at])
        await c.message.answer_document(BufferedInputFile(buf.getvalue().encode("utf-8-sig"),"tickets.csv"))
    elif action=="health":
        total,*_=await stats()
        await c.message.answer(f"🛡 Система активна.\nБаза даних відповідає.\nЗаявок у системі: {total}")
    await c.answer()

@router.message(AdminFlow.search)
async def search_result(m:Message,state:FSMContext):
    if not is_admin(m.from_user.id):return
    await state.clear()
    items=await find_tickets(m.text.strip())
    if not items:return await m.answer("Нічого не знайдено.")
    for t in items: await show_ticket(m,t)

@router.callback_query(F.data.startswith("status:"))
async def status_change(c:CallbackQuery):
    if not is_admin(c.from_user.id):return await c.answer("Немає доступу",show_alert=True)
    _,tid,status=c.data.split(":")
    uid=await set_status(int(tid),status)
    if uid:
        try: await c.bot.send_message(uid,f"Оновлено статус вашої заявки #{tid}: {status_label(status)}")
        except Exception: pass
        await audit(c.from_user.id,"status",f"ticket={tid}; status={status}")
        await c.answer("Статус оновлено")
    else: await c.answer("Заявку не знайдено",show_alert=True)

@router.callback_query(F.data.startswith("priority:"))
async def priority_change(c:CallbackQuery):
    if not is_admin(c.from_user.id):return await c.answer("Немає доступу",show_alert=True)
    tid=int(c.data.split(":")[1]); p=await set_priority(tid)
    await audit(c.from_user.id,"priority",f"ticket={tid}; priority={p}")
    await c.answer(f"Пріоритет: {p}")

@router.callback_query(F.data.startswith("reply:"))
async def reply_start(c:CallbackQuery,state:FSMContext):
    if not is_admin(c.from_user.id):return await c.answer("Немає доступу",show_alert=True)
    tid=int(c.data.split(":")[1]); await state.update_data(ticket_id=tid)
    await state.set_state(AdminFlow.reply); await c.message.answer(f"Введіть відповідь для заявки #{tid}:")
    await c.answer()

@router.message(AdminFlow.reply)
async def reply_send(m:Message,state:FSMContext):
    if not is_admin(m.from_user.id):return
    d=await state.get_data(); tid=d["ticket_id"]; t=await get_ticket(tid)
    if not t: await state.clear(); return await m.answer("Заявку не знайдено.")
    try:
        if m.photo: await m.bot.send_photo(t.user_id,m.photo[-1].file_id,caption=m.caption or f"Відповідь щодо заявки #{tid}")
        else: await m.bot.send_message(t.user_id,f"✉️ Відповідь щодо заявки #{tid}:\n\n{m.text}")
        await save_reply(tid,m.from_user.id,m.text,m.photo[-1].file_id if m.photo else None)
        await audit(m.from_user.id,"reply",f"ticket={tid}")
        await m.answer("✅ Відповідь надіслано.")
    except Exception as e: await m.answer(f"Не вдалося надіслати повідомлення: {e}")
    await state.clear()

@router.callback_query(F.data.startswith("note:"))
async def note_start(c:CallbackQuery,state:FSMContext):
    if not is_admin(c.from_user.id):return await c.answer("Немає доступу",show_alert=True)
    tid=int(c.data.split(":")[1]); await state.update_data(ticket_id=tid)
    await state.set_state(AdminFlow.note); await c.message.answer("Надішліть внутрішню нотатку (її бачить лише адміністратор).")
    await c.answer()

@router.message(AdminFlow.note)
async def note_save(m:Message,state:FSMContext):
    if not is_admin(m.from_user.id):return
    d=await state.get_data(); await save_note(d["ticket_id"],m.text or "")
    await audit(m.from_user.id,"note",f"ticket={d['ticket_id']}")
    await state.clear(); await m.answer("📝 Нотатку збережено.")

@router.message(AdminFlow.broadcast, (F.text != "/send_broadcast") & (F.text != "/cancel"))
async def broadcast_preview(m:Message,state:FSMContext):
    if not is_admin(m.from_user.id):return
    await state.update_data(broadcast_text=m.text or m.caption or "",broadcast_photo=m.photo[-1].file_id if m.photo else None)
    await state.set_state(AdminFlow.broadcast)
    await m.answer("Попередній перегляд:\n\n"+(m.text or m.caption or "[Фото]")+"\n\nДля відправлення: /send_broadcast\nДля скасування: /cancel")

@router.message(Command("send_broadcast"))
async def broadcast_send(m:Message,state:FSMContext):
    if not is_admin(m.from_user.id):return
    d=await state.get_data()
    if not d.get("broadcast_text") and not d.get("broadcast_photo"):return await m.answer("Немає підготовленої розсилки.")
    users=await all_users(); ok=0; failed=0
    for u in users:
        if u.is_blocked:continue
        try:
            if d.get("broadcast_photo"): await m.bot.send_photo(u.id,d["broadcast_photo"],caption=d.get("broadcast_text") or None)
            else: await m.bot.send_message(u.id,d["broadcast_text"])
            ok+=1
        except Exception: failed+=1
        await asyncio.sleep(settings.broadcast_delay)
    await audit(m.from_user.id,"broadcast",f"sent={ok}; failed={failed}")
    await state.clear(); await m.answer(f"📣 Розсилку завершено.\nУспішно: {ok}\nПомилок: {failed}")

@router.message(Command("block"))
async def block_user(m:Message):
    if not is_admin(m.from_user.id):return
    try: uid=int(m.text.split(maxsplit=1)[1])
    except Exception:return await m.answer("Формат: /block TELEGRAM_ID")
    await set_user_flag(uid,"is_blocked",True); await audit(m.from_user.id,"block",str(uid)); await m.answer("Користувача заблоковано.")

@router.message(Command("unblock"))
async def unblock_user(m:Message):
    if not is_admin(m.from_user.id):return
    try: uid=int(m.text.split(maxsplit=1)[1])
    except Exception:return await m.answer("Формат: /unblock TELEGRAM_ID")
    await set_user_flag(uid,"is_blocked",False); await audit(m.from_user.id,"unblock",str(uid)); await m.answer("Користувача розблоковано.")

@router.message(Command("vip"))
async def vip_user(m:Message):
    if not is_admin(m.from_user.id):return
    try: uid=int(m.text.split(maxsplit=1)[1])
    except Exception:return await m.answer("Формат: /vip TELEGRAM_ID")
    async with Session() as s:
        u=await s.get(User,uid)
        if not u:return await m.answer("Користувача не знайдено.")
        u.is_vip=not u.is_vip; await s.commit()
        await m.answer(f"VIP для {uid}: {'увімкнено' if u.is_vip else 'вимкнено'}")

@router.message(Command("cancel"), F.from_user.id == settings.admin_id)
async def admin_cancel(m:Message,state:FSMContext):
    if is_admin(m.from_user.id):
        await state.clear(); await m.answer("Операцію скасовано.")
