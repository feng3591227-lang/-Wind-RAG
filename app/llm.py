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
    """调用百炼 embedding，按批次返回向量（顺序与输入一致）。"""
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
