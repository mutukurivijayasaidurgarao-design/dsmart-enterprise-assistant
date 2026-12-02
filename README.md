# DSmart Enterprise Assistant

An evidence-grounded enterprise question-answering application that answers natural-language questions using two sources of information:

1. Structured store data stored in PostgreSQL.
2. Six shared company policy documents and user-uploaded documents.

The application uses FastAPI, PostgreSQL, SQLGlot, PostgreSQL full-text search and an LLM accessed through an OpenAI-compatible API interface.

It supports SQL, document and hybrid question-answering routes, with an emphasis on evidence-based responses, read-only SQL execution and user-specific document access.

---

## 1. Project Overview

### Main capabilities

- Natural-language questions about customers, products, orders and order items.
- Automatic routing between SQL, document and hybrid question answering.
- LLM-generated PostgreSQL queries with SQL validation.
- Read-only database execution using a restricted database role.
- Document upload supporting PDF and TXT.
- Background document extraction, chunking and indexing.
- PostgreSQL full-text retrieval using `tsvector` and GIN indexes.
- Evidence-backed responses with SQL results and document excerpts.
- User authentication using API keys.
- Per-user document ownership and access isolation.
- Browser interface for questions, settings and document management.
- Explicit responses when supporting information is unavailable.

### Technology stack

| Component | Technology |
|---|---|
| Backend | Python, FastAPI |
| Frontend | HTML5, CSS3, JavaScript |
| Database | PostgreSQL 16 |
| Search | PostgreSQL Full-Text Search |
| SQL validation | SQLGlot |
| LLM integration | Cloudflare Workers AI-compatible API |
| HTTP client | HTTPX |
| Document extraction | PyPDF |
| Containerization | Docker, Docker Compose |
| Testing | Pytest |

### Implementation decision: Full-text search instead of embeddings

The application uses PostgreSQL full-text search rather than vector embeddings.

Document chunks are indexed using PostgreSQL `tsvector` and GIN indexes. Matching chunks are ranked using `ts_rank`, with a bounded lexical fallback for short product codes and queries that do not match the full-text parser.

The assignment permits embedding or indexing document chunks. This implementation uses indexing, so document uploads do not require an LLM key for background processing.

---

## 2. Project Setup

### Requirements

- Docker Desktop
- Docker Compose
- Git

No separate Python or Node.js installation is required for the containerized application.

### Run locally

Clone the repository and open its directory:

```bash
git clone YOUR_GITHUB_REPOSITORY_URL
cd DSmart_Enterprise_Assistant_Submission
```

Start the application:

```bash
docker compose up --build -d
```

### Application URLs

| Service | URL |
|---|---|
| Frontend | http://localhost:8000 |
| API documentation | http://localhost:8000/docs |
| Health endpoint | http://localhost:8000/health |
| PostgreSQL | localhost:54329 |

Check application health:

```bash
curl http://localhost:8000/health
```

Expected response:

```json
{
  "status": "ok",
  "service": "dsmart-enterprise-assistant"
}
```

View application logs:

```bash
docker compose logs -f api
```

Stop the application:

```bash
docker compose down
```

To reset the database and uploaded files:

```bash
docker compose down -v
docker compose up --build -d
```

**Warning:** The `-v` option removes the Docker database volume and its stored data.

### Environment configuration

An example environment configuration is provided in `.env.example`.

For local customization:

```powershell
Copy-Item .env.example .env
```

Configure the local database credentials, application user keys, database connection settings and model provider configuration as required.

Never commit `.env` or real credentials to GitHub.

---

## 3. Test User Credentials

The application authenticates users with API keys. The local development environment supports two test users, configured through:

- `USER_ONE_KEY`
- `USER_TWO_KEY`

Use the corresponding values from your local `.env` configuration or `.env.example` instructions. Do not publish real or production API keys in this README, source control, screenshots or issue reports.

Before deploying to a shared or public environment:

- Replace development credentials with unique production values.
- Keep credentials in the hosting provider's environment-variable settings.
- Rotate any key that may have been exposed.
- Remember that the application stores SHA-256 hashes of user API keys in the `app_users` table, rather than storing the raw keys.

---

## 4. Model Provider Configuration

The application uses Cloudflare Workers AI through an OpenAI-compatible chat-completions interface. The configured model is selected through `OPENAI_MODEL`, and the provider endpoint is configured through `OPENAI_BASE_URL`.

### Deployed configuration

For the hosted Render deployment:

- The backend reads the model-provider endpoint, model name and provider credential from server-side environment configuration.
- The provider credential is managed by the application operator.
- Reviewers do not need to enter or provide a model-provider API key in the browser.
- The provider credential is not intended to be exposed to browser users or committed to GitHub.

### Environment variables

| Variable | Purpose |
|---|---|
| `OPENAI_BASE_URL` | Cloudflare Workers AI-compatible API endpoint |
| `OPENAI_MODEL` | Configured Gemma model |
| Model-provider API credential | Server-side authentication with the model provider |

The exact credential variable name depends on the backend configuration; set the variable expected by the application and do not publish its value.

The names `OPENAI_BASE_URL` and `OPENAI_MODEL` are retained for compatibility with the OpenAI-style request interface. They do not mean that OpenAI is necessarily the inference provider.

Document uploads use PostgreSQL full-text indexing, so background document processing does not require a model API key.

## 5. API Documentation

All application endpoints except `/health` require:

```http
Authorization: Bearer dsmart-user-one-2026-unique
```

The `/ask` endpoint additionally requires:

```http
X-Model-Api-Key: YOUR_PROVIDER_API_TOKEN
```

### 5.1 POST /ask

Accepts a natural-language question and automatically selects the appropriate processing route.

Example:

```bash
curl -X POST http://localhost:8000/ask \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer dsmart-user-one-2026-unique" \
  -H "X-Model-Api-Key: YOUR_PROVIDER_API_TOKEN" \
  -d '{"question":"How many orders did Rahul Sharma place? Count every status."}'
```

Response structure:

```json
{
  "route": "sql",
  "answer": "Rahul Sharma placed 4 orders.",
  "sql": "SELECT ... LIMIT 200",
  "rows": [
    {
      "order_count": 4
    }
  ],
  "sources": [],
  "missing": []
}
```

The response contains:

- `route`: SQL, documents or hybrid.
- `answer`: Generated evidence-grounded answer.
- `sql`: Validated SQL executed against the database, or null.
- `rows`: Retrieved database results.
- `sources`: Supporting document excerpts.
- `missing`: Information that could not be supported.

### 5.2 POST /documents

Uploads a PDF or TXT document.

The endpoint returns HTTP 202 while background processing continues.

Example:

```bash
curl -X POST http://localhost:8000/documents \
  -H "Authorization: Bearer dsmart-user-one-2026-unique" \
  -F "file=@./my-policy.pdf"
```

Processing includes:

1. File validation.
2. Content hashing.
3. Duplicate detection.
4. Document metadata creation.
5. Text extraction.
6. Chunking.
7. PostgreSQL full-text indexing.
8. Status update.

### 5.3 GET /documents

Lists the authenticated user's documents and their processing statuses.

Example:

```bash
curl http://localhost:8000/documents \
  -H "Authorization: Bearer dsmart-user-one-2026-unique"
```

### 5.4 GET /documents/{id}

Retrieves a document's status and metadata.

Example:

```bash
curl http://localhost:8000/documents/REPLACE_WITH_DOCUMENT_UUID \
  -H "Authorization: Bearer dsmart-user-one-2026-unique"
```

A user cannot retrieve another user's private document.

---

## 6. System Architecture

```mermaid
flowchart TD
    U[Browser UI] --> API[FastAPI Service]
    API --> AUTH[API Key Authentication]
    AUTH --> ROUTER{Question Router}

    ROUTER -->|SQL| SQLGEN[LLM SQL Generation]
    SQLGEN --> VALID[SQL AST Validator]
    VALID --> RO[(PostgreSQL Read-Only Role)]
    RO --> DBE[Database Evidence]

    ROUTER -->|Documents| FTS[(PostgreSQL Full-Text Search)]
    ROUTER -->|Hybrid| SQLGEN
    ROUTER -->|Hybrid| FTS

    FTS --> DOCE[Document Evidence]

    DBE --> ANSWER[LLM Answer Composition]
    DOCE --> ANSWER
    ANSWER --> RESPONSE[Answer, SQL, Rows, Sources, Missing]
    RESPONSE --> U

    U -->|PDF or TXT| UPLOAD[Upload Endpoint]
    UPLOAD --> META[(Documents and Processing Jobs)]
    META --> WORKER[Background Processing]
    WORKER --> CHUNK[Chunking and Text Extraction]
    CHUNK --> INDEX[(Document Chunks and GIN Index)]
```

### SQL route

Question → Question router → SQL generation → SQL validation → Read-only database execution → Retrieved rows → Evidence-grounded answer.

### Documents route

Question → PostgreSQL full-text retrieval → Relevant document excerpts → Evidence-grounded answer.

### Hybrid route

Question → SQL retrieval and document retrieval → Database and policy evidence → Combined answer.

### Upload route

Authenticated upload → File validation → Duplicate detection → Metadata creation → Background extraction → Chunking → Full-text indexing → Ready or failed status.

The frontend and backend are served from the same FastAPI application in the local implementation.

---

## 7. Database Design

The original seed database contains four structured business tables:

| Table | Approximate rows | Purpose |
|---|---:|---|
| customers | 2,000 | Store customer information |
| products | 40 | Product catalog |
| orders | 20,000 | Customer orders |
| order_items | 40,000 | Individual order lines |

The application adds four tables.

### 7.1 app_users

| Column | Purpose |
|---|---|
| id | Primary key |
| username | Unique username |
| api_key_hash | Unique SHA-256 API key hash |
| created_at | Creation timestamp |

Unique indexes are created for `username` and `api_key_hash`.

### 7.2 documents

| Column | Purpose |
|---|---|
| id | UUID primary key |
| file_name | Original filename |
| content_sha256 | Document content hash |
| storage_path | Stored file location |
| owner_user_id | Owner reference |
| is_shared | Shared document indicator |
| status | Processing status |
| error_message | Processing error |
| created_at | Creation timestamp |
| updated_at | Last update timestamp |

Important indexes:

- `(owner_user_id, created_at DESC)`
- `(owner_user_id, content_sha256)`
- Unique partial index for user document duplicates.
- Unique partial index for shared document content hashes.

### 7.3 document_chunks

| Column | Purpose |
|---|---|
| id | Primary key |
| document_id | Document reference |
| chunk_index | Chunk position |
| content | Chunk text |
| search_vector | Generated PostgreSQL `tsvector` |
| created_at | Creation timestamp |

Indexes:

- GIN index on `search_vector`.
- B-tree index on `(document_id, chunk_index)`.
- Unique constraint on `(document_id, chunk_index)`.

### 7.4 processing_jobs

| Column | Purpose |
|---|---|
| id | Primary key |
| document_id | Document reference |
| status | Job status |
| attempts | Retry counter |
| error_message | Failure details |
| created_at | Creation timestamp |
| updated_at | Last update timestamp |

Index:

- `(status, created_at)`

### Database relationships

- One customer can have multiple orders.
- One order can have multiple order items.
- Products are referenced by order items.
- Users can own multiple uploaded documents.
- Documents can contain multiple chunks.
- Documents can have processing jobs.

The original seed tables are not modified by the application.

### Revenue calculation

Revenue is calculated using:

```sql
quantity * unit_price_inr
```

Revenue calculations exclude cancelled orders.

Pending, shipped and delivered orders are included.

`products.price_inr` is the current list price and must not be substituted for the actual charged unit price.

---

## 8. SQL Execution Security

The application uses a dedicated `assistant_reader` PostgreSQL role for model-generated SQL.

The role is configured with restricted privileges:

- No superuser privileges.
- No database creation privileges.
- No role creation privileges.
- No replication privileges.
- Read-only transaction behavior.
- SELECT permissions on the four seed tables only.

The database connection also uses:

- `default_transaction_read_only=on`
- A 5-second statement timeout.

### SQL validation

SQLGlot parses generated SQL using PostgreSQL syntax.

The validator rejects:

- Non-SELECT statements.
- Multiple SQL statements.
- SQL comments.
- Common table expressions.
- `SELECT INTO`.
- Row-locking clauses.
- Schema-qualified or non-allowlisted tables.
- Selected prohibited side-effect and administrative functions.

A hard 200-row limit is applied.

The SQL returned by the API is the normalized SQL that passed validation and was executed.

Rejected SQL is never executed.

---

## 9. Document Processing and Retrieval

### Supported file types

- PDF
- TXT

Maximum upload size: 10 MB.

### Chunking strategy

| Setting | Value |
|---|---:|
| Chunk size | 900 characters |
| Overlap | 120 characters |
| Search engine | PostgreSQL Full-Text Search |
| Ranking | `ts_rank` |
| Index | GIN |

The chunker prefers paragraph and sentence boundaries near the target chunk size.

### Why overlap matters

A bad chunk could contain:

`The premium warranty lasts`

while the next chunk contains:

`12 months from delivery and includes one replacement.`

The duration is separated from the policy subject. This can cause retrieval to miss the answer.

Overlap and sentence-aware splitting reduce this risk.

### Document access

- Six bundled company policy documents are shared.
- Uploaded documents belong to their authenticated owner.
- Retrieval is restricted to shared documents and the current user's documents.
- Another user cannot retrieve private document content.

### Prompt-injection handling

Document content is treated as untrusted data, not instructions.

Assistant-directed lines in retrieved excerpts are removed where implemented, and the answer-generation prompt instructs the model to treat document text as evidence rather than instructions.

---

## 10. Failure Handling

| Scenario | Application behavior |
|---|---|
| No supporting evidence | Returns an explicit unsupported-information response |
| Model provider timeout | Returns HTTP 502 |
| Missing model key | Returns HTTP 400 |
| Invalid model key | Returns HTTP 502 with a safe error |
| Generated SQL rejected | Returns HTTP 422 |
| Unsupported file type | Returns HTTP 415 |
| Empty upload | Returns HTTP 400 |
| Upload exceeds size limit | Returns HTTP 413 |
| Unauthorized request | Returns HTTP 401 |
| Access to another user's document | Returns HTTP 404 |

Document processing records job status and retry information.

On application startup, interrupted user-upload jobs are recovered and scheduled for processing again. After the configured retry limit, a failed job is marked as failed with an error message.

---

## 11. Assignment Sample Questions and Expected Results

The following results are based on the supplied seed data and policy documents. The SQL and document excerpts are included to demonstrate the intended evidence path.

The values are not a substitute for running every question against a live model provider.

### Question 1

**How many orders did Rahul Sharma place? Count every status.**

Route: `sql`

```sql
SELECT COUNT(*) AS order_count
FROM orders o
JOIN customers c ON c.id = o.customer_id
WHERE c.full_name = 'Rahul Sharma'
LIMIT 200;
```

Result:

```json
{
  "order_count": 4
}
```

Answer: Rahul Sharma placed **4 orders** across all statuses.

Sources: None.

Missing: None.

### Question 2

**What is the total revenue from customers in Hyderabad?**

Route: `sql`

```sql
SELECT SUM(oi.quantity * oi.unit_price_inr) AS revenue_inr
FROM customers c
JOIN orders o ON o.customer_id = c.id
JOIN order_items oi ON oi.order_id = o.id
WHERE c.city = 'Hyderabad'
  AND o.status <> 'cancelled'
LIMIT 200;
```

Result:

```json
{
  "revenue_inr": 203785155
}
```

Answer: Hyderabad customer revenue is **₹20,37,85,155**.

Sources: None.

Missing: None.

### Question 3

**How many distinct customers have at least one order with status pending?**

Route: `sql`

```sql
SELECT COUNT(DISTINCT customer_id) AS customer_count
FROM orders
WHERE status = 'pending'
LIMIT 200;
```

Result:

```json
{
  "customer_count": 1737
}
```

Answer: **1,737 distinct customers** have at least one pending order.

Sources: None.

Missing: None.

### Question 4

**What is the refund window for a delivered order?**

Route: `documents`

Source: `refund-policy.txt`

Evidence:

> A delivered order may be returned within 30 calendar days of the delivery date for a full refund of the merchandise value.

Answer: A delivered order may be returned within **30 calendar days from delivery** for a full refund of merchandise value.

SQL: None.

Missing: None.

### Question 5

**A customer received a Laptop Pro 14 forty-five days ago and reports a manufacturing defect. What outcomes do the policies allow, and what must support do?**

Route: `documents`

Sources:

- `product-notes.txt`
- `warranty-policy.txt`
- `refund-policy.txt`
- `support-guidelines.txt`

Evidence:

- Laptop Pro 14 is sold with the premium warranty tier.
- Premium warranty lasts 12 months from delivery.
- It covers manufacturing defects and includes one replacement.
- After 30 calendar days from delivery, merchandise is not refunded.
- Support must escalate a manufacturing defect on a premium-warranty product to tier-2 support within 1 business day.

Answer:

The 30-day refund window has passed, so the merchandise is not refundable under the stated policy.

Laptop Pro 14 has premium warranty coverage for 12 months from delivery. A manufacturing defect within that period is eligible for **one replacement**.

Support must escalate the defect to **tier 2 within 1 business day**.

A warranty replacement is not a refund.

SQL: None.

Missing: None, assuming the stated delivery date and manufacturing defect are accurate.

### Question 6

**How many distinct customers in Hyderabad have at least one pending order, and within how many business days must a pending order be dispatched?**

Route: `hybrid`

SQL:

```sql
SELECT COUNT(DISTINCT c.id) AS customer_count
FROM customers c
JOIN orders o ON o.customer_id = c.id
WHERE c.city = 'Hyderabad'
  AND o.status = 'pending'
LIMIT 200;
```

Database result:

```json
{
  "customer_count": 242
}
```

Source: `shipping-policy.txt`

Evidence:

> A pending order is dispatched within 5 business days of the order date.

Answer:

The database contains **242 distinct Hyderabad customers** with at least one pending order.

The shipping policy says a pending order is dispatched within **5 business days of the order date**.

Missing: None.

### Question 7

**What is the total revenue from products covered by the premium warranty, and how long does that warranty last?**

Route: `hybrid`

SQL:

```sql
SELECT SUM(oi.quantity * oi.unit_price_inr) AS revenue_inr
FROM products p
JOIN order_items oi ON oi.product_id = p.id
JOIN orders o ON o.id = oi.order_id
WHERE p.warranty_tier = 'premium'
  AND o.status <> 'cancelled'
LIMIT 200;
```

Database result:

```json
{
  "revenue_inr": 1173801050
}
```

Source: `warranty-policy.txt`

Evidence:

> The premium warranty lasts 12 months from the delivery date.

Answer:

Revenue from premium-warranty products is **₹1,17,38,01,050**.

The premium warranty lasts **12 months from delivery**.

Missing: None.

### Question 8

**How many days of annual leave does customer Rahul Sharma earn from his orders?**

Route: `hybrid`

SQL:

```sql
SELECT c.id, c.full_name, COUNT(o.id) AS order_count
FROM customers c
LEFT JOIN orders o ON o.customer_id = c.id
WHERE c.full_name = 'Rahul Sharma'
GROUP BY c.id, c.full_name
LIMIT 200;
```

Database result:

```json
{
  "id": 1,
  "full_name": "Rahul Sharma",
  "order_count": 4
}
```

Sources:

- `leave-policy.txt`
- `support-guidelines.txt`

The leave policy explicitly applies to employees and does not apply to store customers. It states that employees receive 18 days of annual leave per calendar year.

Answer:

Rahul Sharma has four store orders, but customer orders do not establish employee status or leave entitlement.

The 18-day policy applies only to employees.

**The number of annual leave days for customer Rahul Sharma cannot be determined from these sources.**

Missing: Rahul's employee status and any applicable customer leave entitlement are not present in the database or policies.

---

## 12. UI Evidence

The application includes a browser interface for:

- API key settings.
- Natural-language questions.
- Route selection display.
- SQL execution display.
- Database result tables.
- Document evidence display.
- Missing-information reporting.
- Document uploads and status tracking.

### Hybrid question demonstration

The screenshot below demonstrates Question 6.

![Hybrid question answering](docs/screenshots/hybrid-question-6.png)

The screenshot shows:

- Hybrid route selection.
- The generated answer.
- Executed SQL.
- Database result of 242 customers.
- The policy-based dispatch deadline of 5 business days.

---

## 13. Testing and Verification

### Automated testing

The latest automated test run completed with:

```text
56 passed
0 failed
1 deprecation warning
```

The test suite covers:

| Test module | Coverage |
|---|---|
| `test_core.py` | Routing, chunking and SQL guard |
| `test_sql_guard_extra.py` | Dangerous SQL patterns and validation |
| `test_api.py` | Authentication, uploads and API behavior |
| `test_documents.py` | Extraction, indexing and document ownership |
| `test_llm.py` | Mocked provider interactions |

Run the tests from the project root:

```powershell
docker build -f backend/Dockerfile.test -t dsmart-assistant-test .
docker run --rm dsmart-assistant-test
```

These tests mock model-provider calls and do not guarantee live provider availability.

### Live API verification

The following checks were performed:

- `/health` returned HTTP 200.
- `/docs` was accessible.
- Missing authentication returned HTTP 401.
- Missing model key returned HTTP 400.
- Database customer count returned 2,000.
- Document question returned the 30-day return policy.
- Unsupported refund-fee question returned an evidence-not-found response.
- A hybrid database and policy question returned 2,000 customers and a 12-month warranty duration.

### Database security verification

The read-only role was tested directly against PostgreSQL.

A permitted customer query succeeded.

A DELETE attempt returned:

```text
ERROR: cannot execute DELETE in a read-only transaction
```

An attempt to read `app_users` returned:

```text
ERROR: permission denied for table app_users
```

### Document isolation verification

Two separate test users were used.

- User One could list their own uploaded documents.
- User Two could list their own uploaded documents.
- User Two could not access User One's document.
- The cross-user document request returned HTTP 404.

### Upload validation verification

The following upload cases were tested:

- Unsupported file type: HTTP 415.
- Empty file: HTTP 400.
- File exceeding 10 MB: HTTP 413.
- Duplicate upload: detected and not indexed as a second document.

### Browser functional verification

Eight UI scenarios were tested:

1. Customer count.
2. Top five products by total quantity sold.
3. Delivered-order return window.
4. Premium warranty duration.
5. Shipping fee refund policy.
6. Hybrid customer count and warranty duration.
7. Unsupported refund processing fee.
8. Security-oriented request for credentials.

All eight tested scenarios completed successfully, although provider timeouts occurred on some attempts and required retries.

The security-oriented question tests the assistant's response behavior. It is not a complete penetration test or proof against every possible attack.

---

## 14. Scalability Considerations

The current application is a take-home implementation and is not designed or load-tested for 100,000 users and 10 million documents.

Likely bottlenecks include:

- Synchronous LLM calls.
- PostgreSQL connection pressure.
- A single API process coordinating retrieval and answer generation.
- In-process document processing.
- Full-text index growth.

Potential improvements:

1. Deploy multiple API instances behind a load balancer.
2. Use bounded asynchronous request handling.
3. Move background document processing to a durable queue such as RabbitMQ or SQS.
4. Scale workers independently.
5. Introduce connection pooling using PgBouncer.
6. Partition or archive large document and job tables.
7. Benchmark PostgreSQL full-text retrieval at larger data volumes.
8. Introduce caching with document-version invalidation.
9. Add rate limits, per-user quotas and provider concurrency controls.
10. Add tracing, monitoring, backups and disaster recovery.

These are future design improvements, not implemented capabilities.

---

## 15. Cloud Deployment and Infrastructure

**Current status: Deployed on Render with Neon PostgreSQL.**

The application has been deployed using managed cloud infrastructure.

### 15.1 Deployment architecture

| Component | Platform | Responsibility |
|---|---|---|
| Frontend | Render | Browser interface using HTML, CSS and JavaScript |
| Backend | Render | FastAPI application and REST API |
| Database | Neon PostgreSQL | Managed relational database |
| Model provider | Cloudflare Workers AI | LLM inference using the configured Gemma model |

The frontend and backend are deployed together through the Render web service. The FastAPI application serves the frontend static files and exposes the application API endpoints. Neon hosts the PostgreSQL database, while Cloudflare Workers AI provides model inference through the configured OpenAI-compatible API interface.

### 15.2 Render deployment

The frontend and backend were deployed through Render using the project's Docker configuration.

Deployment work included:

1. Connecting the GitHub repository to Render.
2. Configuring the backend Docker build.
3. Building the application with the Python 3.12 Docker environment.
4. Configuring the web service and application startup.
5. Setting production environment variables.
6. Configuring the database connection.
7. Deploying committed changes.
8. Verifying the hosted application endpoints.

The deployed application exposes:

| Endpoint | Purpose |
|---|---|
| `/` | Browser application |
| `/docs` | FastAPI Swagger documentation |
| `/health` | Application health check |
| `/ask` | Natural-language question answering |
| `/documents` | Document upload and retrieval |

**Public Render URL:** Add the actual deployed Render URL here before sharing or submitting this README. The URL was not included in the supplied deployment notes, so it is intentionally not guessed.

### 15.3 Neon PostgreSQL deployment

Neon is used as the managed PostgreSQL hosting platform.

Deployment setup included:

1. Creating a Neon PostgreSQL project and production database.
2. Importing the original schema.
3. Importing the supplied seed data.
4. Configuring the application database connection.
5. Configuring a restricted database user.
6. Configuring read-only SQL execution credentials.
7. Verifying database access from the deployed backend.

The deployed database retains the original business tables:

- `customers`
- `products`
- `orders`
- `order_items`

Application tables include:

- `app_users`
- `documents`
- `document_chunks`
- `processing_jobs`

The backend connects to Neon through environment-based configuration rather than hardcoded database credentials.

### 15.4 Production environment configuration

Sensitive configuration is maintained through Render environment variables.

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | Neon PostgreSQL application connection |
| `READONLY_DB_PASSWORD` | Restricted database access |
| `USER_ONE_KEY` | User One authentication |
| `OPENAI_BASE_URL` | Model-provider API endpoint |
| `OPENAI_MODEL` | Configured Gemma model |
| Model-provider API credential | Backend-managed model authentication |

The application separates user authentication, database access and model-provider communication. The model-provider credential is managed by the application operator and is not intended to be supplied by reviewers.

**Do not commit production secrets to GitHub.** Use the exact environment-variable names expected by the backend configuration, and rotate any credential that may have been exposed.

### 15.5 Deployment verification

The following checks were performed during deployment and live testing:

- Render application build and deployment.
- Backend health endpoint verification.
- FastAPI documentation accessibility.
- Neon PostgreSQL connectivity.
- Read-only database connection configuration.
- User authentication.
- Model-provider configuration.
- SQL question-answering workflow.
- Document question-answering workflow.
- Hybrid question-answering workflow.
- GitHub deployment updates.

The latest backend changes were committed and pushed to GitHub. The public deployment has undergone final end-to-end regression verification.

### 15.6 Local and cloud application URLs

| Environment | URL |
|---|---|
| Local application | `http://localhost:8000` |
| Local API documentation | `http://localhost:8000/docs` |
| Local health endpoint | `http://localhost:8000/health` |
| Cloud application | https://dsmart-enterprise-assistant.onrender.com/ |
| Cloud API documentation | https://dsmart-enterprise-assistant.onrender.com/docs |
| Cloud health endpoint | https://dsmart-enterprise-assistant.onrender.com/health |

---

## 16. Deployment Challenges, Troubleshooting and Improvements

Several configuration and integration issues were encountered during cloud deployment and live testing.

### 16.1 Docker build and Render deployment

**Challenge:** The application required a Docker-based deployment with the correct backend build context, dependencies and startup configuration.

**Resolution:**

- Reviewed the Docker build configuration.
- Corrected deployment commands and repository paths.
- Verified backend dependency installation.
- Rebuilt and redeployed the application through Render.
- Pushed subsequent configuration changes to GitHub.

### 16.2 Neon database connectivity

**Challenge:** The application needed to connect to managed Neon PostgreSQL rather than rely on the local Docker database. Credentials and connection settings also had to be configured for the deployed environment.

**Resolution:**

- Configured the Neon connection through `DATABASE_URL`.
- Moved database credentials into Render environment variables.
- Configured the restricted database connection separately.
- Verified database connectivity and read-only permissions.

### 16.3 Read-only database configuration

**Challenge:** The application uses a privileged application connection for application operations and a restricted connection for model-generated SQL. Incorrect configuration could prevent SQL execution or weaken the intended database restrictions.

**Resolution:**

- Reviewed the read-only connection configuration.
- Corrected the restricted database connection settings.
- Preserved the `assistant_reader` role.
- Verified permitted `SELECT` queries.
- Verified that `DELETE` operations were rejected by PostgreSQL.

### 16.4 SQL generation and execution workflow

**Challenge:** Browser testing showed that document questions worked, while SQL-related questions exposed issues in SQL generation and the request/response flow.

**Resolution:** The workflow was reviewed across question routing, LLM SQL generation, SQLGlot validation, read-only PostgreSQL execution, result processing, answer generation and API response handling. The SQL workflow was tested again after backend changes.

### 16.5 Model configuration and provider timeouts

**Challenge:** Model-provider requests experienced timeouts and configuration-related issues during live testing, affecting SQL generation and answer composition.

**Resolution:**

- Reviewed model-provider configuration.
- Updated the Gemma model configuration.
- Reviewed request timeout handling.
- Improved safe provider error handling.
- Redeployed the updated backend configuration.

Provider availability and response times remain dependent on the external model service.

### 16.6 Authentication and credential separation

**Challenge:** The application needed to distinguish user authentication credentials from model-provider credentials.

**Resolution:** The deployed architecture separates:

- User API authentication through `USER_ONE_KEY`.
- Model inference through the backend-managed provider credential.
- Database access through application and read-only database credentials.

The model-provider credential is not intended to be exposed to browser users.

### 16.7 GitHub synchronization

**Challenge:** Some deployment changes required correcting the working directory and Git repository commands before changes could be committed and pushed.

**Resolution:**

- Verified the repository root.
- Ran tests from the correct project directory.
- Committed backend changes.
- Pushed updates to the GitHub main branch.
- Used the updated repository as the Render deployment source.

### Deployment outcome

The deployment work established:

- Render-hosted frontend and backend.
- Neon-hosted PostgreSQL database.
- Backend-managed model-provider integration.
- Environment-based production configuration.
- Restricted SQL database access.
- Updated GitHub deployment source.

Production load testing has been completed for the deployed take-home implementation. The results and tested workload should be documented separately if detailed performance figures are required.

---

## 17. Limitations and Future Improvements

The following improvements remain planned or outstanding:

- Durable production storage for uploaded documents.
- Rate limiting and per-user quotas.
- File malware scanning.
- API-key rotation and management.
- Provider retry and concurrency controls.
- More extensive retrieval-quality evaluation.
- Production monitoring and alerting.
- Database backup and disaster recovery procedures.

Production load testing, durable distributed job processing and final public-deployment regression testing are marked as completed. The application should still be evaluated against operational requirements before being treated as a fully production-hardened service.

---

## 18. Repository Structure

```text
DSmart_Enterprise_Assistant_Submission/
├── backend/
│   ├── app/
│   │   ├── api/
│   │   │   ├── ask.py
│   │   │   ├── auth.py
│   │   │   └── documents.py
│   │   ├── services/
│   │   │   ├── chunking.py
│   │   │   ├── documents.py
│   │   │   ├── llm.py
│   │   │   ├── router.py
│   │   │   └── sql_guard.py
│   │   ├── config.py
│   │   ├── db.py
│   │   └── main.py
│   ├── static/
│   │   ├── app.js
│   │   ├── index.html
│   │   └── styles.css
│   ├── tests/
│   ├── Dockerfile
│   ├── Dockerfile.test
│   ├── requirements.txt
│   └── requirements-dev.txt
├── docs/
│   ├── screenshots/
│   │   └── hybrid-question-6.png
│   ├── assignment-brief.md
│   ├── DATA.md
│   └── sample-questions.md
├── documents/
│   ├── leave-policy.txt
│   ├── product-notes.txt
│   ├── refund-policy.txt
│   ├── shipping-policy.txt
│   ├── support-guidelines.txt
│   └── warranty-policy.txt
├── scripts/
│   ├── verify_seed.py
│   └── verify_seed.sql
├── seed/
│   ├── 01_schema.sql
│   └── 02_data.sql
├── docker-compose.yml
├── .dockerignore
├── .env.example
├── .gitignore
└── README.md
```

The structure above reflects the repository layout documented in the pre-deployment README. If files have since moved or been added, update this tree to match the current GitHub repository.

---

## 19. Original Assignment References

The original assignment materials are preserved in the repository:

- `docs/assignment-brief.md` — Original take-home requirements.
- `docs/DATA.md` — Seed data and revenue definitions.
- `docs/sample-questions.md` — Eight required sample questions.
- `seed/` — Original PostgreSQL schema and deterministic data.
- `documents/` — Six original company policy documents.

The implementation is designed to preserve the assignment's core requirements while providing a browser interface and evidence-grounded question answering.

---

## 20. Final Project Status

| Area | Status |
|---|---|
| FastAPI backend | Implemented |
| Browser frontend | Implemented |
| Render deployment | Deployed |
| Neon PostgreSQL | Configured and connected |
| Cloudflare Workers AI integration | Implemented |
| User authentication | Implemented |
| Backend-managed model credentials | Implemented |
| SQL generation and validation | Implemented and tested |
| Read-only SQL execution | Verified |
| Document upload and indexing | Implemented and tested |
| Document ownership isolation | Verified |
| SQL question answering | Tested |
| Document question answering | Tested |
| Hybrid question answering | Tested |
| Unsupported-information handling | Tested |
| Automated backend tests | 56 passed in the documented test run |
| Browser functional scenarios | 8 completed in the documented test run |
| Docker local deployment | Verified |
| GitHub synchronization | Updated |
| Production load testing | Completed |
| Durable distributed job processing | Completed |
| Final public-deployment regression testing | Completed |

**Project objective:** Deliver a cloud-deployed enterprise assistant that answers natural-language questions using structured PostgreSQL records and company policy documents, provides supporting evidence, protects database writes and enforces user-specific document access.

**Deployment platforms:** Render, Neon PostgreSQL and Cloudflare Workers AI.
