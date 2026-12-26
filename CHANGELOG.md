# Changelog

All notable changes to **Twiggy Genie** are documented in this file.

## [1.2.0] - 2026-12-27

### Added
- 20 unique HD restaurant interior photos and 30 dish-specific HD photos in `static/images/`.
- `CONTRIBUTING.md`, `CHANGELOG.md`, `docs/api/API_REFERENCE.md`, and genuine UI screenshots in `docs/design/screenshots/`.
- Automated 15-scenario adversarial test suite (`tests/test_hidden_scenarios.py`) and 12-viewport Playwright responsive suite (`tests/test_responsive.py`).

### Fixed
- Prevented `.page-hero` vertical collapse and overlap with `#explore-grid` in `static/styles.css`.
- Deduplicated `(Regular)`/`(Combo)`/`(Special)` menu variants in `openRestaurantMenu()` and guaranteed exact dish-to-photo matching in `static/app.js`.
- Prevented duplicate restaurant card photos in the Dining Collection grid.

### Changed
- Reorganized repository documentation into `docs/architecture/`, `docs/api/`, `docs/security/`, `docs/testing/`, and `docs/design/screenshots/`.
- Redesigned `README.md` for open-source developer & MCP client onboarding.

## [1.1.0] - 2026-12-26

### Added
- Official MCP Python SDK Streamable HTTP endpoint at `/mcp` with `BearerAuthMCPMiddleware` and typed Pydantic input/output schemas for all 8 tools.
- Defense-in-depth guardrails: 10-minute single-use `confirmation_id` bound to SHA-256 `cart_hash`, `> ₹2,000` high-value reconfirmation, automatic cart purge on unsafe profile changes, and `sanitize_description()` for untrusted restaurant/dish text.
- Bonus features: SSE streaming chat with tool-call trace, live order status simulator (`PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED`), preference memory, group ordering links, Hinglish understanding, voice I/O, and time-of-day suggestions.

## [1.0.0] - 2026-12-21

### Added
- Initial Twiggy Genie FastAPI commerce backend, SQLite database seeded from `data/twiggy_genie_v1/` (120 restaurants, 3,000 dishes), Genie Gemini agent, and web UI.
