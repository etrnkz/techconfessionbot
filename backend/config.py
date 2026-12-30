from pydantic_settings import BaseSettings
from typing import List
import os
from pathlib import Path

# Get the directory where this config file is located
BASE_DIR = Path(__file__).resolve().parent

class Settings(BaseSettings):
    # Telegram
    telegram_bot_token: str
    telegram_channel_id: str
    telegram_admin_ids: str
    telegram_api_id: int = 0
    telegram_api_hash: str = ""
    telegram_bot_username: str = "techconfessionbot"  # Your bot username without @
    
    # Database
    database_url: str
    
    # API
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    secret_key: str
    
    # Web App
    webapp_url: str
    
    # Environment
    environment: str = "development"
    
    class Config:
        env_file = str(BASE_DIR / ".env")
        env_file_encoding = 'utf-8'
    
    @property
    def admin_ids_list(self) -> List[int]:
        ids = []
        for raw in (self.telegram_admin_ids or "").split(","):
            raw = raw.strip()
            if raw.isdigit():
                ids.append(int(raw))
        return ids

settings = Settings()
