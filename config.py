from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field

class Settings(BaseSettings):
    bot_token: str = Field(..., alias="BOT_TOKEN")
    admin_ids: str = Field("7782128805,9193308942", alias="ADMIN_IDS")
    admin_id: int = Field(7782128805, alias="ADMIN_ID")
    seller_id: int = Field(9193308942, alias="SELLER_ID")
    database_url: str = Field("sqlite+aiosqlite:///./data/kc_esim.db", alias="DATABASE_URL")
    start_link: str = Field("@gdemol", alias="START_LINK")
    max_photos: int = Field(5, alias="MAX_PHOTOS")
    broadcast_delay: float = Field(0.06, alias="BROADCAST_DELAY")
    reminder_hours: int = Field(24, alias="REMINDER_HOURS")
    backup_dir: str = Field("backups", alias="BACKUP_DIR")
    start_image_file_id: str = Field("", alias="START_IMAGE_FILE_ID")
    start_image_path: str = Field("assets_welcome.png", alias="START_IMAGE_PATH")
    welcome_text_ru: str = Field("Добро пожаловать! Выберите действие в меню.", alias="WELCOME_TEXT_RU")
    welcome_text_en: str = Field("Welcome! Choose an action from the menu.", alias="WELCOME_TEXT_EN")
    auto_reply_ru: str = Field("Заявка получена. Администратор скоро свяжется с вами.", alias="AUTO_REPLY_RU")
    auto_reply_en: str = Field("Your request has been received. An administrator will contact you soon.", alias="AUTO_REPLY_EN")
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @property
    def admins(self):
        # The authorization boundary is intentionally fixed to the two IDs
        # specified by the owner. Legacy ADMIN_ID / SELLER_ID remain readable
        # for deployment compatibility but cannot grant extra privileges.
        return {7782128805, 9193308942}


settings = Settings()
