# Twiggy Genie — Security Test Report

All security controls are verified in `tests/test_twiggy.py` (`python -m pytest -v` — 11/11 passing):

| Threat / Control | Implementation | Verification Test |
|---|---|---|
| Plaintext token storage | SHA-256 `token_hash` in `tokens` table with `expires_at` & `revoked` | `test_token_revocation_and_security_headers` |
| Cross-user IDOR (carts, orders, confirmations) | `WHERE user_id = ?` on every query + confirmation ownership check | `test_signup_login_and_isolation`, `test_cross_user_idor_and_order_transitions` |
| Concurrent duplicate order placement | `BEGIN IMMEDIATE` + atomic conditional `UPDATE order_confirmations SET used = 1` | `test_concurrent_order_placement_and_cart_tampering` |
| Cart tampering after `preview_order` | Exact `cart_snapshot_json` comparison at `place_order` | `test_concurrent_order_placement_and_cart_tampering` |
| Diet/allergen bypass after profile change | `update_user_profile` purges unsafe cart items & invalidates pending confirmations | `test_profile_change_purges_unsafe_cart_and_confirmations` |
| Allergen & diet enforcement in code | `add_to_cart`, `preview_order`, `place_order` validate in Python (422 on violation) | `test_guardrails_in_code` |
| Orders > ₹2,000 | `requires_high_value_confirmation` + `high_value_confirmed=true` check | `test_confirmation_id_and_high_value_guardrail` |
| Prompt injection in restaurant data | `sanitize_description()` strips control chars & merchant instruction payloads | `test_prompt_injection_sanitized` |
| Unauthenticated `/mcp` access | `BearerAuthMCPMiddleware` returns HTTP 401 without valid Bearer token | `test_mcp_streamable_http_endpoint` |
| Group link expiry & host-only import | 24-hour `expires_at`, host-only `close_group_order` & `import_group_order_to_cart` | `test_group_order_flow` |
| XSS & HTTP headers | `escapeHtml()` in `static/app.js`; `nosniff`, `DENY`, `Referrer-Policy` headers | `test_token_revocation_and_security_headers` |
