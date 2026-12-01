"""Offline check of the deterministic PostgreSQL COPY seed using SQLite.
This is a seed-data cross-check, not a replacement for running the app against Postgres.
"""
import re
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
seed = (ROOT / "seed" / "02_data.sql").read_text(encoding="utf-8")
db = sqlite3.connect(":memory:")
db.executescript("""
CREATE TABLE customers(id INTEGER, full_name TEXT, email TEXT, city TEXT, created_at TEXT);
CREATE TABLE products(id INTEGER, sku TEXT, name TEXT, category TEXT, price_inr INTEGER, warranty_tier TEXT);
CREATE TABLE orders(id INTEGER, customer_id INTEGER, status TEXT, ordered_at TEXT);
CREATE TABLE order_items(id INTEGER, order_id INTEGER, product_id INTEGER, quantity INTEGER, unit_price_inr INTEGER);
""")
for match in re.finditer(r"COPY (\w+) \(([^)]+)\) FROM stdin;\n(.*?)\n\\\.", seed, re.S):
    table, columns, payload = match.groups()
    names = [c.strip() for c in columns.split(",")]
    rows = [line.split("\t") for line in payload.splitlines()]
    placeholders = ",".join("?" for _ in names)
    db.executemany(f"INSERT INTO {table} ({','.join(names)}) VALUES ({placeholders})", rows)

checks = {
    "Q1 Rahul all-status order count": "SELECT COUNT(*) FROM orders o JOIN customers c ON c.id=o.customer_id WHERE c.full_name='Rahul Sharma'",
    "Q2 Hyderabad non-cancelled revenue": "SELECT SUM(oi.quantity*oi.unit_price_inr) FROM customers c JOIN orders o ON o.customer_id=c.id JOIN order_items oi ON oi.order_id=o.id WHERE c.city='Hyderabad' AND o.status<>'cancelled'",
    "Q3 distinct pending customers": "SELECT COUNT(DISTINCT customer_id) FROM orders WHERE status='pending'",
    "Q6 Hyderabad pending customers": "SELECT COUNT(DISTINCT c.id) FROM customers c JOIN orders o ON o.customer_id=c.id WHERE c.city='Hyderabad' AND o.status='pending'",
    "Q7 premium non-cancelled revenue": "SELECT SUM(oi.quantity*oi.unit_price_inr) FROM products p JOIN order_items oi ON oi.product_id=p.id JOIN orders o ON o.id=oi.order_id WHERE p.warranty_tier='premium' AND o.status<>'cancelled'",
    "Q8 Rahul order count only": "SELECT COUNT(o.id) FROM customers c LEFT JOIN orders o ON o.customer_id=c.id WHERE c.full_name='Rahul Sharma'",
}
for label, query in checks.items():
    print(f"{label}: {db.execute(query).fetchone()[0]}")
