# Twiggy Genie — AI Walkthrough Guide

1. **Signup & Profile Setup**: Open **Sign In -> Quick Demo** (or **Sign Up**), choose city (`Bengaluru`), diet (`veg`), and allergens (`peanut`).
2. **Natural-Language Food Request**: Ask `"Order something spicy under ₹300 that arrives in 30 minutes"` — observe the compact `⚡ tool calls` pill and live cart update.
3. **MCP Tool Execution**: Expand the tool-call pill to inspect `search_restaurants`, `get_menu`, `add_to_cart`, and `preview_order` running through `MCPServer.call_tool`.
4. **Restaurants & Menus**: Switch to **Restaurants**, filter by cuisine/ETA/price, open **View Menu & Order**, and observe per-dish safety annotations.
5. **Allergen & Diet Guardrail**: Try adding a non-veg or peanut dish — backend returns HTTP 422 / `GuardrailError` with safe alternatives.
6. **Multi-Turn Cart Editing & Explicit Confirmation**: Say `"make it two"` (agent calls `view_cart` + `add_to_cart`), then `"yes, confirm"` to trigger `place_order(confirmation_id=...)`.
7. **Live Order Tracking**: Watch **Live Orders** / **My Orders** transition `PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED` over SSE.
8. **External MCP Client**: Open **MCP & Profile**, copy your Bearer token, and connect Claude Desktop / Cursor / MCP Inspector to `/mcp` (Streamable HTTP).
9. **Voice, Hinglish & Group Ordering**: Test the mic button (`en-IN` Web Speech API), ask `"Kuch meetha under 200"`, and create/import a shared **Group Order**.
10. **Mobile & Tablet Experience**: Resize or open on a 320px–768px screen to see the bottom navigation bar and mobile cart sheet.
