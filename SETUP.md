# Twiggy Genie — Setup & Deployment Guide

## 1. Local Development Setup

```bash
git clone https://github.com/Vankudoth-Sunil-Kumar/Twiggy-Genie-Ai-Engineer.git
cd Twiggy-Genie-Ai-Engineer
python -m venv .venv
# Windows: .venv\Scripts\activate | Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Set `GEMINI_API_KEY` in `.env` (or export it in your shell), then start the server:
```bash
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```
Open `http://127.0.0.1:8000`.

## 2. Docker & Docker Compose

```bash
export GEMINI_API_KEY="your-gemini-api-key"
docker compose up --build
```

## 3. Running Tests & Evaluations

- **All 29 Backend, Security, MCP & Hidden-Scenario Tests:**
  ```bash
  python -m pytest -v
  ```
- **12-Viewport Responsive Browser Suite (Playwright):**
  ```bash
  python tests/test_responsive.py
  ```
- **40-Intent + 15-Adversarial LLM Evals:**
  ```bash
  python evals/run_evals.py --limit 40 --adv-limit 15
  ```

## 4. Connecting External MCP Clients

1. Issue a Bearer token:
   ```bash
   curl -X POST https://twiggy-genie-ai-engineer.onrender.com/api/eval/token \
     -H "Content-Type: application/json" \
     -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
   ```
2. Connect via **Streamable HTTP** to `https://twiggy-genie-ai-engineer.onrender.com/mcp` with header `Authorization: Bearer <token>`.
