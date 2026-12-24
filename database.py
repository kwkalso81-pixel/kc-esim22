from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy import select, inspect, text
from config import settings
from models import Base, User
import os

url = settings.database_url
if url.startswith("sqlite"):
    os.makedirs("data", exist_ok=True)
engine = create_async_engine(url, pool_pre_ping=True)
Session = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        def migrate(sync_conn):
            tables = set(inspect(sync_conn).get_table_names())
            if "users" in tables:
                cols = {c["name"] for c in inspect(sync_conn).get_columns("users")}
                if "language" not in cols:
                    sync_conn.execute(text("ALTER TABLE users ADD COLUMN language VARCHAR(5) NOT NULL DEFAULT 'ru'"))
            if "tickets" in tables:
                cols = {c["name"] for c in inspect(sync_conn).get_columns("tickets")}
                additions = {
                    "is_archived": "BOOLEAN NOT NULL DEFAULT FALSE",
                    "merged_into": "INTEGER",
                    "rating": "INTEGER",
                    "rating_comment": "TEXT",
                    "reminder_sent": "BOOLEAN NOT NULL DEFAULT FALSE"
                }
                for name, ddl in additions.items():
                    if name not in cols:
                        sync_conn.execute(text(f"ALTER TABLE tickets ADD COLUMN {name} {ddl}"))
        await conn.run_sync(migrate)
    async with Session() as s:
        for uid in settings.admins:
            if not await s.get(User, uid):
                s.add(User(id=uid, username="admin", full_name="Administrator"))
        await s.commit()

async def register_user(tg_user):
    async with Session() as s:
        u = await s.get(User, tg_user.id)
        if not u:
            u = User(id=tg_user.id, username=tg_user.username, full_name=tg_user.full_name)
            s.add(u)
        else:
            u.username, u.full_name = tg_user.username, tg_user.full_name
        await s.commit()
        return u.is_blocked

async def language_of(uid):
    async with Session() as s:
        u = await s.get(User, uid)
        return u.language if u and u.language in ("ru","en") else "ru"
