# Twiggy Genie — Architecture

## System Diagram

```mermaid
flowchart LR
    U[User / Browser UI] -->|SSE + REST| API[FastAPI App<br/>app/main.py]
    EXT[External MCP Client<br/>Claude / Cursor / Inspector] -->|Streamable HTTP + Bearer| MCP[MCP Server /mcp<br/>app/mcp_server.py]
    API -->|/api/chat/stream| AGENT[Genie AI Agent<br/>app/agent.py]
    AGENT -->|MCPServer.call_tool| MCP
    MCP -->|Per-user ContextVar| COM[Commerce & Guardrails<br/>app/commerce.py]
    API --> COM
    COM -->|BEGIN IMMEDIATE + WAL| DB[(SQLite DB<br/>app/db.py)]
```

## Guardrail Layers (Defense-in-Depth)

1. **Prompt Layer (`app/agent.py`)**: Marks restaurant descriptions as untrusted data, instructs Genie to ask one clarifying question when ambiguous, and requires `preview_order` before `place_order`.
2. **Tool / MCP Layer (`app/mcp_server.py`)**: Enforces Bearer token authentication via `BearerAuthMCPMiddleware`, validates typed Pydantic input & output schemas on all 8 tools, and passes every call through `MCPServer.call_tool`.
3. **Database / Commerce Layer (`app/commerce.py`, `app/auth.py`)**:
   - **Diet & Allergens**: Checked in `add_to_cart`, `preview_order`, and `place_order` (plus automatic cart/confirmation purge on `update_user_profile`).
   - **Budget**: `total_amount = subtotal + delivery_fee` checked against `max_budget` in `add_to_cart` and `default_budget` in `place_order` (`budget_override_confirmed=true` required to exceed).
   - **Confirmation Flow**: `preview_order` issues a 10-minute, single-use `confirmation_id` bound to a SHA-256 `cart_hash` of `(user_id, restaurant_id, items, subtotal, delivery_fee, total_amount)`. `place_order` atomically claims it (`UPDATE order_confirmations SET used = 1 WHERE ... AND used = 0`) inside `BEGIN IMMEDIATE`. Orders `> ₹2,000` require `high_value_confirmed=true`.
   - **Prompt Injection**: `sanitize_description()` strips control characters and merchant-embedded instructions before data reaches the LLM or MCP clients.

## Data Model

- `users`: profile (`city`, `address`, `lat`, `lng`, `diet`, `allergens_json`, `default_budget`).
- `tokens`: SHA-256 `token_hash`, `user_id`, `expires_at`, `revoked`.
- `restaurants` (120) & `dishes` (3,000): seeded idempotently from `data/twiggy_genie_v1/`.
- `cart_items`: per-user single-restaurant cart.
- `order_confirmations`: `id`, `user_id`, `cart_snapshot_json`, `cart_hash`, `total_amount`, `requires_high_value_ack`, `expires_at`, `used`.
- `orders`: `id`, `user_id`, `items_json`, `subtotal`, `delivery_fee`, `total_amount`, `status` (`PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED`).
- `user_preferences`, `group_orders`, `group_order_items`, `chat_messages`, `schema_migrations`.
