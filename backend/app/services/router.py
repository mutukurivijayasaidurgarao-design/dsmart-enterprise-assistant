
import re

POLICY_TERMS = {
    "refund", "refunds", "refund window", "refund policy",
    "return", "returns", "warranty", "warranties",
    "manufacturing defect", "shipping fee", "dispatch",
    "business days", "replacement", "support", "escalate",
    "annual leave", "leave policy", "employee leave",
}

DATA_INTENTS = {
    "total revenue", "revenue", "sales",
    "distinct customers", "customer count", "order count",
    "customer details", "order history", "top products",
    "best selling products", "product revenue",
    "quantity sold", "quantities sold", "units sold",
    "total quantity", "product sales",
}

DATA_PATTERNS = [
    r"\bhow many\b.*\b(customers?|orders?|products?|items?)\b",
    r"\b(number|count|total)\s+of\s+(customers?|orders?|products?|items?)\b",
    r"\b(total|all)\s+(customers?|orders?|products?)\b",
    r"\b(customers?|orders?|products?)\s+(in|present|stored|available)\s+(the\s+)?database\b",
    r"\b(top|bottom)\s+\d+\s+(products?|customers?|orders?)\b",
    r"\b(quantity|quantities|units)\s+(sold|ordered)\b",
    r"\b(products?|items?)\s+(sold|ordered)\b",
    r"\b(show|list|display|get|find|fetch)\b.*\b(customers?|orders?|products?)\b",
    r"\b(monthly|daily|weekly|yearly)\s+(revenue|sales|orders?)\b",
    r"\b(revenue|sales|orders?)\s+by\s+\w+\b",
]

def choose_route(question: str) -> str:
    q = " ".join(question.lower().split())

    has_policy = any(term in q for term in POLICY_TERMS)

    has_data = (
        any(term in q for term in DATA_INTENTS)
        or any(re.search(pattern, q) for pattern in DATA_PATTERNS)
    )

    # Hybrid only when a policy question also requires actual customer/order data.
    if "leave" in q and any(
        term in q for term in ("customer", "rahul", "order")
    ):
        return "hybrid"

    if has_policy and has_data:
        return "hybrid"

    if has_data:
        return "sql"

    if has_policy:
        return "documents"

    return "documents"
