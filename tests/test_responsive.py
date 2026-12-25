"""Automated Playwright responsive & interaction tests across 10 device viewports."""

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

import httpx
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
SCREENSHOT_DIR = ROOT / "tests" / "responsive_screenshots"
SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)

VIEWPORTS = [
    ("small_phone", 320, 568),
    ("standard_phone", 360, 800),
    ("modern_phone", 390, 844),
    ("large_phone", 430, 932),
    ("small_tablet", 600, 960),
    ("tablet", 768, 1024),
    ("large_tablet", 1024, 1366),
    ("small_laptop", 1280, 720),
    ("desktop", 1440, 900),
    ("large_desktop", 1920, 1080),
    ("phone_landscape", 844, 390),
    ("tablet_landscape", 1024, 768),
]


def run_responsive_suite(base_url: str = "http://127.0.0.1:8011") -> dict:
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8011"],
        cwd=str(ROOT),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        for _ in range(30):
            try:
                r = httpx.get(f"{base_url}/api/health", timeout=1.0)
                if r.status_code == 200:
                    break
            except Exception:
                time.sleep(0.3)

        results = []
        with sync_playwright() as p:
            browser = p.chromium.launch()
            for name, width, height in VIEWPORTS:
                context = browser.new_context(viewport={"width": width, "height": height})
                page = context.new_page()
                js_errors: list[str] = []
                failed_api: list[str] = []
                page.on("pageerror", lambda err: js_errors.append(str(err)))
                page.on(
                    "response",
                    lambda res: failed_api.append(f"{res.status} {res.url}")
                    if "/api/" in res.url and res.status >= 500
                    else None,
                )

                page.goto(base_url, wait_until="domcontentloaded")
                page.wait_for_selector("#btn-auth", timeout=8000)

                # Sign in via Quick Demo
                page.click("#btn-auth")
                page.click('.tab[data-tab="quick"]')
                page.click('#quick-form button[type="submit"]')
                page.wait_for_selector("#user-badge:not(.hidden)", timeout=8000)

                # Check overflow on Chat page
                overflow_chat = page.evaluate(
                    "document.documentElement.scrollWidth > window.innerWidth"
                )
                chat_input_box = page.locator("#chat-input").bounding_box()
                send_btn_box = page.locator("#btn-send").bounding_box()
                assert chat_input_box and chat_input_box["width"] > 80
                assert send_btn_box and send_btn_box["x"] + send_btn_box["width"] <= width + 2

                # Navigate across all 5 pages (using mobile bottom nav when < 980px)
                nav_sel = ".mobile-bottom-nav" if width <= 980 else ".main-nav"

                page.click(f'{nav_sel} .nav-btn[data-page="explore"]')
                page.wait_for_selector("#explore-grid .rest-card", timeout=8000)
                overflow_explore = page.evaluate(
                    "document.documentElement.scrollWidth > window.innerWidth"
                )

                # Open menu modal and add dish to cart
                page.locator("#explore-grid .rest-card button").first.click()
                page.wait_for_selector("#menu-drawer:not(.hidden)", timeout=5000)
                modal_box = page.locator("#menu-drawer .modal-content").bounding_box()
                assert modal_box and modal_box["width"] <= width + 2
                page.locator('#menu-dishes-list .dish-card:not(.unsafe) button').first.click()
                page.wait_for_selector("#page-chat.active", timeout=5000)

                # Verify cart accessibility on both desktop and mobile
                if width <= 980:
                    page.wait_for_selector("#mobile-cart-bar:not(.hidden)", timeout=5000)
                    page.click("#btn-open-mobile-cart")
                    page.wait_for_selector("#mobile-cart-modal:not(.hidden)", timeout=5000)
                    page.click('#mobile-cart-modal [data-close="mobile-cart-modal"]')
                else:
                    page.wait_for_selector("#cart-body .cart-item", timeout=5000)

                page.click(f'{nav_sel} .nav-btn[data-page="orders"]')
                overflow_orders = page.evaluate(
                    "document.documentElement.scrollWidth > window.innerWidth"
                )

                page.click(f'{nav_sel} .nav-btn[data-page="group"]')
                page.click("#btn-create-group")
                page.wait_for_selector("#group-active-box:not(.hidden)", timeout=5000)
                overflow_group = page.evaluate(
                    "document.documentElement.scrollWidth > window.innerWidth"
                )

                page.click(f'{nav_sel} .nav-btn[data-page="mcp"]')
                overflow_mcp = page.evaluate(
                    "document.documentElement.scrollWidth > window.innerWidth"
                )

                page.screenshot(path=str(SCREENSHOT_DIR / f"{name}_{width}x{height}.png"))

                passed = (
                    not overflow_chat
                    and not overflow_explore
                    and not overflow_orders
                    and not overflow_group
                    and not overflow_mcp
                    and len(js_errors) == 0
                    and len(failed_api) == 0
                )
                results.append(
                    {
                        "viewport": name,
                        "width": width,
                        "height": height,
                        "overflow": {
                            "chat": overflow_chat,
                            "explore": overflow_explore,
                            "orders": overflow_orders,
                            "group": overflow_group,
                            "mcp": overflow_mcp,
                        },
                        "js_errors": js_errors,
                        "failed_api": failed_api,
                        "passed": passed,
                    }
                )
                print(f"[{'PASS' if passed else 'FAIL'}] {name} ({width}x{height}) overflow={any([overflow_chat, overflow_explore, overflow_orders, overflow_group, overflow_mcp])} js_errs={len(js_errors)}")
                page.close()
                context.close()
            browser.close()

        report = {
            "total_viewports": len(results),
            "passed_count": sum(1 for r in results if r["passed"]),
            "results": results,
        }
        (ROOT / "tests" / "responsive_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        return report
    finally:
        proc.terminate()
        proc.wait(timeout=5)


if __name__ == "__main__":
    rep = run_responsive_suite()
    print(f"Responsive suite: {rep['passed_count']}/{rep['total_viewports']} viewports passed.")
    if rep["passed_count"] != rep["total_viewports"]:
        sys.exit(1)
