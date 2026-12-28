"""Налаштування застосунку, що читаються з файлу backend/.env."""

import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import URL

load_dotenv(Path(__file__).resolve().parent.parent / ".env", encoding="utf-8-sig")

# URL.create коректно обробляє паролі зі спецсимволами (@, :, / тощо)
DATABASE_URL = URL.create(
    drivername="postgresql+psycopg",
    username=os.getenv("DB_USER", "postgres"),
    password=os.getenv("DB_PASSWORD", ""),
    host=os.getenv("DB_HOST", "localhost"),
    port=int(os.getenv("DB_PORT", "5432")),
    database=os.getenv("DB_NAME", "travel_planner"),
)

CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",")
    if origin.strip()
]

SECRET_KEY = os.getenv("SECRET_KEY", "")
if len(SECRET_KEY) < 32 or SECRET_KEY.startswith("replace_"):
    raise RuntimeError(
        "У backend/.env задайте SECRET_KEY (щонайменше 32 символи). "
        "Приклад є у backend/.env.example."
    )
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "60"))

# живі ціни SerpApi: без ключа використовуються тестові дані з бази
SERPAPI_KEY = os.getenv("SERPAPI_KEY", "").strip()
SERPAPI_MONTHLY_LIMIT = int(os.getenv("SERPAPI_MONTHLY_LIMIT") or 250)
SERPAPI_CACHE_HOURS = max(24, int(os.getenv("SERPAPI_CACHE_HOURS") or 24))

# фото екскурсій; папка в .gitignore і не роздається напряму
UPLOAD_DIR = Path(
    os.getenv("UPLOAD_DIR") or Path(__file__).resolve().parent.parent / "uploads"
)

# сповіщення модератору: без обох значень нічого не надсилається
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "").strip()
