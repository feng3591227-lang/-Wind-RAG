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


DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
if not DATABASE_URL:
    raise RuntimeError(
        "未设置 DATABASE_URL：请复制 .env.example 为 .env 并配置数据库连接，例如\n"
        "DATABASE_URL=mysql+pymysql://wind:你的强随机密码@127.0.0.1:3306/wind_rag?charset=utf8mb4"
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

# ---------- 切块与检索增强 ----------
# 标题感知分块：识别章节标题并把标题路径注入块前缀
TITLE_AWARE = os.getenv("TITLE_AWARE", "true").strip().lower() in {"1", "true", "yes", "on"}
# 上下文摘要（contextual retrieval）：为每块生成一句上下文，拼入检索文本（失败自动降级）
CONTEXTUAL_CHUNKING = os.getenv("CONTEXTUAL_CHUNKING", "true").strip().lower() in {"1", "true", "yes", "on"}
# 单文档最多为多少个块生成摘要（防止超大文档产生过量模型调用）
CONTEXTUAL_MAX_CHUNKS = _int("CONTEXTUAL_MAX_CHUNKS", 200)
# 语义分块：按相邻句向量相似度确定边界（成本高，默认关闭）
SEMANTIC_CHUNKING = os.getenv("SEMANTIC_CHUNKING", "false").strip().lower() in {"1", "true", "yes", "on"}
SEMANTIC_MAX_CHUNKS = _int("SEMANTIC_MAX_CHUNKS", 300)
# 父子块：检索命中后拼接相邻块一起送入大模型（small-to-big）
PARENT_EXPAND = os.getenv("PARENT_EXPAND", "true").strip().lower() in {"1", "true", "yes", "on"}
PARENT_EXPAND_CHARS = _int("PARENT_EXPAND_CHARS", 1200)

UPLOAD_DIR = BASE_DIR / "data" / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md", ".markdown", ".xlsx", ".xls"}
