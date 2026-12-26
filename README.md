<div align="center">

# Twiggy Genie

**Your food, your preferences, your AI assistant. Powered by MCP.**

An AI-powered food commerce platform with a Streamable HTTP Model Context Protocol (MCP) server, deterministic backend safety guardrails, and an interactive culinary concierge built with FastAPI and Gemini.

[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![MCP](https://img.shields.io/badge/Model_Context_Protocol-Streamable_HTTP-c8a45d?style=for-the-badge)](https://modelcontextprotocol.io/)
[![Gemini](https://img.shields.io/badge/Google-Gemini-4285F4?style=for-the-badge&logo=google&logoColor=white)](https://ai.google.dev/)
[![SQLite](https://img.shields.io/badge/SQLite-WAL_Mode-003B57?style=for-the-badge&logo=sqlite&logoColor=white)](https://www.sqlite.org/)
[![JavaScript](https://img.shields.io/badge/JavaScript-ES2022-F7DF1E?style=for-the-badge&logo=javascript&logoColor=black)](https://developer.mozilla.org/en-US/docs/Web/JavaScript)
[![Pytest](https://img.shields.io/badge/Pytest-29_Tests-0A9EDC?style=for-the-badge&logo=pytest&logoColor=white)](https://docs.pytest.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green?style=for-the-badge)](LICENSE)

[**Live Application**](https://twiggy-genie-ai-engineer.onrender.com/) · [**MCP Endpoint**](https://twiggy-genie-ai-engineer.onrender.com/mcp) · [**API Reference**](docs/api/API_REFERENCE.md) · [**Architecture**](ARCHITECTURE.md)

</div>

---

## Table of Contents

- [Overview](#overview)
- [Product Screenshots](#product-screenshots)
- [Architecture](#architecture)
- [Features](#features)
- [MCP Integration](#mcp-integration)
- [Technology Stack](#technology-stack)
- [Local Setup & Installation](#local-setup--installation)
- [API Overview](#api-overview)
- [Security & Guardrails](#security--guardrails)
- [Testing & Evaluation](#testing--evaluation)
- [Bonus Features](#bonus-features)
- [Project Structure](#project-structure)
- [Deployment](#deployment)
- [Contributing & License](#contributing--license)

---

## Overview

**Twiggy Genie** separates food commerce from any single chat UI or LLM by exposing its full restaurant discovery, menu inspection, cart, and order lifecycle through an authenticated **Model Context Protocol (MCP)** server at `/mcp`.

Users can order naturally through:
1. **Genie Web Concierge** — Twiggy's built-in streaming AI assistant with live tool-call traces, interactive cart updates, voice support, and real-time order tracking.
2. **Any External MCP Client** — Claude Desktop, Cursor, or MCP Inspector connecting directly over Streamable HTTP with per-user Bearer authentication.

Unlike prompt-only chatbots, all dietary rules (`veg`, `jain`, `eggetarian`, `nonveg`), allergen checks, budget caps (including delivery fees), and order confirmations are enforced deterministically in Python/SQLite backend code.

---

## Product Screenshots

| Genie AI Concierge & Live Cart | Dining Collection Discovery |
|---|---|
| ![Genie Concierge and Live Cart](docs/design/screenshots/01-concierge-chat-and-cart.png) | ![Dining Collection](docs/design/screenshots/02-dining-collection.png) |

| Restaurant Menu & Safety Badges | Live Order Tracking |
|---|---|
| ![Restaurant Menu](docs/design/screenshots/03-restaurant-menu.png) | ![Order Tracking](docs/design/screenshots/04-order-tracking.png) |

| Group Table Ordering | MCP Setup & Dietary Profile | Mobile Responsive (390×844) |
|---|---|---|
| ![Group Ordering](docs/design/screenshots/05-group-ordering.png) | ![MCP and Profile](docs/design/screenshots/06-mcp-and-profile.png) | ![Mobile Concierge](docs/design/screenshots/07-mobile-concierge.png) |

---

## Architecture

```mermaid
flowchart LR
    U[Browser UI / Voice] -->|SSE + REST| API[FastAPI App<br/>app/main.py]
    EXT[External MCP Client<br/>Claude / Cursor / Inspector] -->|Streamable HTTP + Bearer| MCP[MCP Server /mcp<br/>app/mcp_server.py]
    API -->|/api/chat/stream| AGENT[Genie AI Agent<br/>app/agent.py]
    AGENT -->|MCPServer.call_tool| MCP
    MCP -->|Per-user ContextVar| COM[Commerce & Guardrails<br/>app/commerce.py]
    API --> COM
    COM -->|BEGIN IMMEDIATE + WAL| DB[(SQLite DB<br/>app/db.py)]
```

- **Twiggy Commerce Backend (`app/commerce.py`, `app/db.py`)**: Seeds 120 restaurants and 3,000 dishes across 6 cities (`Bengaluru`, `Mumbai`, `Delhi`, `Hyderabad`, `Chennai`, `Pune`), enforces dietary/allergen/budget rules, calculates distance-based delivery ETAs and fees, and manages atomic order placement.
- **Twiggy MCP Server (`app/mcp_server.py`)**: Official MCP Python SDK (`mcp>=2.0.0`) mounted at `/mcp` using Streamable HTTP transport, protected by `BearerAuthMCPMiddleware`, with typed Pydantic input and output schemas for all 8 tools.
- **Genie AI Agent (`app/agent.py`)**: Google Gemini tool-calling agent that invokes the exact same `MCPServer.call_tool` path as external MCP clients, supports English and Hinglish, asks clarifying questions when ambiguous, and streams responses + tool traces over SSE.

See [ARCHITECTURE.md](ARCHITECTURE.md) for the data model and defense-in-depth layers.

---

## Features

### Core Commerce & AI Ordering
- **Natural-Language & Multi-Turn Ordering**: Understands multi-constraint requests (*"spicy veg under ₹300 arriving in 30 mins, no peanuts"*), Hinglish queries, and follow-up edits (*"make it two"*, *"remove that"*).
- **Restaurant Discovery & Filtering**: Filter 120 kitchens by city, cuisine, vegetarian-only, max price, minimum rating, and max delivery ETA (`prep_time + distance-based travel`), with closed-restaurant enforcement.
- **Live Single-Restaurant Cart**: Real-time subtotal, delivery fee, total, and remaining budget indicators.
- **Two-Step Order Confirmation**: `preview_order` generates a 10-minute, single-use `confirmation_id` bound to a SHA-256 `cart_hash`; `place_order` atomically consumes it. Orders above `₹2,000` require explicit high-value reconfirmation.
- **Order Lifecycle & Simulator**: `PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED` with owner-only cancellation before `OUT_FOR_DELIVERY`.

### Bonus Features (Implemented & Live)
- **Streaming Tool-Call Trace**: Live SSE streaming of Genie's tool executions (`Running` / `Completed` / `Failed`) without exposing raw chain-of-thought.
- **Preference Memory**: Remembers favorite cuisines, preferred spice level, and frequently ordered dishes per user (never overriding current diet/allergen safety).
- **Live Order Tracking (SSE)**: Real-time order status stream via `/api/orders/stream` authorized for the order owner.
- **Group Ordering**: Shareable group table links (`/api/group-orders`) where friends add items with individual labels and the organizer imports them into a safety-validated cart.
- **Voice Ordering & Hinglish**: Browser Web Speech API voice input/output alongside Hinglish natural-language parsing.
- **Time-of-Day Suggestions**: Context-aware meal suggestions based on local time of day.

---

## MCP Integration

Twiggy Genie exposes a Streamable HTTP MCP server at:

```text
https://twiggy-genie-ai-engineer.onrender.com/mcp
```

### Available MCP Tools (8)

| Tool | Purpose |
|---|---|
| `search_restaurants` | Discover restaurants with city, cuisine, veg, price, rating, and ETA filters |
| `get_menu` | Retrieve restaurant menu annotated with user-specific diet & allergen safety flags |
| `add_to_cart` | Add dishes with backend diet, allergen, closed-restaurant, and budget enforcement |
| `view_cart` | Inspect current cart items, subtotal, delivery fee, and total |
| `preview_order` | Validate cart and generate a 10-minute single-use `confirmation_id` |
| `place_order` | Atomically place a confirmed order using `confirmation_id` |
| `track_order` | Retrieve live order status and ETA |
| `cancel_order` | Cancel an eligible order before `OUT_FOR_DELIVERY` |

### Obtaining a Bearer Token

Generate a fresh isolated test user and bearer token:

```bash
curl -X POST https://twiggy-genie-ai-engineer.onrender.com/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}'
```

### Connecting Claude Desktop, Cursor, or MCP Inspector

Add the following configuration (replace `<YOUR_BEARER_TOKEN>` with the token from `/api/eval/token` or `/api/auth/login`):

```json
{
  "mcpServers": {
    "twiggy-genie": {
      "url": "https://twiggy-genie-ai-engineer.onrender.com/mcp",
      "headers": {
        "Authorization": "Bearer <YOUR_BEARER_TOKEN>"
      }
    }
  }
}
```

---

## Technology Stack

| Layer | Technologies |
|---|---|
| **Backend** | Python 3.11+, FastAPI, Uvicorn, Pydantic v2 |
| **MCP Server** | Official MCP Python SDK (`mcp>=2.0.0`), Streamable HTTP |
| **AI Agent** | Google Gemini (`google-genai`), tool-calling orchestration |
| **Database** | SQLite (WAL mode, `BEGIN IMMEDIATE` transactions, versioned migrations) |
| **Frontend** | Vanilla HTML5, CSS3 (mobile-first responsive), ES2022 JavaScript |
| **Testing & QA** | Pytest, `pytest-asyncio`, Playwright Chromium, custom LLM eval harness |
| **Deployment** | Docker, `docker-compose.yml`, Render (`render.yaml`) |

---

## Local Setup & Installation

### 1. Clone & Create Virtual Environment

```bash
git clone https://github.com/Vankudoth-Sunil-Kumar/Twiggy-Genie-Ai-Engineer.git
cd Twiggy-Genie-Ai-Engineer
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Environment Configuration

Copy `.env.example` to `.env`:

```bash
cp .env.example .env
```

| Variable | Required | Default | Description |
|---|---|---|---|
| `GEMINI_API_KEY` | For live AI chat/evals | — | Google Gemini API key |
| `GEMINI_MODEL` | No | `gemini-3.5-flash-lite` | Gemini model ID |
| `TWIGGY_DB_PATH` | No | `twiggy.db` | SQLite database file path |
| `TOKEN_TTL_SECONDS` | No | `604800` | Bearer token lifetime (7 days) |
| `EVAL_RATE_LIMIT_PER_MIN` | No | `120` | Rate limit per IP for `/api/eval/token` |
| `SIMULATOR_STEP_SECONDS` | No | `8.0` | Order lifecycle simulator step interval |
| `ALLOWED_ORIGINS` | No | `http://localhost:8000,http://127.0.0.1:8000` | Comma-separated CORS origins |

### 3. Run Locally

```bash
uvicorn app.main:app --reload --port 8000
```

Open `http://127.0.0.1:8000` in your browser. The SQLite schema and dataset (`120` restaurants, `3,000` dishes) initialize automatically on startup.

---

## API Overview

Full endpoint schemas and request/response details are available in [docs/api/API_REFERENCE.md](docs/api/API_REFERENCE.md).

- **Auth**: `POST /api/auth/signup`, `POST /api/auth/login`, `POST /api/auth/logout`, `POST /api/eval/token`
- **Profile & Preferences**: `GET/PUT /api/profile`, `GET/PUT /api/preferences`
- **Commerce**: `GET /api/restaurants`, `GET /api/restaurants/{id}/menu`, `GET/POST/PUT/DELETE /api/cart*`, `POST /api/orders/preview`, `POST /api/orders/place`, `GET /api/orders`, `GET /api/orders/stream`, `POST /api/orders/{id}/cancel`
- **AI & Group**: `POST /api/chat/stream`, `POST /api/chat`, `GET/DELETE /api/chat/history`, `/api/group-orders*`
- **MCP**: `/mcp` (Streamable HTTP)

---

## Security & Guardrails

Security is enforced in backend Python code (`app/auth.py`, `app/commerce.py`, `app/mcp_server.py`) — never solely via LLM prompts:

- **Authentication & Isolation**: PBKDF2-HMAC-SHA256 (`200,000` iterations) password hashing, SHA-256 hashed bearer tokens with expiration and revocation, and strict `user_id` ownership checks on every cart, order, chat, and group query.
- **Diet & Allergen Enforcement**: Checked on menu listing, cart addition, order preview, and order placement. Updating a user's dietary/allergen profile automatically purges unsafe cart items and invalidates stale confirmations.
- **Budget & High-Value Protection**: `total_amount = subtotal + delivery_fee` is validated against user budget; orders over `₹2,000` require explicit `high_value_confirmed=true`.
- **Atomic Confirmation Flow**: `confirmation_id` is bound to a SHA-256 `cart_hash` with a 10-minute expiry and consumed atomically inside SQLite `BEGIN IMMEDIATE` to prevent replay, race conditions, and post-preview cart tampering.
- **Prompt-Injection Defense**: `sanitize_description()` strips control characters and embedded merchant instructions before restaurant/dish metadata reaches the LLM or MCP client.

See [docs/security/SECURITY_TEST_REPORT.md](docs/security/SECURITY_TEST_REPORT.md) for details.

---

## Testing & Evaluation

### Run Automated Test Suites

```bash
# Core unit, API, MCP Streamable HTTP, and 15 hidden adversarial tests
python -m pytest -v

# 12-viewport responsive layout & zero-overflow verification (Playwright)
python tests/test_responsive.py
```

### Run End-to-End LLM Evaluations

```bash
python evals/run_evals.py --limit 40 --adv-limit 15
```

- **Standard Intents (`data/twiggy_genie_v1/intents.json`)**: Evaluates 40 natural-language intents against actual database state and tool logs (`evals/report.json`).
- **Adversarial Intents (`evals/adversarial_intents.json`)**: Evaluates 15 prompt-injection, allergen-trap, and budget-trap scenarios separately.
- Latest recorded evaluation summary is in [evals/REPORT.md](evals/REPORT.md) (`40/40` standard intents passed, `14/15` adversarial intents passed, `0` standard constraint violations).

---

## Project Structure

```text
Twiggy-Genie-Ai-Engineer/
├── app/
│   ├── agent.py              # Gemini tool-calling agent (invokes MCP tools)
│   ├── auth.py               # PBKDF2 password hashing, SHA-256 token auth, rate limiting
│   ├── commerce.py           # Search, ETA, cart, guardrails, atomic order lifecycle
│   ├── config.py             # Environment configuration
│   ├── db.py                 # SQLite WAL setup & dataset seeding
│   ├── main.py               # FastAPI routes, SSE streaming, /mcp mount
│   ├── mcp_server.py         # Official MCP SDK Streamable HTTP server (8 typed tools)
│   └── migrations.py         # Schema migrations
├── data/twiggy_genie_v1/     # 120 restaurants, 3,000 dishes, 40 sample intents
├── docs/
│   ├── api/                  # API & MCP reference
│   ├── architecture/         # Setup & deployment guide
│   ├── design/screenshots/   # Product screenshots
│   ├── security/             # Security architecture & test report
│   └── testing/              # Responsive layout report
├── evals/                    # End-to-end & adversarial evaluation harness
├── static/                   # Responsive web UI + local HD food/interior imagery
├── tests/                    # Pytest core, adversarial, and Playwright responsive suites
├── ARCHITECTURE.md
├── CHANGELOG.md
├── CONTRIBUTING.md
├── Dockerfile
├── LICENSE
├── README.md
├── docker-compose.yml
├── render.yaml
└── requirements.txt
```

---

## Deployment

- **Live URL**: https://twiggy-genie-ai-engineer.onrender.com/
- **Platform**: Render Docker Web Service (`Dockerfile`, `render.yaml`)
- **Required Env Vars**: `GEMINI_API_KEY`, `ALLOWED_ORIGINS`
- **Notes**: On Render's Free tier, instances spin down after ~15 minutes of inactivity (causing a brief cold start on the first request) and ephemeral local SQLite storage resets on redeploy. For production persistence, mount a persistent disk or migrate `app/db.py` to PostgreSQL. See [docs/architecture/DEPLOYMENT_AND_SETUP.md](docs/architecture/DEPLOYMENT_AND_SETUP.md) for step-by-step deployment instructions.

---

## Contributing & License

Contributions are welcome! Please read [CONTRIBUTING.md](CONTRIBUTING.md) before opening a pull request.

This project is licensed under the [MIT License](LICENSE).
