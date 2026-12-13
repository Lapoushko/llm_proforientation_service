"""Run against a local preview. Credentials are read only from the environment."""
import os
from pathlib import Path

from playwright.sync_api import sync_playwright

url = "http://127.0.0.1:" + os.getenv("PULS_PORT", "8001") + "/admin/analytics"
screens = Path(os.getenv("TEMP", "."))
with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="msedge")
    page = browser.new_page(viewport={"width": 1440, "height": 1050})
    page.set_default_timeout(5500)
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.goto(url)
    assert page.request.get(url + "/data").status == 401
    page.locator("input[type=password]").fill(os.environ["CAREER_ADMIN_PASSWORD"])
    page.get_by_role("button", name="Войти").click()
    page.locator("#kpis strong").first.wait_for()
    assert page.locator(".kpi").count() == 5
    page.screenshot(path=screens / "puls-desktop.png", full_page=True)
    page.locator("[data-days='7']").click()
    page.wait_for_selector("#reload:enabled")
    assert page.locator("#plot svg").count() == 1 or page.locator("#plot .empty").count() == 1
    if page.locator("#plot svg").count():
        page.locator("#plot").hover()
        page.locator(".pop").wait_for()
        page.locator("#plot").press("ArrowRight")
        assert "Диалоги" in page.locator(".pop").inner_text()
        page.locator("[data-line='1']").click()
        assert page.locator("#area1").count() == 0
        page.locator("[data-line='1']").click()
    page.locator("[data-days='30']").click()
    page.wait_for_selector("#reload:enabled")
    page.locator("#range").click()
    page.locator("#start").fill("2000-01-01")
    page.locator("#end").fill("2000-01-03")
    page.locator("#custom button").click()
    page.locator("#plot .empty").wait_for()
    assert page.locator(".kpi strong").all_inner_texts() == ["0", "0", "—", "—", "0"]
    page.locator("[data-days='1']").click()
    page.wait_for_selector("#reload:enabled")
    page.locator("#reload").click()
    page.wait_for_selector("#reload:enabled")
    page.set_viewport_size({"width": 390, "height": 844})
    page.locator("#range").click()
    assert page.evaluate("document.body.scrollWidth <= innerWidth")
    page.keyboard.press("Escape")
    page.screenshot(path=screens / "puls-mobile.png", full_page=True)
    page.get_by_role("button", name="Выйти").click()
    page.locator("input[type=password]").wait_for()
    assert page.request.get(url + "/data").status == 401
    assert not errors, errors
    browser.close()
    print("Dashboard smoke passed")
