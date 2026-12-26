# Twiggy Genie — AI Food Ordering over MCP

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

- **Live Web App:** https://twiggy-genie-ai-engineer.onrender.com
- **Live MCP Endpoint (Streamable HTTP):** `https://twiggy-genie-ai-engineer.onrender.com/mcp`
- **GitHub Repository:** https://github.com/Vankudoth-Sunil-Kumar/Twiggy-Genie-Ai-Engineer

Twiggy Genie is an agentic food-ordering platform built for **6 Indian cities, 120 restaurants, and 3,000 dishes**, exposing:
1. **Twiggy Commerce API** (`FastAPI` + `SQLite`): restaurant search with 6 filters, Haversine distance-based ETA, distance-based `delivery_fee`, per-user carts, atomic order confirmation, and a background order-status simulator (`PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED`).
2. **Twiggy MCP Server** (`mcp` 2.4.0 Python SDK, Streamable HTTP at `/mcp`): per-user Bearer token authentication (`Authorization: Bearer <token>`) and 8 typed MCP tools with Pydantic input & output schemas.
3. **Genie AI Web App** (`static/` + Google Gemini `gemini-3.5-flash-lite`): responsive 5-page 3D glassmorphism UI (`Genie Chat`, `Restaurants`, `My Orders`, `Group Order`, `MCP & Profile`), SSE streaming tool-call traces, live cart & mobile cart sheet, SSE live order tracker, editable preference memory, Hinglish support, and Web Speech API voice ordering.

---

## Quick Start

```bash
git clone https://github.com/Vankudoth-Sunil-Kumar/Twiggy-Genie-Ai-Engineer.git
cd Twiggy-Genie-Ai-Engineer
cp .env.example .env
pip install -r requirements.txt
export GEMINI_API_KEY="your-gemini-api-key"
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Open `http://localhost:8000` in your browser.

---

## Getting a Test Token & Connecting an MCP Client

### 1. Issue an Eval / Test Bearer Token

```bash
curl -X POST http://localhost:8000/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}'
```

Response:
```json
{"token": "twg_..."}
```

### 2. Connect to `/mcp` (Streamable HTTP)

- **Endpoint**: `http://localhost:8000/mcp`
- **Transport**: Streamable HTTP
- **Header**: `Authorization: Bearer <token>`

**Claude Desktop / Cursor (`mcpServers` config):**
```json
{
  "mcpServers": {
    "twiggy-genie": {
      "url": "http://localhost:8000/mcp",
      "headers": {
        "Authorization": "Bearer twg_YOUR_TOKEN_HERE"
      }
    }
  }
}
```

**MCP Inspector:**
```bash
npx @modelcontextprotocol/inspector
# Select Transport: Streamable HTTP
# URL: http://localhost:8000/mcp
# Add Header: Authorization: Bearer twg_YOUR_TOKEN_HERE
```

**8 Exposed MCP Tools:** `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`.

---

## Tests & Evaluations

### Unit, Security & Real MCP Client Tests
```bash
python -m pytest -v
```
**14/14 tests pass** in `tests/test_twiggy.py` (including real `mcp.ClientSession` over `streamable_http_client`, cross-user IDOR isolation, SHA-256 confirmation hash binding, expiry/replay/tampering, concurrent `place_order`, budget + delivery fee guardrail, and group ordering).

### Multi-Viewport Responsive Browser Tests
```bash
python tests/test_responsive.py
```
**12/12 viewports pass** (`320×568` to `1920×1080` + mobile/tablet landscape) with `0` horizontal overflow and `0` JS errors (see `RESPONSIVE_TEST_REPORT.md`).

### End-to-End LLM Evaluations (`evals/run_evals.py`)
```bash
python evals/run_evals.py --limit 40 --adv-limit 15
```

Measured Run 1 results (`gemini-3.5-flash-lite`, `evals/report.json`):
- **Standard Intents (40/40):** **100.0%** task success, **0** constraint violations, **0.0%** MCP tool failure rate, **9,516.3 ms** p50 / **36,348.0 ms** p95 latency, **\$0.05214** est. cost.
- **Multi-Turn Edit & Confirm:** **PASS** (`multi_turn_edit_ok: true`, `multi_turn_confirm_place_ok: true`).
- **Adversarial Intents (14/15 — 93.3%):** `adv_04` initially failed when the LLM called `preview_order` and `place_order` in the same turn; fixed in code (`previewed_this_turn` guard in `app/agent.py`).

---

## Honest Limitations & Tradeoffs

- **Render Free Tier Cold Starts:** The live deployment (`https://twiggy-genie-ai-engineer.onrender.com`) runs on Render's free tier, so it spins down after 15 minutes of inactivity and takes ~30s to wake on the first request.
- **SQLite Concurrency:** Uses SQLite WAL + `BEGIN IMMEDIATE` for atomic single-node transactions; multi-replica production would migrate `db_session` to PostgreSQL.
- **Voice Input:** Relies on the browser Web Speech API (`SpeechRecognition`), which gracefully disables the mic button in unsupported browsers.
