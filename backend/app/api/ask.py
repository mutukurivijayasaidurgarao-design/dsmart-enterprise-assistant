import logging
from datetime import date, datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field

from .auth import current_user
from ..db import connection
from ..services.router import choose_route
from ..services.llm import generate_sql, generate_answer, ModelError
from ..services.sql_guard import validate_and_limit_sql, SQLRejected
from ..services.documents import retrieve_chunks

router = APIRouter()
logger = logging.getLogger(__name__)

class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=1500)


def json_value(value):
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    return value


def run_readonly_query(query: str):
    with connection(readonly=True) as conn:
        with conn.cursor() as cur:
            cur.execute(query)
            columns = [d.name for d in cur.description]
            return [
                {
                    columns[i]: json_value(value)
                    for i, value in enumerate(row)
                }
                for row in cur.fetchall()
            ]


@router.post("/ask")
def ask(
    body: AskRequest,
    user=Depends(current_user),
    model_api_key: str | None = Header(
        default=None,
        alias="X-Model-Api-Key",
    ),
):
    if not model_api_key or not model_api_key.strip():
        raise HTTPException(
            status_code=400,
            detail="Model API key is required. Add your provider key in Settings.",
        )

    route = choose_route(body.question)
    query = None
    rows = []
    sources = []

    try:
        if route in ("sql", "hybrid"):
            try:
                candidate = generate_sql(body.question, model_api_key)
            except ModelError as exc:
                raise HTTPException(
                    status_code=502,
                    detail=f"SQL generation failed: {exc}",
                ) from exc

            try:
                query = validate_and_limit_sql(candidate)
            except SQLRejected as exc:
                raise HTTPException(
                    status_code=422,
                    detail=f"Generated SQL was rejected: {exc}",
                )

            try:
                rows = run_readonly_query(query)
            except Exception:
                logger.exception("Read-only SQL execution failed")
                raise HTTPException(
                    status_code=422,
                    detail="The validated read-only query could not be executed. Please rephrase the question.",
                )

        if route in ("documents", "hybrid"):
            sources = retrieve_chunks(body.question, user["id"])

        try:
            generated = generate_answer(
                body.question,
                route,
                rows,
                sources,
                model_api_key,
            )
        except ModelError as exc:
            raise HTTPException(
                status_code=502,
                detail=f"Final answer generation failed: {exc}",
            ) from exc

        return {
            "route": route,
            "answer": generated["answer"],
            "sql": query,
            "rows": rows,
            "sources": [
                {
                    "document": s["document"],
                    "excerpt": s["excerpt"],
                }
                for s in sources
            ],
            "missing": generated["missing"],
        }

    except ModelError as exc:
        raise HTTPException(status_code=502, detail=str(exc))
