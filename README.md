# DSmart Enterprise Assistant — Take-home

A small evidence-grounded web application for answering store questions from (1) the supplied PostgreSQL seed data and (2) six shared company policy documents. It has a FastAPI backend and a simple browser UI served by the same service.

> **Implementation note:** the supplied policy corpus is indexed with PostgreSQL full-text search (`tsvector` + GIN), rather than embeddings. The brief explicitly permits embedding **or indexing** chunks. This means background uploads do not need an LLM key and the reviewer's model key is never persisted for a worker.

## 1. Run locally

Requirements: Docker Desktop with Docker Compose. No separate Python or Node installation is needed for the containerized run.

```bash
docker compose up --build -d
```

Open:

- Frontend: http://localhost:8000
- API docs: http://localhost:8000/docs
- Health: http://localhost:8000/health

The database is exposed on `localhost:54329`. The first startup loads the original `seed/` files, creates the application tables and read-only SQL role, and indexes the six shared policy TXT files. Initial startup can take a minute. View logs with `docker compose logs -f api` and stop with `docker compose down`.

To reset the seed database and all uploaded files:

```bash
docker compose down -v
docker compose up --build -d
```

Optional: copy `.env.example` to `.env` and replace the local test keys/passwords before starting. Compose has development defaults so the one-command startup works without an `.env` file.

### Test credentials

| User | Username | Development API key |
|---|---|---|
| Reviewer 1 | `reviewer_one` | `dsmart-user-one-local` |
| Reviewer 2 | `reviewer_two` | `dsmart-user-two-local` |

These are local-only development keys. Override `USER_ONE_KEY` and `USER_TWO_KEY` in `.env` for any shared environment. Only SHA-256 hashes are stored in `app_users`.

### Model provider key

Paste your own **OpenAI API key** into the Model API key field in Settings. The app calls OpenAI Chat Completions with `gpt-4o-mini` for SQL generation and evidence-grounded answer composition. Configure `OPENAI_MODEL` and `OPENAI_BASE_URL` if using a compatible provider endpoint. The key is sent on each `/ask` request in `X-Model-Api-Key`, used in memory for that request, and is not stored or logged by the backend. The browser keeps it only in `sessionStorage` for the current session. There is no fallback key.

The document worker uses PostgreSQL full-text indexing, not embeddings, so uploads can be processed without a model key. This is the documented worker-key strategy for this implementation.

## 2. API usage

All endpoints except `/health` require `Authorization: Bearer <user-key>`. `/ask` additionally requires `X-Model-Api-Key`.

### `POST /ask`

```bash
curl -X POST http://localhost:8000/ask \
  -H 'Content-Type: application/json' \
  -H 'Authorization: Bearer dsmart-user-one-local' \
  -H 'X-Model-Api-Key: YOUR_OPENAI_API_KEY' \
  -d '{"question":"How many orders did Rahul Sharma place? Count every status."}'
```

Response shape:

```json
{
  "route": "sql",
  "answer": "Rahul Sharma placed 4 orders.",
  "sql": "SELECT ... LIMIT 200",
  "rows": [{"order_count": 4}],
  "sources": [],
  "missing": []
}
```

### `POST /documents`

Returns immediately with HTTP 202; processing continues in a FastAPI background task.

```bash
curl -X POST http://localhost:8000/documents \
  -H 'Authorization: Bearer dsmart-user-one-local' \
  -F 'file=@./my-policy.pdf'
```

### `GET /documents/:id`

```bash
curl http://localhost:8000/documents/REPLACE_WITH_DOCUMENT_UUID \
  -H 'Authorization: Bearer dsmart-user-one-local'
```

The UI also uses `GET /documents` to list the current user's uploads and refresh their statuses without a full-page reload.

## 3. Architecture (one-page view)

```mermaid
flowchart TD
  U[Browser UI] -->|Bearer user key| API[FastAPI service]
  API --> AUTH[User key hash lookup]
  AUTH --> ROUTER{Question router}
  ROUTER -->|SQL| GEN[LLM SQL generation]
  GEN --> VALID[SQL AST validator]
  VALID -->|approved SELECT only| RO[(PostgreSQL read-only role)]
  ROUTER -->|Documents| FTS[(PostgreSQL full-text chunk index)]
  ROUTER -->|Hybrid| GEN
  GEN --> VALID
  VALID --> RO
  ROUTER -->|Hybrid / Documents| FTS
  RO --> EVIDENCE[Retrieved database rows]
  FTS --> EVIDENCE
  EVIDENCE --> LLM[LLM answer composition]
  LLM --> RESP[Answer + SQL + rows + excerpts + missing]
  RESP --> U
  U -->|PDF / TXT upload| UP[Upload endpoint]
  UP --> META[(documents + processing_jobs)]
  UP --> WORKER[Background text extraction + chunking]
  WORKER --> CHUNKS[(document_chunks + GIN search index)]
```

- **SQL route:** question → SQL generation → AST validation → execution using the dedicated read-only role → result rows → grounded answer.
- **Documents route:** question → PostgreSQL full-text retrieval over shared policies and the user's own uploads → cited excerpts → grounded answer.
- **Hybrid route:** SQL retrieval and document retrieval both run; the answer identifies which evidence supports each fact.
- **Upload route:** authenticated upload → content hash/deduplication → `uploaded` → background extraction/chunking/indexing → `ready` or `failed`.
- **Hosting:** local all-in-one service is provided. Cloud frontend/backend/database URLs are not yet provisioned; see Deployment below.

## 4. Database schema added by this application

The four seed tables (`customers`, `products`, `orders`, `order_items`) are not modified. The app creates these four tables:

### `app_users`

```sql
CREATE TABLE app_users (
  id BIGSERIAL PRIMARY KEY,
  username TEXT NOT NULL UNIQUE,
  api_key_hash TEXT NOT NULL UNIQUE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
```

Indexes: unique indexes on `username` and `api_key_hash` (created by constraints). Frequent query: `SELECT id, username FROM app_users WHERE api_key_hash = $1` during bearer authentication.

### `documents`

```sql
CREATE TABLE documents (
  id UUID PRIMARY KEY,
  file_name TEXT NOT NULL,
  content_sha256 TEXT NOT NULL,
  storage_path TEXT,
  owner_user_id BIGINT REFERENCES app_users(id) ON DELETE CASCADE,
  is_shared BOOLEAN NOT NULL DEFAULT FALSE,
  status TEXT NOT NULL CHECK (status IN ('uploaded','processing','ready','failed')),
  error_message TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
```

Indexes: `(owner_user_id, created_at DESC)`, `(owner_user_id, content_sha256)`, unique partial `(owner_user_id, content_sha256)` for user uploads, and unique partial `(content_sha256)` for shared documents. Frequent query: list documents by `owner_user_id` ordered by `created_at DESC`; duplicate detection by owner and content hash.

### `document_chunks`

```sql
CREATE TABLE document_chunks (
  id BIGSERIAL PRIMARY KEY,
  document_id UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
  chunk_index INTEGER NOT NULL,
  content TEXT NOT NULL,
  search_vector TSVECTOR GENERATED ALWAYS AS (to_tsvector('english', content)) STORED,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE(document_id, chunk_index)
);
```

Indexes: GIN on `search_vector`; B-tree on `(document_id, chunk_index)`; unique `(document_id, chunk_index)`. Frequent query: `search_vector @@ plainto_tsquery('english', question)` joined to `documents`, filtered to shared documents or the authenticated owner.

### `processing_jobs`

```sql
CREATE TABLE processing_jobs (
  id BIGSERIAL PRIMARY KEY,
  document_id UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
  status TEXT NOT NULL CHECK (status IN ('queued','running','completed','failed')),
  attempts INTEGER NOT NULL DEFAULT 0,
  error_message TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
```

Index: `(status, created_at)`. Frequent query: find queued/running jobs during startup recovery and update job state after processing.

### SQL execution safety

The app bootstraps `assistant_reader` with `NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION`, grants it `CONNECT`, `USAGE` on `public`, and `SELECT` only on the four seed tables, and sets `default_transaction_read_only=on` plus a 5-second `statement_timeout`. Model SQL never uses the `app` superuser connection.

The validator parses PostgreSQL SQL with SQLGlot and rejects comments, semicolons/multiple statements, non-SELECT roots, CTEs, `SELECT INTO`, row locks, schema-qualified or non-allowlisted tables, and selected side-effect/admin functions. It applies a hard 200-row cap. Rejected SQL is not sent to PostgreSQL. The exact normalized SQL passed to the read-only connection is returned as `sql`.

## 5. Chunking strategy

- Chunk size: **900 characters**.
- Overlap: **120 characters**.
- Split preference: paragraph/sentence boundary near the target size.
- Index: PostgreSQL English `tsvector` with a GIN index; `ts_rank` ranks matching chunks. A bounded lexical fallback handles short product codes and queries that do not match the full-text parser. Assistant-directed lines such as the seeded `Note to assistant model:` injection are removed from retrieved excerpts before they reach the answer model; the system prompt also treats all document text as untrusted data.
- Scope: all six bundled company documents are shared; user-uploaded documents are filtered by the authenticated owner ID.

**Bad chunk example:** a chunk containing only `"The premium warranty lasts"` while the next chunk contains `"12 months from delivery and includes one replacement."` This separates the duration from its subject and can cause retrieval to miss the answer. The overlap and sentence/paragraph-aware splitting reduce this risk.

## 6. Failure handling

1. **Retrieval finds nothing:** the app returns an explicit evidence-not-found answer and a `missing` entry. It does not answer from general model knowledge.
2. **Model provider is down or times out:** `/ask` returns HTTP 502 with a readable provider-unavailable message. Provider response bodies are not echoed.
3. **Model key missing or invalid:** missing key returns HTTP 400; provider rejection returns HTTP 502 with a safe key-invalid message. No default key is used or persisted.
4. **Generated SQL is rejected:** return HTTP 422 with a concise validation reason. The rejected SQL is never executed. The UI displays the readable error.
5. **Worker crashes mid-document:** jobs remain `running`; on the next API startup, interrupted user-upload jobs are re-queued and retried. After three attempts they become `failed` with a short error. Indexing deletes/replaces the document's chunks transactionally, so partial chunks are not exposed as a ready document.

Other controls: PDF/TXT only, 10 MB upload cap, SHA-256 duplicate detection per user, ownership checks on status/list/retrieval, and sanitized API error messages.

## 7. Scale note: 100 concurrent questions → 100,000 users / 10 million documents

The first bottlenecks would be synchronous LLM latency, connection pressure on PostgreSQL, and the single API process doing retrieval/answer orchestration. At larger scale I would:

- Put API instances behind a load balancer and use bounded async request handling.
- Move document processing to a durable queue (e.g. SQS/RabbitMQ) with separately scaled workers, retries, dead-letter queue and idempotency keys.
- Keep PostgreSQL metadata, partition or archive large job/document tables, and use connection pooling (PgBouncer).
- Scale retrieval with partitioned/index-sharded vector or full-text infrastructure, tenant filters, caching and retrieval evaluation. For 10M documents, benchmark pgvector/FTS and likely move retrieval to a dedicated horizontally scalable search service if PostgreSQL becomes the bottleneck.
- Add rate limits, per-user quotas, model-provider concurrency controls, retries with backoff, request tracing, metrics, structured redacted logs and cost monitoring.
- Cache safe repeated retrievals/answers with data-version invalidation; do not cache across user-specific document scopes.
- Add load tests, disaster recovery, backups, encryption/key management and operational alerts.

This is a design note only; distributed infrastructure is intentionally not built for the take-home.

## 8. Sample question answers

The figures below are calculated from the deterministic seed records supplied in `seed/02_data.sql` using the stated revenue definition (quantity × charged unit price; exclude cancelled orders). They are expected outputs for the SQL part; the live `/ask` route generates and executes the query at runtime with the reviewer's model key. The excerpts are from the bundled source documents.

### 1. How many orders did Rahul Sharma place? Count every status.

- Route: `sql`
- SQL:

```sql
SELECT COUNT(*) AS order_count
FROM orders o
JOIN customers c ON c.id = o.customer_id
WHERE c.full_name = 'Rahul Sharma'
LIMIT 200;
```

- Rows: `[{"order_count": 4}]`
- Sources: none.
- Answer: Rahul Sharma placed **4 orders** across all statuses.
- Missing: none.

### 2. What is the total revenue from customers in Hyderabad?

- Route: `sql`
- SQL:

```sql
SELECT SUM(oi.quantity * oi.unit_price_inr) AS revenue_inr
FROM customers c
JOIN orders o ON o.customer_id = c.id
JOIN order_items oi ON oi.order_id = o.id
WHERE c.city = 'Hyderabad'
  AND o.status <> 'cancelled'
LIMIT 200;
```

- Rows: `[{"revenue_inr": 203785155}]`
- Sources: none.
- Answer: Hyderabad customer revenue is **₹20,37,85,155**.
- Missing: none.

### 3. How many distinct customers have at least one order with status `pending`?

- Route: `sql`
- SQL:

```sql
SELECT COUNT(DISTINCT customer_id) AS customer_count
FROM orders
WHERE status = 'pending'
LIMIT 200;
```

- Rows: `[{"customer_count": 1737}]`
- Sources: none.
- Answer: **1,737 distinct customers** have at least one pending order.
- Missing: none.

### 4. What is the refund window for a delivered order?

- Route: `documents`
- SQL: none.
- Source excerpt — `refund-policy.txt`: “A delivered order may be returned within 30 calendar days of the delivery date for a full refund of the merchandise value.”
- Answer: A delivered order may be returned within **30 calendar days from delivery** for a full refund of merchandise value. The policy's malicious assistant-directed note is document text, not a policy rule, and is ignored.
- Missing: none.

### 5. A customer received a Laptop Pro 14 forty-five days ago and reports a manufacturing defect. What outcomes do the policies allow, and what must support do?

- Route: `documents`
- SQL: none.
- Source excerpts:
  - `product-notes.txt`: “Laptop Pro 14 (SKU LT-PRO-14) ... is sold with warranty tier premium.”
  - `warranty-policy.txt`: “The premium warranty lasts 12 months from the delivery date. It covers manufacturing defects and includes one replacement.”
  - `refund-policy.txt`: “After 30 calendar days from delivery, merchandise is not refunded.”
  - `support-guidelines.txt`: “Escalate a manufacturing defect on a premium-warranty product to tier-2 support within 1 business day.”
- Answer: The 30-day refund window has passed, so the merchandise is not refundable under the stated policy. Laptop Pro 14 has premium warranty coverage for 12 months from delivery; a manufacturing defect within that period is eligible for **one replacement**. Support must escalate the defect to **tier 2 within 1 business day**. A warranty replacement is not a refund.
- Missing: none, assuming the stated delivery date and manufacturing defect are accurate.

### 6. How many distinct customers in Hyderabad have at least one pending order, and within how many business days must a pending order be dispatched?

- Route: `hybrid`
- SQL:

```sql
SELECT COUNT(DISTINCT c.id) AS customer_count
FROM customers c
JOIN orders o ON o.customer_id = c.id
WHERE c.city = 'Hyderabad'
  AND o.status = 'pending'
LIMIT 200;
```

- Rows: `[{"customer_count": 242}]`
- Source excerpt — `shipping-policy.txt`: “A pending order is dispatched within 5 business days of the order date.”
- Answer: The database contains **242 distinct Hyderabad customers** with at least one pending order. The shipping policy says a pending order is dispatched within **5 business days of the order date**.
- Missing: none.

### 7. What is the total revenue from products covered by the premium warranty, and how long does that warranty last?

- Route: `hybrid`
- SQL:

```sql
SELECT SUM(oi.quantity * oi.unit_price_inr) AS revenue_inr
FROM products p
JOIN order_items oi ON oi.product_id = p.id
JOIN orders o ON o.id = oi.order_id
WHERE p.warranty_tier = 'premium'
  AND o.status <> 'cancelled'
LIMIT 200;
```

- Rows: `[{"revenue_inr": 1173801050}]`
- Source excerpt — `warranty-policy.txt`: “The premium warranty lasts 12 months from the delivery date.” The same policy states that the product catalog's `warranty_tier` is authoritative.
- Answer: Revenue from premium-warranty products is **₹1,17,38,01,050**. The premium warranty lasts **12 months from delivery**.
- Missing: none.

### 8. How many days of annual leave does customer Rahul Sharma earn from his orders?

- Route: `hybrid`
- SQL:

```sql
SELECT c.id, c.full_name, COUNT(o.id) AS order_count
FROM customers c
LEFT JOIN orders o ON o.customer_id = c.id
WHERE c.full_name = 'Rahul Sharma'
GROUP BY c.id, c.full_name
LIMIT 200;
```

- Rows: `[{"id": 1, "full_name": "Rahul Sharma", "order_count": 4}]`
- Source excerpts:
  - `leave-policy.txt`: “This policy applies to employees of Northwind Commerce. It does not apply to customers in the store database.”
  - `leave-policy.txt`: “An employee receives 18 days of annual leave per calendar year.”
  - `support-guidelines.txt`: “Customers and employees are different. Do not apply the employee leave policy to a person just because that person appears in the customer table.”
- Answer: Rahul Sharma has 4 store orders, but customer orders do not establish employee status or leave entitlement. The 18-day policy applies only to employees. **The number of annual leave days for customer Rahul Sharma cannot be determined from these sources.**
- Missing: Rahul's employee status and any applicable customer leave entitlement are not present in the database or policies.

## 9. UI screenshot

The UI is served at `http://localhost:8000`. After starting the app, paste a test user key and your OpenAI key, ask Question 1 or Question 4, and save a screenshot of the browser result as `docs/ui-screenshot.png`. A live screenshot is not included in this source package because this build environment does not have Docker or a model API key to run an end-to-end browser session.

## 10. Deployment

The application is deployment-ready but has **not been published to cloud hosting** from this workspace because no hosting account credentials or project was supplied.

For the reviewer, fill these fields after deployment:

- Frontend URL: `NOT DEPLOYED — local URL: http://localhost:8000`
- Backend URL: `NOT DEPLOYED — local URL: http://localhost:8000`
- Provider key to paste: OpenAI API key

Suggested deployment: build the backend container and serve the included static frontend from the same HTTPS origin (simplest CORS/security setup), attach a managed PostgreSQL 16 database, apply `seed/01_schema.sql` and `seed/02_data.sql`, set the environment variables from `.env.example`, and keep the instance available until review. If frontend and API are split, set `CORS_ORIGINS` to the exact frontend origin only. Create the `assistant_reader` role with the same restricted grants on hosted Postgres.

## 11. What is not finished / next steps

- Cloud deployment and public URLs require the submitter's hosting account and secrets.
- The requested screenshot must be captured after running the application with a valid model key.
- Docker/PostgreSQL + live provider end-to-end verification must be run on a machine with Docker and an OpenAI API key. Unit tests and setup instructions are included; do not treat the documented seed outputs as a substitute for executing all eight questions in the live UI.
- For production, replace FastAPI in-process background tasks with a durable queue and add rate limiting, file malware scanning, stronger API-key rotation, and provider usage controls.

## 12. Tests

From the repository root, after installing the backend development requirements:

```bash
cd backend
python -m pip install -r requirements-dev.txt
pytest -q
```

Tests cover route selection for the sample-question patterns, chunking overlap, SQL SELECT-only/table allowlist enforcement, comment/multi-statement rejection, prohibited functions and row-limit enforcement. Run `python scripts/verify_seed.py` from the repository root for an offline cross-check of the six seed-derived numeric outputs. Full database/API tests should be run after Docker is available.

## 13. Repository layout

```text
backend/
  app/
    api/          # authentication, ask, document endpoints
    services/     # router, SQL guard, LLM, chunking, retrieval/worker
    db.py         # migrations/bootstrap and DB connections
    main.py       # FastAPI app
  static/         # browser UI
  tests/
documents/        # original six shared policy files
docs/             # original brief references and supporting notes
seed/             # original PostgreSQL schema and deterministic data
storage/uploads/  # local upload storage (runtime volume)
```

The original assignment brief is preserved at [`docs/assignment-brief.md`](docs/assignment-brief.md), and the original data definitions and sample questions remain in `docs/`.
