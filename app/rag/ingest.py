from pathlib import Path

from .. import config, llm
from ..db import SessionLocal
from ..models import Chunk, Document
from .parser import parse_document
from .splitter import split_text


def process_document(doc_id: int) -> None:
    """后台任务：解析 -> 分块 -> embedding -> 写入 chunk。"""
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

        embeddings = llm.embed(chunks)

        db.query(Chunk).filter(Chunk.doc_id == doc.id).delete()
        for seq, (content, vector) in enumerate(zip(chunks, embeddings)):
            db.add(
                Chunk(
                    kb_id=doc.kb_id,
                    doc_id=doc.id,
                    seq=seq,
                    content=content,
                    embedding=vector,
                )
            )
        doc.chunk_count = len(chunks)
        doc.status = "READY"
        doc.error = None
        db.commit()
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        failed = db.get(Document, doc_id)
        if failed is not None:
            failed.status = "FAILED"
            failed.error = str(exc)[:500]
            db.commit()
    finally:
        db.close()
