"""Redis 缓存：query embedding 与知识库检索结果。

设计原则：
- 完全可选：Redis 不可用时所有函数静默降级（返回 None / 不写入），不影响主流程。
- 检索结果缓存带「知识库版本号」，文档增删/更新时递增版本使旧缓存自然失效。
"""

import hashlib
import json
import threading

from . import config

_lock = threading.Lock()
_client = None
_initialized = False


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def get_client():
    """懒加载 Redis 客户端；连接失败返回 None 并禁用缓存。"""
    global _client, _initialized
    if _initialized:
        return _client
    with _lock:
        if _initialized:
            return _client
        _initialized = True
        if not config.REDIS_URL:
            return None
        try:
            import redis

            client = redis.Redis.from_url(
                config.REDIS_URL,
                socket_timeout=0.5,
                socket_connect_timeout=0.5,
                decode_responses=True,
            )
            client.ping()
            _client = client
            print("[cache] redis connected")
        except Exception as exc:  # noqa: BLE001
            print(f"[cache] redis disabled: {exc}")
            _client = None
    return _client


def enabled() -> bool:
    return get_client() is not None


def _version(kb_id: int) -> str:
    client = get_client()
    if client is None:
        return "0"
    try:
        return client.get(f"kbver:{kb_id}") or "0"
    except Exception:  # noqa: BLE001
        return "0"


def bump_kb_version(kb_id: int) -> None:
    """文档变更后调用，使该知识库的检索缓存失效。"""
    client = get_client()
    if client is None:
        return
    try:
        client.incr(f"kbver:{kb_id}")
    except Exception:  # noqa: BLE001
        pass


# ---------- query embedding ----------
def get_embedding(text: str) -> list[float] | None:
    client = get_client()
    if client is None:
        return None
    try:
        raw = client.get(f"emb:{config.EMBEDDING_MODEL}:{_sha(text)}")
        return json.loads(raw) if raw else None
    except Exception:  # noqa: BLE001
        return None


def set_embedding(text: str, vector: list[float]) -> None:
    client = get_client()
    if client is None:
        return
    try:
        client.setex(
            f"emb:{config.EMBEDDING_MODEL}:{_sha(text)}",
            config.CACHE_TTL,
            json.dumps(vector),
        )
    except Exception:  # noqa: BLE001
        pass


# ---------- 检索结果 ----------
def get_retrieval(kb_id: int, mode: str, query: str, top_k: int) -> list[dict] | None:
    client = get_client()
    if client is None:
        return None
    key = f"ret:{kb_id}:{mode}:{_version(kb_id)}:{top_k}:{_sha(query)}"
    try:
        raw = client.get(key)
        return json.loads(raw) if raw else None
    except Exception:  # noqa: BLE001
        return None


def set_retrieval(kb_id: int, mode: str, query: str, top_k: int, hits: list[dict]) -> None:
    client = get_client()
    if client is None:
        return
    key = f"ret:{kb_id}:{mode}:{_version(kb_id)}:{top_k}:{_sha(query)}"
    try:
        client.setex(key, config.CACHE_TTL, json.dumps(hits, ensure_ascii=False))
    except Exception:  # noqa: BLE001
        pass
