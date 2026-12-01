
import re

POLICY_TERMS = {
    "refund", "refunds", "return", "warranty", "warranties",
    "manufacturing defect", "shipping fee", "dispatch",
    "business days", "refund window", "replacement",
    "support", "escalate", "annual leave", "leave policy",
    "employee leave"
}

DATA_INTENTS = {
    "total revenue", "revenue", "sales", "distinct customers",
    "customers in", "orders did", "orders has", "orders have",
    "order count", "customer count", "customer details",
    "order history", "products covered", "product revenue",
    "quantity sold", "quantities sold", "top products",
    "best selling products", "units sold", "most sold",
    "total quantity", "product sales"
}

DATA_PATTERNS = [
    r"\bhow many\b.*\b(customers?|orders?|products?)\b",
    r"\b(number|count|total)\s+of\s+(customers?|orders?|products?)\b",
    r"\b(total|all)\s+(customers?|orders?|products?)\b",
    r"\b(customers?|orders?|products?)\s+(in|present|stored|available)\s+(the\s+)?database\b",
    r"\b(top|bottom)\s+\d+\s+(products?|customers?|orders?)\b",
    r"\b(quantity|quantities|units)\s+(sold|ordered)\b",
    r"\b(products?|items?)\s+(sold|ordered)\b",
]

def choose_route(question: str) -> str:
    q = " ".join(question.lower().split())

    has_policy = any(term in q for term in POLICY_TERMS)

    has_data = (
        any(term in q for term in DATA_INTENTS)
        or any(re.search(pattern, q) for pattern in DATA_PATTERNS)
    )

    # Customer leave questions require both database and policy evidence.
    if "leave" in q and any(x in q for x in ("customer", "rahul", "order")):
        return "hybrid"

    if has_policy and has_data:
        return "hybrid"

    if has_policy:
        return "documents"

    if has_data:
        return "sql"

    return "documents"
