import sqlite3
from contextlib import closing
from pathlib import Path


SAMPLE_DATABASE_PATH = Path(__file__).resolve().parents[2] / "eval" / "sample.db"

_SCHEMA_AND_SEED = """
DROP TABLE IF EXISTS order_items;
DROP TABLE IF EXISTS orders;
DROP TABLE IF EXISTS products;
DROP TABLE IF EXISTS customers;

CREATE TABLE customers (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    email TEXT NOT NULL,
    city TEXT NOT NULL,
    signup_date TEXT NOT NULL
);
CREATE TABLE products (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    price REAL NOT NULL
);
CREATE TABLE orders (
    id INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES customers(id),
    order_date TEXT NOT NULL,
    status TEXT NOT NULL
);
CREATE TABLE order_items (
    id INTEGER PRIMARY KEY,
    order_id INTEGER NOT NULL REFERENCES orders(id),
    product_id INTEGER NOT NULL REFERENCES products(id),
    quantity INTEGER NOT NULL,
    unit_price REAL NOT NULL
);

INSERT INTO customers VALUES
    (1, 'Alice Johnson', 'alice@example.com', 'Seattle', '2022-01-15'),
    (2, 'Bob Smith', 'bob@example.com', 'Portland', '2023-02-20'),
    (3, 'Carol Lee', 'carol@example.com', 'Seattle', '2022-06-10'),
    (4, 'David Kim', 'david@example.com', 'Austin', '2024-01-05'),
    (5, 'Eva Brown', 'eva@example.com', 'Portland', '2023-09-12');

INSERT INTO products VALUES
    (1, 'Laptop', 'Electronics', 1200.0),
    (2, 'Mouse', 'Electronics', 25.0),
    (3, 'Desk', 'Furniture', 300.0),
    (4, 'Chair', 'Furniture', 150.0),
    (5, 'Coffee Beans', 'Grocery', 18.0),
    (6, 'Monitor', 'Electronics', 400.0);

INSERT INTO orders VALUES
    (1, 1, '2024-01-10', 'completed'),
    (2, 1, '2024-02-15', 'completed'),
    (3, 2, '2024-02-20', 'completed'),
    (4, 3, '2024-03-05', 'cancelled'),
    (5, 4, '2024-03-12', 'completed'),
    (6, 5, '2024-04-02', 'completed'),
    (7, 2, '2023-12-29', 'completed'),
    (8, 3, '2024-04-20', 'completed'),
    (9, 1, '2024-04-25', 'pending'),
    (10, 4, '2024-05-01', 'completed');

INSERT INTO order_items VALUES
    (1, 1, 1, 1, 1200.0),
    (2, 1, 2, 2, 25.0),
    (3, 2, 4, 2, 150.0),
    (4, 2, 5, 3, 18.0),
    (5, 3, 6, 1, 400.0),
    (6, 3, 2, 1, 25.0),
    (7, 4, 3, 1, 300.0),
    (8, 5, 3, 1, 300.0),
    (9, 5, 4, 2, 150.0),
    (10, 6, 5, 5, 18.0),
    (11, 6, 4, 1, 150.0),
    (12, 7, 1, 1, 1100.0),
    (13, 8, 6, 2, 400.0),
    (14, 8, 2, 1, 25.0),
    (15, 9, 1, 1, 1200.0),
    (16, 10, 3, 2, 300.0),
    (17, 10, 5, 2, 18.0);
"""


def initialize_sample_database(path: Path = SAMPLE_DATABASE_PATH) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as connection:
        connection.executescript(_SCHEMA_AND_SEED)
        connection.commit()
    return path


def ensure_sample_database() -> Path:
    if not SAMPLE_DATABASE_PATH.exists():
        initialize_sample_database(SAMPLE_DATABASE_PATH)
    return SAMPLE_DATABASE_PATH


if __name__ == "__main__":
    print(initialize_sample_database())
