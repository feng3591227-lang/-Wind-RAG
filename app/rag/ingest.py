import hashlib
from pathlib import Path

from .. import cache, config, llm
from ..db import SessionLocal
from ..models import Chunk, Document
from .normalizer import clean_text
from .parser import parse_document
from .splitter import semantic_merge, split_text_structured


def _content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _contextual_summary(filename: str, chunk: str) -> str:
    """为单个块生成上下文概括（失败返回空串，静默降级）。"""
    prompt = (
        f"下面是文档《{filename}》中的一个片段。请用一句不超过 30 字的陈述概括"
        "该片段所属的章节与主题，用于提升检索效果。只输出一句概括，不要回答内容。\n\n"
        f"片段：\n{chunk[:400]}"
    )
    try:
        return llm.complete(prompt, system="你是文档结构化助手，仅输出一句概括。")
    except Exception:  # noqa: BLE001
        return ""


def process_document(doc_id: int) -> None:
    """后台任务：清洗 -> 分块 -> 上下文摘要 -> embedding -> 写入 chunk。

    增量策略：按 chunk 文本 SHA256 与旧版本对比，内容未变的块直接复用
    旧向量与上下文摘要，仅为新增/变更的块调用模型，降低重复成本。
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
        text = clean_text(parse_document(path))
        chunks = split_text_structured(
            text,
            config.CHUNK_SIZE,
            config.CHUNK_OVERLAP,
            title_aware=config.TITLE_AWARE,
        )
        if config.SEMANTIC_CHUNKING:
            chunks = semantic_merge(
                chunks, llm.embed, max_chunks=config.SEMANTIC_MAX_CHUNKS
            )
        if not chunks:
            raise ValueError("文档解析后没有可用文本")

        hashes = [_content_hash(chunk) for chunk in chunks]
        old_rows = (
            db.query(Chunk.content_hash, Chunk.embedding, Chunk.context)
            .filter(Chunk.doc_id == doc.id)
            .all()
        )
        old_map = {h: (emb, ctx) for h, emb, ctx in old_rows if h}

        reuse = sum(1 for h in hashes if h in old_map)
        need_idx = [i for i, h in enumerate(hashes) if h not in old_map]

        contexts: list[str] = ["" for _ in chunks]
        if config.CONTEXTUAL_CHUNKING:
            for i in need_idx:
                if i >= config.CONTEXTUAL_MAX_CHUNKS:
                    break
                contexts[i] = _contextual_summary(doc.filename, chunks[i])

        need_texts = [
            f"{contexts[i]}\n{chunks[i]}" if contexts[i] else chunks[i]
            for i in need_idx
        ]
        new_vectors = llm.embed(need_texts) if need_texts else []
        if len(new_vectors) != len(need_idx):
            raise RuntimeError("Embedding 返回结果数量与请求不一致")

        vectors: list[list] = []
        final_contexts: list[str | None] = []
        new_iter = iter(new_vectors)
        for i, h in enumerate(hashes):
            if h in old_map:
                emb, ctx = old_map[h]
                vectors.append(emb)
                final_contexts.append(ctx)
            else:
                vectors.append(next(new_iter))
                final_contexts.append(contexts[i] or None)

        db.query(Chunk).filter(Chunk.doc_id == doc.id).delete(synchronize_session=False)
        for seq, (content, content_hash, context, vector) in enumerate(
            zip(chunks, hashes, final_contexts, vectors)
        ):
            db.add(
                Chunk(
                    kb_id=doc.kb_id,
                    doc_id=doc.id,
                    seq=seq,
                    content=content,
                    content_hash=content_hash,
                    context=context,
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
