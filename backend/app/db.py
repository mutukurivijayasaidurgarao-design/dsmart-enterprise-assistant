
import socket
from contextlib import contextmanager
import hashlib
import os

import psycopg
from psycopg import sql

from .config import (
    DATABASE_URL,
    READONLY_DB_USER,
    READONLY_DB_PASSWORD,
    SQL_TIMEOUT_MS,
)


def sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


@contextmanager
def connection(readonly: bool = False):
    if readonly:
        from urllib.parse import urlparse, parse_qs

        p = urlparse(DATABASE_URL)
        query = parse_qs(p.query)

        # Resolve IPv4 explicitly to avoid IPv6 connectivity issues.
        addresses = socket.getaddrinfo(
            p.hostname,
            p.port or 5432,
            family=socket.AF_INET,
            type=socket.SOCK_STREAM,
        )

        if not addresses:
            raise RuntimeError(
                "Neon database hostname has no IPv4 address."
            )

        ipv4_address = addresses[0][4][0]

        conn_options = {
            "host": p.hostname,
            "hostaddr": ipv4_address,
            "port": p.port or 5432,
            "dbname": p.path.lstrip("/"),
            "user": READONLY_DB_USER,
            "password": READONLY_DB_PASSWORD,
        }

        for option in (
            "sslmode",
            "sslrootcert",
            "sslcert",
            "sslkey",
            "connect_timeout",
            "channel_binding",
        ):
            if query.get(option):
                conn_options[option] = query[option][0]

        conn = psycopg.connect(**conn_options)

        try:
            # Apply restrictions after connecting.
            conn.execute("SET TRANSACTION READ ONLY")

            # SET LOCAL does not support parameter placeholders.
            # set_config supports parameterized values.
            conn.execute(
                "SELECT set_config('statement_timeout', %s, true)",
                (f"{SQL_TIMEOUT_MS}ms",),
            )

        except Exception:
            conn.close()
            raise

    else:
        conn = psycopg.connect(DATABASE_URL)

    try:
        yield conn

        if not readonly:
            conn.commit()

    except Exception:
        if not readonly:
            conn.rollback()
        raise

    finally:
        conn.close()


def initialize_database():
    with connection() as conn:
        with conn.cursor() as cur:
            # Application tables and indexes.
            ddl_statements = [
                "CREATE TABLE IF NOT EXISTS app_users (id BIGSERIAL PRIMARY KEY, username TEXT NOT NULL UNIQUE, api_key_hash TEXT NOT NULL UNIQUE, created_at TIMESTAMPTZ NOT NULL DEFAULT now())",
                "CREATE TABLE IF NOT EXISTS documents (id UUID PRIMARY KEY, file_name TEXT NOT NULL, content_sha256 TEXT NOT NULL, storage_path TEXT, owner_user_id BIGINT REFERENCES app_users(id) ON DELETE CASCADE, is_shared BOOLEAN NOT NULL DEFAULT FALSE, status TEXT NOT NULL CHECK (status IN ('uploaded','processing','ready','failed')), error_message TEXT, created_at TIMESTAMPTZ NOT NULL DEFAULT now(), updated_at TIMESTAMPTZ NOT NULL DEFAULT now())",
                "CREATE TABLE IF NOT EXISTS document_chunks (id BIGSERIAL PRIMARY KEY, document_id UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE, chunk_index INTEGER NOT NULL, content TEXT NOT NULL, search_vector TSVECTOR GENERATED ALWAYS AS (to_tsvector('english', content)) STORED, created_at TIMESTAMPTZ NOT NULL DEFAULT now(), UNIQUE(document_id, chunk_index))",
                "CREATE TABLE IF NOT EXISTS processing_jobs (id BIGSERIAL PRIMARY KEY, document_id UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE, status TEXT NOT NULL CHECK (status IN ('queued','running','completed','failed')), attempts INTEGER NOT NULL DEFAULT 0, error_message TEXT, created_at TIMESTAMPTZ NOT NULL DEFAULT now(), updated_at TIMESTAMPTZ NOT NULL DEFAULT now())",
                "CREATE INDEX IF NOT EXISTS documents_owner_created_idx ON documents(owner_user_id, created_at DESC)",
                "CREATE INDEX IF NOT EXISTS documents_hash_owner_idx ON documents(owner_user_id, content_sha256)",
                "CREATE UNIQUE INDEX IF NOT EXISTS user_document_dedupe_idx ON documents(owner_user_id, content_sha256) WHERE owner_user_id IS NOT NULL",
                "CREATE UNIQUE INDEX IF NOT EXISTS shared_document_dedupe_idx ON documents(content_sha256) WHERE is_shared=TRUE",
                "CREATE INDEX IF NOT EXISTS document_chunks_search_idx ON document_chunks USING GIN(search_vector)",
                "CREATE INDEX IF NOT EXISTS document_chunks_document_idx ON document_chunks(document_id, chunk_index)",
                "CREATE INDEX IF NOT EXISTS processing_jobs_status_idx ON processing_jobs(status, created_at)",
            ]

            for statement in ddl_statements:
                cur.execute(statement)

            # Create or update the dedicated read-only database role.
            cur.execute(
                "SELECT 1 FROM pg_roles WHERE rolname = %s",
                (READONLY_DB_USER,),
            )

            if cur.fetchone():
                cur.execute(
                    sql.SQL("ALTER ROLE {} WITH LOGIN PASSWORD {}").format(
                        sql.Identifier(READONLY_DB_USER),
                        sql.Literal(READONLY_DB_PASSWORD),
                    )
                )
            else:
                cur.execute(
                    sql.SQL("CREATE ROLE {} WITH LOGIN PASSWORD {}").format(
                        sql.Identifier(READONLY_DB_USER),
                        sql.Literal(READONLY_DB_PASSWORD),
                    )
                )

            cur.execute("SELECT current_database()")
            database_name = cur.fetchone()[0]

            cur.execute(
                sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(
                    sql.Identifier(database_name),
                    sql.Identifier(READONLY_DB_USER),
                )
            )

            cur.execute(
                sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(
                    sql.Identifier(READONLY_DB_USER)
                )
            )

            cur.execute(
                sql.SQL(
                    "REVOKE ALL ON ALL TABLES IN SCHEMA public FROM {}"
                ).format(sql.Identifier(READONLY_DB_USER))
            )

            cur.execute(
                sql.SQL(
                    "GRANT SELECT ON customers, products, orders, order_items TO {}"
                ).format(sql.Identifier(READONLY_DB_USER))
            )

            # Enforce read-only mode and timeout at the database-role level too.
            cur.execute(
                sql.SQL(
                    "ALTER ROLE {} SET default_transaction_read_only = on"
                ).format(sql.Identifier(READONLY_DB_USER))
            )

            cur.execute(
                sql.SQL("ALTER ROLE {} SET statement_timeout = {}").format(
                    sql.Identifier(READONLY_DB_USER),
                    sql.Literal(f"{SQL_TIMEOUT_MS}ms"),
                )
            )

            users = [
                (
                    "reviewer_one",
                    sha256_text(
                        os.getenv("USER_ONE_KEY", "dsmart-user-one-local")
                    ),
                ),
                (
                    "reviewer_two",
                    sha256_text(
                        os.getenv("USER_TWO_KEY", "dsmart-user-two-local")
                    ),
                ),
            ]

            for username, key_hash in users:
                cur.execute(
                    """
                    INSERT INTO app_users(username, api_key_hash)
                    VALUES (%s, %s)
                    ON CONFLICT (username)
                    DO UPDATE SET api_key_hash = EXCLUDED.api_key_hash
                    """,
                    (username, key_hash),
                )


def get_user_by_key(api_key: str):
    digest = sha256_text(api_key)

    with connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, username FROM app_users WHERE api_key_hash = %s",
                (digest,),
            )
            row = cur.fetchone()

    return {"id": row[0], "username": row[1]} if row else None
