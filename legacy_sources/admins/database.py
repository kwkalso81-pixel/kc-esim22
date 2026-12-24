from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy import select, inspect, text
from config import settings
from models import Base, User

engine = create_async_engine(settings.database_url, pool_pre_ping=True)
Session = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        def migrate_language(sync_conn):
            columns = {c["name"] for c in inspect(sync_conn).get_columns("users")}
            if "language" not in columns:
                sync_conn.execute(text("ALTER TABLE users ADD COLUMN language VARCHAR(5) NOT NULL DEFAULT 'ru'"))
        await conn.run_sync(migrate_language)
    # Ensure the configured administrator has a user record and full admin access is tied to ADMIN_ID.
    async with Session() as session:
        admin = await session.get(User, settings.admin_id)
        if not admin:
            session.add(User(id=settings.admin_id, username="admin", full_name="Administrator"))
            await session.commit()

async def register_user(tg_user):
    async with Session() as session:
        user = await session.get(User, tg_user.id)
        if user is None:
            user = User(id=tg_user.id, username=tg_user.username, full_name=tg_user.full_name)
            session.add(user)
        else:
            user.username, user.full_name = tg_user.username, tg_user.full_name
        await session.commit()
        return user.is_blocked


async def get_user_language(user_id: int) -> str:
    async with Session() as session:
        user = await session.get(User, user_id)
        return user.language if user and user.language in {"ru", "en"} else "ru"

async def set_user_language(user_id: int, language: str) -> None:
    if language not in {"ru", "en"}:
        return
    async with Session() as session:
        user = await session.get(User, user_id)
        if user is None:
            user = User(id=user_id, language=language)
            session.add(user)
        else:
            user.language = language
        await session.commit()
