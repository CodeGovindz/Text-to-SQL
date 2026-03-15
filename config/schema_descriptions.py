"""
Schema descriptions for Text-to-SQL system.

This file contains human-provided semantic descriptions for each column
and explicit relationship definitions. These are used for column-level
embedding and intelligent schema retrieval.
"""

# Column-level descriptions with semantic information
COLUMN_DESCRIPTIONS = {
    "customers": {
        "customer_id": "Unique identifier for each customer. Primary key. Integer. Links to orders.customer_id via JOIN.",
        "name": "Full name of the customer. Indian names e.g. Rajesh Kumar, Priya Sharma.",
        "email": "Customer email address. Format: firstname.lastname@email.com.",
        "city": "City where the customer lives. Use for location-based filtering. Known values: Mumbai, Delhi, Bangalore, Pune, Chennai, Hyderabad, Ahmedabad, Kochi, Jaipur, Chandigarh, Lucknow.",
        "signup_date": "Date the customer registered. Format: YYYY-MM-DD. Use for filtering customers by registration period."
    },
    "orders": {
        "order_id": "Unique identifier for each order. Primary key. Integer.",
        "customer_id": "Foreign key. Links to customers.customer_id. Always use ON customers.customer_id = orders.customer_id for JOIN.",
        "product_name": "Name of the product ordered. Text. Links to products.name — use orders.product_name = products.name for JOIN.",
        "quantity": "Number of units ordered in this order. Integer. Multiply with price to get total order value.",
        "price": "Unit price of the product at time of order. Decimal. IMPORTANT: This is price per unit, not total. Use quantity * price to get the total value of an order. Use SUM(quantity * price) for total revenue or total spend per customer.",
        "order_date": "Date and time the order was placed. Stored as datetime e.g. 2025-02-16T00:00:00. Always use CAST(order_date AS DATE) for date comparisons. Use GETDATE() for current date. Use for monthly or daily filtering.",
        "status": "Current status of the order. Exact values: Delivered, Shipped, Processing, Pending. Case-sensitive. Use for filtering by order state."
    },
    "products": {
        "product_id": "Unique identifier for each product. Primary key. Integer.",
        "name": "Product name. Links to orders.product_name — use products.name = orders.product_name for JOIN. Examples: Laptop Pro 15, Wireless Mouse, Desk Chair.",
        "category": "Product category. Exact values: Electronics, Accessories, Furniture, Stationery, Lifestyle. Use for grouping or filtering by product type.",
        "price": "Current listed retail price of the product. Decimal. This is the catalog price, different from orders.price which is the price at time of order.",
        "stock_quantity": "Current inventory count. Integer. Use to find low stock items e.g. WHERE stock_quantity < 10. Use for inventory analysis."
    }
}

# Explicit relationship definitions with join conditions and examples
RELATIONSHIPS = [
    {
        "text": """Relationship: customers JOIN orders.
Join condition: customers.customer_id = orders.customer_id.
Use this JOIN when the query involves BOTH:
- Customer attributes: name, email, city, signup_date
- Order attributes: price, quantity, order_date, status, product_name

IMPORTANT: Total order value = SUM(o.quantity * o.price), not SUM(o.price).

Examples:
- Customers from Mumbai with total order value above 1000
- Top 5 customers by total spend
- All orders placed by customers in Delhi""",
        "tables": ["customers", "orders"]
    },
    {
        "text": """Relationship: orders JOIN products.
Join condition: orders.product_name = products.name.
Use this JOIN when the query involves BOTH:
- Order data: quantity, price, order_date, status, customer_id
- Product attributes: category, stock_quantity, products.price

IMPORTANT: Total order value = SUM(o.quantity * o.price), not SUM(o.price).

Examples:
- Total revenue by product category
- Orders for Electronics products
- Sales quantity per category""",
        "tables": ["orders", "products"]
    },
    {
        "text": """Relationship: customers JOIN orders JOIN products (three-way join).
customers.customer_id = orders.customer_id AND orders.product_name = products.name.
Use when query involves customer details, order data, AND product information together.

IMPORTANT: Total order value = SUM(o.quantity * o.price), not SUM(o.price).

Examples:
- Customers from Mumbai who bought Electronics
- Top customers by spend in Furniture category
- Which cities generate most revenue from a specific category""",
        "tables": ["customers", "orders", "products"]
    }
]
