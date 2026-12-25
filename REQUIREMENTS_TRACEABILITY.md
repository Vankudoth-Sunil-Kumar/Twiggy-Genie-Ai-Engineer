# Twiggy Genie — Requirements Traceability Matrix

Classification legend:
- **Fully implemented and verified**
- **Implemented but insufficiently tested**
- **Partially implemented**
- **Missing**
- **Failing**

| Requirement | Area | Baseline Status | Target After Upgrade |
|---|---|---|---|
| Signup, login, PBKDF2 hashing, Bearer tokens | Auth (10) | Fully implemented and verified | Fully implemented and verified |
| `POST /api/eval/token` contract | Auth (10) | Fully implemented and verified | Fully implemented and verified |
| Cross-user IDOR isolation (cart, order, chat) | Auth (10) | Implemented but insufficiently tested | Fully implemented and verified |
| Restaurant search + 6 filters + ETA | Commerce (15) | Fully implemented and verified | Fully implemented and verified |
| Delivery fee + subtotal + historical prices | Commerce (15) | Partially implemented | Fully implemented and verified |
| Order lifecycle & state transition validation | Commerce (15) | Partially implemented | Fully implemented and verified |
| 8 MCP tools at `/mcp` (Streamable HTTP + Bearer) | MCP (20) | Implemented but insufficiently tested | Fully implemented and verified |
| Typed MCP input & output schemas | MCP (20) | Partially implemented | Fully implemented and verified |
| Verification with real MCP SDK client | MCP (20) | Missing | Fully implemented and verified |
| Genie uses the exact same MCP tools | Agent (20) | Partially implemented (direct Python calls) | Fully implemented and verified |
| Multi-turn edits, clarifications, Hinglish, memory | Agent (20) | Fully implemented and verified | Fully implemented and verified |
| Allergen, diet, >₹2,000, injection guardrails | Guardrails (15) | Fully implemented and verified | Fully implemented and verified |
| Budget check including delivery fee | Guardrails (15) | Partially implemented | Fully implemented and verified |
| Honest 40-intent + multi-turn eval + MD/JSON report | Evals (10) | Partially implemented (metric inflation) | Fully implemented and verified |
| `.env.example`, `docker-compose.yml`, migrations | Engineering (10) | Missing | Fully implemented and verified |
| Streaming trace, memory, SSE, voice, Hinglish, group | Bonus (+30) | Fully implemented and verified | Fully implemented and verified |
