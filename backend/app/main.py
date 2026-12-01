from contextlib import asynccontextmanager
import asyncio
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from .config import CORS_ORIGINS
from .db import initialize_database
from .services.documents import seed_shared_documents, recover_interrupted_jobs, index_document
from .api.ask import router as ask_router
from .api.documents import router as documents_router

@asynccontextmanager
async def lifespan(app: FastAPI):
    initialize_database()
    seed_shared_documents()
    # Resume queued or interrupted document indexing after a process restart.
    for document_id, path in recover_interrupted_jobs():
        asyncio.create_task(asyncio.to_thread(index_document, document_id, path))
    yield

app = FastAPI(title="DSmart Enterprise Assistant", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Model-Api-Key"],
)
app.include_router(ask_router)
app.include_router(documents_router)
static_dir = Path(__file__).resolve().parent.parent / "static"
app.mount("/static", StaticFiles(directory=static_dir), name="static")

@app.get("/health")
def health():
    return {"status": "ok", "service": "dsmart-enterprise-assistant"}

@app.get("/")
def home():
    return FileResponse(static_dir / "index.html")
