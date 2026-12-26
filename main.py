import asyncio, logging
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import MenuButtonWebApp, WebAppInfo
import os
try:
    from aiogram.fsm.storage.redis import RedisStorage
except ImportError:
    RedisStorage = None
from config import settings
from database import init_db, engine
from handlers import router, background
from services import event
from keyboards import WEBAPP_URL

async def main():
    logging.basicConfig(level=logging.INFO,format="%(asctime)s | %(levelname)s | %(name)s | %(message)s")
    await init_db()
    bot=Bot(settings.bot_token,default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    storage = RedisStorage.from_url(os.environ["REDIS_URL"]) if os.getenv("REDIS_URL") and RedisStorage else MemoryStorage()
    dp=Dispatcher(storage=storage)
    dp.include_router(router)
    # Кнопка мини-приложения слева от поля ввода сообщения (меню бота)
    try:
        await bot.set_chat_menu_button(menu_button=MenuButtonWebApp(text="📱 Приложение", web_app=WebAppInfo(url=WEBAPP_URL)))
    except Exception as e:
        await event("ERROR", f"menu button setup: {e}")
    task=asyncio.create_task(background(bot))
    try:
        await bot.delete_webhook(drop_pending_updates=True)
        await dp.start_polling(bot,allowed_updates=dp.resolve_used_update_types())
    except Exception as e:
        await event("ERROR",str(e));raise
    finally:
        task.cancel()
        await bot.session.close()
        await engine.dispose()

if __name__=="__main__": asyncio.run(main())
