import hashlib
import uuid
from psycopg.errors import UniqueViolation
from pathlib import Path
from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile
from .auth import current_user
from ..config import STORAGE_DIR, MAX_UPLOAD_BYTES
from ..db import connection
from ..services.documents import index_document

router = APIRouter()
ALLOWED = {".txt", ".pdf"}

@router.post("/documents", status_code=202)
def upload_document(background_tasks: BackgroundTasks, file: UploadFile = File(...), user=Depends(current_user)):
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in ALLOWED:
        raise HTTPException(status_code=415, detail="Only PDF and TXT files are supported.")
    content = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="File exceeds the 10 MB upload limit.")
    if not content:
        raise HTTPException(status_code=400, detail="The uploaded file is empty.")
    digest = hashlib.sha256(content).hexdigest()
    with connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id,status FROM documents WHERE owner_user_id=%s AND content_sha256=%s", (user["id"], digest))
            existing = cur.fetchone()
            if existing:
                return {"id": str(existing[0]), "status": existing[1], "duplicate": True}
    STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    doc_id = str(uuid.uuid4())
    safe_name = Path(file.filename).name[:180]
    target = STORAGE_DIR / f"{doc_id}{suffix}"
    target.write_bytes(content)
    try:
        with connection() as conn:
            with conn.cursor() as cur:
                cur.execute("INSERT INTO documents(id,file_name,content_sha256,storage_path,owner_user_id,is_shared,status) VALUES (%s,%s,%s,%s,%s,FALSE,'uploaded')", (doc_id, safe_name, digest, str(target), user["id"]))
                cur.execute("INSERT INTO processing_jobs(document_id,status) VALUES (%s,'queued')", (doc_id,))
    except UniqueViolation:
        target.unlink(missing_ok=True)
        with connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT id,status FROM documents WHERE owner_user_id=%s AND content_sha256=%s", (user["id"], digest))
                existing = cur.fetchone()
        if existing:
            return {"id": str(existing[0]), "status": existing[1], "duplicate": True}
        raise
    except Exception:
        target.unlink(missing_ok=True)
        raise
    background_tasks.add_task(index_document, doc_id, target)
    return {"id": doc_id, "status": "uploaded", "duplicate": False}

@router.get("/documents")
def list_documents(user=Depends(current_user)):
    with connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id,file_name,status,error_message,created_at FROM documents WHERE owner_user_id=%s ORDER BY created_at DESC", (user["id"],))
            rows = cur.fetchall()
    return [{"id": str(r[0]), "file_name": r[1], "status": r[2], "error": r[3], "created_at": r[4].isoformat()} for r in rows]

@router.get("/documents/{document_id}")
def document_status(document_id: str, user=Depends(current_user)):
    with connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id,file_name,status,error_message,created_at FROM documents WHERE id=%s AND owner_user_id=%s", (document_id, user["id"]))
            row = cur.fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Document not found.")
    return {"id": str(row[0]), "file_name": row[1], "status": row[2], "error": row[3], "created_at": row[4].isoformat()}
