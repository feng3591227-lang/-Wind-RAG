import hashlib
from pathlib import Path

from .. import cache, config, llm
from ..db import SessionLocal
from ..models import Chunk, Document
from .parser import parse_document
from .splitter import split_text


def _content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def process_document(doc_id: int) -> None:
    """后台任务：解析 -> 分块 -> embedding -> 写入 chunk。

    增量策略：按 chunk 文本的 SHA256 与旧版本对比，内容未变的块直接复用旧向量，
    仅为新增/变更的块调用 embedding，避免文档更新时全量重建。
    """
    db = SessionLocal()
    try:
        doc = db.get(Document, doc_id)
        if doc is None:
            return
        doc.status = "PROCESSING"
        doc.error = None
        db.commit()

        ext = Path(doc.filename).suffix.lower()
        path = config.UPLOAD_DIR / f"{doc.id}{ext}"
        text = parse_document(path)
        chunks = split_text(text, config.CHUNK_SIZE, config.CHUNK_OVERLAP)
        if not chunks:
            raise ValueError("文档解析后没有可用文本")

        hashes = [_content_hash(chunk) for chunk in chunks]
        old_rows = (
            db.query(Chunk.content_hash, Chunk.embedding)
            .filter(Chunk.doc_id == doc.id)
            .all()
        )
        old_map = {h: emb for h, emb in old_rows if h}

        reuse = sum(1 for h in hashes if h in old_map)
        need_idx = [i for i, h in enumerate(hashes) if h not in old_map]
        need_texts = [chunks[i] for i in need_idx]
        new_vectors = llm.embed(need_texts) if need_texts else []
        if len(new_vectors) != len(need_idx):
            raise RuntimeError("Embedding 返回结果数量与请求不一致")

        new_iter = iter(new_vectors)
        vectors = [old_map[h] if h in old_map else next(new_iter) for h in hashes]

        db.query(Chunk).filter(Chunk.doc_id == doc.id).delete(synchronize_session=False)
        for seq, (content, content_hash, vector) in enumerate(
            zip(chunks, hashes, vectors)
        ):
            db.add(
                Chunk(
                    kb_id=doc.kb_id,
                    doc_id=doc.id,
                    seq=seq,
                    content=content,
                    content_hash=content_hash,
                    embedding=vector,
                )
            )
        doc.chunk_count = len(chunks)
        doc.status = "READY"
        doc.error = None
        db.commit()

        cache.bump_kb_version(doc.kb_id)
        print(
            f"[ingest] doc={doc.id} chunks={len(chunks)} "
            f"reused={reuse} embedded={len(need_idx)}"
        )
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        failed = db.get(Document, doc_id)
        if failed is not None:
            failed.status = "FAILED"
            failed.error = str(exc)[:500]
            db.commit()
    finally:
        db.close()
