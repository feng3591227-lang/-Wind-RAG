import json
from collections.abc import Iterator

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from .. import config, llm
from ..db import SessionLocal, get_db
from ..identity.deps import require_user
from ..identity.models import User
from ..models import ChatSession, Chunk, KnowledgeBase, Message
from ..rag.retrieve import RetrievedChunk, get_retriever
from ..schemas import ChatRequest, Citation, MessageOut, SessionOut

router = APIRouter(prefix="/api/chat", tags=["chat"])

HISTORY_LIMIT = 6

SYSTEM_PROMPT = (
    "你是一个严谨的企业知识库问答助手。请严格依据用户提供的「参考资料」回答问题，"
    "不要编造资料之外的内容；如果资料不足以回答，请明确说明「根据现有资料无法回答」。"
    "引用资料时，在句末用 [1]、[2] 这样的编号标注来源。回答要简洁、准确、条理清晰。"
)


def _sse(payload: dict) -> str:
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


def _expand_content(db: Session, chunk: RetrievedChunk) -> str:
    """父子块扩展：将命中块与同文档相邻块拼接，给模型更完整上下文。"""
    if not config.PARENT_EXPAND:
        return chunk.content
    rows = (
        db.query(Chunk.content)
        .filter(
            Chunk.doc_id == chunk.doc_id,
            Chunk.seq.between(chunk.seq - 1, chunk.seq + 1),
        )
        .order_by(Chunk.seq)
        .all()
    )
    joined = "\n".join(row.content for row in rows)
    if config.PARENT_EXPAND_CHARS > 0:
        joined = joined[: config.PARENT_EXPAND_CHARS]
    return joined or chunk.content


def _build_messages(
    history: list[Message],
    chunks_with_ctx: list[tuple[RetrievedChunk, str]],
    question: str,
) -> list[dict]:
    refs = [
        f"[{idx}] 来源：{chunk.filename}（片段 {chunk.seq + 1}）\n{ctx}"
        for idx, (chunk, ctx) in enumerate(chunks_with_ctx, start=1)
    ]
    messages: list[dict] = [{"role": "system", "content": SYSTEM_PROMPT}]
    messages.extend({"role": m.role, "content": m.content} for m in history)
    messages.append(
        {
            "role": "user",
            "content": "参考资料：\n"
            + "\n\n".join(refs)
            + f"\n\n用户问题：{question}",
        }
    )
    return messages


@router.post("")
def chat(
    payload: ChatRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
):
    kb = db.get(KnowledgeBase, payload.kb_id)
    if kb is None:
        raise HTTPException(status_code=404, detail="知识库不存在")

    question = payload.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="问题不能为空")

    if payload.session_id is not None:
        session = db.get(ChatSession, payload.session_id)
        if session is None or session.user_id != user.id:
            raise HTTPException(status_code=404, detail="会话不存在")
    else:
        session = ChatSession(kb_id=payload.kb_id, user_id=user.id, title=question[:40])
        db.add(session)
        db.commit()
        db.refresh(session)

    history = (
        db.query(Message)
        .filter(Message.session_id == session.id)
        .order_by(Message.id.desc())
        .limit(HISTORY_LIMIT)
        .all()
    )
    history.reverse()

    db.add(Message(session_id=session.id, role="user", content=question))
    db.commit()

    session_id = session.id
    kb_id = payload.kb_id

    def event_stream() -> Iterator[str]:
        stream_db = SessionLocal()
        try:
            retriever = get_retriever()
            chunks = retriever.retrieve(stream_db, kb_id, question, config.TOP_K)
            chunks_with_ctx = [(c, _expand_content(stream_db, c)) for c in chunks]
            yield _sse({"type": "session", "session_id": session_id})

            if not chunks:
                answer = "根据当前知识库检索不到与该问题相关的内容，暂时无法回答。请先上传相关资料后再试。"
                yield _sse({"type": "token", "content": answer})
                stream_db.add(
                    Message(
                        session_id=session_id,
                        role="assistant",
                        content=answer,
                        citations=[],
                    )
                )
                stream_db.commit()
                yield _sse({"type": "done", "citations": []})
                return

            messages = _build_messages(history, chunks_with_ctx, question)
            pieces: list[str] = []
            for token in llm.chat_stream(messages):
                pieces.append(token)
                yield _sse({"type": "token", "content": token})

            answer = "".join(pieces)
            citations = [
                Citation(
                    index=idx,
                    doc_id=chunk.doc_id,
                    filename=chunk.filename,
                    seq=chunk.seq,
                    score=round(chunk.score, 4),
                    snippet=chunk.content[:200],
                ).model_dump()
                for idx, chunk in enumerate(chunks, start=1)
            ]
            stream_db.add(
                Message(
                    session_id=session_id,
                    role="assistant",
                    content=answer,
                    citations=citations,
                )
            )
            stream_db.commit()
            yield _sse({"type": "done", "citations": citations})
        except Exception as exc:  # noqa: BLE001
            yield _sse({"type": "error", "message": str(exc)})
        finally:
            stream_db.close()

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/sessions", response_model=list[SessionOut])
def list_sessions(
    kb_id: int = Query(...),
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
):
    return (
        db.query(ChatSession)
        .filter(ChatSession.kb_id == kb_id, ChatSession.user_id == user.id)
        .order_by(ChatSession.id.desc())
        .all()
    )


@router.get("/sessions/{session_id}/messages", response_model=list[MessageOut])
def list_messages(
    session_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
):
    session = db.get(ChatSession, session_id)
    if session is None or session.user_id != user.id:
        raise HTTPException(status_code=404, detail="会话不存在")
    return (
        db.query(Message)
        .filter(Message.session_id == session_id)
        .order_by(Message.id.asc())
        .all()
    )


@router.delete("/sessions/{session_id}")
def delete_session(
    session_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
):
    session = db.get(ChatSession, session_id)
    if session is None or session.user_id != user.id:
        raise HTTPException(status_code=404, detail="会话不存在")
    db.query(Message).filter(Message.session_id == session_id).delete(
        synchronize_session=False
    )
    db.delete(session)
    db.commit()
    return {"ok": True}
