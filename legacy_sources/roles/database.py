from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy import select
from config import settings
from models import Base, User

engine = create_async_engine(settings.database_url, pool_pre_ping=True)
Session = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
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
