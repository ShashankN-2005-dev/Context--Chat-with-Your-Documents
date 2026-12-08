import os
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

AI_API_KEY = os.getenv("AI_API_KEY", "").strip()
AI_BASE_URL = os.getenv("AI_BASE_URL", "https://api.cohere.com/v2").rstrip("/")
EMBED_MODEL = os.getenv("AI_EMBED_MODEL", "embed-english-v3.0")
CHAT_MODEL = os.getenv("AI_CHAT_MODEL", "command-a-03-2025")
TOP_K = int(os.getenv("TOP_K", "5"))
CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", "900"))
CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "150"))
MAX_FILE_MB = int(os.getenv("MAX_FILE_MB", "15"))
MAX_OCR_PAGES = int(os.getenv("MAX_OCR_PAGES", "40"))

DATA_DIR = ROOT / "data"
UPLOAD_DIR = DATA_DIR / "uploads"
DB_PATH = DATA_DIR / "rag.sqlite3"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
