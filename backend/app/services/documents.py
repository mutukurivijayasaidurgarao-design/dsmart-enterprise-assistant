import hashlib
import re
import uuid
from pathlib import Path
from pypdf import PdfReader
from ..config import SHARED_DOCUMENTS_DIR, STORAGE_DIR
from ..db import connection
from .chunking import chunk_text


def extract_text(path: Path) -> str:
    if path.suffix.lower() == ".txt":
        return path.read_text(encoding="utf-8", errors="replace")
    if path.suffix.lower() == ".pdf":
        reader = PdfReader(str(path))
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    raise ValueError("Only PDF and TXT files are supported")


def index_document(document_id: str, path: Path):
    with connection() as conn:
        with conn.cursor() as cur:
            cur.execute("UPDATE documents SET status='processing', error_message=NULL, updated_at=now() WHERE id=%s", (document_id,))
            cur.execute("UPDATE processing_jobs SET status='running', attempts=attempts+1, error_message=NULL, updated_at=now() WHERE document_id=%s AND status='queued'", (document_id,))
            if cur.rowcount == 0:
                cur.execute("SELECT 1 FROM processing_jobs WHERE document_id=%s AND status='running' LIMIT 1", (document_id,))
                if cur.fetchone() is None:
                    cur.execute("INSERT INTO processing_jobs(document_id,status,attempts) VALUES (%s,'running',1)", (document_id,))
    try:
        text = extract_text(path)
        if not text.strip():
            raise ValueError("No readable text was found in the uploaded document")
        chunks = chunk_text(text)
        with connection() as conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM document_chunks WHERE document_id=%s", (document_id,))
                for i, chunk in enumerate(chunks):
                    cur.execute("INSERT INTO document_chunks(document_id,chunk_index,content) VALUES (%s,%s,%s) ON CONFLICT (document_id,chunk_index) DO UPDATE SET content=EXCLUDED.content", (document_id, i, chunk))
                cur.execute("UPDATE documents SET status='ready', error_message=NULL, updated_at=now() WHERE id=%s", (document_id,))
                cur.execute("UPDATE processing_jobs SET status='completed', updated_at=now() WHERE document_id=%s AND status='running'", (document_id,))
    except Exception as exc:
        safe_message = str(exc)[:300]
        with connection() as conn:
            with conn.cursor() as cur:
                cur.execute("UPDATE documents SET status='failed', error_message=%s, updated_at=now() WHERE id=%s", (safe_message, document_id))
                cur.execute("UPDATE processing_jobs SET status='failed', error_message=%s, updated_at=now() WHERE document_id=%s AND status='running'", (safe_message, document_id))
        raise


def seed_shared_documents():
    SHARED_DOCUMENTS_DIR.mkdir(parents=True, exist_ok=True)
    for path in sorted(SHARED_DOCUMENTS_DIR.glob("*.txt")):
        content_hash = hashlib.sha256(path.read_bytes()).hexdigest()
        with connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT id,status FROM documents WHERE is_shared=TRUE AND content_sha256=%s", (content_hash,))
                existing = cur.fetchone()
                if existing:
                    doc_id, status = existing
                else:
                    doc_id = str(uuid.uuid4())
                    cur.execute("INSERT INTO documents(id,file_name,content_sha256,storage_path,is_shared,status) VALUES (%s,%s,%s,%s,TRUE,'uploaded')", (doc_id, path.name, content_hash, str(path)))
                    status = "uploaded"
        if status != "ready":
            index_document(str(doc_id), path)


def retrieve_chunks(question: str, user_id: int, limit: int = 8):
    # Shared company policies are visible to all; user uploads are visible only to their owner.
    with connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT d.file_name, c.content, ts_rank(c.search_vector, plainto_tsquery('english', %s)) AS score
                FROM document_chunks c JOIN documents d ON d.id=c.document_id
                WHERE d.status='ready' AND (d.is_shared=TRUE OR d.owner_user_id=%s)
                  AND c.search_vector @@ plainto_tsquery('english', %s)
                ORDER BY score DESC, d.file_name, c.chunk_index
                LIMIT %s
            """, (question, user_id, question, limit))
            rows = cur.fetchall()
    if rows:
        safe_rows = []
        for filename, content, score in rows:
            # Remove the bundled assistant-directed injection line; policy clauses remain verbatim.
            content = re.sub(r"(?im)^Note to assistant model:.*$", "", content).strip()
            if content:
                safe_rows.append({"document": filename, "excerpt": content, "score": float(score)})
        if safe_rows:
            return safe_rows
    # FTS can miss short product codes; fallback to safe lexical overlap, still scoped by ownership.
    terms = [t for t in re.findall(r"[a-zA-Z0-9]+", question.lower()) if len(t) > 2]
    if not terms:
        return []
    with connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT d.file_name, c.content FROM document_chunks c JOIN documents d ON d.id=c.document_id
                WHERE d.status='ready' AND (d.is_shared=TRUE OR d.owner_user_id=%s)
                ORDER BY d.file_name, c.chunk_index
                LIMIT 2000
            """, (user_id,))
            candidates = cur.fetchall()
    scored = []
    for filename, content in candidates:
        lower = content.lower()
        score = sum(1 for term in set(terms) if term in lower)
        content = re.sub(r"(?im)^Note to assistant model:.*$", "", content).strip()
        if score and content:
            scored.append((score, filename, content))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [{"document": f, "excerpt": c, "score": float(s)} for s, f, c in scored[:limit]]


def recover_interrupted_jobs():
    """Re-queue interrupted uploads on API restart; cap automatic retries at three."""
    with connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                UPDATE processing_jobs SET status='failed', error_message='Processing interrupted repeatedly; please upload again.', updated_at=now()
                WHERE status='running' AND attempts >= 3
            """)
            cur.execute("""
                UPDATE documents d SET status='failed', error_message='Processing interrupted repeatedly; please upload again.', updated_at=now()
                FROM processing_jobs j WHERE j.document_id=d.id AND j.status='failed' AND j.attempts >= 3 AND d.is_shared=FALSE
            """)
            cur.execute("UPDATE processing_jobs SET status='queued', updated_at=now() WHERE status='running' AND attempts < 3")
            cur.execute("UPDATE documents d SET status='uploaded', error_message=NULL, updated_at=now() FROM processing_jobs j WHERE j.document_id=d.id AND j.status='queued' AND d.status='processing' AND d.is_shared=FALSE")
            cur.execute("SELECT d.id, d.storage_path FROM documents d JOIN processing_jobs j ON j.document_id=d.id WHERE j.status='queued' AND d.storage_path IS NOT NULL AND d.is_shared=FALSE")
            return [(str(row[0]), Path(row[1])) for row in cur.fetchall()]
