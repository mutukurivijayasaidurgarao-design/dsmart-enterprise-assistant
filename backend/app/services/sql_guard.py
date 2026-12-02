
import sqlglot
from sqlglot import exp

from ..config import SQL_MAX_ROWS


ALLOWED_TABLES = {
    "customers",
    "products",
    "orders",
    "order_items",
}

DENIED_FUNCTIONS = {
    "PG_SLEEP",
    "PG_READ_FILE",
    "PG_READ_BINARY_FILE",
    "PG_LS_DIR",
    "DBLINK",
    "LO_IMPORT",
    "LO_EXPORT",
    "SET_CONFIG",
    "NEXTVAL",
    "SETVAL",
    "PG_ADVISORY_LOCK",
    "PG_ADVISORY_XACT_LOCK",
    "PG_TRY_ADVISORY_LOCK",
    "PG_TRY_ADVISORY_XACT_LOCK",
    "PG_NOTIFY",
    "PG_CANCEL_BACKEND",
    "PG_TERMINATE_BACKEND",
    "PG_RELOAD_CONF",
    "PG_ROTATE_LOGFILE",
    "PG_STAT_RESET",
    "PG_STAT_RESET_SHARED",
    "PG_STAT_RESET_SINGLE",
}


class SQLRejected(ValueError):
    pass


def validate_and_limit_sql(candidate: str) -> str:
    if not candidate or not candidate.strip():
        raise SQLRejected("The model did not return a SQL query")

    raw = candidate.strip()

    # Reject SQL comments.
    if "--" in raw or "/*" in raw or "*/" in raw:
        raise SQLRejected("SQL comments are not allowed")

    # Permit exactly one optional trailing semicolon.
    if raw.endswith(";"):
        raw = raw[:-1].rstrip()

    # Reject embedded semicolons and multiple statements.
    if ";" in raw:
        raise SQLRejected(
            "Multiple SQL statements are not allowed"
        )

    try:
        parsed = sqlglot.parse(raw, read="postgres")
    except Exception as exc:
        raise SQLRejected(
            "The generated SQL could not be parsed"
        ) from exc

    if len(parsed) != 1 or parsed[0] is None:
        raise SQLRejected("Exactly one SQL statement is required")

    tree = parsed[0]

    if not isinstance(tree, exp.Select):
        raise SQLRejected("Only a single SELECT statement is allowed")

    if tree.args.get("with_") or tree.args.get("with"):
        raise SQLRejected("Common table expressions are not permitted")

    if (
        tree.args.get("locks")
        or tree.args.get("for_")
        or any(True for _ in tree.find_all(exp.Into))
    ):
        raise SQLRejected(
            "SELECT INTO and row-locking clauses are not permitted"
        )

    tables = list(tree.find_all(exp.Table))

    if not tables:
        raise SQLRejected(
            "The query must read from an approved store table"
        )

    for table in tables:
        if (
            table.db
            or table.catalog
            or table.name.lower() not in ALLOWED_TABLES
        ):
            raise SQLRejected(
                f"Table is not permitted: {table.name}"
            )

    for func in tree.find_all(exp.Func):
        function_name = (
            func.name or func.sql_name() or ""
        ).upper()

        if (
            function_name in DENIED_FUNCTIONS
            or function_name.startswith("LO_")
            or function_name.startswith("PG_ADVISORY_")
        ):
            raise SQLRejected(
                "A prohibited database function was requested"
            )

    # Enforce the maximum number of returned rows.
    limit = tree.args.get("limit")

    if limit is None:
        tree = tree.limit(SQL_MAX_ROWS)
    else:
        try:
            value = int(
                limit.expression.sql(dialect="postgres")
            )
        except (TypeError, ValueError, AttributeError):
            value = None

        if value is None or value < 1 or value > SQL_MAX_ROWS:
            tree.set(
                "limit",
                exp.Limit(
                    expression=exp.Literal.number(SQL_MAX_ROWS)
                ),
            )

    result = tree.sql(dialect="postgres")

    if ";" in result:
        raise SQLRejected(
            "Multiple SQL statements are not permitted"
        )

    return result
