"""FastAPI application for Twiggy Commerce API, Genie AI Agent, Web App, and Streamable HTTP MCP Server."""

from __future__ import annotations

import asyncio
import json
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app import agent, auth, commerce
from app.config import ALLOWED_ORIGINS, EVAL_RATE_LIMIT_PER_MIN, STATIC_DIR
from app.db import db_session, init_db
from app.mcp_server import create_mcp_asgi_app, mcp_server


# --- Pydantic request models ---


class SignupRequest(BaseModel):
    email: str
    password: str = Field(min_length=4)
    name: str = "Twiggy User"
    city: str = "Bengaluru"
    address: str | None = None
    diet: str = "veg"
    allergens: list[str] = Field(default_factory=list)
    default_budget: int = 500


class LoginRequest(BaseModel):
    email: str
    password: str


class EvalTokenRequest(BaseModel):
    diet: str = "veg"
    allergens: list[str] = Field(default_factory=list)
    city: str = "Bengaluru"
    budget: int = 500


class ProfileUpdateRequest(BaseModel):
    name: str | None = None
    city: str | None = None
    address: str | None = None
    diet: str | None = None
    allergens: list[str] | None = None
    default_budget: int | None = None


class AddToCartRequest(BaseModel):
    dish_id: str
    quantity: int = 1
    replace_cart: bool = False


class SetCartQuantityRequest(BaseModel):
    quantity: int = Field(ge=0)


class PlaceOrderRequest(BaseModel):
    confirmation_id: str
    high_value_confirmed: bool = False
    budget_override_confirmed: bool = False


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    session_id: str = "default"


class GroupOrderCreateRequest(BaseModel):
    restaurant_id: str | None = None


class GroupOrderItemRequest(BaseModel):
    participant_name: str = Field(min_length=1, max_length=60)
    dish_id: str
    quantity: int = Field(default=1, ge=1, le=20)


class PreferencesUpdateRequest(BaseModel):
    favorite_cuisines: list[str] | None = None
    preferred_spice_level: int | None = Field(default=None, ge=1, le=5)
    memory_enabled: bool | None = None


# --- Rate limiter for /api/eval/token ---

_eval_rate_buckets: dict[str, deque[float]] = defaultdict(deque)


def _check_eval_rate_limit(client_ip: str) -> None:
    now = time.time()
    bucket = _eval_rate_buckets[client_ip]
    while bucket and now - bucket[0] > 60.0:
        bucket.popleft()
    if len(bucket) >= EVAL_RATE_LIMIT_PER_MIN:
        raise HTTPException(status_code=429, detail="Rate limit exceeded for /api/eval/token.")
    bucket.append(now)


# --- Auth dependencies ---


def _extract_bearer_token(authorization: str | None) -> str:
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return ""


def get_current_user(authorization: str | None = Header(default=None)) -> dict[str, Any]:
    """Resolve Bearer token strictly from Authorization header."""
    raw_token = _extract_bearer_token(authorization)
    if not raw_token:
        raise HTTPException(status_code=401, detail="Missing Authorization: Bearer <token> header.")

    with db_session() as conn:
        user = auth.get_user_by_token(conn, raw_token)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid, expired, or revoked Bearer token.")
    return user


def get_sse_user(
    authorization: str | None = Header(default=None),
    token: str | None = Query(default=None),
) -> dict[str, Any]:
    """Resolve Bearer token for EventSource SSE endpoints (supports ?token= fallback)."""
    raw_token = _extract_bearer_token(authorization) or (token.strip() if token else "")
    if not raw_token:
        raise HTTPException(status_code=401, detail="Missing Bearer token.")
    with db_session() as conn:
        user = auth.get_user_by_token(conn, raw_token)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid, expired, or revoked Bearer token.")
    return user


# --- Background order-status simulator ---


async def _order_simulator_loop(stop_event: asyncio.Event) -> None:
    while not stop_event.is_set():
        try:
            with db_session() as conn:
                commerce.advance_order_statuses(conn)
        except Exception:
            pass
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=2.0)
        except asyncio.TimeoutError:
            continue


mcp_asgi_app = create_mcp_asgi_app()


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    init_db()
    stop_event = asyncio.Event()
    sim_task = asyncio.create_task(_order_simulator_loop(stop_event))
    try:
        async with mcp_server.session_manager.run():
            yield
    finally:
        stop_event.set()
        await sim_task


fastapi_app = FastAPI(
    title="Twiggy Genie",
    description="Twiggy Commerce API, Streamable HTTP MCP Server, and Genie AI Ordering Agent",
    version="1.0.0",
    lifespan=lifespan,
)

fastapi_app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


@fastapi_app.middleware("http")
async def add_security_headers(request: Request, call_next: Any) -> Any:
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response

if STATIC_DIR.exists():
    fastapi_app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


# --- Health & Frontend ---


@fastapi_app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "twiggy-genie"}


@fastapi_app.get("/", include_in_schema=False)
def serve_index() -> FileResponse:
    index_path = STATIC_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="Frontend not found.")
    return FileResponse(str(index_path))


# --- Auth & Eval Token ---


@fastapi_app.post("/api/auth/signup")
def signup(req: SignupRequest) -> dict[str, Any]:
    try:
        with db_session() as conn:
            user, token = auth.signup_user(
                conn,
                email=req.email,
                password=req.password,
                name=req.name,
                city=req.city,
                address=req.address,
                diet=req.diet,
                allergens=req.allergens,
                default_budget=req.default_budget,
            )
        return {"user": user, "token": token}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@fastapi_app.post("/api/auth/login")
def login(req: LoginRequest) -> dict[str, Any]:
    try:
        with db_session() as conn:
            user, token = auth.login_user(conn, email=req.email, password=req.password)
        return {"user": user, "token": token}
    except ValueError as exc:
        raise HTTPException(status_code=401, detail=str(exc))


@fastapi_app.post("/api/auth/logout")
def logout(authorization: str | None = Header(default=None)) -> dict[str, bool]:
    raw_token = _extract_bearer_token(authorization)
    if not raw_token:
        raise HTTPException(status_code=401, detail="Missing Bearer token.")
    with db_session() as conn:
        revoked = auth.revoke_token(conn, raw_token)
    return {"revoked": revoked}


@fastapi_app.post("/api/eval/token")
def issue_eval_token(req: EvalTokenRequest, request: Request) -> dict[str, str]:
    """Required test contract: creates a fresh user with the given profile and returns {"token": "..."}."""
    client_ip = request.client.host if request.client else "unknown"
    _check_eval_rate_limit(client_ip)
    try:
        with db_session() as conn:
            _, token = auth.create_eval_user(
                conn,
                diet=req.diet,
                allergens=req.allergens,
                city=req.city,
                budget=req.budget,
            )
        return {"token": token}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@fastapi_app.get("/api/profile")
def get_profile(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    return {"user": user}


@fastapi_app.put("/api/profile")
def update_profile(
    req: ProfileUpdateRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    try:
        with db_session() as conn:
            updated = auth.update_user_profile(
                conn,
                user["id"],
                name=req.name,
                city=req.city,
                address=req.address,
                diet=req.diet,
                allergens=req.allergens,
                default_budget=req.default_budget,
            )
        return {"user": updated}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


# --- Commerce REST API ---


@fastapi_app.get("/api/restaurants")
def list_restaurants(
    city: str | None = None,
    cuisine: str | None = None,
    query: str | None = None,
    veg_only: bool | None = None,
    max_price: int | None = None,
    min_rating: float | None = None,
    max_eta_minutes: int | None = None,
    open_only: bool = True,
    limit: int = 20,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    with db_session() as conn:
        results = commerce.search_restaurants(
            conn,
            user,
            city=city,
            cuisine=cuisine,
            query=query,
            veg_only=veg_only,
            max_price=max_price,
            min_rating=min_rating,
            max_eta_minutes=max_eta_minutes,
            open_only=open_only,
            limit=limit,
        )
    return {"count": len(results), "restaurants": results}


@fastapi_app.get("/api/restaurants/{restaurant_id}/menu")
def restaurant_menu(
    restaurant_id: str,
    safe_only: bool = False,
    max_price: int | None = None,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    try:
        with db_session() as conn:
            return commerce.get_menu(
                conn,
                user,
                restaurant_id=restaurant_id,
                safe_only=safe_only,
                max_price=max_price,
            )
    except commerce.CommerceError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@fastapi_app.get("/api/cart")
def get_cart(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    with db_session() as conn:
        return commerce.view_cart(conn, user)


@fastapi_app.post("/api/cart/items")
def add_cart_item(
    req: AddToCartRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    try:
        with db_session() as conn:
            return commerce.add_to_cart(
                conn,
                user,
                dish_id=req.dish_id,
                quantity=req.quantity,
                replace_cart=req.replace_cart,
            )
    except commerce.GuardrailError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except commerce.CommerceError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@fastapi_app.put("/api/cart/items/{dish_id}")
def set_cart_item_qty(
    dish_id: str,
    req: SetCartQuantityRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    try:
        with db_session() as conn:
            return commerce.set_cart_item_quantity(
                conn,
                user,
                dish_id=dish_id,
                quantity=req.quantity,
            )
    except commerce.GuardrailError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except commerce.CommerceError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@fastapi_app.delete("/api/cart")
def empty_cart(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    with db_session() as conn:
        commerce.clear_cart(conn, user["id"])
        return commerce.view_cart(conn, user)


@fastapi_app.post("/api/orders/preview")
def api_preview_order(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    try:
        with db_session() as conn:
            return commerce.preview_order(conn, user)
    except commerce.GuardrailError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except commerce.CommerceError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@fastapi_app.post("/api/orders/place")
def api_place_order(
    req: PlaceOrderRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    try:
        with db_session(immediate=True) as conn:
            return commerce.place_order(
                conn,
                user,
                confirmation_id=req.confirmation_id,
                high_value_confirmed=req.high_value_confirmed,
                budget_override_confirmed=req.budget_override_confirmed,
            )
    except commerce.GuardrailError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except commerce.CommerceError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@fastapi_app.get("/api/orders")
def api_list_orders(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    with db_session() as conn:
        return {"orders": commerce.list_orders(conn, user)}


@fastapi_app.get("/api/orders/stream")
async def stream_orders(user: dict[str, Any] = Depends(get_sse_user)) -> StreamingResponse:
    """SSE endpoint pushing live order status updates (G3)."""

    async def event_generator() -> AsyncIterator[str]:
        last_payload = ""
        for _ in range(150):
            with db_session() as conn:
                orders = commerce.list_orders(conn, user, limit=5)
            payload = json.dumps({"orders": orders})
            if payload != last_payload:
                last_payload = payload
                yield f"data: {payload}\n\n"
            await asyncio.sleep(2.0)

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@fastapi_app.get("/api/orders/{order_id}")
def api_track_order(order_id: str, user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    try:
        with db_session() as conn:
            return commerce.track_order(conn, user, order_id=order_id)
    except commerce.CommerceError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@fastapi_app.post("/api/orders/{order_id}/cancel")
def api_cancel_order(order_id: str, user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    try:
        with db_session() as conn:
            return commerce.cancel_order(conn, user, order_id=order_id)
    except commerce.CommerceError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


# --- Genie AI Agent Chat ---


@fastapi_app.post("/api/chat/stream")
async def chat_stream(
    req: ChatRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> StreamingResponse:
    """SSE streaming chat with Genie, emitting tool_call, tool_result, cart, token, and done events."""

    async def event_gen() -> AsyncIterator[str]:
        try:
            async for event in agent.run_agent_stream(user, req.message, session_id=req.session_id):
                yield f"data: {json.dumps(event)}\n\n"
        except Exception as exc:
            yield f"data: {json.dumps({'type': 'error', 'detail': str(exc)})}\n\n"

    return StreamingResponse(event_gen(), media_type="text/event-stream")


@fastapi_app.post("/api/chat")
async def chat_sync(
    req: ChatRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    return await agent.run_agent_turn(user, req.message, session_id=req.session_id)


@fastapi_app.get("/api/chat/history")
def get_chat_history(
    session_id: str = "default",
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    with db_session() as conn:
        rows = conn.execute(
            """
            SELECT role, content, tool_calls_json, created_at
            FROM chat_messages
            WHERE user_id = ? AND session_id = ?
            ORDER BY id ASC
            """,
            (user["id"], session_id),
        ).fetchall()
    return {
        "messages": [
            {
                "role": r["role"],
                "content": r["content"],
                "tool_calls": json.loads(r["tool_calls_json"]) if r["tool_calls_json"] else [],
                "created_at": r["created_at"],
            }
            for r in rows
        ]
    }


@fastapi_app.delete("/api/chat/history")
def clear_chat_history(
    session_id: str = "default",
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, str]:
    with db_session() as conn:
        conn.execute(
            "DELETE FROM chat_messages WHERE user_id = ? AND session_id = ?",
            (user["id"], session_id),
        )
    return {"status": "cleared"}


@fastapi_app.get("/api/preferences")
def api_get_preferences(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    with db_session() as conn:
        return commerce.get_user_preferences_summary(conn, user["id"])


@fastapi_app.put("/api/preferences")
def api_update_preferences(
    req: PreferencesUpdateRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    with db_session() as conn:
        return commerce.update_user_preferences(
            conn,
            user["id"],
            favorite_cuisines=req.favorite_cuisines,
            preferred_spice_level=req.preferred_spice_level,
            memory_enabled=req.memory_enabled,
        )


# --- Bonus: Group Ordering via Shared Links ---


@fastapi_app.post("/api/group-orders")
def api_create_group_order(
    req: GroupOrderCreateRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    with db_session() as conn:
        return commerce.create_group_order(conn, user, restaurant_id=req.restaurant_id)


@fastapi_app.get("/api/group-orders/{group_id}")
def api_get_group_order(group_id: str) -> dict[str, Any]:
    try:
        with db_session() as conn:
            return commerce.get_group_order(conn, group_id)
    except commerce.CommerceError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@fastapi_app.post("/api/group-orders/{group_id}/items")
def api_add_group_order_item(group_id: str, req: GroupOrderItemRequest) -> dict[str, Any]:
    try:
        with db_session() as conn:
            return commerce.add_group_order_item(
                conn,
                group_id=group_id,
                participant_name=req.participant_name,
                dish_id=req.dish_id,
                quantity=req.quantity,
            )
    except commerce.CommerceError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@fastapi_app.post("/api/group-orders/{group_id}/import")
def api_import_group_order(
    group_id: str,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    try:
        with db_session() as conn:
            return commerce.import_group_order_to_cart(conn, user, group_id)
    except commerce.GuardrailError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except commerce.CommerceError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@fastapi_app.post("/api/group-orders/{group_id}/close")
def api_close_group_order(
    group_id: str,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    try:
        with db_session() as conn:
            return commerce.close_group_order(conn, user, group_id)
    except commerce.CommerceError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


# --- Top-level ASGI dispatcher combining FastAPI and /mcp Streamable HTTP ---


async def app(scope: dict[str, Any], receive: Any, send: Any) -> None:
    """Route /mcp directly to the authenticated Streamable HTTP MCP app without 307 redirects."""
    if scope["type"] == "http" and scope.get("path", "").rstrip("/") == "/mcp":
        # Normalize /mcp/ -> /mcp so MCPServer's streamable_http_path='/mcp' matches cleanly
        normalized_scope = dict(scope)
        normalized_scope["path"] = "/mcp"
        await mcp_asgi_app(normalized_scope, receive, send)
        return
    await fastapi_app(scope, receive, send)
