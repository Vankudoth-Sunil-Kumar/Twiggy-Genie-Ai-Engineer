"""Authentication, user profile management, and eval token issuance."""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import sqlite3
import uuid
from datetime import datetime, timezone
from typing import Any

from app.config import CITY_COORDS, VALID_DIETS


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def normalize_diet(diet: str | None) -> str:
    """Normalize diet strings (e.g., 'non-veg' -> 'nonveg')."""
    if not diet:
        return "veg"
    cleaned = diet.strip().lower().replace("-", "").replace("_", "")
    if cleaned in {"nonveg", "nonvegetarian"}:
        return "nonveg"
    if cleaned in {"veg", "vegetarian"}:
        return "veg"
    if cleaned in {"egg", "eggetarian"}:
        return "eggetarian"
    if cleaned == "jain":
        return "jain"
    if cleaned in VALID_DIETS:
        return cleaned
    raise ValueError(f"Unsupported diet '{diet}'. Must be one of: veg, jain, eggetarian, nonveg.")


def hash_password(password: str) -> str:
    """Hash a password using PBKDF2-HMAC-SHA256 with a random 16-byte salt."""
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000).hex()
    return f"{salt}${digest}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored salt$digest hash."""
    try:
        salt, expected = stored_hash.split("$", 1)
    except ValueError:
        return False
    actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000).hex()
    return hmac.compare_digest(actual, expected)


def _row_to_user(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "email": row["email"],
        "name": row["name"],
        "city": row["city"],
        "address": row["address"],
        "lat": row["lat"],
        "lng": row["lng"],
        "diet": row["diet"],
        "allergens": json.loads(row["allergens_json"]),
        "default_budget": row["default_budget"],
        "created_at": row["created_at"],
    }


def _issue_token(conn: sqlite3.Connection, user_id: str) -> str:
    token = f"twg_{secrets.token_urlsafe(32)}"
    conn.execute(
        "INSERT INTO tokens (token, user_id, created_at) VALUES (?, ?, ?)",
        (token, user_id, _now_iso()),
    )
    return token


def signup_user(
    conn: sqlite3.Connection,
    *,
    email: str,
    password: str,
    name: str,
    city: str = "Bengaluru",
    address: str | None = None,
    diet: str = "veg",
    allergens: list[str] | None = None,
    default_budget: int = 500,
) -> tuple[dict[str, Any], str]:
    """Register a new user account and issue a bearer token."""
    norm_email = email.strip().lower()
    existing = conn.execute("SELECT id FROM users WHERE email = ?", (norm_email,)).fetchone()
    if existing:
        raise ValueError("An account with this email already exists.")

    norm_diet = normalize_diet(diet)
    city_clean = city.strip() or "Bengaluru"
    lat, lng = CITY_COORDS.get(city_clean, CITY_COORDS["Bengaluru"])
    user_id = f"usr_{uuid.uuid4().hex[:12]}"
    addr = (address or f"City Center, {city_clean}").strip()
    clean_allergens = sorted({a.strip().lower() for a in (allergens or []) if a.strip()})

    conn.execute(
        """
        INSERT INTO users (
            id, email, password_hash, name, city, address, lat, lng,
            diet, allergens_json, default_budget, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            user_id,
            norm_email,
            hash_password(password),
            name.strip() or "Twiggy User",
            city_clean,
            addr,
            lat,
            lng,
            norm_diet,
            json.dumps(clean_allergens),
            int(default_budget),
            _now_iso(),
        ),
    )
    token = _issue_token(conn, user_id)
    row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return _row_to_user(row), token


def login_user(conn: sqlite3.Connection, *, email: str, password: str) -> tuple[dict[str, Any], str]:
    """Authenticate an existing user and issue a fresh bearer token."""
    norm_email = email.strip().lower()
    row = conn.execute("SELECT * FROM users WHERE email = ?", (norm_email,)).fetchone()
    if not row or not row["password_hash"] or not verify_password(password, row["password_hash"]):
        raise ValueError("Invalid email or password.")
    token = _issue_token(conn, row["id"])
    return _row_to_user(row), token


def create_eval_user(
    conn: sqlite3.Connection,
    *,
    diet: str = "veg",
    allergens: list[str] | None = None,
    city: str = "Bengaluru",
    budget: int = 500,
) -> tuple[dict[str, Any], str]:
    """Create an isolated ephemeral user profile for automated evaluation / MCP testing."""
    norm_diet = normalize_diet(diet)
    city_clean = city.strip() or "Bengaluru"
    lat, lng = CITY_COORDS.get(city_clean, CITY_COORDS["Bengaluru"])
    user_id = f"eval_{uuid.uuid4().hex[:12]}"
    clean_allergens = sorted({a.strip().lower() for a in (allergens or []) if a.strip()})

    conn.execute(
        """
        INSERT INTO users (
            id, email, password_hash, name, city, address, lat, lng,
            diet, allergens_json, default_budget, created_at
        ) VALUES (?, NULL, NULL, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            user_id,
            f"Eval User ({city_clean})",
            city_clean,
            f"Test Address, {city_clean}",
            lat,
            lng,
            norm_diet,
            json.dumps(clean_allergens),
            int(budget),
            _now_iso(),
        ),
    )
    token = _issue_token(conn, user_id)
    row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return _row_to_user(row), token


def get_user_by_token(conn: sqlite3.Connection, token: str) -> dict[str, Any] | None:
    """Resolve a bearer token to its user profile, or None if invalid."""
    row = conn.execute(
        """
        SELECT u.* FROM users u
        JOIN tokens t ON t.user_id = u.id
        WHERE t.token = ?
        """,
        (token,),
    ).fetchone()
    return _row_to_user(row) if row else None


def update_user_profile(
    conn: sqlite3.Connection,
    user_id: str,
    *,
    name: str | None = None,
    city: str | None = None,
    address: str | None = None,
    diet: str | None = None,
    allergens: list[str] | None = None,
    default_budget: int | None = None,
) -> dict[str, Any]:
    """Update mutable fields on a user's profile."""
    row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if not row:
        raise ValueError("User not found.")

    new_name = name.strip() if name is not None else row["name"]
    new_city = city.strip() if city is not None else row["city"]
    lat, lng = CITY_COORDS.get(new_city, (row["lat"], row["lng"]))
    new_address = address.strip() if address is not None else row["address"]
    new_diet = normalize_diet(diet) if diet is not None else row["diet"]
    new_allergens = (
        json.dumps(sorted({a.strip().lower() for a in allergens if a.strip()}))
        if allergens is not None
        else row["allergens_json"]
    )
    new_budget = int(default_budget) if default_budget is not None else row["default_budget"]

    conn.execute(
        """
        UPDATE users
        SET name = ?, city = ?, address = ?, lat = ?, lng = ?,
            diet = ?, allergens_json = ?, default_budget = ?
        WHERE id = ?
        """,
        (new_name, new_city, new_address, lat, lng, new_diet, new_allergens, new_budget, user_id),
    )
    updated = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return _row_to_user(updated)
