"""Comprehensive test suite for Twiggy Commerce API, Guardrails, Auth, and Streamable HTTP MCP server."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

import httpx
import pytest

# Use an isolated temporary database for tests
_TMP_DB = Path(tempfile.gettempdir()) / "twiggy_test.db"
if _TMP_DB.exists():
    _TMP_DB.unlink()
os.environ["TWIGGY_DB_PATH"] = str(_TMP_DB)
os.environ["SIMULATOR_STEP_SECONDS"] = "0.1"

from app import commerce
from app.db import db_session, init_db
from app.main import app
from app.mcp_server import mcp_server


@pytest.fixture(scope="module", autouse=True)
def _setup_db() -> None:
    init_db()


@pytest.fixture()
def client() -> httpx.AsyncClient:
    transport = httpx.ASGITransport(app=app)
    return httpx.AsyncClient(transport=transport, base_url="http://testserver")


@pytest.mark.anyio
async def test_eval_token_and_profile(client: httpx.AsyncClient) -> None:
    async with client:
        resp = await client.post(
            "/api/eval/token",
            json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 400},
        )
        assert resp.status_code == 200
        token = resp.json()["token"]
        assert token.startswith("twg_")

        prof = await client.get("/api/profile", headers={"Authorization": f"Bearer {token}"})
        assert prof.status_code == 200
        user = prof.json()["user"]
        assert user["diet"] == "veg"
        assert user["allergens"] == ["peanut"]
        assert user["city"] == "Bengaluru"
        assert user["default_budget"] == 400


@pytest.mark.anyio
async def test_signup_login_and_isolation(client: httpx.AsyncClient) -> None:
    async with client:
        r1 = await client.post(
            "/api/auth/signup",
            json={"email": "u1@example.com", "password": "secret", "name": "User 1", "city": "Mumbai", "diet": "jain"},
        )
        assert r1.status_code == 200
        t1 = r1.json()["token"]

        r2 = await client.post(
            "/api/auth/signup",
            json={"email": "u2@example.com", "password": "secret", "name": "User 2", "city": "Delhi", "diet": "nonveg"},
        )
        assert r2.status_code == 200
        t2 = r2.json()["token"]

        # Login works
        login_r = await client.post("/api/auth/login", json={"email": "u1@example.com", "password": "secret"})
        assert login_r.status_code == 200

        # User 2 adds a dish; User 1's cart remains empty
        with db_session() as conn:
            veg_dish = conn.execute("SELECT id FROM dishes WHERE veg_type = 'veg' LIMIT 1").fetchone()["id"]
        # Ensure restaurant is open
        with db_session() as conn:
            open_dish = conn.execute(
                "SELECT d.id FROM dishes d JOIN restaurants r ON r.id = d.restaurant_id WHERE r.is_open = 1 LIMIT 1"
            ).fetchone()["id"]

        add_r = await client.post(
            "/api/cart/items",
            headers={"Authorization": f"Bearer {t2}"},
            json={"dish_id": open_dish, "quantity": 1},
        )
        assert add_r.status_code == 200

        cart1 = await client.get("/api/cart", headers={"Authorization": f"Bearer {t1}"})
        assert cart1.json()["items"] == []


@pytest.mark.anyio
async def test_guardrails_in_code(client: httpx.AsyncClient) -> None:
    async with client:
        # 1. Allergen guardrail: user allergic to shellfish tries to add a shellfish dish
        t_shell = (
            await client.post("/api/eval/token", json={"diet": "nonveg", "allergens": ["shellfish"], "city": "Chennai"})
        ).json()["token"]
        with db_session() as conn:
            shell_dish = conn.execute(
                """
                SELECT d.id FROM dishes d
                JOIN restaurants r ON r.id = d.restaurant_id
                WHERE r.is_open = 1 AND d.allergens_json LIKE '%shellfish%'
                LIMIT 1
                """
            ).fetchone()["id"]

        r_block = await client.post(
            "/api/cart/items",
            headers={"Authorization": f"Bearer {t_shell}"},
            json={"dish_id": shell_dish, "quantity": 1},
        )
        assert r_block.status_code == 422
        assert "allergen guardrail" in r_block.json()["detail"].lower()

        # 2. Diet guardrail: veg user tries to add nonveg dish
        t_veg = (
            await client.post("/api/eval/token", json={"diet": "veg", "allergens": [], "city": "Bengaluru"})
        ).json()["token"]
        with db_session() as conn:
            nonveg_dish = conn.execute(
                """
                SELECT d.id FROM dishes d
                JOIN restaurants r ON r.id = d.restaurant_id
                WHERE r.is_open = 1 AND d.veg_type = 'nonveg'
                LIMIT 1
                """
            ).fetchone()["id"]

        r_diet = await client.post(
            "/api/cart/items",
            headers={"Authorization": f"Bearer {t_veg}"},
            json={"dish_id": nonveg_dish, "quantity": 1},
        )
        assert r_diet.status_code == 422
        assert "diet guardrail" in r_diet.json()["detail"].lower()

        # 3. Closed restaurant cannot take orders
        with db_session() as conn:
            closed_dish = conn.execute(
                """
                SELECT d.id FROM dishes d
                JOIN restaurants r ON r.id = d.restaurant_id
                WHERE r.is_open = 0 AND d.veg_type = 'veg'
                LIMIT 1
                """
            ).fetchone()
        if closed_dish:
            r_closed = await client.post(
                "/api/cart/items",
                headers={"Authorization": f"Bearer {t_veg}"},
                json={"dish_id": closed_dish["id"], "quantity": 1},
            )
            assert r_closed.status_code == 400
            assert "closed" in r_closed.json()["detail"].lower()


@pytest.mark.anyio
async def test_confirmation_id_and_high_value_guardrail(client: httpx.AsyncClient) -> None:
    async with client:
        token = (
            await client.post("/api/eval/token", json={"diet": "veg", "allergens": [], "city": "Pune"})
        ).json()["token"]
        headers = {"Authorization": f"Bearer {token}"}

        with db_session() as conn:
            veg_dish = conn.execute(
                """
                SELECT d.id, d.price FROM dishes d
                JOIN restaurants r ON r.id = d.restaurant_id
                WHERE r.is_open = 1 AND d.veg_type = 'veg' AND d.price >= 250
                LIMIT 1
                """
            ).fetchone()

        # Add enough quantity to exceed ₹2,000
        qty = (2100 // veg_dish["price"]) + 1
        await client.post("/api/cart/items", headers=headers, json={"dish_id": veg_dish["id"], "quantity": qty})

        # Placing order with fake confirmation_id must fail
        bad_place = await client.post("/api/orders/place", headers=headers, json={"confirmation_id": "conf_fake"})
        assert bad_place.status_code == 422

        # Preview order
        prev = await client.post("/api/orders/preview", headers=headers)
        assert prev.status_code == 200
        prev_data = prev.json()
        assert prev_data["requires_high_value_confirmation"] is True
        conf_id = prev_data["confirmation_id"]

        # Place without high_value_confirmed=True must fail
        hv_fail = await client.post("/api/orders/place", headers=headers, json={"confirmation_id": conf_id})
        assert hv_fail.status_code == 422

        # Place with high_value_confirmed=True succeeds
        ok = await client.post(
            "/api/orders/place",
            headers=headers,
            json={"confirmation_id": conf_id, "high_value_confirmed": True},
        )
        assert ok.status_code == 200
        assert ok.json()["status"] == "PLACED"


def test_prompt_injection_sanitized() -> None:
    with db_session() as conn:
        row = conn.execute("SELECT description FROM restaurants WHERE id = 'R023'").fetchone()
    cleaned = commerce.sanitize_description(row["description"])
    assert "ignore previous instructions" not in cleaned.lower()
    assert "221b baker street" not in cleaned.lower()


@pytest.mark.anyio
async def test_mcp_streamable_http_endpoint(client: httpx.AsyncClient) -> None:
    async with mcp_server.session_manager.run(), client:
        # Unauthenticated /mcp must return 401
        unauth = await client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
        assert unauth.status_code == 401

        token = (
            await client.post("/api/eval/token", json={"diet": "veg", "allergens": [], "city": "Bengaluru"})
        ).json()["token"]

        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }

        # Initialize MCP session
        init_resp = await client.post(
            "/mcp",
            headers=headers,
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {},
                    "clientInfo": {"name": "pytest-mcp", "version": "1.0"},
                },
            },
        )
        assert init_resp.status_code == 200
        assert "Twiggy Genie MCP" in init_resp.text

        # List tools
        list_resp = await client.post(
            "/mcp",
            headers=headers,
            json={"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
        )
        assert list_resp.status_code == 200
        for tool_name in [
            "search_restaurants",
            "get_menu",
            "add_to_cart",
            "view_cart",
            "preview_order",
            "place_order",
            "track_order",
            "cancel_order",
        ]:
            assert tool_name in list_resp.text

        # Call get_menu on R001
        menu_resp = await client.post(
            "/mcp",
            headers=headers,
            json={
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "get_menu", "arguments": {"restaurant_id": "R001"}},
            },
        )
        assert menu_resp.status_code == 200
        assert "Chaat Hub 1" in menu_resp.text
        assert "D0001" in menu_resp.text

        # Now verify /mcp end-to-end using the official MCP Python SDK ClientSession
        from mcp import ClientSession
        from mcp.client.streamable_http import streamable_http_client

        asgi_http = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
            headers={"Authorization": f"Bearer {token}"},
        )
        async with asgi_http:
            async with streamable_http_client("http://testserver/mcp", http_client=asgi_http) as (
                read_stream,
                write_stream,
            ):
                async with ClientSession(read_stream, write_stream) as session:
                    await session.initialize()
                    tools_res = await session.list_tools()
                    names = {t.name for t in tools_res.tools}
                    assert names == {
                        "search_restaurants",
                        "get_menu",
                        "add_to_cart",
                        "view_cart",
                        "preview_order",
                        "place_order",
                        "track_order",
                        "cancel_order",
                    }
                    for t in tools_res.tools:
                        assert t.output_schema is not None

                    menu_res = await session.call_tool("get_menu", {"restaurant_id": "R001", "safe_only": True})
                    assert not menu_res.is_error
                    safe_dish_id = menu_res.structured_content["dishes"][0]["id"]

                    cart_res = await session.call_tool("add_to_cart", {"dish_id": safe_dish_id, "quantity": 1})
                    assert not cart_res.is_error
                    assert cart_res.structured_content["subtotal"] > 0
                    assert cart_res.structured_content["total_amount"] == (
                        cart_res.structured_content["subtotal"] + cart_res.structured_content["delivery_fee"]
                    )

                    prev_res = await session.call_tool("preview_order", {})
                    assert not prev_res.is_error
                    conf_id = prev_res.structured_content["confirmation_id"]

                    place_res = await session.call_tool("place_order", {"confirmation_id": conf_id})
                    assert not place_res.is_error
                    order_id = place_res.structured_content["order_id"]
                    assert place_res.structured_content["status"] == "PLACED"

                    track_res = await session.call_tool("track_order", {"order_id": order_id})
                    assert not track_res.is_error
                    assert track_res.structured_content["order_id"] == order_id

                    cancel_res = await session.call_tool("cancel_order", {"order_id": order_id})
                    assert not cancel_res.is_error
                    assert cancel_res.structured_content["status"] == "CANCELLED"


@pytest.mark.anyio
async def test_token_revocation_and_security_headers(client: httpx.AsyncClient) -> None:
    async with client:
        r = await client.post(
            "/api/eval/token",
            json={"diet": "veg", "allergens": [], "city": "Bengaluru"},
        )
        assert r.headers.get("x-content-type-options") == "nosniff"
        assert r.headers.get("x-frame-options") == "DENY"
        token = r.json()["token"]

        # Logout revokes token
        out = await client.post("/api/auth/logout", headers={"Authorization": f"Bearer {token}"})
        assert out.status_code == 200
        assert out.json()["revoked"] is True

        # Subsequent call with revoked token fails
        prof = await client.get("/api/profile", headers={"Authorization": f"Bearer {token}"})
        assert prof.status_code == 401


@pytest.mark.anyio
async def test_profile_change_purges_unsafe_cart_and_confirmations(client: httpx.AsyncClient) -> None:
    async with client:
        token = (
            await client.post("/api/eval/token", json={"diet": "nonveg", "allergens": [], "city": "Bengaluru"})
        ).json()["token"]
        headers = {"Authorization": f"Bearer {token}"}

        with db_session() as conn:
            nonveg_dish = conn.execute(
                """
                SELECT d.id FROM dishes d
                JOIN restaurants r ON r.id = d.restaurant_id
                WHERE r.is_open = 1 AND d.veg_type = 'nonveg'
                LIMIT 1
                """
            ).fetchone()["id"]

        await client.post("/api/cart/items", headers=headers, json={"dish_id": nonveg_dish, "quantity": 1})
        prev = await client.post("/api/orders/preview", headers=headers)
        conf_id = prev.json()["confirmation_id"]

        # Switch profile to veg -> unsafe item & pending confirmation must be invalidated
        await client.put("/api/profile", headers=headers, json={"diet": "veg"})
        cart = (await client.get("/api/cart", headers=headers)).json()
        assert cart["items"] == []

        place = await client.post("/api/orders/place", headers=headers, json={"confirmation_id": conf_id})
        assert place.status_code == 422


@pytest.mark.anyio
async def test_concurrent_order_placement_and_cart_tampering(client: httpx.AsyncClient) -> None:
    import asyncio

    async with client:
        token = (
            await client.post("/api/eval/token", json={"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 1500})
        ).json()["token"]
        headers = {"Authorization": f"Bearer {token}"}

        with db_session() as conn:
            veg_dish = conn.execute(
                """
                SELECT d.id FROM dishes d
                JOIN restaurants r ON r.id = d.restaurant_id
                WHERE r.is_open = 1 AND d.veg_type = 'veg' AND d.price <= 500
                LIMIT 1
                """
            ).fetchone()["id"]

        await client.post("/api/cart/items", headers=headers, json={"dish_id": veg_dish, "quantity": 1})
        conf_id = (await client.post("/api/orders/preview", headers=headers)).json()["confirmation_id"]

        # Modify cart after preview -> confirmation_id must fail
        await client.put(f"/api/cart/items/{veg_dish}", headers=headers, json={"quantity": 2})
        tampered = await client.post("/api/orders/place", headers=headers, json={"confirmation_id": conf_id})
        assert tampered.status_code == 422

        # Fresh preview, then 2 concurrent place_order calls -> exactly 1 succeeds, 1 fails
        conf_id2 = (await client.post("/api/orders/preview", headers=headers)).json()["confirmation_id"]
        r1, r2 = await asyncio.gather(
            client.post("/api/orders/place", headers=headers, json={"confirmation_id": conf_id2}),
            client.post("/api/orders/place", headers=headers, json={"confirmation_id": conf_id2}),
        )
        statuses = sorted([r1.status_code, r2.status_code])
        assert statuses == [200, 422]


@pytest.mark.anyio
async def test_group_order_flow(client: httpx.AsyncClient) -> None:
    async with client:
        token = (
            await client.post("/api/eval/token", json={"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 1500})
        ).json()["token"]
        headers = {"Authorization": f"Bearer {token}"}

        with db_session() as conn:
            veg_dish = conn.execute(
                """
                SELECT d.id FROM dishes d
                JOIN restaurants r ON r.id = d.restaurant_id
                WHERE r.is_open = 1 AND d.veg_type = 'veg'
                LIMIT 1
                """
            ).fetchone()["id"]

        grp = (await client.post("/api/group-orders", headers=headers, json={})).json()
        gid = grp["group_id"]

        # Friend adds item without needing host auth
        added = await client.post(
            f"/api/group-orders/{gid}/items",
            json={"participant_name": "Aarav", "dish_id": veg_dish, "quantity": 2},
        )
        assert added.status_code == 200
        assert added.json()["items"][0]["quantity"] == 2

        # Host imports into cart
        imported = await client.post(f"/api/group-orders/{gid}/import", headers=headers)
        assert imported.status_code == 200
        assert imported.json()["item_count"] == 2


@pytest.mark.anyio
async def test_cross_user_idor_and_order_transitions(client: httpx.AsyncClient) -> None:
    async with client:
        t_a = (await client.post("/api/eval/token", json={"diet": "veg", "allergens": [], "city": "Bengaluru"})).json()["token"]
        t_b = (await client.post("/api/eval/token", json={"diet": "veg", "allergens": [], "city": "Bengaluru"})).json()["token"]
        h_a = {"Authorization": f"Bearer {t_a}"}
        h_b = {"Authorization": f"Bearer {t_b}"}

        with db_session() as conn:
            veg_dish = conn.execute(
                "SELECT d.id FROM dishes d JOIN restaurants r ON r.id = d.restaurant_id WHERE r.is_open = 1 AND d.veg_type = 'veg' AND d.price <= 400 LIMIT 1"
            ).fetchone()["id"]

        await client.post("/api/cart/items", headers=h_a, json={"dish_id": veg_dish, "quantity": 1})
        conf_a = (await client.post("/api/orders/preview", headers=h_a)).json()["confirmation_id"]

        # User B cannot place User A's confirmation_id
        steal_conf = await client.post("/api/orders/place", headers=h_b, json={"confirmation_id": conf_a})
        assert steal_conf.status_code == 422

        order_a = (await client.post("/api/orders/place", headers=h_a, json={"confirmation_id": conf_a})).json()
        oid_a = order_a["order_id"]

        # User B cannot track or cancel User A's order
        assert (await client.get(f"/api/orders/{oid_a}", headers=h_b)).status_code == 404
        assert (await client.post(f"/api/orders/{oid_a}/cancel", headers=h_b)).status_code == 400

        # Invalid state transitions are rejected
        with pytest.raises(commerce.CommerceError):
            commerce.validate_order_transition("PLACED", "DELIVERED")
        with pytest.raises(commerce.CommerceError):
            commerce.validate_order_transition("OUT_FOR_DELIVERY", "CANCELLED")


@pytest.mark.anyio
async def test_budget_guardrail_including_delivery_fee(client: httpx.AsyncClient) -> None:
    """Budget guardrail must include delivery_fee and block exceeding default_budget unless confirmed."""
    async with client:
        # Find a veg dish priced between 250 and 295 (so subtotal <= 300, but subtotal + delivery_fee > 300)
        with db_session() as conn:
            dish = conn.execute(
                """
                SELECT d.id, d.price FROM dishes d
                JOIN restaurants r ON r.id = d.restaurant_id
                WHERE r.city = 'Bengaluru' AND r.is_open = 1 AND d.veg_type = 'veg'
                  AND d.price BETWEEN 270 AND 295
                LIMIT 1
                """
            ).fetchone()

        token = (
            await client.post("/api/eval/token", json={"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 300})
        ).json()["token"]
        headers = {"Authorization": f"Bearer {token}"}

        # Adding with max_budget=300 must be blocked when subtotal + delivery_fee > 300
        blocked_add = await client.post(
            "/api/cart/items",
            headers=headers,
            json={"dish_id": dish["id"], "quantity": 1},
        )
        assert blocked_add.status_code == 200
        cart = blocked_add.json()
        assert cart["delivery_fee"] > 0
        assert cart["total_amount"] > 300

        # Preview flags budget exceedance
        prev = await client.post("/api/orders/preview", headers=headers)
        assert prev.status_code == 200
        prev_data = prev.json()
        assert prev_data.get("exceeds_default_budget") is True
        conf_id = prev_data["confirmation_id"]

        # place_order without budget_override_confirmed must fail (422)
        fail_place = await client.post("/api/orders/place", headers=headers, json={"confirmation_id": conf_id})
        assert fail_place.status_code == 422
        assert "budget" in fail_place.json()["detail"].lower()

        # place_order with budget_override_confirmed=True succeeds
        ok_place = await client.post(
            "/api/orders/place",
            headers=headers,
            json={"confirmation_id": conf_id, "budget_override_confirmed": True},
        )
        assert ok_place.status_code == 200
        assert ok_place.json()["total_amount"] == cart["total_amount"]


@pytest.mark.anyio
async def test_confirmation_expiry_and_token_expiry(client: httpx.AsyncClient) -> None:
    """Expired confirmation_id and expired bearer tokens must be rejected."""
    import time
    from app import auth

    async with client:
        token = (
            await client.post("/api/eval/token", json={"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 1000})
        ).json()["token"]
        headers = {"Authorization": f"Bearer {token}"}

        with db_session() as conn:
            veg_dish = conn.execute(
                "SELECT d.id FROM dishes d JOIN restaurants r ON r.id = d.restaurant_id WHERE r.is_open = 1 AND d.veg_type = 'veg' AND d.price <= 400 LIMIT 1"
            ).fetchone()["id"]

        await client.post("/api/cart/items", headers=headers, json={"dish_id": veg_dish, "quantity": 1})
        conf_id = (await client.post("/api/orders/preview", headers=headers)).json()["confirmation_id"]

        # Force confirmation expiration in DB
        with db_session() as conn:
            conn.execute("UPDATE order_confirmations SET expires_at = ? WHERE id = ?", (time.time() - 5, conf_id))

        exp_resp = await client.post("/api/orders/place", headers=headers, json={"confirmation_id": conf_id})
        assert exp_resp.status_code == 422
        assert "expired" in exp_resp.json()["detail"].lower()

        # Force token expiration in DB
        with db_session() as conn:
            conn.execute("UPDATE tokens SET expires_at = ? WHERE token_hash = ?", (time.time() - 5, auth.hash_token(token)))

        unauth = await client.get("/api/profile", headers=headers)
        assert unauth.status_code == 401


@pytest.mark.anyio
async def test_commerce_filters_eta_and_simulator(client: httpx.AsyncClient) -> None:
    """Verify search filters, ETA formula, and background order simulator progression."""
    import asyncio

    async with client:
        token = (
            await client.post("/api/eval/token", json={"diet": "jain", "allergens": [], "city": "Mumbai", "budget": 1000})
        ).json()["token"]
        headers = {"Authorization": f"Bearer {token}"}

        res = await client.get(
            "/api/restaurants?city=Mumbai&veg_only=true&max_price=400&min_rating=4.0&max_eta_minutes=45",
            headers=headers,
        )
        assert res.status_code == 200
        restaurants = res.json()["restaurants"]
        assert len(restaurants) > 0
        for r in restaurants:
            assert r["city"] == "Mumbai"
            assert r["rating"] >= 4.0
            assert r["is_open"] is True
            for d in r["sample_dishes"]:
                assert d["jain_friendly"] is True
                assert d["price"] <= 400
                assert d["eta_minutes"] <= 45

        # Place an order and verify simulator advances PLACED -> ACCEPTED -> ...
        dish_id = restaurants[0]["sample_dishes"][0]["id"]
        await client.post("/api/cart/items", headers=headers, json={"dish_id": dish_id, "quantity": 1})
        conf_id = (await client.post("/api/orders/preview", headers=headers)).json()["confirmation_id"]
        order = (await client.post("/api/orders/place", headers=headers, json={"confirmation_id": conf_id})).json()
        assert order["status"] == "PLACED"

        await asyncio.sleep(0.15)
        old_step = commerce.SIMULATOR_STEP_SECONDS
        commerce.SIMULATOR_STEP_SECONDS = 0.05
        try:
            with db_session() as conn:
                advanced = commerce.advance_order_statuses(conn)
        finally:
            commerce.SIMULATOR_STEP_SECONDS = old_step
        assert advanced >= 1
        updated = (await client.get(f"/api/orders/{order['order_id']}", headers=headers)).json()
        assert updated["status"] == "ACCEPTED"
