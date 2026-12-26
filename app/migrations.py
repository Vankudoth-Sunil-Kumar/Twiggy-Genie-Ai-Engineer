"""Database migration runner for Twiggy Genie."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone


def run_migrations(conn: sqlite3.Connection) -> None:
    """Apply idempotent forward migrations to an existing SQLite database."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version INTEGER PRIMARY KEY,
            description TEXT NOT NULL,
            applied_at TEXT NOT NULL
        );
        """
    )
    applied = {
        r["version"]
        for r in conn.execute("SELECT version FROM schema_migrations").fetchall()
    }

    # Migration 1: Ensure tokens uses token_hash, expires_at, revoked
    if 1 not in applied:
        cols = [r["name"] for r in conn.execute("PRAGMA table_info(tokens)").fetchall()]
        if cols and "token_hash" not in cols:
            conn.execute("DROP TABLE tokens;")
        conn.execute(
            "INSERT INTO schema_migrations (version, description, applied_at) VALUES (?, ?, ?)",
            (1, "hashed_expiring_tokens", datetime.now(timezone.utc).isoformat()),
        )

    # Migration 2: Add subtotal and delivery_fee columns to orders
    if 2 not in applied:
        order_cols = [r["name"] for r in conn.execute("PRAGMA table_info(orders)").fetchall()]
        if order_cols:
            if "subtotal" not in order_cols:
                conn.execute("ALTER TABLE orders ADD COLUMN subtotal INTEGER NOT NULL DEFAULT 0;")
                conn.execute("UPDATE orders SET subtotal = total_amount WHERE subtotal = 0;")
            if "delivery_fee" not in order_cols:
                conn.execute("ALTER TABLE orders ADD COLUMN delivery_fee INTEGER NOT NULL DEFAULT 0;")
        conn.execute(
            "INSERT INTO schema_migrations (version, description, applied_at) VALUES (?, ?, ?)",
            (2, "orders_subtotal_and_delivery_fee", datetime.now(timezone.utc).isoformat()),
        )

    # Migration 3: Add expires_at to group_orders
    if 3 not in applied:
        grp_cols = [r["name"] for r in conn.execute("PRAGMA table_info(group_orders)").fetchall()]
        if grp_cols and "expires_at" not in grp_cols:
            conn.execute("ALTER TABLE group_orders ADD COLUMN expires_at REAL NOT NULL DEFAULT 0;")
        conn.execute(
            "INSERT INTO schema_migrations (version, description, applied_at) VALUES (?, ?, ?)",
            (3, "group_orders_expires_at", datetime.now(timezone.utc).isoformat()),
        )

    # Migration 4: Add cart_hash to order_confirmations
    if 4 not in applied:
        conf_cols = [r["name"] for r in conn.execute("PRAGMA table_info(order_confirmations)").fetchall()]
        if conf_cols and "cart_hash" not in conf_cols:
            conn.execute("ALTER TABLE order_confirmations ADD COLUMN cart_hash TEXT NOT NULL DEFAULT '';")
        conn.execute(
            "INSERT INTO schema_migrations (version, description, applied_at) VALUES (?, ?, ?)",
            (4, "order_confirmations_cart_hash", datetime.now(timezone.utc).isoformat()),
        )
