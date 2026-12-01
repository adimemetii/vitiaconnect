"""Playwright visual/geometry audit for the report wizard stepper."""
import asyncio
import os
import sys
from pathlib import Path

from playwright.async_api import async_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import create_app
from app.extensions import db
from app.models import User, UserSession


BASE_URL = os.getenv("VITIACONNECT_BASE_URL", "http://127.0.0.1:5000")
CHROME = os.getenv("VITIACONNECT_CHROME", r"C:\Program Files\Google\Chrome\Application\chrome.exe")
OUT = Path(__file__).resolve().parents[1] / "docs" / "screenshots"
USERNAME = "ui_wizard_audit"
EMAIL = "ui_wizard_audit@vitiaconnect.local"
PASSWORD = "ui-wizard-audit-2026"
VIEWPORTS = [("360", 360, 800), ("768", 768, 900), ("1280", 1280, 900)]


def create_fixture():
    app = create_app()
    context = app.app_context()
    context.push()
    old = User.query.filter_by(username=USERNAME).first()
    if old:
        UserSession.query.filter_by(user_id=old.id).delete()
        db.session.delete(old)
        db.session.commit()
    user = User(username=USERNAME, email=EMAIL, full_name="Audit Wizard", role="user")
    user.set_password(PASSWORD)
    db.session.add(user)
    db.session.commit()
    return app, context, user.id


def remove_fixture(context, user_id):
    try:
        UserSession.query.filter_by(user_id=user_id).delete()
        user = db.session.get(User, user_id)
        if user:
            db.session.delete(user)
        db.session.commit()
    finally:
        db.session.remove()
        context.pop()


async def main():
    OUT.mkdir(parents=True, exist_ok=True)
    app, context, user_id = create_fixture()
    failures = []
    try:
        async with async_playwright() as playwright:
            browser = await playwright.chromium.launch(executable_path=CHROME, headless=True)
            for theme in ("light", "dark"):
                for viewport_name, width, height in VIEWPORTS:
                    browser_context = await browser.new_context(viewport={"width": width, "height": height}, color_scheme=theme)
                    await browser_context.add_init_script("localStorage.setItem('vc-theme', '%s')" % theme)
                    page = await browser_context.new_page()
                    console_errors = []
                    failed_assets = []
                    page.on("console", lambda message: console_errors.append(message.text) if message.type == "error" else None)
                    page.on("response", lambda response: failed_assets.append(f"{response.status} {response.url}") if response.status >= 400 else None)
                    await page.goto(f"{BASE_URL}/auth/login?next=/raporto", wait_until="networkidle")
                    await page.locator('input[name="identity"]').fill(USERNAME)
                    await page.locator('input[name="password"]').fill(PASSWORD)
                    await page.locator('button[type="submit"]').click()
                    await page.wait_for_url("**/raporto")
                    await page.wait_for_timeout(400)

                    for step in range(1, 5):
                        active = page.locator(".wizard-step.active")
                        circle = active.locator("span")
                        label = active.locator("small")
                        progress = page.locator(".wizard-progress")
                        circle_box = await circle.bounding_box()
                        label_box = await label.bounding_box()
                        progress_box = await progress.bounding_box()
                        style = await active.evaluate("""element => {
                            const style = getComputedStyle(element);
                            const circle = getComputedStyle(element.querySelector('span'));
                            return {
                                border: style.border,
                                borderRadius: style.borderRadius,
                                boxShadow: style.boxShadow,
                                display: style.display,
                                circleBackground: circle.backgroundColor,
                                circleColor: circle.color,
                            };
                        }""")
                        if style["boxShadow"] != "none" or style["borderRadius"] != "0px" or style["border"].startswith("0px") is False:
                            failures.append(f"{theme}/{viewport_name}/step{step}: active step has a container border/box")
                        if circle_box and label_box and label_box["y"] < circle_box["y"] + circle_box["height"]:
                            failures.append(f"{theme}/{viewport_name}/step{step}: label overlaps circle")
                        if progress_box and label_box and label_box["y"] + label_box["height"] > progress_box["y"] + progress_box["height"] + 1:
                            failures.append(f"{theme}/{viewport_name}/step{step}: label overflows stepper")
                        await page.screenshot(path=str(OUT / f"after_wizard_{theme}_{viewport_name}_step{step}.png"), full_page=True)

                        if step == 1:
                            await page.locator(".wizard-panel.active .next-step").click()
                        elif step == 2:
                            await page.locator("#village").select_option(index=1)
                            await page.locator("#address_text").fill("Qendra e qytetit")
                            await page.locator(".wizard-panel.active .next-step").click()
                        elif step == 3:
                            await page.locator("#title").fill("Problemi i ndriçimit")
                            await page.locator("#description").fill("Ndriçimi publik nuk punon pranë rrugës kryesore.")
                            await page.locator(".wizard-panel.active .next-step").click()
                    if console_errors:
                        failures.append(f"{theme}/{viewport_name}: console errors {console_errors[:3]}")
                    if failed_assets:
                        failures.append(f"{theme}/{viewport_name}: failed assets {failed_assets[:3]}")
                    await page.close()
                    await browser_context.close()
            await browser.close()
    finally:
        remove_fixture(context, user_id)
    if failures:
        raise SystemExit("\n".join(failures))
    print("Wizard audit PASS: 24 screenshots, 0 stepper overlaps, 0 console errors, 0 failed assets")


if __name__ == "__main__":
    asyncio.run(main())
