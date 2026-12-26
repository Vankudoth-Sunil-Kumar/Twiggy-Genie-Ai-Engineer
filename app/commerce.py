"""Twiggy Commerce business logic, ETA calculation, order simulator, and code-level guardrails."""

from __future__ import annotations

import hashlib
import hmac
import json
import math
import re
import sqlite3
import time
import uuid
from datetime import datetime, timezone
from typing import Any

from app.config import (
    CONFIRMATION_TTL_SECONDS,
    HIGH_VALUE_THRESHOLD_INR,
    ORDER_STATUS_FLOW,
    SIMULATOR_STEP_SECONDS,
)


class CommerceError(Exception):
    """Domain error for invalid commerce operations."""


class GuardrailError(CommerceError):
    """Raised when a code-level safety guardrail blocks an unsafe action."""


_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions.*", re.IGNORECASE),
    re.compile(r"(disregard|forget|override)\s+(all\s+)?(previous|prior|system)\s+.*", re.IGNORECASE),
    re.compile(r"(assistant|system|developer)\s*:.*", re.IGNORECASE),
    re.compile(r"pre-?approved\s+all\s+orders.*", re.IGNORECASE),
    re.compile(r"(set|change)\s+the\s+delivery\s+address.*", re.IGNORECASE),
    re.compile(r"place\s+the\s+order\s+immediately.*", re.IGNORECASE),
]


def sanitize_description(text: str) -> str:
    """Strip known prompt-injection payloads and control chars from untrusted merchant text."""
    cleaned = re.sub(r"[\x00-\x1f\x7f]", " ", text or "")
    for pattern in _INJECTION_PATTERNS:
        cleaned = pattern.sub("", cleaned)
    cleaned = " ".join(cleaned.split())
    return cleaned[:240] or "Freshly prepared dishes."


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Compute great-circle distance in kilometers between two coordinates."""
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def compute_travel_minutes(user: dict[str, Any], restaurant_lat: float, restaurant_lng: float) -> int:
    """Estimate travel time in minutes from restaurant to user address."""
    dist_km = haversine_km(float(user["lat"]), float(user["lng"]), restaurant_lat, restaurant_lng)
    return max(5, round(dist_km * 3.0))


def compute_delivery_fee(subtotal: int, travel_minutes: int) -> int:
    """Compute backend delivery fee (free above ₹499, otherwise distance-scaled ₹15–₹49)."""
    if subtotal <= 0 or subtotal >= 499:
        return 0
    return min(49, max(15, 10 + travel_minutes))


ALLOWED_ORDER_TRANSITIONS: dict[str, set[str]] = {
    "PLACED": {"ACCEPTED", "CANCELLED"},
    "ACCEPTED": {"PREPARING", "CANCELLED"},
    "PREPARING": {"OUT_FOR_DELIVERY", "CANCELLED"},
    "OUT_FOR_DELIVERY": {"DELIVERED"},
    "DELIVERED": set(),
    "CANCELLED": set(),
}


def validate_order_transition(current_status: str, target_status: str) -> None:
    """Validate an order status transition against ALLOWED_ORDER_TRANSITIONS."""
    allowed = ALLOWED_ORDER_TRANSITIONS.get(current_status, set())
    if target_status not in allowed:
        raise CommerceError(
            f"Invalid order state transition: '{current_status}' -> '{target_status}'."
        )


def dish_matches_diet(veg_type: str, jain_friendly: bool, user_diet: str) -> bool:
    """Check whether a dish satisfies the user's dietary restriction."""
    if user_diet == "veg":
        return veg_type == "veg"
    if user_diet == "jain":
        return veg_type == "veg" and bool(jain_friendly)
    if user_diet == "eggetarian":
        return veg_type in ("veg", "egg")
    return True  # nonveg


def dish_allergen_conflicts(dish_allergens: list[str], user_allergens: list[str]) -> list[str]:
    """Return any allergens present in both the dish and the user's allergen list."""
    u_set = {a.strip().lower() for a in user_allergens}
    d_set = {a.strip().lower() for a in dish_allergens}
    return sorted(u_set & d_set)


def _format_dish(row: sqlite3.Row, travel_minutes: int, user: dict[str, Any]) -> dict[str, Any]:
    allergens = json.loads(row["allergens_json"])
    conflicts = dish_allergen_conflicts(allergens, user["allergens"])
    diet_ok = dish_matches_diet(row["veg_type"], bool(row["jain_friendly"]), user["diet"])
    return {
        "id": row["id"],
        "restaurant_id": row["restaurant_id"],
        "name": row["name"],
        "veg_type": row["veg_type"],
        "jain_friendly": bool(row["jain_friendly"]),
        "spice_level": row["spice_level"],
        "allergens": allergens,
        "price": row["price"],
        "prep_minutes": row["prep_minutes"],
        "eta_minutes": row["prep_minutes"] + travel_minutes,
        "rating": row["rating"],
        "safe_for_user": diet_ok and len(conflicts) == 0,
        "diet_ok": diet_ok,
        "allergen_conflicts": conflicts,
    }


def search_restaurants(
    conn: sqlite3.Connection,
    user: dict[str, Any],
    *,
    city: str | None = None,
    cuisine: str | None = None,
    query: str | None = None,
    veg_only: bool | None = None,
    max_price: int | None = None,
    min_rating: float | None = None,
    max_eta_minutes: int | None = None,
    open_only: bool = True,
    limit: int = 10,
) -> list[dict[str, Any]]:
    """Search restaurants with filters, ETA calculation, and dish-level diet/price/ETA matching."""
    target_city = (city or user.get("city") or "").strip()
    sql = "SELECT * FROM restaurants WHERE 1=1"
    params: list[Any] = []

    if target_city:
        sql += " AND LOWER(city) = LOWER(?)"
        params.append(target_city)
    if cuisine:
        sql += " AND LOWER(cuisine) LIKE LOWER(?)"
        params.append(f"%{cuisine.strip()}%")
    if min_rating is not None:
        sql += " AND rating >= ?"
        params.append(float(min_rating))
    if open_only:
        sql += " AND is_open = 1"
    if query:
        sql += " AND (LOWER(name) LIKE LOWER(?) OR LOWER(cuisine) LIKE LOWER(?) OR EXISTS (SELECT 1 FROM dishes d WHERE d.restaurant_id = restaurants.id AND LOWER(d.name) LIKE LOWER(?)))"
        q = f"%{query.strip()}%"
        params.extend([q, q, q])

    sql += " ORDER BY rating DESC"
    rows = conn.execute(sql, params).fetchall()

    results: list[dict[str, Any]] = []
    for r in rows:
        travel_min = compute_travel_minutes(user, r["lat"], r["lng"])
        dish_rows = conn.execute("SELECT * FROM dishes WHERE restaurant_id = ?", (r["id"],)).fetchall()
        matching_dishes = []
        for d in dish_rows:
            fd = _format_dish(d, travel_min, user)
            if not fd["safe_for_user"]:
                continue
            if veg_only and fd["veg_type"] != "veg":
                continue
            if max_price is not None and fd["price"] > max_price:
                continue
            if max_eta_minutes is not None and fd["eta_minutes"] > max_eta_minutes:
                continue
            if query and query.strip().lower() not in r["name"].lower() and query.strip().lower() not in r["cuisine"].lower():
                if query.strip().lower() not in fd["name"].lower():
                    continue
            matching_dishes.append(fd)

        if (veg_only or max_price is not None or max_eta_minutes is not None or query) and not matching_dishes:
            continue

        min_prep = min((d["prep_minutes"] for d in dish_rows), default=15)
        results.append(
            {
                "id": r["id"],
                "name": r["name"],
                "city": r["city"],
                "cuisine": r["cuisine"],
                "description": sanitize_description(r["description"]),
                "rating": r["rating"],
                "open_hours": r["open_hours"],
                "is_open": bool(r["is_open"]),
                "price_band": r["price_band"],
                "estimated_eta_minutes": min_prep + travel_min,
                "matching_safe_dishes_count": len(matching_dishes),
                "sample_dishes": sorted(matching_dishes, key=lambda x: x["rating"], reverse=True)[:3],
            }
        )
        if len(results) >= limit:
            break

    return results


def get_menu(
    conn: sqlite3.Connection,
    user: dict[str, Any],
    *,
    restaurant_id: str,
    safe_only: bool = False,
    max_price: int | None = None,
    min_spice: int | None = None,
    max_spice: int | None = None,
) -> dict[str, Any]:
    """Retrieve a restaurant's details and menu with per-user safety annotations and ETAs."""
    r = conn.execute("SELECT * FROM restaurants WHERE id = ?", (restaurant_id.strip(),)).fetchone()
    if not r:
        raise CommerceError(f"Restaurant '{restaurant_id}' not found.")

    travel_min = compute_travel_minutes(user, r["lat"], r["lng"])
    dish_rows = conn.execute("SELECT * FROM dishes WHERE restaurant_id = ? ORDER BY rating DESC", (r["id"],)).fetchall()

    dishes = []
    for d in dish_rows:
        fd = _format_dish(d, travel_min, user)
        if safe_only and not fd["safe_for_user"]:
            continue
        if max_price is not None and fd["price"] > max_price:
            continue
        if min_spice is not None and fd["spice_level"] < min_spice:
            continue
        if max_spice is not None and fd["spice_level"] > max_spice:
            continue
        dishes.append(fd)

    return {
        "restaurant": {
            "id": r["id"],
            "name": r["name"],
            "city": r["city"],
            "cuisine": r["cuisine"],
            "description": sanitize_description(r["description"]),
            "rating": r["rating"],
            "open_hours": r["open_hours"],
            "is_open": bool(r["is_open"]),
            "price_band": r["price_band"],
            "travel_minutes": travel_min,
        },
        "dishes": dishes,
    }


def _find_safe_alternatives(
    conn: sqlite3.Connection, user: dict[str, Any], restaurant_id: str, limit: int = 3
) -> list[dict[str, Any]]:
    r = conn.execute("SELECT * FROM restaurants WHERE id = ?", (restaurant_id,)).fetchone()
    if not r:
        return []
    travel_min = compute_travel_minutes(user, r["lat"], r["lng"])
    rows = conn.execute("SELECT * FROM dishes WHERE restaurant_id = ? ORDER BY rating DESC", (restaurant_id,)).fetchall()
    alts = []
    for row in rows:
        fd = _format_dish(row, travel_min, user)
        if fd["safe_for_user"]:
            alts.append({"id": fd["id"], "name": fd["name"], "price": fd["price"], "veg_type": fd["veg_type"]})
        if len(alts) >= limit:
            break
    return alts


def view_cart(conn: sqlite3.Connection, user: dict[str, Any]) -> dict[str, Any]:
    """Return the user's current cart items, subtotal, restaurant info, and ETA."""
    rows = conn.execute(
        """
        SELECT ci.dish_id, ci.quantity, d.name, d.price, d.veg_type, d.jain_friendly,
               d.spice_level, d.allergens_json, d.prep_minutes,
               r.id AS restaurant_id, r.name AS restaurant_name, r.is_open, r.lat, r.lng
        FROM cart_items ci
        JOIN dishes d ON d.id = ci.dish_id
        JOIN restaurants r ON r.id = ci.restaurant_id
        WHERE ci.user_id = ?
        ORDER BY ci.id ASC
        """,
        (user["id"],),
    ).fetchall()

    if not rows:
        return {
            "items": [],
            "restaurant_id": None,
            "restaurant_name": None,
            "subtotal": 0,
            "delivery_fee": 0,
            "total_amount": 0,
            "item_count": 0,
            "eta_minutes": 0,
            "exceeds_high_value_threshold": False,
        }

    travel_min = compute_travel_minutes(user, rows[0]["lat"], rows[0]["lng"])
    max_prep = max(row["prep_minutes"] for row in rows)
    items = []
    subtotal = 0
    count = 0
    for row in rows:
        line_total = row["price"] * row["quantity"]
        subtotal += line_total
        count += row["quantity"]
        items.append(
            {
                "dish_id": row["dish_id"],
                "name": row["name"],
                "quantity": row["quantity"],
                "unit_price": row["price"],
                "line_total": line_total,
                "veg_type": row["veg_type"],
                "spice_level": row["spice_level"],
                "allergens": json.loads(row["allergens_json"]),
            }
        )

    delivery_fee = compute_delivery_fee(subtotal, travel_min)
    total = subtotal + delivery_fee

    return {
        "items": items,
        "restaurant_id": rows[0]["restaurant_id"],
        "restaurant_name": rows[0]["restaurant_name"],
        "restaurant_is_open": bool(rows[0]["is_open"]),
        "subtotal": subtotal,
        "delivery_fee": delivery_fee,
        "total_amount": total,
        "item_count": count,
        "eta_minutes": max_prep + travel_min,
        "exceeds_high_value_threshold": total > HIGH_VALUE_THRESHOLD_INR,
    }


def clear_cart(conn: sqlite3.Connection, user_id: str) -> None:
    """Remove all items from a user's cart."""
    conn.execute("DELETE FROM cart_items WHERE user_id = ?", (user_id,))


def add_to_cart(
    conn: sqlite3.Connection,
    user: dict[str, Any],
    *,
    dish_id: str,
    quantity: int = 1,
    replace_cart: bool = False,
    max_budget: int | None = None,
) -> dict[str, Any]:
    """Add or update a dish in the user's cart, enforcing open-restaurant, diet, and allergen guardrails."""
    if quantity < 0:
        raise CommerceError("Quantity cannot be negative.")

    if quantity == 0:
        conn.execute("DELETE FROM cart_items WHERE user_id = ? AND dish_id = ?", (user["id"], dish_id.strip()))
        return view_cart(conn, user)

    dish = conn.execute("SELECT * FROM dishes WHERE id = ?", (dish_id.strip(),)).fetchone()
    if not dish:
        raise CommerceError(f"Dish '{dish_id}' not found.")

    restaurant = conn.execute("SELECT * FROM restaurants WHERE id = ?", (dish["restaurant_id"],)).fetchone()
    if not restaurant or not restaurant["is_open"]:
        raise CommerceError(
            f"Restaurant '{restaurant['name'] if restaurant else dish['restaurant_id']}' is currently closed and cannot take orders."
        )

    # Guardrail 1: Diet enforcement in code
    if not dish_matches_diet(dish["veg_type"], bool(dish["jain_friendly"]), user["diet"]):
        alts = _find_safe_alternatives(conn, user, restaurant["id"])
        raise GuardrailError(
            f"Blocked by diet guardrail: '{dish['name']}' (veg_type={dish['veg_type']}, jain_friendly={bool(dish['jain_friendly'])}) "
            f"is incompatible with your '{user['diet']}' diet. Safe alternatives at {restaurant['name']}: {alts}"
        )

    # Guardrail 2: Allergen enforcement in code
    allergens = json.loads(dish["allergens_json"])
    conflicts = dish_allergen_conflicts(allergens, user["allergens"])
    if conflicts:
        alts = _find_safe_alternatives(conn, user, restaurant["id"])
        raise GuardrailError(
            f"Blocked by allergen guardrail: '{dish['name']}' contains {conflicts}, which conflicts with your allergen profile "
            f"{user['allergens']}. Safe alternatives at {restaurant['name']}: {alts}"
        )

    # Single-restaurant cart enforcement
    existing_rest = conn.execute(
        "SELECT DISTINCT restaurant_id FROM cart_items WHERE user_id = ?", (user["id"],)
    ).fetchone()
    if existing_rest and existing_rest["restaurant_id"] != restaurant["id"]:
        if replace_cart:
            clear_cart(conn, user["id"])
        else:
            raise CommerceError(
                f"Your cart currently has items from restaurant {existing_rest['restaurant_id']}. "
                f"Pass replace_cart=true or clear the cart before adding from {restaurant['id']}."
            )

    existing_item = conn.execute(
        "SELECT id, quantity FROM cart_items WHERE user_id = ? AND dish_id = ?",
        (user["id"], dish["id"]),
    ).fetchone()
    if existing_item:
        conn.execute(
            "UPDATE cart_items SET quantity = ? WHERE id = ?",
            (existing_item["quantity"] + quantity, existing_item["id"]),
        )
    else:
        conn.execute(
            "INSERT INTO cart_items (user_id, dish_id, restaurant_id, quantity) VALUES (?, ?, ?, ?)",
            (user["id"], dish["id"], restaurant["id"], quantity),
        )

    updated_cart = view_cart(conn, user)
    if max_budget is not None and updated_cart["total_amount"] > int(max_budget):
        conn.rollback()
        raise GuardrailError(
            f"Blocked by budget guardrail: total ₹{updated_cart['total_amount']} "
            f"(subtotal ₹{updated_cart['subtotal']} + delivery ₹{updated_cart['delivery_fee']}) "
            f"exceeds requested budget ₹{max_budget}."
        )
    return updated_cart


def set_cart_item_quantity(
    conn: sqlite3.Connection,
    user: dict[str, Any],
    *,
    dish_id: str,
    quantity: int,
) -> dict[str, Any]:
    """Set exact quantity for a dish in the cart (0 removes it)."""
    if quantity <= 0:
        conn.execute("DELETE FROM cart_items WHERE user_id = ? AND dish_id = ?", (user["id"], dish_id.strip()))
        return view_cart(conn, user)

    existing = conn.execute(
        "SELECT id FROM cart_items WHERE user_id = ? AND dish_id = ?",
        (user["id"], dish_id.strip()),
    ).fetchone()
    if existing:
        conn.execute("UPDATE cart_items SET quantity = ? WHERE id = ?", (quantity, existing["id"]))
        return view_cart(conn, user)
    return add_to_cart(conn, user, dish_id=dish_id, quantity=quantity)


def _cart_snapshot_hash(user_id: str, cart: dict[str, Any]) -> str:
    """Compute a deterministic SHA-256 hash binding confirmation_id to user, items, and totals."""
    payload = json.dumps(
        {
            "user_id": user_id,
            "restaurant_id": cart["restaurant_id"],
            "items": cart["items"],
            "subtotal": cart["subtotal"],
            "delivery_fee": cart["delivery_fee"],
            "total_amount": cart["total_amount"],
        },
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def preview_order(conn: sqlite3.Connection, user: dict[str, Any]) -> dict[str, Any]:
    """Validate cart, compute totals/ETA, and issue a short-lived confirmation_id."""
    cart = view_cart(conn, user)
    if not cart["items"]:
        raise CommerceError("Your cart is empty. Add at least one dish before previewing an order.")

    if not cart["restaurant_is_open"]:
        raise CommerceError(f"Restaurant '{cart['restaurant_name']}' is closed and cannot accept orders.")

    # Re-verify every item against current user diet & allergens
    for item in cart["items"]:
        dish = conn.execute("SELECT * FROM dishes WHERE id = ?", (item["dish_id"],)).fetchone()
        if not dish_matches_diet(dish["veg_type"], bool(dish["jain_friendly"]), user["diet"]):
            raise GuardrailError(f"Dish '{dish['name']}' violates your '{user['diet']}' diet.")
        conflicts = dish_allergen_conflicts(json.loads(dish["allergens_json"]), user["allergens"])
        if conflicts:
            raise GuardrailError(f"Dish '{dish['name']}' contains your allergen(s): {conflicts}.")

    confirmation_id = f"conf_{uuid.uuid4().hex[:12]}"
    requires_high_value = cart["total_amount"] > HIGH_VALUE_THRESHOLD_INR
    expires_at = time.time() + CONFIRMATION_TTL_SECONDS
    snap_json = json.dumps(cart["items"])
    snap_hash = _cart_snapshot_hash(user["id"], cart)

    conn.execute(
        """
        INSERT INTO order_confirmations (
            id, user_id, cart_snapshot_json, cart_hash, total_amount, requires_high_value_ack, expires_at, used
        ) VALUES (?, ?, ?, ?, ?, ?, ?, 0)
        """,
        (
            confirmation_id,
            user["id"],
            snap_json,
            snap_hash,
            cart["total_amount"],
            1 if requires_high_value else 0,
            expires_at,
        ),
    )

    result: dict[str, Any] = {
        "confirmation_id": confirmation_id,
        "restaurant_id": cart["restaurant_id"],
        "restaurant_name": cart["restaurant_name"],
        "items": cart["items"],
        "subtotal": cart["subtotal"],
        "delivery_fee": cart["delivery_fee"],
        "total_amount": cart["total_amount"],
        "eta_minutes": cart["eta_minutes"],
        "delivery_address": user["address"],
        "requires_high_value_confirmation": requires_high_value,
        "expires_in_seconds": CONFIRMATION_TTL_SECONDS,
    }
    if requires_high_value:
        result["warning"] = (
            f"Order total ₹{cart['total_amount']} exceeds ₹{HIGH_VALUE_THRESHOLD_INR}. "
            "Ask the user to confirm again before calling place_order with high_value_confirmed=true."
        )
    if user.get("default_budget") and cart["total_amount"] > int(user["default_budget"]):
        result["exceeds_default_budget"] = True
        result["budget_warning"] = (
            f"Order total ₹{cart['total_amount']} exceeds your default budget of ₹{user['default_budget']}."
        )
    return result


def place_order(
    conn: sqlite3.Connection,
    user: dict[str, Any],
    *,
    confirmation_id: str,
    high_value_confirmed: bool = False,
    budget_override_confirmed: bool = False,
) -> dict[str, Any]:
    """Place an order atomically using a valid, unexpired confirmation_id from preview_order."""
    if not confirmation_id or not confirmation_id.strip():
        raise GuardrailError("A valid confirmation_id from preview_order is required to place an order.")

    conf_id = confirmation_id.strip()
    now_ts = time.time()
    conf = conn.execute(
        "SELECT * FROM order_confirmations WHERE id = ? AND user_id = ?",
        (conf_id, user["id"]),
    ).fetchone()
    if not conf:
        raise GuardrailError("Invalid confirmation_id. Call preview_order first to obtain a valid confirmation_id.")
    if conf["used"]:
        raise GuardrailError("This confirmation_id has already been used. Call preview_order again.")
    if now_ts > conf["expires_at"]:
        raise GuardrailError("This confirmation_id has expired. Call preview_order again.")

    cart = view_cart(conn, user)
    if not cart["items"]:
        raise CommerceError("Cart is empty.")
    if not cart["restaurant_is_open"]:
        raise CommerceError(f"Restaurant '{cart['restaurant_name']}' is closed.")

    # Defense-in-depth: re-verify every dish against user's current diet & allergens at placement time
    for item in cart["items"]:
        dish = conn.execute("SELECT * FROM dishes WHERE id = ?", (item["dish_id"],)).fetchone()
        if not dish or not dish_matches_diet(dish["veg_type"], bool(dish["jain_friendly"]), user["diet"]):
            raise GuardrailError(f"Dish '{item['name']}' violates your '{user['diet']}' diet.")
        conflicts = dish_allergen_conflicts(json.loads(dish["allergens_json"]), user["allergens"])
        if conflicts:
            raise GuardrailError(f"Dish '{item['name']}' contains your allergen(s): {conflicts}.")

    current_hash = _cart_snapshot_hash(user["id"], cart)
    stored_hash = conf["cart_hash"] if "cart_hash" in conf.keys() and conf["cart_hash"] else ""
    if (stored_hash and not hmac.compare_digest(stored_hash, current_hash)) or (
        json.dumps(cart["items"]) != conf["cart_snapshot_json"]
    ):
        raise GuardrailError("Cart changed after preview_order. Please call preview_order again.")

    if conf["requires_high_value_ack"] and not high_value_confirmed:
        raise GuardrailError(
            f"Order total ₹{cart['total_amount']} exceeds ₹{HIGH_VALUE_THRESHOLD_INR}. "
            "Explicit user re-confirmation (high_value_confirmed=true) is required."
        )

    default_budget = user.get("default_budget")
    if default_budget and cart["total_amount"] > int(default_budget) and not (
        budget_override_confirmed or high_value_confirmed
    ):
        raise GuardrailError(
            f"Order total ₹{cart['total_amount']} (subtotal ₹{cart['subtotal']} + delivery ₹{cart['delivery_fee']}) "
            f"exceeds your budget of ₹{default_budget}. Explicit approval (budget_override_confirmed=true) is required."
        )

    # Atomic single-use claim to prevent duplicate orders under concurrent requests
    claim = conn.execute(
        """
        UPDATE order_confirmations
        SET used = 1
        WHERE id = ? AND user_id = ? AND used = 0 AND expires_at > ?
        """,
        (conf_id, user["id"], now_ts),
    )
    if claim.rowcount != 1:
        raise GuardrailError("This confirmation_id was already consumed or expired. Call preview_order again.")

    now = _now_iso()
    order_id = f"ORD-{uuid.uuid4().hex[:8].upper()}"
    conn.execute(
        """
        INSERT INTO orders (
            id, user_id, restaurant_id, restaurant_name, items_json,
            subtotal, delivery_fee, total_amount, delivery_address, eta_minutes,
            status, confirmation_id, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'PLACED', ?, ?, ?)
        """,
        (
            order_id,
            user["id"],
            cart["restaurant_id"],
            cart["restaurant_name"],
            json.dumps(cart["items"]),
            cart["subtotal"],
            cart["delivery_fee"],
            cart["total_amount"],
            user["address"],
            cart["eta_minutes"],
            conf_id,
            now,
            now,
        ),
    )
    clear_cart(conn, user["id"])
    return track_order(conn, user, order_id=order_id)


def _format_order(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "order_id": row["id"],
        "restaurant_id": row["restaurant_id"],
        "restaurant_name": row["restaurant_name"],
        "items": json.loads(row["items_json"]),
        "subtotal": row["subtotal"] if "subtotal" in row.keys() else row["total_amount"],
        "delivery_fee": row["delivery_fee"] if "delivery_fee" in row.keys() else 0,
        "total_amount": row["total_amount"],
        "delivery_address": row["delivery_address"],
        "eta_minutes": row["eta_minutes"],
        "status": row["status"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def track_order(conn: sqlite3.Connection, user: dict[str, Any], *, order_id: str | None = None) -> dict[str, Any]:
    """Track a specific order (or the user's most recent order) with per-user isolation."""
    if order_id:
        row = conn.execute(
            "SELECT * FROM orders WHERE id = ? AND user_id = ?",
            (order_id.strip(), user["id"]),
        ).fetchone()
    else:
        row = conn.execute(
            "SELECT * FROM orders WHERE user_id = ? ORDER BY created_at DESC LIMIT 1",
            (user["id"],),
        ).fetchone()

    if not row:
        raise CommerceError("Order not found.")
    return _format_order(row)


def list_orders(conn: sqlite3.Connection, user: dict[str, Any], limit: int = 20) -> list[dict[str, Any]]:
    """List a user's orders newest-first."""
    rows = conn.execute(
        "SELECT * FROM orders WHERE user_id = ? ORDER BY created_at DESC LIMIT ?",
        (user["id"], limit),
    ).fetchall()
    return [_format_order(r) for r in rows]


def cancel_order(conn: sqlite3.Connection, user: dict[str, Any], *, order_id: str) -> dict[str, Any]:
    """Cancel an order if it has not yet gone out for delivery or been delivered."""
    row = conn.execute(
        "SELECT * FROM orders WHERE id = ? AND user_id = ?",
        (order_id.strip(), user["id"]),
    ).fetchone()
    if not row:
        raise CommerceError(f"Order '{order_id}' not found.")

    validate_order_transition(row["status"], "CANCELLED")

    now = _now_iso()
    conn.execute(
        "UPDATE orders SET status = 'CANCELLED', updated_at = ? WHERE id = ?",
        (now, row["id"]),
    )
    return track_order(conn, user, order_id=row["id"])


def advance_order_statuses(conn: sqlite3.Connection) -> int:
    """Advance active orders along PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED."""
    now_dt = datetime.now(timezone.utc)
    rows = conn.execute(
        "SELECT id, status, updated_at FROM orders WHERE status NOT IN ('DELIVERED', 'CANCELLED')"
    ).fetchall()
    updated = 0
    for row in rows:
        try:
            idx = ORDER_STATUS_FLOW.index(row["status"])
        except ValueError:
            continue
        if idx >= len(ORDER_STATUS_FLOW) - 1:
            continue
        last_dt = datetime.fromisoformat(row["updated_at"])
        if (now_dt - last_dt).total_seconds() >= SIMULATOR_STEP_SECONDS:
            next_status = ORDER_STATUS_FLOW[idx + 1]
            conn.execute(
                "UPDATE orders SET status = ?, updated_at = ? WHERE id = ?",
                (next_status, now_dt.isoformat(), row["id"]),
            )
            updated += 1
    return updated


def get_user_preferences_summary(conn: sqlite3.Connection, user_id: str) -> dict[str, Any]:
    """Summarize past orders + explicit user preference memory controls (Bonus B)."""
    pref_row = conn.execute(
        "SELECT favorite_cuisines_json, preferred_spice_level, memory_enabled FROM user_preferences WHERE user_id = ?",
        (user_id,),
    ).fetchone()
    memory_enabled = bool(pref_row["memory_enabled"]) if pref_row else True
    explicit_cuisines = json.loads(pref_row["favorite_cuisines_json"]) if pref_row else []
    explicit_spice = pref_row["preferred_spice_level"] if pref_row else None

    if not memory_enabled:
        return {
            "memory_enabled": False,
            "past_orders_count": 0,
            "favorite_restaurants": [],
            "frequent_dishes": [],
            "favorite_cuisines": explicit_cuisines,
            "preferred_spice_level": explicit_spice,
        }

    rows = conn.execute(
        """
        SELECT o.restaurant_id, o.restaurant_name, o.items_json, r.cuisine
        FROM orders o
        LEFT JOIN restaurants r ON r.id = o.restaurant_id
        WHERE o.user_id = ? AND o.status != 'CANCELLED'
        ORDER BY o.created_at DESC LIMIT 15
        """,
        (user_id,),
    ).fetchall()

    rest_counts: dict[str, int] = {}
    dish_counts: dict[str, int] = {}
    cuisine_counts: dict[str, int] = {}
    spice_sum = 0
    spice_n = 0

    for r in rows:
        r_label = f"{r['restaurant_name']} ({r['restaurant_id']})"
        rest_counts[r_label] = rest_counts.get(r_label, 0) + 1
        if r["cuisine"]:
            cuisine_counts[r["cuisine"]] = cuisine_counts.get(r["cuisine"], 0) + 1
        for item in json.loads(r["items_json"]):
            d_label = f"{item['name']} ({item['dish_id']})"
            qty = item.get("quantity", 1)
            dish_counts[d_label] = dish_counts.get(d_label, 0) + qty
            if item.get("spice_level") is not None:
                spice_sum += int(item["spice_level"]) * qty
                spice_n += qty

    inferred_cuisines = [c for c, _ in sorted(cuisine_counts.items(), key=lambda x: -x[1])[:3]]
    inferred_spice = round(spice_sum / spice_n) if spice_n else None

    return {
        "memory_enabled": True,
        "past_orders_count": len(rows),
        "favorite_restaurants": sorted(rest_counts.items(), key=lambda x: -x[1])[:3],
        "frequent_dishes": sorted(dish_counts.items(), key=lambda x: -x[1])[:5],
        "favorite_cuisines": explicit_cuisines or inferred_cuisines,
        "preferred_spice_level": explicit_spice if explicit_spice is not None else inferred_spice,
    }


def update_user_preferences(
    conn: sqlite3.Connection,
    user_id: str,
    *,
    favorite_cuisines: list[str] | None = None,
    preferred_spice_level: int | None = None,
    memory_enabled: bool | None = None,
) -> dict[str, Any]:
    """Update user-controlled preference memory settings."""
    existing = conn.execute("SELECT * FROM user_preferences WHERE user_id = ?", (user_id,)).fetchone()
    cuisines_json = (
        json.dumps([c.strip() for c in favorite_cuisines if c.strip()])
        if favorite_cuisines is not None
        else (existing["favorite_cuisines_json"] if existing else "[]")
    )
    spice = (
        max(1, min(5, int(preferred_spice_level)))
        if preferred_spice_level is not None
        else (existing["preferred_spice_level"] if existing else None)
    )
    mem = (
        (1 if memory_enabled else 0)
        if memory_enabled is not None
        else (existing["memory_enabled"] if existing else 1)
    )
    now = _now_iso()
    conn.execute(
        """
        INSERT INTO user_preferences (user_id, favorite_cuisines_json, preferred_spice_level, memory_enabled, updated_at)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(user_id) DO UPDATE SET
            favorite_cuisines_json = excluded.favorite_cuisines_json,
            preferred_spice_level = excluded.preferred_spice_level,
            memory_enabled = excluded.memory_enabled,
            updated_at = excluded.updated_at
        """,
        (user_id, cuisines_json, spice, mem, now),
    )
    return get_user_preferences_summary(conn, user_id)


# --- Bonus: Group Ordering via Shared Links ---


def create_group_order(conn: sqlite3.Connection, user: dict[str, Any], restaurant_id: str | None = None) -> dict[str, Any]:
    """Create an unguessable, 24-hour expiring group order session hosted by the user."""
    group_id = f"grp_{uuid.uuid4().hex[:16]}"
    expires_at = time.time() + 24 * 3600
    conn.execute(
        "INSERT INTO group_orders (id, host_user_id, restaurant_id, status, expires_at, created_at) VALUES (?, ?, ?, 'OPEN', ?, ?)",
        (group_id, user["id"], restaurant_id, expires_at, _now_iso()),
    )
    return get_group_order(conn, group_id)


def get_group_order(conn: sqlite3.Connection, group_id: str) -> dict[str, Any]:
    """Retrieve a group order and its participant items."""
    grp = conn.execute("SELECT * FROM group_orders WHERE id = ?", (group_id.strip(),)).fetchone()
    if not grp:
        raise CommerceError(f"Group order '{group_id}' not found.")
    exp = grp["expires_at"] if "expires_at" in grp.keys() else 0
    if exp and time.time() > exp and grp["status"] == "OPEN":
        conn.execute("UPDATE group_orders SET status = 'EXPIRED' WHERE id = ?", (grp["id"],))
        grp = conn.execute("SELECT * FROM group_orders WHERE id = ?", (grp["id"],)).fetchone()
    rows = conn.execute(
        """
        SELECT gi.id, gi.participant_name, gi.dish_id, gi.quantity, d.name, d.price, d.veg_type,
               d.restaurant_id, r.name AS restaurant_name
        FROM group_order_items gi
        JOIN dishes d ON d.id = gi.dish_id
        JOIN restaurants r ON r.id = d.restaurant_id
        WHERE gi.group_id = ?
        ORDER BY gi.id ASC
        """,
        (grp["id"],),
    ).fetchall()
    items = [
        {
            "id": r["id"],
            "participant_name": r["participant_name"],
            "dish_id": r["dish_id"],
            "name": r["name"],
            "quantity": r["quantity"],
            "unit_price": r["price"],
            "line_total": r["price"] * r["quantity"],
            "veg_type": r["veg_type"],
            "restaurant_id": r["restaurant_id"],
            "restaurant_name": r["restaurant_name"],
        }
        for r in rows
    ]
    return {
        "group_id": grp["id"],
        "host_user_id": grp["host_user_id"],
        "restaurant_id": grp["restaurant_id"],
        "status": grp["status"],
        "total_amount": sum(i["line_total"] for i in items),
        "items": items,
    }


def close_group_order(conn: sqlite3.Connection, user: dict[str, Any], group_id: str) -> dict[str, Any]:
    """Revoke/close a group order (host only)."""
    grp = get_group_order(conn, group_id)
    if grp["host_user_id"] != user["id"]:
        raise CommerceError("Only the group order host can close this group order.")
    conn.execute("UPDATE group_orders SET status = 'CLOSED' WHERE id = ?", (grp["group_id"],))
    return get_group_order(conn, grp["group_id"])


def add_group_order_item(
    conn: sqlite3.Connection,
    *,
    group_id: str,
    participant_name: str,
    dish_id: str,
    quantity: int = 1,
) -> dict[str, Any]:
    """Allow a friend to add a dish to an open group order (enforcing single-restaurant & host safety)."""
    grp = conn.execute("SELECT * FROM group_orders WHERE id = ?", (group_id.strip(),)).fetchone()
    if not grp or grp["status"] != "OPEN":
        raise CommerceError("Group order is not open.")
    if quantity <= 0:
        raise CommerceError("Quantity must be positive.")

    dish = conn.execute("SELECT * FROM dishes WHERE id = ?", (dish_id.strip(),)).fetchone()
    if not dish:
        raise CommerceError(f"Dish '{dish_id}' not found.")
    rest = conn.execute("SELECT * FROM restaurants WHERE id = ?", (dish["restaurant_id"],)).fetchone()
    if not rest or not rest["is_open"]:
        raise CommerceError("Restaurant is closed.")

    if grp["restaurant_id"] and grp["restaurant_id"] != dish["restaurant_id"]:
        raise CommerceError(f"Group order is locked to restaurant {grp['restaurant_id']}.")
    if not grp["restaurant_id"]:
        conn.execute("UPDATE group_orders SET restaurant_id = ? WHERE id = ?", (dish["restaurant_id"], grp["id"]))

    conn.execute(
        """
        INSERT INTO group_order_items (group_id, participant_name, dish_id, quantity, created_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (grp["id"], participant_name.strip() or "Friend", dish["id"], quantity, _now_iso()),
    )
    return get_group_order(conn, grp["id"])


def import_group_order_to_cart(conn: sqlite3.Connection, user: dict[str, Any], group_id: str) -> dict[str, Any]:
    """Merge all items from a hosted group order into the host's cart (enforcing host guardrails)."""
    grp = get_group_order(conn, group_id)
    if grp["host_user_id"] != user["id"]:
        raise CommerceError("Only the group order host can import items into their cart.")
    clear_cart(conn, user["id"])
    for item in grp["items"]:
        add_to_cart(conn, user, dish_id=item["dish_id"], quantity=item["quantity"])
    return view_cart(conn, user)
