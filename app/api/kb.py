import hashlib
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, UploadFile
from sqlalchemy import func
from sqlalchemy.orm import Session

from .. import cache, config
from ..db import get_db
from ..models import Chunk, ChatSession, Document, KnowledgeBase, Message
from ..rag.ingest import process_document
from ..schemas import DocumentOut, KbCreate, KbOut

router = APIRouter(prefix="/api", tags=["knowledge"])


def _kb_out(kb: KnowledgeBase, doc_count: int) -> KbOut:
    return KbOut(
        id=kb.id,
        name=kb.name,
        description=kb.description,
        created_at=kb.created_at,
        doc_count=doc_count,
    )


@router.get("/kb", response_model=list[KbOut])
def list_kbs(db: Session = Depends(get_db)):
    rows = (
        db.query(KnowledgeBase, func.count(Document.id))
        .outerjoin(Document, Document.kb_id == KnowledgeBase.id)
        .group_by(KnowledgeBase.id)
        .order_by(KnowledgeBase.id.desc())
        .all()
    )
    return [_kb_out(kb, count) for kb, count in rows]


@router.post("/kb", response_model=KbOut)
def create_kb(payload: KbCreate, db: Session = Depends(get_db)):
    kb = KnowledgeBase(name=payload.name.strip(), description=payload.description)
    db.add(kb)
    db.commit()
    db.refresh(kb)
    return _kb_out(kb, 0)


@router.delete("/kb/{kb_id}")
def delete_kb(kb_id: int, db: Session = Depends(get_db)):
    kb = db.get(KnowledgeBase, kb_id)
    if kb is None:
        raise HTTPException(status_code=404, detail="知识库不存在")

    docs = db.query(Document.id, Document.filename).filter(Document.kb_id == kb_id).all()
    session_ids = [
        row.id
        for row in db.query(ChatSession.id).filter(ChatSession.kb_id == kb_id).all()
    ]
    if session_ids:
        db.query(Message).filter(Message.session_id.in_(session_ids)).delete(
            synchronize_session=False
        )
        db.query(ChatSession).filter(ChatSession.id.in_(session_ids)).delete(
            synchronize_session=False
        )
    db.query(Chunk).filter(Chunk.kb_id == kb_id).delete(synchronize_session=False)
    db.query(Document).filter(Document.kb_id == kb_id).delete(synchronize_session=False)
    db.delete(kb)
    db.commit()

    for doc_id, filename in docs:
        path = config.UPLOAD_DIR / f"{doc_id}{Path(filename).suffix.lower()}"
        if path.exists():
            path.unlink()
    cache.bump_kb_version(kb_id)
    return {"ok": True}


@router.get("/kb/{kb_id}/documents", response_model=list[DocumentOut])
def list_documents(kb_id: int, db: Session = Depends(get_db)):
    return (
        db.query(Document)
        .filter(Document.kb_id == kb_id)
        .order_by(Document.id.desc())
        .all()
    )


@router.post("/kb/{kb_id}/documents", response_model=DocumentOut)
async def upload_document(
    kb_id: int,
    file: UploadFile,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    kb = db.get(KnowledgeBase, kb_id)
    if kb is None:
        raise HTTPException(status_code=404, detail="知识库不存在")

    filename = Path(file.filename or "unnamed").name
    ext = Path(filename).suffix.lower()
    if ext not in config.ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"不支持的格式 {ext}，仅支持 PDF/Word/TXT/Excel/Markdown",
        )

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="文件内容为空")
    file_hash = hashlib.sha256(content).hexdigest()

    existing = (
        db.query(Document)
        .filter(Document.kb_id == kb_id, Document.file_hash == file_hash)
        .first()
    )
    if existing is not None:
        # 之前因鉴权/网络等原因失败的文件，重新上传时自动重试
        if existing.status == "FAILED":
            existing.status = "PENDING"
            existing.error = None
            ext_saved = Path(existing.filename).suffix.lower()
            (config.UPLOAD_DIR / f"{existing.id}{ext_saved}").write_bytes(content)
            db.commit()
            background_tasks.add_task(process_document, existing.id)
            db.refresh(existing)
        return existing

    # 同名文档内容已变化：视为「更新」，复用文档记录并触发增量入库
    same_name = (
        db.query(Document)
        .filter(
            Document.kb_id == kb_id,
            Document.filename == filename,
            Document.file_hash != file_hash,
        )
        .first()
    )
    if same_name is not None:
        same_name.file_hash = file_hash
        same_name.status = "PENDING"
        same_name.error = None
        db.commit()
        (config.UPLOAD_DIR / f"{same_name.id}{ext}").write_bytes(content)
        background_tasks.add_task(process_document, same_name.id)
        db.refresh(same_name)
        return same_name

    doc = Document(
        kb_id=kb_id,
        filename=filename,
        file_hash=file_hash,
        status="PENDING",
        chunk_count=0,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)

    (config.UPLOAD_DIR / f"{doc.id}{ext}").write_bytes(content)
    background_tasks.add_task(process_document, doc.id)
    return doc


@router.delete("/documents/{doc_id}")
def delete_document(doc_id: int, db: Session = Depends(get_db)):
    doc = db.get(Document, doc_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="文档不存在")
    ext = Path(doc.filename).suffix.lower()
    db.query(Chunk).filter(Chunk.doc_id == doc.id).delete(synchronize_session=False)
    db.delete(doc)
    db.commit()

    path = config.UPLOAD_DIR / f"{doc_id}{ext}"
    if path.exists():
        path.unlink()
    cache.bump_kb_version(doc.kb_id)
    return {"ok": True}
