"""Run on the local guide preview with the extended SQLite snapshot."""
from playwright.sync_api import sync_playwright
import os

with sync_playwright() as p:
    browser = p.chromium.launch(channel=os.getenv("BROWSER_CHANNEL", "msedge"))
    page = browser.new_page(viewport={"width": 1366, "height": 860})
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.set_default_timeout(5500)
    page.goto("http://127.0.0.1:5183/")
    page.click("#adult")
    page.fill("textarea", "Знаю Python и Excel. Интересует анализ данных. Предложи профессии и карту развития")
    page.click(".primary")
    page.locator(".openPlan").first.click()
    plan = page.locator(".orbitPlan")
    assert plan.locator(".planet").count() == 3
    page.screenshot(path="catalog_rag/.local/orbits.png",full_page=True)
    plan.locator(".planet").first.click()
    assert "Python" not in plan.locator(".routeRows").inner_text()
    assert plan.locator(".lane").count() >= 4
    tile = plan.locator(".tile[data-order='1']").first
    tile.click()
    assert tile.get_attribute("aria-pressed") == "true"
    tile.press("Alt+ArrowRight")
    assert plan.locator(".tile[data-order='1']").nth(1).get_attribute("aria-pressed") == "true"
    page.screenshot(path="catalog_rag/.local/branches.png",full_page=True)
    for width in [320,390,768,1366]:
        page.set_viewport_size({"width":width,"height":840})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
    plan.get_by_text("← Все орбиты").click()
    plan.locator(".planet").nth(1).click()
    page.locator(".jobLink a[href^='https://trudvsem.ru/vacancy/card/']").first.wait_for()
    assert page.locator(".jobSources a").count() == 3
    for width in [320,390,768,1366]:
        page.set_viewport_size({"width":width,"height":840})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
    page.screenshot(path="catalog_rag/.local/jobs.png", full_page=True)
    plan.get_by_text("← Все орбиты").click()
    plan.locator(".planet").last.click()
    page.locator(".uniGrid a").first.wait_for()
    assert page.locator(".university:not(.programs) option").count() == 11
    page.select_option(".university:not(.programs) select", label="УрФУ")
    page.fill(".university:not(.programs) input[type=search]", "Python")
    page.check(".university input[type=checkbox]")
    assert page.locator(".uniGrid a[href^='https://openedu.ru/course/urfu/']").count() == 2
    page.fill(".university:not(.programs) input[type=search]", "")
    page.select_option(".university:not(.programs) select", index=0)
    assert page.locator(".topicLinks a[href^='https://openedu.ru/']").count()
    assert page.locator(".topicLinks a[href^='https://stepik.org/course/']").count()
    assert page.locator(".topicLinks").get_by_text("ЛЭТИ", exact=False).count()
    page.locator(".uniProfile").first.wait_for()
    assert page.locator(".programs option").count() == 11
    page.select_option(".programs select", value="misis")
    page.fill(".programs input", "09.03.01")
    program = page.locator(".uniProfile").filter(has_text="НИТУ МИСИС · 09.03.01").first
    program.locator("summary").first.click()
    assert program.locator(".uniDocs a").count() >= 2
    assert program.locator("li").count() > 0
    page.screenshot(path="catalog_rag/.local/resources.png",full_page=True)
    for width in [320,390,768,1366]:
        page.set_viewport_size({"width": width, "height": 840})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
    page.click(".backPlan")
    page.locator(".openPlan").nth(1).click()
    plan.locator(".planet").first.click()
    assert plan.locator(".lane").count() == 4
    assert not plan.locator(".tile[aria-pressed=true]").count()
    assert not errors, errors
    print("OK")
    browser.close()
