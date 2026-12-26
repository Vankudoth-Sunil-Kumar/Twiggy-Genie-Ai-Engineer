# Security Architecture & Test Report

Twiggy Genie enforces all safety, authorization, and financial integrity rules deterministically in backend Python code (`app/auth.py`, `app/commerce.py`, `app/mcp_server.py`) rather than relying on LLM prompt instructions.

## Implemented Controls

- **Password & Token Security (`app/auth.py`)**:
  - PBKDF2-HMAC-SHA256 password hashing (`200,000` iterations) with per-user random salt.
  - SHA-256 hashed bearer tokens stored in SQLite with configurable TTL (`TOKEN_TTL_SECONDS`, default 7 days) and explicit logout revocation.
  - Per-user isolation via `user_id` ownership checks on carts, orders, chat history, and group order management.
- **Diet, Allergen & Budget Guardrails (`app/commerce.py`)**:
  - Allergen overlap detection (`user.allergens` vs `dish.allergens`) enforced at search, cart addition, order preview, and order placement.
  - Dietary compatibility (`veg`, `jain`, `eggetarian`, `nonveg`) enforced in code; updating a user's profile automatically purges incompatible cart items and invalidates stale confirmations.
  - Total budget validation (`subtotal + delivery_fee`) enforced against `max_budget` and `default_budget`.
- **Atomic Order Confirmation & Replay Protection (`app/commerce.py`)**:
  - `preview_order` generates a 10-minute single-use `confirmation_id` bound to a SHA-256 `cart_hash` of `(user_id, restaurant_id, items, subtotal, delivery_fee, total_amount)`.
  - `place_order` atomically claims the confirmation (`UPDATE order_confirmations SET used = 1 WHERE ... AND used = 0`) inside SQLite `BEGIN IMMEDIATE` to prevent race conditions, cart tampering, and duplicate orders.
  - Orders above ₹2,000 require explicit `high_value_confirmed=true`.
- **Prompt-Injection Defense (`app/commerce.py`, `app/agent.py`)**:
  - `sanitize_description()` strips control characters and merchant-embedded instruction payloads from restaurant and dish descriptions before LLM or MCP exposure.

## Verification

Run the security & guardrail test suites:

```bash
python -m pytest -v
```

Includes `tests/test_twiggy.py` (14 core auth, IDOR, concurrency, confirmation, and MCP tests) and `tests/test_hidden_scenarios.py` (15 adversarial guardrail scenarios covering peanut allergies, prompt injections, >₹2,000 confirmation, expired tokens, closed restaurants, and replay attacks).
