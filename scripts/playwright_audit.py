"""Responsive smoke audit for a running VitiaConnect instance.

Run after installing requirements and Playwright browsers:
    python -m playwright install chromium
    python scripts/playwright_audit.py
"""
import asyncio
import os
from pathlib import Path

from playwright.async_api import async_playwright


BASE_URL = os.getenv("VITIACONNECT_BASE_URL", "http://127.0.0.1:5000")
ROUTES = ["/", "/login", "/register", "/harta", "/statistika", "/rreth-nesh", "/pyetje-te-shpeshta", "/kontakt"]
ADMIN_ROUTES = ["/admin/dashboard", "/admin/harta", "/admin/raportimet", "/admin/raportimet/1", "/admin/aktiviteti"]
VIEWPORTS = [("mobile", 360, 800), ("tablet", 768, 900), ("desktop", 1280, 900), ("wide", 1920, 1080)]
OUTPUT = Path(__file__).resolve().parents[1] / "docs" / "screenshots"


async def audit_routes(page, label, routes, filename_prefix, failures):
    console_errors = []
    failed_responses = []
    page.on("console", lambda message: console_errors.append(message.text) if message.type in {"error", "warning"} else None)
    page.on("response", lambda response: failed_responses.append(f"{response.status} {response.url}") if response.status >= 400 else None)
    for route in routes:
        await page.goto(f"{BASE_URL}{route}", wait_until="networkidle")
        await page.wait_for_timeout(750)
        await page.screenshot(path=str(OUTPUT / f"{filename_prefix}{label}{route.replace('/', '_') or '_home'}.png"), full_page=True)
        if await page.locator("body").count() != 1:
            failures.append(f"{label} {route}: missing body")
    if console_errors:
        failures.append(f"{filename_prefix}{label}: console warnings/errors: {console_errors[:5]}")
    if failed_responses:
        failures.append(f"{filename_prefix}{label}: failed responses: {failed_responses[:5]}")


async def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    failures = []
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(executable_path=os.getenv("VITIACONNECT_CHROME"))
        for label, width, height in VIEWPORTS:
            page = await browser.new_page(viewport={"width": width, "height": height}, device_scale_factor=1)
            await audit_routes(page, label, ROUTES, "", failures)
            await page.close()
            admin_page = await browser.new_page(viewport={"width": width, "height": height}, device_scale_factor=1)
            await admin_page.goto(f"{BASE_URL}/auth/login", wait_until="networkidle")
            await admin_page.locator('input[name="identity"]').fill(os.getenv("VITIACONNECT_ADMIN_USERNAME", "admin"))
            await admin_page.locator('input[name="password"]').fill(os.getenv("VITIACONNECT_ADMIN_PASSWORD", "admini123"))
            await admin_page.locator('button[type="submit"]').click()
            await admin_page.wait_for_url("**/admin/dashboard")
            await audit_routes(admin_page, label, ADMIN_ROUTES, "admin_", failures)
            await admin_page.close()
        await browser.close()
    if failures:
        raise SystemExit("\n".join(failures))
    print(f"Playwright audit PASS: {(len(ROUTES) + len(ADMIN_ROUTES)) * len(VIEWPORTS)} page/viewport checks")


if __name__ == "__main__":
    asyncio.run(main())
