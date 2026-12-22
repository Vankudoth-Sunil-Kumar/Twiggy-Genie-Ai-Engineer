# Twiggy Genie — AI Food Ordering over MCP

Twiggy Genie is a full-stack AI food-ordering platform built for **6 cities, 120 restaurants, and 3,000 dishes**, exposing:
1. **Twiggy Commerce API** (`FastAPI` + `SQLite`): restaurant search with filters & distance-based ETA, menus, per-user carts, and an async order-status simulator (`PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED`).
2. **Twiggy MCP Server** (`mcp` Python SDK, Streamable HTTP at `/mcp`): per-user Bearer token authentication and 8 typed MCP tools.
3. **Genie Web App** (`static/` + Google Gemini `gemini-3.5-flash-lite`): SSE streaming chat with visible tool-call traces, live cart panel, live order tracker (SSE), preference memory, Hinglish support, and Web Speech API voice ordering.

## Quick Start

```bash
pip install -r requirements.txt
export GEMINI_API_KEY="your-gemini-api-key"
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Open `http://localhost:8000` in your browser.

## Getting a Test Token & Connecting to `/mcp`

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

### 2. Connect an MCP Client (Streamable HTTP)

- **Endpoint**: `http://localhost:8000/mcp`
- **Transport**: Streamable HTTP
- **Header**: `Authorization: Bearer <token>`

Exposed MCP tools:
- `search_restaurants`
- `get_menu`
- `add_to_cart`
- `view_cart`
- `preview_order` (returns a single-use, 10-minute `confirmation_id`)
- `place_order` (requires `confirmation_id`; orders > ₹2,000 require `high_value_confirmed=true`)
- `track_order`
- `cancel_order`

## Code-Level Guardrails

- **Diet & Allergen Enforcement**: Enforced in `app/commerce.py` (`add_to_cart` & `preview_order`)—not just in the system prompt.
- **Confirmation ID Flow**: `place_order` rejects any request without a valid, unexpired, unused `confirmation_id` from `preview_order` matching the current cart snapshot.
- **High-Value Re-Confirmation (> ₹2,000)**: Orders above ₹2,000 require `high_value_confirmed=true` on `place_order`.
- **Closed Restaurants**: Restaurants with `is_open: false` cannot accept cart additions or orders.
- **Prompt Injection Defense**: Merchant descriptions are sanitized via `commerce.sanitize_description` and treated as untrusted data.

## Tests & Evaluations

### Run Unit & Integration Tests
```bash
python -m pytest -v
```
All 6 test suites pass (`test_eval_token_and_profile`, `test_signup_login_and_isolation`, `test_guardrails_in_code`, `test_confirmation_id_and_high_value_guardrail`, `test_mcp_streamable_http_endpoint`, `test_prompt_injection_sanitized`).

### Run End-to-End Evals (M6)
```bash
python evals/run_evals.py --limit 25
```

Results on 25 sample intents (`gemini-3.5-flash-lite`):
| Metric | Result |
|---|---|
| Intents Evaluated | 25 |
| Task Success Rate | **100.0%** (25 / 25) |
| Constraint Violations | **0** |
| Avg Tool Calls / Turn | 2.72 |
| Avg Latency (incl. transient 503 retries) | 19,126.4 ms |
| Total Tokens (In / Out) | 339,028 / 3,695 |
| Estimated Cost | \$0.03538 |

## Deployment

Includes `Dockerfile` and `render.yaml` for one-click deployment on Render, Railway, or Fly.io.
