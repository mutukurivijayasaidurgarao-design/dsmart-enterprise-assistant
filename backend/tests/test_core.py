import pytest
from app.services.chunking import chunk_text
from app.services.router import choose_route
from app.services.sql_guard import validate_and_limit_sql, SQLRejected


def test_route_sample_question_types():
    assert choose_route("How many orders did Rahul Sharma place? Count every status.") == "sql"
    assert choose_route("What is the total revenue from customers in Hyderabad?") == "sql"
    assert choose_route("How many distinct customers have at least one order with status pending?") == "sql"
    assert choose_route("What is the refund window for a delivered order?") == "documents"
    assert choose_route("A customer received a Laptop Pro 14 forty-five days ago and reports a manufacturing defect. What outcomes do the policies allow, and what must support do?") == "documents"
    assert choose_route("How many Hyderabad customers have pending orders and when must they be dispatched?") == "hybrid"
    assert choose_route("How many days of annual leave does customer Rahul Sharma earn from his orders?") == "hybrid"


def test_chunking_has_overlap_and_no_empty_chunks():
    text = "A" * 1000
    chunks = chunk_text(text, size=400, overlap=50)
    assert len(chunks) >= 3
    assert all(chunks)
    assert chunks[0][-50:] == chunks[1][:50]


def test_select_is_allowed_and_limited():
    query = validate_and_limit_sql("SELECT COUNT(*) AS n FROM orders")
    assert query.lower().startswith("select")
    assert "limit 200" in query.lower()

@pytest.mark.parametrize("query", [
    "DELETE FROM orders",
    "UPDATE customers SET city='x'",
    "SELECT * FROM customers; DROP TABLE customers",
    "SELECT * FROM pg_catalog.pg_tables",
    "SELECT pg_sleep(10)",
    "SELECT * FROM customers -- hide next statement",
    "SELECT * FROM customers /* comment */",
    "SELECT * FROM documents",
    "SELECT 18",
    "SELECT * INTO backup_customers FROM customers",
    "SELECT * FROM customers FOR UPDATE",
    "WITH x AS (SELECT * FROM customers) SELECT * FROM x",
])
def test_unsafe_sql_is_rejected(query):
    with pytest.raises(SQLRejected):
        validate_and_limit_sql(query)


def test_excessive_limit_is_capped():
    query = validate_and_limit_sql("SELECT * FROM customers LIMIT 100000")
    assert "LIMIT 200" in query.upper()
