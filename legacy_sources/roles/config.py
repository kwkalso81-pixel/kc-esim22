from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field

class Settings(BaseSettings):
    bot_token: str = Field(..., alias="BOT_TOKEN")
    admin_id: int = Field(7782128805, alias="ADMIN_ID")
    seller_id: int = Field(9193308942, alias="SELLER_ID")
    database_url: str = Field("sqlite+aiosqlite:///./kc_esim.db", alias="DATABASE_URL")
    start_link: str = Field("@gdemoli", alias="START_LINK")
    max_photos: int = Field(5, alias="MAX_PHOTOS")
    max_photo_mb: int = Field(8, alias="MAX_PHOTO_MB")
    page_size: int = Field(8, alias="PAGE_SIZE")
    broadcast_delay: float = Field(0.06, alias="BROADCAST_DELAY")
    auto_reply: str = Field("Заявку отримано. Адміністратор скоро з вами зв’яжеться.", alias="AUTO_REPLY")
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

settings = Settings()
