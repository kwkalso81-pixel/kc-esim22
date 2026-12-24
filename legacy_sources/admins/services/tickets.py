from sqlalchemy import select, func
from database import Session
from models import Ticket, TicketPhoto, TicketReply, User, AuditLog

async def create_ticket(user_id, operator, text, photos):
    async with Session() as s:
        t=Ticket(user_id=user_id, operator=operator, text=text)
        s.add(t); await s.flush()
        for fid in photos: s.add(TicketPhoto(ticket_id=t.id,file_id=fid))
        await s.commit()
        return t.id

async def audit(admin_id, action, details=""):
    async with Session() as s:
        s.add(AuditLog(admin_id=admin_id,action=action,details=details))
        await s.commit()

async def get_ticket(ticket_id):
    async with Session() as s:
        return await s.scalar(select(Ticket).where(Ticket.id==ticket_id))

async def ticket_list(status=None, limit=30):
    async with Session() as s:
        q=select(Ticket).order_by(Ticket.created_at.desc()).limit(limit)
        if status and status!="all": q=q.where(Ticket.status==status)
        return list((await s.scalars(q)).all())

async def user_tickets(user_id):
    async with Session() as s:
        return list((await s.scalars(select(Ticket).where(Ticket.user_id==user_id).order_by(Ticket.id.desc()).limit(30))).all())

async def ticket_photos(ticket_id):
    async with Session() as s:
        return list((await s.scalars(select(TicketPhoto).where(TicketPhoto.ticket_id==ticket_id))).all())

async def set_status(ticket_id,status):
    async with Session() as s:
        t=await s.get(Ticket,ticket_id)
        if not t:return None
        t.status=status; await s.commit()
        return t.user_id

async def set_priority(ticket_id):
    async with Session() as s:
        t=await s.get(Ticket,ticket_id)
        if not t:return None
        t.priority={"normal":"high","high":"urgent","urgent":"normal"}.get(t.priority,"normal")
        await s.commit()
        return t.priority

async def save_reply(ticket_id,author_id,body=None,photo=None):
    async with Session() as s:
        s.add(TicketReply(ticket_id=ticket_id,author_id=author_id,body=body,photo_file_id=photo))
        await s.commit()

async def save_note(ticket_id,note):
    async with Session() as s:
        t=await s.get(Ticket,ticket_id)
        if t: t.internal_note=note; await s.commit()

async def find_tickets(query):
    async with Session() as s:
        if query.isdigit():
            q=select(Ticket).where((Ticket.id==int(query)) | (Ticket.user_id==int(query)))
        else:
            q=select(Ticket).join(User).where(User.username.ilike(f"%{query.lstrip('@')}%"))
        return list((await s.scalars(q.order_by(Ticket.id.desc()).limit(30))).all())

async def stats():
    async with Session() as s:
        total=await s.scalar(select(func.count(Ticket.id))) or 0
        new=await s.scalar(select(func.count(Ticket.id)).where(Ticket.status=="new")) or 0
        active=await s.scalar(select(func.count(Ticket.id)).where(Ticket.status=="active")) or 0
        done=await s.scalar(select(func.count(Ticket.id)).where(Ticket.status=="done")) or 0
        users=await s.scalar(select(func.count(User.id))) or 0
        return total,new,active,done,users

async def all_users():
    async with Session() as s:
        return list((await s.scalars(select(User))).all())

async def set_user_flag(user_id, field, value):
    async with Session() as s:
        u=await s.get(User,user_id)
        if not u:return False
        setattr(u,field,value); await s.commit(); return True
