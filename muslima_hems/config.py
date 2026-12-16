import os
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")

if not BOT_TOKEN:
    raise RuntimeError(".env faylida BOT_TOKEN topilmadi")

HEMIS_BASE_URL = os.getenv("HEMIS_BASE_URL", "https://student.iiau.uz")