import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "mysql+pymysql://root:@127.0.0.1:3306/wind_rag?charset=utf8mb4",
)

DASHSCOPE_API_KEY = os.getenv("DASHSCOPE_API_KEY", "")
DASHSCOPE_BASE_URL = os.getenv(
    "DASHSCOPE_BASE_URL",
    "https://dashscope.aliyuncs.com/compatible-mode/v1",
)
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "text-embedding-v3")
CHAT_MODEL = os.getenv("CHAT_MODEL", "qwen-plus")

TOP_K = _int("TOP_K", 5)
VECTOR_TOP_K = _int("VECTOR_TOP_K", 20)
KEYWORD_TOP_K = _int("KEYWORD_TOP_K", 20)
RRF_K = _int("RRF_K", 60)
CHUNK_SIZE = _int("CHUNK_SIZE", 500)
CHUNK_OVERLAP = _int("CHUNK_OVERLAP", 80)
RETRIEVER = os.getenv("RETRIEVER", "hybrid")
CORS_ORIGINS = os.getenv("CORS_ORIGINS", "*")
SESSION_TTL_HOURS = _int("SESSION_TTL_HOURS", 24)

# ---------- Rerank（百炼 text-rerank，融合后精排） ----------
RERANK_ENABLED = os.getenv("RERANK_ENABLED", "true").strip().lower() in {"1", "true", "yes", "on"}
RERANK_MODEL = os.getenv("RERANK_MODEL", "gte-rerank-v2")
RERANK_CANDIDATES = _int("RERANK_CANDIDATES", 10)
DASHSCOPE_RERANK_URL = os.getenv(
    "DASHSCOPE_RERANK_URL",
    "https://dashscope.aliyuncs.com/api/v1/services/rerank/text-rerank/text-rerank",
)

# ---------- Redis 缓存（embedding / 检索结果） ----------
REDIS_URL = os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")
CACHE_TTL = _int("CACHE_TTL", 300)

UPLOAD_DIR = BASE_DIR / "data" / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md", ".markdown", ".xlsx", ".xls"}
