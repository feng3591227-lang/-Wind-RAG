import re

_SEPARATORS = ["\n\n", "\n", "。", "！", "？", "；", "，", " ", ""]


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


def split_text(text: str, chunk_size: int = 500, overlap: int = 80) -> list[str]:
    text = re.sub(r"\r\n?", "\n", text)
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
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
