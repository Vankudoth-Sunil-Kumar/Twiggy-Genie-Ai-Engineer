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
