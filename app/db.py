"""SQLite database schema, connection management, atomic transactions, and dataset seeding."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from app.config import DATA_DIR, DB_PATH
from app.migrations import run_migrations


def get_connection(db_path: Path | None = None) -> sqlite3.Connection:
    """Create a SQLite connection with row factory, foreign keys, WAL mode, and busy timeout."""
    target = db_path or DB_PATH
    conn = sqlite3.connect(str(target), timeout=15.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA busy_timeout = 10000;")
    return conn


@contextmanager
def db_session(db_path: Path | None = None, *, immediate: bool = False) -> Iterator[sqlite3.Connection]:
    """Context manager yielding a committed/rolled-back SQLite connection.

    When immediate=True, acquires a RESERVED write lock upfront (BEGIN IMMEDIATE)
    to serialize concurrent writers such as atomic order placement.
    """
    conn = get_connection(db_path)
    try:
        if immediate:
            conn.execute("BEGIN IMMEDIATE;")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    email TEXT UNIQUE,
    password_hash TEXT,
    name TEXT NOT NULL,
    city TEXT NOT NULL DEFAULT 'Bengaluru',
    address TEXT NOT NULL DEFAULT 'MG Road, Bengaluru',
    lat REAL NOT NULL DEFAULT 12.9716,
    lng REAL NOT NULL DEFAULT 77.5946,
    diet TEXT NOT NULL DEFAULT 'veg',
    allergens_json TEXT NOT NULL DEFAULT '[]',
    default_budget INTEGER NOT NULL DEFAULT 500,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tokens (
    token_hash TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at REAL NOT NULL,
    revoked INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_tokens_user ON tokens(user_id);

CREATE TABLE IF NOT EXISTS restaurants (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    city TEXT NOT NULL,
    cuisine TEXT NOT NULL,
    description TEXT NOT NULL,
    lat REAL NOT NULL,
    lng REAL NOT NULL,
    rating REAL NOT NULL,
    open_hours TEXT NOT NULL,
    is_open INTEGER NOT NULL,
    price_band INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_restaurants_city ON restaurants(city);
CREATE INDEX IF NOT EXISTS idx_restaurants_cuisine ON restaurants(cuisine);

CREATE TABLE IF NOT EXISTS dishes (
    id TEXT PRIMARY KEY,
    restaurant_id TEXT NOT NULL REFERENCES restaurants(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    veg_type TEXT NOT NULL,
    jain_friendly INTEGER NOT NULL,
    spice_level INTEGER NOT NULL,
    allergens_json TEXT NOT NULL DEFAULT '[]',
    price INTEGER NOT NULL,
    prep_minutes INTEGER NOT NULL,
    rating REAL NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_dishes_restaurant ON dishes(restaurant_id);

CREATE TABLE IF NOT EXISTS cart_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    dish_id TEXT NOT NULL REFERENCES dishes(id) ON DELETE CASCADE,
    restaurant_id TEXT NOT NULL REFERENCES restaurants(id) ON DELETE CASCADE,
    quantity INTEGER NOT NULL CHECK(quantity > 0),
    UNIQUE(user_id, dish_id)
);

CREATE TABLE IF NOT EXISTS order_confirmations (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    cart_snapshot_json TEXT NOT NULL,
    cart_hash TEXT NOT NULL DEFAULT '',
    total_amount INTEGER NOT NULL,
    requires_high_value_ack INTEGER NOT NULL DEFAULT 0,
    expires_at REAL NOT NULL,
    used INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS orders (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    restaurant_id TEXT NOT NULL REFERENCES restaurants(id),
    restaurant_name TEXT NOT NULL,
    items_json TEXT NOT NULL,
    subtotal INTEGER NOT NULL DEFAULT 0,
    delivery_fee INTEGER NOT NULL DEFAULT 0,
    total_amount INTEGER NOT NULL,
    delivery_address TEXT NOT NULL,
    eta_minutes INTEGER NOT NULL,
    status TEXT NOT NULL,
    confirmation_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_orders_user ON orders(user_id);

CREATE TABLE IF NOT EXISTS chat_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    session_id TEXT NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    tool_calls_json TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_chat_user_session ON chat_messages(user_id, session_id);

CREATE TABLE IF NOT EXISTS user_preferences (
    user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    favorite_cuisines_json TEXT NOT NULL DEFAULT '[]',
    preferred_spice_level INTEGER,
    memory_enabled INTEGER NOT NULL DEFAULT 1,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS group_orders (
    id TEXT PRIMARY KEY,
    host_user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    restaurant_id TEXT,
    status TEXT NOT NULL DEFAULT 'OPEN',
    expires_at REAL NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS group_order_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    group_id TEXT NOT NULL REFERENCES group_orders(id) ON DELETE CASCADE,
    participant_name TEXT NOT NULL,
    dish_id TEXT NOT NULL REFERENCES dishes(id) ON DELETE CASCADE,
    quantity INTEGER NOT NULL CHECK(quantity > 0),
    created_at TEXT NOT NULL
);
"""


def init_db(db_path: Path | None = None) -> None:
    """Initialize database tables, apply migrations, and seed dataset."""
    with db_session(db_path) as conn:
        conn.executescript(SCHEMA_SQL)
        run_migrations(conn)
    seed_db(db_path)


def seed_db(db_path: Path | None = None) -> None:
    """Seed restaurants and dishes from twiggy_genie_v1 JSON files."""
    restaurants_file = DATA_DIR / "restaurants.json"
    dishes_file = DATA_DIR / "dishes.json"
    if not restaurants_file.exists() or not dishes_file.exists():
        return

    with db_session(db_path) as conn:
        count = conn.execute("SELECT COUNT(*) FROM restaurants").fetchone()[0]
        if count > 0:
            return

        restaurants = json.loads(restaurants_file.read_text(encoding="utf-8"))
        dishes = json.loads(dishes_file.read_text(encoding="utf-8"))

        conn.executemany(
            """
            INSERT INTO restaurants (
                id, name, city, cuisine, description, lat, lng,
                rating, open_hours, is_open, price_band
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    r["id"],
                    r["name"],
                    r["city"],
                    r["cuisine"],
                    r["description"],
                    float(r["lat"]),
                    float(r["lng"]),
                    float(r["rating"]),
                    r["open_hours"],
                    1 if r["is_open"] else 0,
                    int(r["price_band"]),
                )
                for r in restaurants
            ],
        )

        conn.executemany(
            """
            INSERT INTO dishes (
                id, restaurant_id, name, veg_type, jain_friendly,
                spice_level, allergens_json, price, prep_minutes, rating
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    d["id"],
                    d["restaurant_id"],
                    d["name"],
                    d["veg_type"],
                    1 if d["jain_friendly"] else 0,
                    int(d["spice_level"]),
                    json.dumps(d.get("allergens", [])),
                    int(d["price"]),
                    int(d["prep_minutes"]),
                    float(d["rating"]),
                )
                for d in dishes
            ],
        )
