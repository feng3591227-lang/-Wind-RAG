from dataclasses import dataclass
from typing import Protocol

import numpy as np
from sqlalchemy.orm import Session

from .. import config, llm
from ..models import Chunk, Document


@dataclass
class RetrievedChunk:
    chunk_id: int
    doc_id: int
    filename: str
    seq: int
    content: str
    score: float


class Retriever(Protocol):
    def retrieve(
        self, db: Session, kb_id: int, query: str, top_k: int = 5
    ) -> list[RetrievedChunk]: ...


class VectorRetriever:
    """纯向量检索：chunk 向量存 MySQL(JSON)，查询时在内存做余弦相似度。"""

    def retrieve(
        self, db: Session, kb_id: int, query: str, top_k: int = 5
    ) -> list[RetrievedChunk]:
        rows = (
            db.query(
                Chunk.id,
                Chunk.doc_id,
                Chunk.seq,
                Chunk.content,
                Chunk.embedding,
            )
            .filter(Chunk.kb_id == kb_id)
            .all()
        )
        if not rows:
            return []

        query_vec = np.asarray(llm.embed([query])[0], dtype=np.float32)
        matrix = np.asarray([row.embedding for row in rows], dtype=np.float32)

        query_norm = float(np.linalg.norm(query_vec)) or 1.0
        row_norms = np.linalg.norm(matrix, axis=1)
        row_norms[row_norms == 0] = 1.0
        scores = (matrix @ query_vec) / (row_norms * query_norm)

        top_indices = np.argsort(-scores)[:top_k]
        filenames = dict(
            db.query(Document.id, Document.filename)
            .filter(Document.kb_id == kb_id)
            .all()
        )
        results: list[RetrievedChunk] = []
        for idx in top_indices:
            row = rows[int(idx)]
            results.append(
                RetrievedChunk(
                    chunk_id=row.id,
                    doc_id=row.doc_id,
                    filename=filenames.get(row.doc_id, "未知文档"),
                    seq=row.seq,
                    content=row.content,
                    score=float(scores[int(idx)]),
                )
            )
        return results


def get_retriever() -> Retriever:
    """检索器工厂：后续可在此接入关键词 / 混合检索，不影响上层调用。"""
    if config.RETRIEVER in {"keyword", "hybrid"}:
        # 预留：关键词或混合检索实现后可在此返回对应 Retriever
        return VectorRetriever()
    return VectorRetriever()
