# Twiggy Genie — Prioritized Improvement Plan (Phase 2)

| Priority | Category (Rubric) | Improvement | Target Files |
|---|---|---|---|
| **P0** | Agent Quality (20) & MCP (20) | Route `app/agent.py` tool execution through `app/mcp_server.py` (`mcp_server.call_tool` with user context) so Genie uses the exact same MCP tool layer as external clients. | `app/agent.py`, `app/mcp_server.py` |
| **P0** | MCP Server (20) | Add typed Pydantic output models for all 8 MCP tools and verify `/mcp` end-to-end with the official `mcp` Python SDK `ClientSession` over `streamable_http_client`. | `app/mcp_server.py`, `tests/test_twiggy.py` |
| **P1** | Commerce API (15) & Guardrails (15) | Add distance-based `delivery_fee` + `subtotal` + `total_amount` across cart, preview, and orders; enforce `ALLOWED_ORDER_TRANSITIONS`; add cross-user access & adversarial security tests. | `app/db.py`, `app/commerce.py`, `tests/test_twiggy.py` |
| **P1** | Evaluations (10) | Fix `evals/run_evals.py` so only applicable constraints are denominator-counted (no default `True` inflation); measure `mcp_tool_failure_rate` and `order_confirmation_violations`; output `evals/report.json` and `evals/REPORT.md`. | `evals/run_evals.py` |
| **P2** | Engineering & Deployment (10) | Add `.env.example`, `docker-compose.yml`, `app/migrations.py`, structured logging, and update `README.md`, `ARCHITECTURE.md`, and `FINAL_COMPETITION_REPORT.md`. | `.env.example`, `docker-compose.yml`, `app/migrations.py`, `README.md`, `FINAL_COMPETITION_REPORT.md` |
