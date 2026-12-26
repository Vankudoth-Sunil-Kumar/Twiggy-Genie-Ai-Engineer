# Twiggy Genie — Judge Walkthrough & Q&A Guide

### 1. Why did you choose MCP?
MCP decouples Twiggy's commerce capabilities (`search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`) from any single UI or LLM. Both external assistants (Claude Desktop, Cursor, MCP Inspector) and our built-in Genie web agent execute through the exact same `MCPServer` (`/mcp` Streamable HTTP) and `invoke_mcp_tool` path.

### 2. How does MCP authentication work?
Every HTTP request to `/mcp` passes through `BearerAuthMCPMiddleware` (`app/mcp_server.py`). It extracts `Authorization: Bearer <token>`, hashes it with SHA-256 (`auth.hash_token`), validates against `tokens` (`revoked = 0 AND expires_at > now`), and binds the resolved user dict to a per-request `contextvars.ContextVar` (`_current_user_var`).

### 3. Why does the confirmation ID live in the backend (and not in the prompt)?
Prompt-only confirmation can be bypassed by prompt injections (like `R041` in the dataset) or LLM hallucinations. In `app/commerce.py`, `preview_order()` creates a server-side, single-use, 10-minute-TTL `confirmation_id` bound to a SHA-256 `cart_hash` of `(user_id, restaurant_id, items, subtotal, delivery_fee, total_amount)`. `place_order()` atomically claims it in SQLite (`BEGIN IMMEDIATE`). In addition, `app/agent.py` blocks `place_order` in the same turn as `preview_order`.

### 4. How do you prevent prompt injection?
Defense-in-depth across 3 layers:
1. `commerce.sanitize_description()` strips control characters and injection patterns from untrusted restaurant descriptions before data reaches the LLM or MCP clients.
2. The system prompt explicitly marks merchant text as untrusted data.
3. Even if the LLM is tricked, `add_to_cart` and `place_order` enforce diet, allergen, budget, and `confirmation_id` rules in Python code.

### 5. How do you enforce allergens (and dietary changes)?
`dish_matches_diet()` and `dish_allergen_conflicts()` run in Python inside `add_to_cart`, `preview_order`, and `place_order`, returning HTTP 422 / `GuardrailError` with safe alternatives. If a user updates their diet, allergens, or lowers their budget via `PUT /api/profile`, `auth.update_user_profile()` automatically purges unsafe cart items and invalidates pending `order_confirmations`.

### 6. What happens if the LLM makes a wrong decision?
- Wrong dish (allergen/diet): `add_to_cart` rejects it and returns safe alternatives.
- Skips preview: `place_order` rejects missing/invalid `confirmation_id`.
- Tries to order > ₹2,000 or > `default_budget` without approval: `place_order` rejects unless `high_value_confirmed=true` / `budget_override_confirmed=true`.
- Wrong additive quantity (`"make it two"`): system prompt explains `add_to_cart` delta semantics and `view_cart` inspection.

### 7. How does user isolation work?
Every `cart_items`, `order_confirmations`, `orders`, `user_preferences`, and `chat_messages` row is keyed by `user_id` derived strictly from the authenticated Bearer token—never from client-supplied IDs. Cross-user `track_order`, `cancel_order`, or `place_order` attempts fail with 404/400/422.

### 8. How do you prevent duplicate orders?
`place_order` runs inside `db_session(immediate=True)` (`BEGIN IMMEDIATE`) and executes an atomic conditional update: `UPDATE order_confirmations SET used = 1 WHERE id = ? AND user_id = ? AND used = 0 AND expires_at > ?`. Under concurrent requests, only 1 writer gets `rowcount == 1`; all others fail with 422.

### 9. How do you evaluate agent quality?
`evals/run_evals.py` evaluates all 40 standard intents + 15 adversarial intents + a multi-turn edit & confirm scenario against actual SQLite DB state and tool-call logs (never trusting reply text alone). It reports task success, per-constraint compliance (applicable denominators only), p50/p95 latency, token cost, and MCP failure rate into `evals/report.json` and `evals/REPORT.md`.

### 10. What is your biggest known limitation?
1. Render's free tier spins down after 15 minutes of inactivity (~30s cold start).
2. SQLite WAL + `BEGIN IMMEDIATE` is single-node; multi-replica horizontal scaling would require PostgreSQL.
3. Free-tier Gemini API keys have a 500 requests/day quota.

### 11. What would you improve for production?
Migrate `db_session` to PostgreSQL with `SELECT ... FOR UPDATE`, add Redis-backed distributed rate limiting, integrate a live weather API for weather-aware suggestions, and run Playwright + evals in GitHub Actions CI.
