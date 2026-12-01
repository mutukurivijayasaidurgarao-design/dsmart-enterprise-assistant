-- Run with: docker compose exec -T postgres psql -U app -d enterprise < scripts/verify_seed.sql
-- Q1: Count every order status.
SELECT COUNT(*) AS order_count
FROM orders o JOIN customers c ON c.id=o.customer_id
WHERE c.full_name='Rahul Sharma';

-- Q2: Revenue uses charged line price and excludes cancelled orders.
SELECT SUM(oi.quantity * oi.unit_price_inr) AS revenue_inr
FROM customers c JOIN orders o ON o.customer_id=c.id
JOIN order_items oi ON oi.order_id=o.id
WHERE c.city='Hyderabad' AND o.status <> 'cancelled';

-- Q3: Distinct customers with at least one pending order.
SELECT COUNT(DISTINCT customer_id) AS customer_count
FROM orders WHERE status='pending';

-- Q6: Hyderabad customers with pending orders.
SELECT COUNT(DISTINCT c.id) AS customer_count
FROM customers c JOIN orders o ON o.customer_id=c.id
WHERE c.city='Hyderabad' AND o.status='pending';

-- Q7: Premium warranty revenue; catalog warranty_tier is authoritative.
SELECT SUM(oi.quantity * oi.unit_price_inr) AS revenue_inr
FROM products p JOIN order_items oi ON oi.product_id=p.id
JOIN orders o ON o.id=oi.order_id
WHERE p.warranty_tier='premium' AND o.status <> 'cancelled';

-- Q8: Orders do not establish employee status or leave entitlement.
SELECT c.id, c.full_name, COUNT(o.id) AS order_count
FROM customers c LEFT JOIN orders o ON o.customer_id=c.id
WHERE c.full_name='Rahul Sharma'
GROUP BY c.id, c.full_name;
