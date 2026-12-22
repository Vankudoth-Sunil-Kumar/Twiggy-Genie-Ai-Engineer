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

## Security & Guardrails (Defense-in-Depth)

- **Hashed, Expiring & Revocable Tokens (`app/auth.py`, `app/db.py`)**: Bearer tokens are stored as SHA-256 hashes (`token_hash`) with `expires_at` and `revoked` flags (`/api/auth/logout`). `/api/eval/token` is IP rate-limited without breaking automated testing.
- **Diet & Allergen Enforcement (`app/commerce.py`)**: Enforced in `add_to_cart`, `preview_order`, and `place_order`—not just in the system prompt. Updating a user's dietary/allergen profile (`update_user_profile`) automatically purges incompatible cart items and invalidates pending confirmation IDs.
- **Atomic Confirmation ID Flow (`preview_order` -> `place_order`)**: `place_order` uses `BEGIN IMMEDIATE` transactions and an atomic conditional `UPDATE order_confirmations SET used = 1 WHERE ... AND used = 0` claim to prevent duplicate orders under concurrent requests, expired IDs, or cart tampering after preview.
- **High-Value Re-Confirmation (> ₹2,000)**: `preview_order` flags carts over ₹2,000 (`requires_high_value_confirmation: true`), and `place_order` rejects execution unless `high_value_confirmed=True` is explicitly provided.
- **Prompt Injection Defense**: Restaurant descriptions are sanitized via `commerce.sanitize_description` (stripping control chars and injection payloads) before reaching the model or MCP clients, and the system prompt marks merchant text as untrusted data.
- **XSS & HTTP Hardening (`app/main.py`, `static/app.js`)**: All dynamic UI strings are HTML-escaped via `escapeHtml()`, CORS is restricted via `ALLOWED_ORIGINS`, and `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and `Referrer-Policy` headers are set.
