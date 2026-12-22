# Twiggy Genie — Architecture

## Overview

Twiggy Genie is composed of three integrated layers running in a single FastAPI/ASGI service (`app/main.py`):

1. **Twiggy Commerce API & SQLite Store (`app/db.py`, `app/auth.py`, `app/commerce.py`)**
   - Seeded idempotently from `data/twiggy_genie_v1/` (120 restaurants across 6 cities, 3,000 dishes, preserving `R001`–`R120` and `D0001`–`D3000`).
   - Per-user isolation: every cart, confirmation token, order, and chat session is scoped to `user_id`.
   - ETA calculation: `prep_minutes + max(5, round(haversine_km(user, restaurant) * 3.0))`.
   - Background order-status simulator: advances active orders through `PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED`.

2. **Twiggy MCP Server (`app/mcp_server.py`)**
   - Built with the official MCP Python SDK (`mcp.server.mcpserver.MCPServer`, Streamable HTTP transport) exposed at `/mcp`.
   - Wrapped with `BearerAuthMCPMiddleware`, which validates `Authorization: Bearer <token>` on every HTTP request and binds the resolved user profile to a `contextvars.ContextVar` for tool execution.
   - Exposes 8 typed tools: `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`.

3. **Genie AI Agent & Web App (`app/agent.py`, `static/`)**
   - Uses Google Gemini (`gemini-3.5-flash-lite`) with function calling over the exact same 8 MCP-aligned tools.
   - Streams SSE events (`tool_call`, `tool_result`, `cart`, `token`, `done`) to the web UI (`POST /api/chat/stream`), alongside a live order-status SSE stream (`GET /api/orders/stream`).
   - Includes past-order preference memory, Hinglish support, time-of-day hints, and Web Speech API voice input/output.

## Why Guardrails Live in Code (Not Just Prompts)

- **Diet & Allergen Enforcement (`commerce.add_to_cart`)**: Even if an LLM or external MCP client attempts to add an unsafe dish, `add_to_cart` rejects any dish that violates the user's `diet` (`veg`, `jain`, `eggetarian`, `nonveg`) or intersects `user.allergens`, returning safe alternatives from the same restaurant.
- **Confirmation ID Flow (`preview_order` -> `place_order`)**: `place_order` requires a server-generated, single-use, 10-minute-TTL `confirmation_id` whose `cart_snapshot_json` must match the current cart. This prevents an agent (or prompt injection) from placing an unreviewed order directly.
- **High-Value Re-Confirmation (> ₹2,000)**: `preview_order` flags carts over ₹2,000 (`requires_high_value_confirmation: true`), and `place_order` rejects execution unless `high_value_confirmed=True` is explicitly provided.
- **Prompt Injection Defense**: Restaurant descriptions are sanitized via `commerce.sanitize_description` before reaching the model or MCP clients, and the system prompt explicitly marks merchant text as untrusted data.
