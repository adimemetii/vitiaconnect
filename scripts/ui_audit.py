"""Visual regression pass for the public and admin surfaces.

The audit intentionally captures both themes at the four requested widths and
fails on browser errors or missing static assets.  It is safe to run against
the local development server.
"""
import asyncio
import os
from pathlib import Path

from playwright.async_api import async_playwright


BASE_URL = os.getenv("VITIACONNECT_BASE_URL", "http://127.0.0.1:5000")
CHROME = os.getenv("VITIACONNECT_CHROME", r"C:\Program Files\Google\Chrome\Application\chrome.exe")
OUT = Path(__file__).resolve().parents[1] / "docs" / "screenshots"
VIEWPORTS = [("360", 360, 800), ("768", 768, 900), ("1280", 1280, 900), ("1920", 1920, 1080)]
PUBLIC_ROUTES = {
    "home": "/",
    "login": "/auth/login",
    "register": "/auth/register",
    "track": "/ndiq",
    "map": "/harta",
    "faq": "/pyetje-te-shpeshta",
}
ADMIN_ROUTES = {"admin-dashboard": "/admin/dashboard", "admin-map": "/admin/harta"}
USER_ROUTES = {
    "report": "/raporto",
    "tracking": "/raporto/sukses/VC-2026-00004",
}


async def capture(page, route_name, route, viewport_name, theme, failures):
    console_errors = []
    failed_assets = []

    def on_console(message):
        if message.type == "error":
            console_errors.append(message.text)

    def on_response(response):
        if response.status >= 400 and "/api/" not in response.url:
            failed_assets.append(f"{response.status} {response.url}")

    page.on("console", on_console)
    page.on("response", on_response)
    await page.goto(f"{BASE_URL}{route}", wait_until="networkidle")
    await page.wait_for_timeout(500)
    await page.screenshot(path=str(OUT / f"after_{theme}_{viewport_name}_{route_name}.png"), full_page=True)
    if console_errors:
        failures.append(f"{theme}/{viewport_name}/{route_name} console: {console_errors[:3]}")
    if failed_assets:
        failures.append(f"{theme}/{viewport_name}/{route_name} responses: {failed_assets[:3]}")
    page.remove_listener("console", on_console)
    page.remove_listener("response", on_response)


async def main():
    OUT.mkdir(parents=True, exist_ok=True)
    failures = []
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(executable_path=CHROME, headless=True)
        for theme in ("light", "dark"):
            for viewport_name, width, height in VIEWPORTS:
                context = await browser.new_context(viewport={"width": width, "height": height}, color_scheme=theme)
                await context.add_init_script("localStorage.setItem('vc-theme', '%s')" % theme)
                page = await context.new_page()
                for route_name, route in PUBLIC_ROUTES.items():
                    await capture(page, route_name, route, viewport_name, theme, failures)
                await page.close()
                await context.close()

                user_context = await browser.new_context(viewport={"width": width, "height": height}, color_scheme=theme)
                await user_context.add_init_script("localStorage.setItem('vc-theme', '%s')" % theme)
                user_page = await user_context.new_page()
                await user_page.goto(f"{BASE_URL}/auth/login", wait_until="networkidle")
                await user_page.locator('input[name="identity"]').fill(os.getenv("VITIACONNECT_USER_USERNAME", "demo_user"))
                await user_page.locator('input[name="password"]').fill(os.getenv("VITIACONNECT_USER_PASSWORD", "demo12345"))
                await user_page.locator('button[type="submit"]').click()
                await user_page.wait_for_url("**/")
                for route_name, route in USER_ROUTES.items():
                    await capture(user_page, route_name, route, viewport_name, theme, failures)
                await user_page.close()
                await user_context.close()

                admin_context = await browser.new_context(viewport={"width": width, "height": height}, color_scheme=theme)
                await admin_context.add_init_script("localStorage.setItem('vc-theme', '%s')" % theme)
                admin_page = await admin_context.new_page()
                await admin_page.goto(f"{BASE_URL}/auth/login", wait_until="networkidle")
                await admin_page.locator('input[name="identity"]').fill(os.getenv("VITIACONNECT_ADMIN_USERNAME", "admin"))
                await admin_page.locator('input[name="password"]').fill(os.getenv("VITIACONNECT_ADMIN_PASSWORD", "admini123"))
                await admin_page.locator('button[type="submit"]').click()
                await admin_page.wait_for_url("**/admin/dashboard")
                for route_name, route in ADMIN_ROUTES.items():
                    await capture(admin_page, route_name, route, viewport_name, theme, failures)
                await admin_page.close()
                await admin_context.close()
        await browser.close()
    if failures:
        raise SystemExit("\n".join(failures))
    count = (len(PUBLIC_ROUTES) + len(USER_ROUTES) + len(ADMIN_ROUTES)) * len(VIEWPORTS) * 2
    print(f"UI audit PASS: {count} screenshots, 0 console errors, 0 failed assets")


if __name__ == "__main__":
    asyncio.run(main())
