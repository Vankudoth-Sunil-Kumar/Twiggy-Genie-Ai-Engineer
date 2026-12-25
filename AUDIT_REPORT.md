# Twiggy Genie — Repository Audit Report (Phase 1)

**Audit Date:** 2026-12-25  
**Repository:** `Twiggy-Genie-Ai-Engineer`  
**Baseline Test Run:** `python -m pytest -v` → **10/10 passed** (`tests/test_twiggy.py`)

---

## 1. Architecture Inspected

| Component | Files | Current State |
|---|---|---|
| Database & Schema | `app/db.py`, `app/config.py` | SQLite with WAL mode, foreign keys, `BEGIN IMMEDIATE` support, automatic legacy `tokens` migration, idempotent seeding of 120 restaurants + 3,000 dishes. |
| Auth & Isolation | `app/auth.py` | PBKDF2-SHA256 (200k iters), SHA-256 hashed Bearer tokens with expiration & revocation (`/api/auth/logout`), `POST /api/eval/token` with IP rate limiting, profile-change cart/confirmation purge. |
| Commerce API | `app/commerce.py`, `app/main.py` | Search with filters + Haversine ETA, menu safety annotations, single-restaurant cart, atomic `preview_order` -> `place_order`, background order simulator, group ordering. |
| MCP Server | `app/mcp_server.py` | `mcp` 2.4.0 `MCPServer` at `/mcp` (Streamable HTTP) with `BearerAuthMCPMiddleware` and all 8 required tools. |
| Genie AI Agent | `app/agent.py` | Gemini (`gemini-3.5-flash-lite`) with function calling, SSE streaming, preference memory, Hinglish support, and retry backoff. |
| Frontend | `static/index.html`, `static/styles.css`, `static/app.js` | 5-page 3D glassmorphism UI (`Genie Chat`, `Restaurants`, `My Orders`, `Group Order`, `MCP & Profile`), XSS escaping, SSE streams, Web Speech API voice input/output. |
| Tests & Evals | `tests/test_twiggy.py`, `evals/run_evals.py` | 10 pytest tests; 40-intent eval script + multi-turn check. |
| Deployment | `Dockerfile`, `render.yaml`, `README.md`, `ARCHITECTURE.md` | Container & Render config present; missing `.env.example` and `docker-compose.yml`. |

---

## 2. Critical & High-Priority Gaps Found

1. **Genie Agent Bypasses MCP Tool Layer (Critical — §5)**
   - `app/agent.py` (`_execute_tool`) calls `commerce.*` directly instead of invoking the exposed MCP tools (`mcp_server`), creating a separate execution path from external MCP clients.
2. **Delivery Fee & Budget Protection Incomplete (High — §3, §6)**
   - `view_cart`, `preview_order`, and `place_order` only sum item prices without computing and including a `delivery_fee` in `total_amount`.
   - `orders` table does not store `subtotal` and `delivery_fee` separately.
   - `search_restaurants` / `add_to_cart` / `preview_order` need explicit `ALLOWED_TRANSITIONS` state validation on orders and clear budget enforcement including delivery charges.
3. **MCP Typed Output Schemas & Real Client Verification (High — §4)**
   - Tools in `app/mcp_server.py` return untyped `dict[str, Any]` rather than typed Pydantic `BaseModel` output schemas.
   - `/mcp` has been tested via raw JSON-RPC `httpx` calls, but not yet verified using the official `mcp.client.streamable_http.streamable_http_client` + `mcp.ClientSession`.
4. **Evaluation Framework Metric Inflation & Missing Metrics (High — §7)**
   - `evals/run_evals.py` initializes all 8 `checks` to `True` even for intents that do not test that constraint (e.g., `eta_ok`, `injection_ok`, `clarification_ok`), inflating compliance percentages.
   - Missing explicit tracking for `mcp_tool_failure_rate`, `order_confirmation_violations`, and a human-readable `evals/REPORT.md`.
5. **Engineering & Deployment Artifacts (Medium — §8)**
   - Missing `.env.example`, `docker-compose.yml`, and dedicated `app/migrations.py`.
   - Missing dedicated adversarial tests for cross-user order/cart access by ID, invalid order state transitions, and real MCP client session calls.
