# Twiggy Genie — API & MCP Reference

## Authentication

All protected endpoints require an `Authorization: Bearer <token>` header.

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/health` | Health check (`{"status": "ok", "service": "twiggy-genie"}`) |
| `POST` | `/api/auth/signup` | Create user account (`email`, `password`, `name`, `city`, `address`, `diet`, `allergens`, `default_budget`) |
| `POST` | `/api/auth/login` | Authenticate user and issue bearer token |
| `POST` | `/api/auth/logout` | Revoke current bearer token |
| `POST` | `/api/eval/token` | Create a fresh isolated user with `{diet, allergens, city, budget}` and return `{"token": "..."}` |

## Profile & Preferences

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/profile` | Retrieve current user's profile |
| `PUT` | `/api/profile` | Update profile; automatically purges incompatible cart items and invalidates stale confirmations |
| `GET` | `/api/preferences` | Read user's preference memory (favorite cuisines, dishes, spice preference) |
| `PUT` | `/api/preferences` | Update user's preference memory |

## Restaurants, Cart & Orders

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/restaurants` | Search restaurants (`city`, `cuisine`, `query`, `veg_only`, `max_price`, `min_rating`, `max_eta_minutes`, `limit`) |
| `GET` | `/api/restaurants/{restaurant_id}/menu` | Retrieve restaurant details and dish list annotated with `diet_ok`, `allergen_conflicts`, and `safe_for_user` |
| `GET` | `/api/cart` | View current user's single-restaurant cart with subtotal, delivery fee, and total |
| `POST` | `/api/cart/items` | Add item (`dish_id`, `quantity`, optional `max_budget`, `replace_cart`) |
| `PUT` | `/api/cart/items/{dish_id}` | Update item quantity (`quantity = 0` removes item) |
| `DELETE` | `/api/cart` | Clear cart |
| `POST` | `/api/orders/preview` | Validate cart and generate single-use 10-minute `confirmation_id` |
| `POST` | `/api/orders/place` | Place order with `confirmation_id` (plus `high_value_confirmed` if total > ₹2,000) |
| `GET` | `/api/orders` | List user's orders |
| `GET` | `/api/orders/stream` | Server-Sent Events (SSE) stream for live order status updates |
| `GET` | `/api/orders/{order_id}` | Get specific order (owner-only) |
| `POST` | `/api/orders/{order_id}/cancel` | Cancel eligible order (before `OUT_FOR_DELIVERY`) |

## Genie AI Agent & Group Ordering

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/chat/stream` | Stream Genie AI response and MCP tool-call trace over SSE |
| `POST` | `/api/chat` | Non-streaming Genie AI chat turn |
| `GET` | `/api/chat/history` | Retrieve user's chat history |
| `DELETE` | `/api/chat/history` | Clear user's chat history |
| `POST` | `/api/group-orders` | Create a shared group ordering session |
| `GET` | `/api/group-orders/{group_id}` | View group order participants and shared items |
| `POST` | `/api/group-orders/{group_id}/items` | Add participant item to group order |
| `POST` | `/api/group-orders/{group_id}/import` | Import group order items into organizer's cart (validated against organizer's diet/allergens) |
| `POST` | `/api/group-orders/{group_id}/close` | Close group ordering session |

## MCP Endpoint (`/mcp`)

Streamable HTTP endpoint protected by `BearerAuthMCPMiddleware`, exposing 8 typed tools:
1. `search_restaurants`
2. `get_menu`
3. `add_to_cart`
4. `view_cart`
5. `preview_order`
6. `place_order`
7. `track_order`
8. `cancel_order`
