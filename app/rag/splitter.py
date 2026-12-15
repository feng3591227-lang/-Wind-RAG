import re

import numpy as np

_SEPARATORS = ["\n\n", "\n", "。", "！", "？", "；", "，", " ", ""]

# 标题识别：第X章 / 一、 / 1.1 / Markdown #
_HEADING_PATTERNS = [
    (1, re.compile(r"^第[一二三四五六七八九十百千零0-9]+[编章部].{0,50}$")),
    (1, re.compile(r"^(part|chapter)\s+\d+.*$", re.IGNORECASE)),
    (1, re.compile(r"^#\s+.{1,50}$")),
    (2, re.compile(r"^[一二三四五六七八九十]+[、.．].{0,50}$")),
    (2, re.compile(r"^##\s+.{1,50}$")),
    (3, re.compile(r"^\d+(\.\d+)*[\s、.．].{0,50}$")),
    (3, re.compile(r"^###\s+.{1,50}$")),
]


def _heading_level(line: str) -> int:
    text = line.strip()
    if not text or len(text) > 60:
        return 0
    for level, pattern in _HEADING_PATTERNS:
        if pattern.match(text):
            return level
    return 0


def _normalize(text: str) -> str:
    text = re.sub(r"\r\n?", "\n", text)
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _split(text: str, separators: list[str], size: int) -> list[str]:
    if len(text) <= size:
        return [text] if text.strip() else []

    sep = separators[0] if separators else ""
    if sep == "":
        step = max(size, 1)
        return [text[i : i + step] for i in range(0, len(text), step)]

    parts = text.split(sep)
    pieces: list[str] = []
    for idx, part in enumerate(parts):
        if not part:
            continue
        suffix = sep if idx < len(parts) - 1 else ""
        pieces.append(part + suffix)

    chunks: list[str] = []
    current = ""
    for piece in pieces:
        if len(piece) > size:
            if current.strip():
                chunks.append(current)
                current = ""
            chunks.extend(_split(piece, separators[1:], size))
        elif len(current) + len(piece) <= size:
            current += piece
        else:
            if current.strip():
                chunks.append(current)
            current = piece
    if current.strip():
        chunks.append(current)
    return chunks


def _split_with_overlap(text: str, chunk_size: int, overlap: int) -> list[str]:
    text = _normalize(text)
    if not text:
        return []

    raw_chunks = [c.strip() for c in _split(text, _SEPARATORS, chunk_size) if c.strip()]
    if not raw_chunks:
        return []

    result: list[str] = []
    for idx, chunk in enumerate(raw_chunks):
        if idx > 0 and overlap > 0:
            tail = raw_chunks[idx - 1][-overlap:]
            chunk = tail + chunk
        result.append(chunk)
    return result


def split_text(text: str, chunk_size: int = 500, overlap: int = 80) -> list[str]:
    """基础递归切分（无标题感知），保留给需要纯文本切分的场景与测试。"""
    return _split_with_overlap(text, chunk_size, overlap)


def split_text_structured(
    text: str, chunk_size: int = 500, overlap: int = 80, title_aware: bool = True
) -> list[str]:
    """标题感知分块：识别章节标题，按章节切分并把标题路径注入每个块的前缀。

    这样每个块都带有「所属章节」信息，检索命中后能更准确地定位与引用。
    title_aware=False 时退化为普通递归切分。
    """
    text = _normalize(text)
    if not text:
        return []
    if not title_aware:
        return _split_with_overlap(text, chunk_size, overlap)

    sections: list[tuple[str, str]] = []  # (标题路径, 正文)
    stack: dict[int, str] = {}
    body: list[str] = []

    def flush() -> None:
        nonlocal body
        body_text = "\n".join(body).strip()
        if body_text:
            path = " > ".join(stack[level] for level in sorted(stack))
            sections.append((path, body_text))
        body = []

    for line in text.split("\n"):
        level = _heading_level(line)
        if level:
            flush()
            for key in [k for k in stack if k >= level]:
                del stack[key]
            stack[level] = line.strip()
        else:
            body.append(line)
    flush()

    if not sections:
        return _split_with_overlap(text, chunk_size, overlap)

    chunks: list[str] = []
    for path, body_text in sections:
        prefix = f"{path}\n" if path else ""
        budget = max(80, chunk_size - len(prefix)) if prefix else chunk_size
        for piece in _split_with_overlap(body_text, budget, overlap):
            if piece.strip():
                chunks.append(prefix + piece)
    return chunks


def _cosine(a: list[float], b: list[float]) -> float:
    va = np.asarray(a, dtype=np.float32)
    vb = np.asarray(b, dtype=np.float32)
    denom = float(np.linalg.norm(va) * np.linalg.norm(vb)) or 1.0
    return float(va @ vb) / denom


def semantic_merge(
    chunks: list[str], embed_fn, max_chunks: int | None = None
) -> list[str]:
    """语义分块（可选，成本较高）：相邻块向量相似度高于中位数则合并。

    embed_fn 为可注入的批量向量函数（如 llm.embed），便于测试与降级。
    块数超过 max_chunks 时跳过，避免超大文档产生过量调用。
    """
    if len(chunks) <= 2:
        return chunks
    if max_chunks is not None and len(chunks) > max_chunks:
        return chunks

    vectors = embed_fn(chunks)
    if len(vectors) != len(chunks):
        return chunks

    sims = [_cosine(vectors[i], vectors[i + 1]) for i in range(len(chunks) - 1)]
    threshold = float(np.median(sims))

    merged = [chunks[0]]
    for idx, sim in enumerate(sims):
        if sim >= threshold:
            merged[-1] = merged[-1] + "\n" + chunks[idx + 1]
        else:
            merged.append(chunks[idx + 1])
    return merged
