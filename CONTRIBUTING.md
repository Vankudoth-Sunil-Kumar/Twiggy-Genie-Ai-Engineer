# Contributing to Twiggy Genie

Thank you for your interest in contributing to **Twiggy Genie**!

## Development Setup

1. Clone the repository and create a Python 3.11+ virtual environment:
   ```bash
   git clone https://github.com/Vankudoth-Sunil-Kumar/Twiggy-Genie-Ai-Engineer.git
   cd Twiggy-Genie-Ai-Engineer
   python -m venv .venv
   source .venv/bin/activate  # On Windows: .venv\Scripts\activate
   pip install -r requirements.txt
   ```
2. Copy `.env.example` to `.env` and set `GEMINI_API_KEY` (only required for live LLM chat/evals; all unit, security, and MCP tests run offline).
3. Start the development server:
   ```bash
   uvicorn app.main:app --reload --port 8000
   ```

## Running Tests

Before submitting a pull request, ensure all automated checks pass:

```bash
# Core unit, API, MCP, and adversarial guardrail tests
python -m pytest -v

# Responsive layout & zero-overflow check (12 viewports via Playwright)
python tests/test_responsive.py
```

## Guidelines

- Keep all safety constraints (diet, allergens, budget, confirmation IDs, prompt-injection sanitization) enforced in backend code (`app/commerce.py`, `app/auth.py`, `app/mcp_server.py`), never solely in system prompts.
- Do not commit `.env`, `*.db` runtime databases, `__pycache__/`, or API keys.
- Use clear, scoped commit messages (e.g., `fix(commerce): ...`, `feat(mcp): ...`, `docs: ...`).

## Reporting Bugs

Please open a GitHub issue with:
- Steps to reproduce
- Expected vs. actual behavior
- Relevant logs or HTTP/MCP payloads (with tokens redacted)
