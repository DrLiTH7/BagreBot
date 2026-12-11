import os
from dotenv import load_dotenv

load_dotenv()

TELEGRAM_TOKEN = os.environ["TELEGRAM_TOKEN"]
YTDLP_COOKIES_FILE = os.getenv("YTDLP_COOKIES_FILE", "").strip() or None
WORK_DIR = os.getenv("WORK_DIR", "").strip() or None
USE_ARIA2C = os.getenv("USE_ARIA2C", "").strip().lower() in ("1", "true", "yes", "on")
