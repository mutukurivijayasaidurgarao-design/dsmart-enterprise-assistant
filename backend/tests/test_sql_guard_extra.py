
import pytest

from app.services.sql_guard import validate_and_limit_sql, SQLRejected


@pytest.mark.parametrize("query", [
    "SELECT nextval('test_seq') FROM orders",
    "SELECT setval('test_seq', 10) FROM orders",
    "SELECT pg_read_file('/etc/passwd') FROM customers",
    "SELECT pg_terminate_backend(123) FROM orders",
    "SELECT lo_import('/tmp/test') FROM customers",
])
def test_dangerous_postgres_functions_are_rejected(query):
    with pytest.raises(SQLRejected):
        validate_and_limit_sql(query)


@pytest.mark.parametrize("query", [
    "SELECT * FROM customers LIMIT 0",
    "SELECT * FROM customers LIMIT -1",
    "SELECT * FROM customers LIMIT 999999",
])
def test_limits_are_capped(query):
    result = validate_and_limit_sql(query)
    assert "LIMIT 200" in result.upper()


def test_valid_join_is_allowed():
    query = validate_and_limit_sql(
        "SELECT customers.id, orders.id "
        "FROM customers "
        "JOIN orders ON customers.id = orders.customer_id"
    )
    assert query.upper().startswith("SELECT")
    assert "LIMIT 200" in query.upper()


def test_schema_qualified_table_is_rejected():
    with pytest.raises(SQLRejected):
        validate_and_limit_sql("SELECT * FROM public.customers")
