from sqlalchemy import select, func, or_
from database import Session
from models import *
from datetime import datetime, timedelta, date
import os, shutil, sqlite3

async def audit(uid, action, details=""):
    async with Session() as s:
        s.add(AuditLog(admin_id=uid,action=action,details=details)); await s.commit()

async def event(level, message):
    async with Session() as s:
        s.add(SystemEvent(level=level,message=message)); await s.commit()

async def create_ticket(uid, op, body, photos, priority="normal"):
    async with Session() as s:
        # Idempotency guard: avoid duplicate submissions caused by rapid retries.
        recent=await s.scalar(select(Ticket).where(Ticket.user_id==uid,Ticket.operator==op,Ticket.text==body,Ticket.created_at>=datetime.utcnow()-timedelta(seconds=20)).order_by(Ticket.id.desc()).limit(1))
        if recent:return recent.id
        t=Ticket(user_id=uid,operator=op,text=body,priority=priority); s.add(t); await s.flush()
        for f in photos: s.add(TicketPhoto(ticket_id=t.id,file_id=f))
        await s.commit(); return t.id
        
async def add_photo(tid, file_id):
    async with Session() as s:
        s.add(TicketPhoto(ticket_id=tid,file_id=file_id)); await s.commit()
async def ticket(ticket_id):
    async with Session() as s: return await s.get(Ticket,ticket_id)

async def list_tickets(status="all", limit=30, archived=False):
    async with Session() as s:
        q=select(Ticket).where(Ticket.is_archived==archived).order_by(Ticket.created_at.desc()).limit(limit)
        if status!="all": q=q.where(Ticket.status==status)
        items=list((await s.scalars(q)).all())
    # Заявки с приоритетом (в т.ч. автоматический VIP-приоритет) — в начало списка.
    rank={"urgent":0,"high":1,"normal":2}
    items.sort(key=lambda t: rank.get(t.priority,2))
    return items

async def photos(tid):
    async with Session() as s: return list((await s.scalars(select(TicketPhoto).where(TicketPhoto.ticket_id==tid))).all())

async def replies(tid):
    async with Session() as s: return list((await s.scalars(select(TicketReply).where(TicketReply.ticket_id==tid).order_by(TicketReply.created_at))).all())

async def users():
    async with Session() as s: return list((await s.scalars(select(User).order_by(User.created_at.desc()).limit(1000))).all())

async def search(q):
    async with Session() as s:
        if q.isdigit():
            stmt=select(Ticket).where(or_(Ticket.id==int(q),Ticket.user_id==int(q)))
        else:
            stmt=select(Ticket).join(User).where(User.username.ilike(f"%{q.lstrip('@')}%"))
        return list((await s.scalars(stmt.order_by(Ticket.id.desc()).limit(30))).all())

async def set_status(tid,status,admin_id=0):
    async with Session() as s:
        t=await s.get(Ticket,tid)
        if not t:return None
        old=t.status
        t.status=status
        if status in {"new", "active"}:
            t.reminder_sent = False
        if old != status:
            s.add(TicketStatusHistory(ticket_id=t.id,admin_id=admin_id,old_status=old,new_status=status))
        await s.commit(); return t.user_id

async def status_history(tid):
    async with Session() as s:
        return list((await s.scalars(select(TicketStatusHistory).where(TicketStatusHistory.ticket_id==tid).order_by(TicketStatusHistory.created_at))).all())

async def set_priority(tid):
    async with Session() as s:
        t=await s.get(Ticket,tid)
        if not t:return None
        t.priority={"normal":"high","high":"urgent","urgent":"normal"}.get(t.priority,"normal")
        await s.commit(); return t.priority

async def save_reply(tid,uid,body=None,photo=None):
    async with Session() as s:
        s.add(TicketReply(ticket_id=tid,author_id=uid,body=body,photo_file_id=photo)); await s.commit()

async def set_note(tid,body):
    async with Session() as s:
        t=await s.get(Ticket,tid)
        if t:t.internal_note=body; await s.commit()

async def set_flag(uid,field,value):
    async with Session() as s:
        u=await s.get(User,uid)
        if not u:return False
        setattr(u,field,value); await s.commit(); return True

async def analytics():
    async with Session() as s:
        now=datetime.utcnow(); start_day=now.replace(hour=0,minute=0,second=0,microsecond=0)
        week=now-timedelta(days=7); month=now-timedelta(days=30)
        total=await s.scalar(select(func.count(Ticket.id))) or 0
        day=await s.scalar(select(func.count(Ticket.id)).where(Ticket.created_at>=start_day)) or 0
        w=await s.scalar(select(func.count(Ticket.id)).where(Ticket.created_at>=week)) or 0
        m=await s.scalar(select(func.count(Ticket.id)).where(Ticket.created_at>=month)) or 0
        byop=(await s.execute(select(Ticket.operator,func.count(Ticket.id)).group_by(Ticket.operator))).all()
        status=(await s.execute(select(Ticket.status,func.count(Ticket.id)).group_by(Ticket.status))).all()
        ratings=(await s.execute(select(func.avg(Ticket.rating),func.count(Ticket.rating)).where(Ticket.rating.is_not(None)))).one()
        admin_rows=(await s.execute(select(TicketReply.author_id,func.count(TicketReply.id)).where(TicketReply.author_id.in_([7782128805,9193308942])).group_by(TicketReply.author_id))).all()
        tickets=(await s.scalars(select(Ticket).where(Ticket.created_at.is_not(None)))).all()
        response_minutes=[]
        for item in tickets:
            first=await s.scalar(select(TicketReply.created_at).where(TicketReply.ticket_id==item.id,TicketReply.author_id.in_([7782128805,9193308942])).order_by(TicketReply.created_at).limit(1))
            if first and item.created_at: response_minutes.append(max(0,(first-item.created_at).total_seconds()/60))
        avg_response=(sum(response_minutes)/len(response_minutes)) if response_minutes else None
        return total,day,w,m,byop,status,ratings,admin_rows,avg_response

async def add_rating(tid,score,comment=None):
    async with Session() as s:
        t=await s.get(Ticket,tid)
        if t:t.rating=score;t.rating_comment=comment;await s.commit()

async def templates():
    async with Session() as s:return list((await s.scalars(select(QuickReply).order_by(QuickReply.id))).all())

async def add_template(title,body,lang="ru"):
    async with Session() as s:s.add(QuickReply(title=title,body=body,language=lang));await s.commit()

async def schedule(body,photo,audience,send_at,uid):
    async with Session() as s:s.add(ScheduledBroadcast(body=body,photo_file_id=photo,audience=audience,send_at=send_at,created_by=uid));await s.commit()

async def due_broadcasts():
    async with Session() as s:
        return list((await s.scalars(select(ScheduledBroadcast).where(ScheduledBroadcast.sent==False,ScheduledBroadcast.send_at<=datetime.utcnow()))).all())

async def mark_sent(bid):
    async with Session() as s:
        b=await s.get(ScheduledBroadcast,bid)
        if b:b.sent=True;await s.commit()

async def audit_rows():
    async with Session() as s:return list((await s.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(50))).all())

async def health_rows():
    async with Session() as s:return list((await s.scalars(select(SystemEvent).order_by(SystemEvent.created_at.desc()).limit(20))).all())

async def backup_database():
    from config import settings
    os.makedirs(settings.backup_dir,exist_ok=True)
    # SQLite backup is handled through SQLite's online backup API.
    if settings.database_url.startswith("sqlite"):
        dbpath=settings.database_url.split("///",1)[1]
        target=os.path.join(settings.backup_dir,f"kc_esim_{datetime.utcnow():%Y%m%d_%H%M%S}.db")
        os.makedirs(settings.backup_dir,exist_ok=True)
        src=sqlite3.connect(dbpath); dst=sqlite3.connect(target)
        src.backup(dst); dst.close(); src.close()
        return target
    return None

async def merge_tickets(source_id,target_id):
    async with Session() as s:
        a=await s.get(Ticket,source_id); b=await s.get(Ticket,target_id)
        if not a or not b or a.id==b.id:return False
        a.merged_into=b.id
        a.is_archived=True
        b.text += f"\n\n[Объединена заявка #{a.id}]\n{a.text}"
        await s.commit();return True


async def delete_template(template_id):
    async with Session() as s:
        item=await s.get(QuickReply,template_id)
        if not item:return False
        await s.delete(item); await s.commit(); return True

async def update_template(template_id, title=None, body=None):
    async with Session() as s:
        item=await s.get(QuickReply,template_id)
        if not item:return False
        if title is not None:item.title=title
        if body is not None:item.body=body
        await s.commit(); return True

async def user_ticket_counts():
    async with Session() as s:
        total=await s.scalar(select(func.count(User.id))) or 0
        blocked=await s.scalar(select(func.count(User.id)).where(User.is_blocked==True)) or 0
        vip=await s.scalar(select(func.count(User.id)).where(User.is_vip==True)) or 0
        return total,blocked,vip


async def set_rating_comment(ticket_id, user_id, comment):
    async with Session() as s:
        t=await s.get(Ticket,ticket_id)
        if not t or t.user_id!=user_id or t.rating is None:return False
        t.rating_comment=comment[:2000]
        await s.commit(); return True


async def users_by_segment(segment="vip"):
    async with Session() as s:
        q = select(User).order_by(User.created_at.desc())
        if segment == "vip": q = q.where(User.is_vip.is_(True))
        elif segment == "blocked": q = q.where(User.is_blocked.is_(True))
        return list((await s.scalars(q.limit(500))).all())

async def scheduled_rows():
    async with Session() as s:
        return list((await s.scalars(select(ScheduledBroadcast).order_by(ScheduledBroadcast.send_at.desc()).limit(50))).all())
