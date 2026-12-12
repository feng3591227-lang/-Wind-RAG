from dataclasses import asdict, dataclass, replace
from typing import Protocol

import numpy as np
from sqlalchemy import text
from sqlalchemy.orm import Session

from .. import cache, config, llm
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


def _filenames(db: Session, kb_id: int) -> dict[int, str]:
    rows = (
        db.query(Document.id, Document.filename)
        .filter(Document.kb_id == kb_id)
        .all()
    )
    return {row.id: row.filename for row in rows}


def _chunk_rows(db: Session, kb_id: int) -> list[dict]:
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
    return [
        {
            "id": row.id,
            "doc_id": row.doc_id,
            "seq": row.seq,
            "content": row.content,
            "embedding": row.embedding,
        }
        for row in rows
    ]


class VectorRetriever:
    """纯向量检索：chunk 向量存 MySQL(JSON)，查询时在内存做余弦相似度。
    查询向量走 llm.embed 的 Redis 缓存，重复问题零网络开销。
    """

    def retrieve(
        self, db: Session, kb_id: int, query: str, top_k: int = 5
    ) -> list[RetrievedChunk]:
        rows = _chunk_rows(db, kb_id)
        if not rows:
            return []
        query_vec = np.asarray(llm.embed([query])[0], dtype=np.float32)
        matrix = np.asarray([row["embedding"] for row in rows], dtype=np.float32)
        scores = self._cosine(matrix, query_vec)
        top_indices = np.argsort(-scores)[:top_k]
        filenames = _filenames(db, kb_id)
        results: list[RetrievedChunk] = []
        for idx in top_indices:
            row = rows[int(idx)]
            results.append(
                RetrievedChunk(
                    chunk_id=row["id"],
                    doc_id=row["doc_id"],
                    filename=filenames.get(row["doc_id"], "未知文档"),
                    seq=row["seq"],
                    content=row["content"],
                    score=float(scores[int(idx)]),
                )
            )
        return results

    @staticmethod
    def _cosine(matrix: np.ndarray, query_vec: np.ndarray) -> np.ndarray:
        query_norm = float(np.linalg.norm(query_vec)) or 1.0
        row_norms = np.linalg.norm(matrix, axis=1)
        row_norms[row_norms == 0] = 1.0
        return (matrix @ query_vec) / (row_norms * query_norm)


class KeywordRetriever:
    """基于 MySQL 全文索引的关键词检索（中文 ngram），非 MySQL 环境自动降级为空结果。"""

    def retrieve(
        self, db: Session, kb_id: int, query: str, top_k: int = 5
    ) -> list[RetrievedChunk]:
        if db.get_bind().dialect.name != "mysql":
            return []
        rows = self._search(db, kb_id, query, top_k)
        if not rows:
            return []
        filenames = _filenames(db, kb_id)
        return [
            RetrievedChunk(
                chunk_id=row["id"],
                doc_id=row["doc_id"],
                filename=filenames.get(row["doc_id"], "未知文档"),
                seq=row["seq"],
                content=row["content"],
                score=float(row["score"]),
            )
            for row in rows
        ]

    @staticmethod
    def _search(db: Session, kb_id: int, query: str, top_k: int) -> list[dict]:
        sql = text(
            """
            SELECT c.id, c.doc_id, c.seq, c.content,
                   MATCH(c.content) AGAINST (:q IN NATURAL LANGUAGE MODE) AS score
            FROM chunk c
            WHERE c.kb_id = :kb
              AND MATCH(c.content) AGAINST (:q IN NATURAL LANGUAGE MODE)
            ORDER BY score DESC
            LIMIT :k
            """
        )
        try:
            rows = db.execute(sql, {"kb": kb_id, "q": query, "k": top_k}).mappings().all()
        except Exception:
            return []
        return [
            {
                "id": row["id"],
                "doc_id": row["doc_id"],
                "seq": row["seq"],
                "content": row["content"],
                "score": row["score"],
            }
            for row in rows
        ]


class HybridRetriever:
    """向量 + 关键词混合检索，经 RRF 融合，再用百炼 Rerank 精排。

    检索结果按知识库版本号缓存到 Redis；文档增删/更新后版本递增，旧缓存失效。
    """

    def __init__(self) -> None:
        self.vector = VectorRetriever()
        self.keyword = KeywordRetriever()

    def retrieve(
        self, db: Session, kb_id: int, query: str, top_k: int = 5
    ) -> list[RetrievedChunk]:
        cached = cache.get_retrieval(kb_id, "hybrid", query, top_k)
        if cached is not None:
            return [RetrievedChunk(**item) for item in cached]

        vector_hits = self.vector.retrieve(db, kb_id, query, config.VECTOR_TOP_K)
        keyword_hits = self.keyword.retrieve(db, kb_id, query, config.KEYWORD_TOP_K)
        fused = self._rrf(vector_hits, keyword_hits)

        if config.RERANK_ENABLED and fused:
            candidates = fused[: config.RERANK_CANDIDATES]
            ranked = llm.rerank(query, [c.content for c in candidates])
            if ranked:
                fused = [replace(candidates[i], score=float(s)) for i, s in ranked]
            fused = fused[:top_k]
        else:
            fused = fused[:top_k]

        payload = [asdict(chunk) for chunk in fused]
        cache.set_retrieval(kb_id, "hybrid", query, top_k, payload)
        return fused

    @staticmethod
    def _rrf(
        vector_hits: list[RetrievedChunk],
        keyword_hits: list[RetrievedChunk],
    ) -> list[RetrievedChunk]:
        scores: dict[int, float] = {}
        store: dict[int, RetrievedChunk] = {}

        def accumulate(hits: list[RetrievedChunk]) -> None:
            for rank, hit in enumerate(hits, start=1):
                scores[hit.chunk_id] = (
                    scores.get(hit.chunk_id, 0.0) + 1.0 / (config.RRF_K + rank)
                )
                store.setdefault(hit.chunk_id, hit)

        accumulate(vector_hits)
        accumulate(keyword_hits)

        ordered = sorted(scores.items(), key=lambda item: -item[1])
        return [replace(store[cid], score=round(s, 6)) for cid, s in ordered]


def get_retriever() -> Retriever:
    mode = config.RETRIEVER.lower()
    if mode == "keyword":
        return KeywordRetriever()
    if mode == "hybrid":
        return HybridRetriever()
    return VectorRetriever()
