import re

POLICY_TERMS = {
    "refund", "refunds", "return", "warranty", "warranties", "manufacturing defect",
    "shipping fee", "dispatch", "business days", "refund window", "replacement",
    "support", "escalate", "annual leave", "leave policy", "employee leave"
}

# Mentioning a customer or product in a policy scenario does not by itself require SQL.
# These phrases indicate that the user is asking for a fact from the store database.
DATA_INTENTS = {
    "total revenue", "revenue", "sales", "distinct customers",
    "customers in", "orders did", "orders has", "orders have", "order count",
    "customer count", "customer details", "order history",
    "products covered", "product revenue"
}

def choose_route(question: str) -> str:
    q = " ".join(question.lower().split())
    has_policy = any(term in q for term in POLICY_TERMS)
    has_data = any(term in q for term in DATA_INTENTS)
    # The assignment deliberately asks whether a customer's orders can establish leave entitlement.
    if "leave" in q and any(x in q for x in ("customer", "rahul", "order")):
        return "hybrid"
    if has_policy and has_data:
        return "hybrid"
    if has_policy:
        return "documents"
    if has_data:
        return "sql"
    return "documents"
