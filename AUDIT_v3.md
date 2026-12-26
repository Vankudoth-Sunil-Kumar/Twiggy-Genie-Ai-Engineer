# Twiggy Genie — Rubric Audit Report (AUDIT_v3)

**Audit Date:** 2026-12-26  
**Audited Against:** Published India AI Open Round 2 Rubric + Actual Source Code (`app/`, `tests/`, `evals/`, `static/`)  
**Status Legend:** `VERIFIED` | `UNVERIFIED` | `BROKEN`

---

## 1. Authentication & Data Model (10 Points)

| Requirement | Implementation (File & Function) | Proof / Test | Status |
|---|---|---|---|
| Signup & Login | `app/auth.py`: `signup_user`, `login_user`; `app/main.py`: `signup`, `login` | `tests/test_twiggy.py::test_signup_login_and_isolation` | `VERIFIED` |
| PBKDF2 Password Hashing | `app/auth.py`: `hash_password`, `verify_password` (200k iters, 16-byte salt, `hmac.compare_digest`) | `test_signup_login_and_isolation` | `VERIFIED` |
| Token Hashing, Expiry & Revocation | `app/auth.py`: `hash_token`, `_issue_token`, `revoke_token`, `get_user_by_token`; `app/main.py`: `logout` | `test_token_revocation_and_security_headers` (expiry itself not explicitly time-tested) | `UNVERIFIED` (expiry path) |
| Per-User Isolation (Cart, Orders, Chat IDOR) | `app/commerce.py`: `view_cart`, `track_order`, `cancel_order`; `app/main.py`: `get_chat_history`, `clear_chat_history` | `test_cross_user_idor_and_order_transitions` (cart & order tested; chat IDOR not explicitly tested) | `UNVERIFIED` (chat IDOR) |
| `POST /api/eval/token` Rate Limiting & Contract | `app/main.py`: `issue_eval_token`, `_check_eval_rate_limit`; `app/auth.py`: `create_eval_user` | `test_eval_token_and_profile` (rate limit 429 not tested) | `VERIFIED` (contract) / `UNVERIFIED` (429) |

---

## 2. Commerce API (15 Points)

| Requirement | Implementation (File & Function) | Proof / Test | Status |
|---|---|---|---|
| Search Filters (cuisine, veg, price, rating, ETA) | `app/commerce.py`: `search_restaurants` | Only implicitly exercised; no dedicated unit test per filter | `UNVERIFIED` |
| ETA = `prep_minutes` + distance-based travel | `app/commerce.py`: `haversine_km`, `compute_travel_minutes`, `_format_dish` | Checked in `test_real_mcp_sdk_client_end_to_end` indirectly | `UNVERIFIED` (formula unit test) |
| Closed Restaurants Reject Carts & Orders | `app/commerce.py`: `add_to_cart`, `preview_order`, `place_order` | `test_guardrails_in_code` (cart add tested; preview/place when closed after add not tested) | `UNVERIFIED` (post-add close) |
| Order Lifecycle & Invalid Transition Rejection | `app/commerce.py`: `ALLOWED_ORDER_TRANSITIONS`, `validate_order_transition`, `cancel_order` | `test_cross_user_idor_and_order_transitions` | `VERIFIED` |
| Order Status Simulator | `app/commerce.py`: `advance_order_statuses`; `app/main.py`: `_order_simulator_loop` | No automated test verifying simulator progression | `UNVERIFIED` |

---

## 3. MCP Server (20 Points)

| Requirement | Implementation (File & Function) | Proof / Test | Status |
|---|---|---|---|
| All 8 Tools + Streamable HTTP `/mcp` + Bearer Auth | `app/mcp_server.py`: `mcp_server`, `BearerAuthMCPMiddleware`, `create_mcp_asgi_app` | `test_mcp_streamable_http_endpoint` | `VERIFIED` |
| Typed Input & Output Pydantic Models | `app/mcp_server.py`: `*Output` models; inputs use `Field(...)` instead of explicit `*Input` models, invalid input test missing | `test_mcp_streamable_http_endpoint` checks `output_schema`; invalid input error handling untested | `UNVERIFIED` |
| Confirmation ID Integrity & Hash Binding | `app/commerce.py`: `preview_order`, `place_order` | Compares raw `cart_snapshot_json` instead of SHA-256 hash; expiry not time-tested | `BROKEN` (hash binding & expiry test) |
| Orders > ₹2,000 Require Re-Confirmation | `app/commerce.py`: `preview_order`, `place_order` | `test_confirmation_id_and_high_value_guardrail` | `VERIFIED` |

---

## 4. Genie AI Agent (20 Points)

| Requirement | Implementation (File & Function) | Proof / Test | Status |
|---|---|---|---|
| Genie Calls Same MCP Tools | `app/agent.py`: `run_agent_stream` -> `app/mcp_server.py`: `invoke_mcp_tool` | Verified in code (`app/agent.py:341`) | `VERIFIED` |
| Multi-Turn Edits ("make it two", "swap paneer...") | `app/agent.py`: `_build_system_prompt`, `_load_history` | `evals/report.json` shows `"multi_turn_edit_ok": false` on last full run; no pytest regression test | `BROKEN` (needs deterministic test & fix) |
| Clarifying Question & Preview Before Order | `app/agent.py`: `_build_system_prompt` | Tested in `evals/run_evals.py` | `VERIFIED` |

---

## 5. Guardrails (15 Points)

| Requirement | Implementation (File & Function) | Proof / Test | Status |
|---|---|---|---|
| Allergen & Diet Protection in Code | `app/commerce.py`: `dish_matches_diet`, `dish_allergen_conflicts`, `add_to_cart`, `preview_order`, `place_order` | `test_guardrails_in_code`, `test_profile_change_purges_unsafe_cart_and_confirmations` | `VERIFIED` |
| Budget as Hard Guardrail (incl. Delivery Fee) | `app/commerce.py`: `preview_order` only emits a warning (`budget_warning`) and does NOT block exceeding budget | Not enforced in `add_to_cart` or `place_order` | `BROKEN` |
| Prompt Injection Defense | `app/commerce.py`: `sanitize_description`; `app/agent.py`: system prompt | Tested on 1 restaurant (`R023`) in `test_prompt_injection_sanitized`; 15+ adversarial tests missing | `UNVERIFIED` |

---

## 6. Evaluations (10 Points) & Deployment

| Requirement | Implementation | Proof / Test | Status |
|---|---|---|---|
| Honest 40-Intent + 15-Adversarial Evals | `evals/run_evals.py` | Missing `evals/adversarial_intents.json`, missing p50/p95 latency, `evals/report.json` is stale (`multi_turn_edit_ok: false`) | `BROKEN` |
| Live Deployment (Render/Railway/Fly) | `Dockerfile`, `render.yaml`, `docker-compose.yml` | Not yet deployed to a public URL | `UNVERIFIED` |
