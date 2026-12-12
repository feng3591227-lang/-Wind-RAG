from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import config
from .api import chat, kb
from .db import Base, engine, ensure_database, ensure_fulltext_index, ensure_schema
from .identity import models as identity_models  # noqa: F401  确保建表
from .identity.deps import require_user
from .identity.router import router as auth_router

ensure_database()
Base.metadata.create_all(bind=engine)
ensure_schema()
ensure_fulltext_index()

app = FastAPI(title="Wind RAG", version="0.1.0")

origins = ["*"] if config.CORS_ORIGINS.strip() == "*" else [
    o.strip() for o in config.CORS_ORIGINS.split(",") if o.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(kb.router, dependencies=[Depends(require_user)])
app.include_router(chat.router, dependencies=[Depends(require_user)])


@app.get("/health")
def health():
    return {"status": "ok"}


dist_dir = config.BASE_DIR / "frontend" / "dist"
if dist_dir.exists():
    assets_dir = dist_dir / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa_fallback(full_path: str):
        if full_path.startswith("api/") or full_path in {"health", "docs", "openapi.json"}:
            raise HTTPException(status_code=404, detail="Not Found")
        candidate = (dist_dir / full_path).resolve()
        if full_path and candidate.is_file() and dist_dir.resolve() in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(dist_dir / "index.html")
