# Twiggy Genie — Final Competition Readiness Report

## 1. Official Rubric Coverage

| Category | Max | Implementation & Verification Evidence |
|---|---:|---|
| Auth & Data Model | 10 | PBKDF2-SHA256, SHA-256 hashed expiring/revocable Bearer tokens, `POST /api/eval/token`, strict per-user isolation, `app/migrations.py` (`schema_migrations`), `BEGIN IMMEDIATE` atomic transactions. |
| Commerce API | 15 | 120 restaurants & 3,000 dishes, 6 filters, Haversine ETA, distance-based `delivery_fee`, `subtotal` + `total_amount`, `ALLOWED_ORDER_TRANSITIONS`, closed-restaurant rejection, background simulator. |
| MCP Server | 20 | Official `mcp` Python SDK (`MCPServer`) at `/mcp` (Streamable HTTP + Bearer auth), all 8 tools with Pydantic input & output schemas, verified end-to-end via `mcp.ClientSession` over `streamable_http_client`. |
| Agent Quality | 20 | Gemini (`gemini-3.5-flash-lite`) routing tool calls through `MCPServer.call_tool` (`invoke_mcp_tool`), multi-turn cart edits, clarifying questions, explicit confirmation, SSE streaming, retry backoff. |
| Guardrails | 15 | Code-enforced diet & allergen checks (`add_to_cart`, `preview_order`, `place_order`), profile-change cart/confirmation purge, atomic single-use `confirmation_id`, cart-snapshot integrity, `> ₹2,000` re-confirmation, prompt-injection sanitization. |
| Evaluations | 10 | Honest per-metric denominators in `evals/run_evals.py` generating `evals/report.json` and `evals/REPORT.md` (40/40 intents + multi-turn check verified in prior run; latest `pytest` 11/11 passing after final edits). |
| Engineering | 10 | Modular `app/` architecture, `Dockerfile`, `docker-compose.yml`, `render.yaml`, `.env.example`, `AUDIT_REPORT.md`, `SECURITY_TEST_REPORT.md`, `RESPONSIVE_TEST_REPORT.md` (12/12 viewports passing). |
| Bonus | +30 | Streaming tool-call trace, editable Preference Memory (`GET/PUT /api/preferences`), SSE live order tracking, Web Speech API voice ordering, Hinglish support, expiring Group Ordering, time-of-day context. |

## 2. Verified Test Suites

- **Backend, Security & Real MCP SDK Client (`python -m pytest -v`)**: **11/11 passed** (`tests/test_twiggy.py`).
- **Multi-Viewport Responsive Browser Suite (`python tests/test_responsive.py`)**: **12/12 viewports passed** (`320×568` to `1920×1080` + phone/tablet landscape, 0 horizontal overflow, 0 JS errors, 0 failed API calls).

## 3. Remaining Limitations

- Local development uses SQLite (with WAL mode & `BEGIN IMMEDIATE`); `render.yaml` and `docker-compose.yml` support persistent disk/volume deployment.
- Voice ordering uses the browser's Web Speech API (`SpeechRecognition` / `speechSynthesis`), which gracefully disables the mic button in unsupported browsers.
