import json
from collections.abc import Iterator

import httpx

from . import config

_EMBED_BATCH = 10
_TIMEOUT = httpx.Timeout(120.0, connect=15.0)


def _headers() -> dict[str, str]:
    if not config.DASHSCOPE_API_KEY:
        raise RuntimeError("未配置 DASHSCOPE_API_KEY，请在 .env 中填写百炼 API Key")
    return {
        "Authorization": f"Bearer {config.DASHSCOPE_API_KEY}",
        "Content-Type": "application/json",
    }


def embed(texts: list[str]) -> list[list[float]]:
    """调用百炼 embedding，按批次返回向量（顺序与输入一致）；命中 Redis 缓存则跳过网络请求。"""
    if not texts:
        return []
    from . import cache

    results: list[list[float] | None] = [None] * len(texts)
    missing: list[int] = []
    for i, text in enumerate(texts):
        cached = cache.get_embedding(text)
        if cached is not None:
            results[i] = cached
        else:
            missing.append(i)

    if missing:
        vectors = _embed_remote([texts[i] for i in missing])
        if len(vectors) != len(missing):
            raise RuntimeError("Embedding 返回结果数量与请求不一致")
        for i, vector in zip(missing, vectors):
            results[i] = vector
            cache.set_embedding(texts[i], vector)

    return [vector for vector in results if vector is not None]  # type: ignore[misc]


def _embed_remote(texts: list[str]) -> list[list[float]]:
    if not texts:
        return []
    vectors: list[list[float]] = []
    with httpx.Client(
        base_url=config.DASHSCOPE_BASE_URL,
        headers=_headers(),
        timeout=_TIMEOUT,
    ) as client:
        for start in range(0, len(texts), _EMBED_BATCH):
            batch = texts[start : start + _EMBED_BATCH]
            resp = client.post(
                "/embeddings",
                json={
                    "model": config.EMBEDDING_MODEL,
                    "input": batch,
                    "encoding_format": "float",
                },
            )
            if resp.status_code >= 400:
                raise RuntimeError(f"Embedding 调用失败 {resp.status_code}: {resp.text[:300]}")
            data = resp.json()["data"]
            data.sort(key=lambda item: item.get("index", 0))
            vectors.extend(item["embedding"] for item in data)
    return vectors


def chat_stream(messages: list[dict]) -> Iterator[str]:
    """流式调用 chat 模型，逐段产出文本。"""
    payload = {
        "model": config.CHAT_MODEL,
        "messages": messages,
        "stream": True,
        "temperature": 0.3,
    }
    with httpx.Client(
        base_url=config.DASHSCOPE_BASE_URL,
        headers=_headers(),
        timeout=_TIMEOUT,
    ) as client:
        with client.stream("POST", "/chat/completions", json=payload) as resp:
            if resp.status_code >= 400:
                body = resp.read().decode("utf-8", errors="ignore")
                raise RuntimeError(f"Chat 调用失败 {resp.status_code}: {body[:300]}")
            for line in resp.iter_lines():
                if not line or not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                try:
                    obj = json.loads(data)
                except json.JSONDecodeError:
                    continue
                choices = obj.get("choices") or []
                if not choices:
                    continue
                delta = choices[0].get("delta") or {}
                content = delta.get("content")
                if content:
                    yield content


def complete(prompt: str, system: str | None = None) -> str:
    """非流式一次性生成，用于上下文摘要等短任务。"""
    messages: list[dict] = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})
    payload = {"model": config.CHAT_MODEL, "messages": messages, "temperature": 0.2}
    with httpx.Client(
        base_url=config.DASHSCOPE_BASE_URL,
        headers=_headers(),
        timeout=_TIMEOUT,
    ) as client:
        resp = client.post("/chat/completions", json=payload)
        if resp.status_code >= 400:
            raise RuntimeError(f"Chat 调用失败 {resp.status_code}: {resp.text[:300]}")
        data = resp.json()
    choices = data.get("choices") or []
    if not choices:
        return ""
    return (choices[0].get("message") or {}).get("content", "").strip()


def rerank(query: str, documents: list[str], top_n: int | None = None) -> list[tuple[int, float]]:
    """百炼 text-rerank 重排，返回 (原文索引, 相关度分)，失败返回空列表并由调用方降级。"""
    if not documents:
        return []
    payload = {
        "model": config.RERANK_MODEL,
        "input": {"query": query, "documents": documents},
        "parameters": {"return_documents": False, "top_n": top_n or len(documents)},
    }
    try:
        with httpx.Client(headers=_headers(), timeout=_TIMEOUT) as client:
            resp = client.post(config.DASHSCOPE_RERANK_URL, json=payload)
            if resp.status_code >= 400:
                raise RuntimeError(f"Rerank 调用失败 {resp.status_code}: {resp.text[:300]}")
            data = resp.json()
    except Exception as exc:  # noqa: BLE001
        print(f"[rerank] disabled: {exc}")
        return []
    results = (data.get("output") or {}).get("results") or []
    return [(int(item.get("index", 0)), float(item.get("relevance_score", 0.0))) for item in results]
