from urllib.parse import urlparse
from pathlib import Path


def check_contrast(page, selectors):
    # Solid text/background pairs only. Gradients and pictures need visual review.
    for selector in selectors:
        ratio = page.locator(selector).first.evaluate("""el => {
            const luminance = color => {
                const [r,g,b] = color.match(/[0-9]+/g).slice(0,3).map(Number).map(v => {
                    const x=v/255
                    return x<=.04045 ? x/12.92 : ((x+.055)/1.055)**2.4
                })
                return .2126*r + .7152*g + .0722*b
            }
            const fg=luminance(getComputedStyle(el).color)
            while(el && getComputedStyle(el).backgroundColor==='rgba(0, 0, 0, 0)') el=el.parentElement
            const bg=el ? luminance(getComputedStyle(el).backgroundColor) : 1
            return (Math.max(fg,bg)+.05)/(Math.min(fg,bg)+.05)
        }""")
        assert ratio >= 4.5, (selector, ratio)


def check_budget(browser, root):
    page = browser.new_page()
    page.set_default_timeout(5000)
    config = dict(limit=None, reserve=0, thresholds=[20,40,70], rates=[], version=1)
    pending = []
    fail = False

    def serve(route):
        path = urlparse(route.request.url).path
        if path.endswith("/budget"):
            if route.request.method == "PUT":
                pending.append(route)
            elif fail:
                route.fulfill(status=503)
            else:
                route.fulfill(json=dict(config=config,models=[],history=[]))
        elif path.endswith("/data"):
            route.fulfill(status=503)
        else:
            name = "index.html" if path.endswith("/analytics") else Path(path).name
            file = root / "admin" / name
            if file.is_file():
                route.fulfill(path=file)
            else:
                route.fulfill(status=404)

    page.route("**/*", serve)
    page.goto("http://localhost/admin/analytics")
    page.evaluate("""async () => {
        const {renderAI} = await import('/admin/analytics/assets/economy.js')
        renderAI({ai:{period:{tokens:100},historic:{},hourly:{},direct:9,full:12,groups:{
            model:{},kind:{},phase:{},dialog_stage:{},mode:{}
        }}})
    }""")
    assert page.locator("#costStrip strong").all_text_contents() == ["100", "9 ₽", "12 ₽"]
    page.click("[data-page=manage]")
    page.wait_for_selector("#cap:enabled")
    assert "Тарифы не заданы" in page.inner_text("#budgetStatus")
    check_contrast(page, ["#budgetStatus", "#submitBudget", "#cap"])
    assert "Лимит токенов не задан" in page.inner_text("#budgetStatus")
    assert "Нет резерва" in page.inner_text("#budgetStatus")
    page.fill("#cap", "5200")
    with page.expect_request("**/budget"):
        page.click("#submitBudget")
    page.wait_for_selector("#undo:disabled")
    for selector in ("#cap", "#submitBudget", "#addRate", "#reserve"):
        assert page.is_disabled(selector)
    fail = True
    pending.pop().fulfill(json={})
    page.wait_for_selector("text=Настройки сохранены, но")
    assert page.is_disabled("#submitBudget")
    fail = False
    config.update(version=2, limit=5200)
    page.click("#undo")
    page.wait_for_selector("#submitBudget:enabled")
    assert "Лимит токенов не задан" not in page.inner_text("#budgetStatus")
    assert page.inner_text("#version") == "Версия 2"
    with page.expect_request("**/budget") as put:
        page.click("#submitBudget")
    assert put.value.post_data_json["version"] == 2
    pending.pop().fulfill(status=409)
    page.wait_for_selector("text=Настройки уже изменились")
    assert page.is_disabled("#submitBudget") and page.is_enabled("#undo")
    page.close()


def check_export(browser, ready):
    page = browser.new_page()
    page.set_default_timeout(5000)
    downloads = []
    page.on("download", downloads.append)
    page.route("**/chat", lambda r: r.fulfill(json=ready))
    page.goto("http://127.0.0.1:5187/")
    page.set_viewport_size({"width": 320, "height": 720})
    page.click("text=Крупный текст")
    page.click("text=Без движения")
    page.keyboard.press("Tab")
    assert page.evaluate("document.activeElement.matches('.student-guide summary:focus-visible')")
    page.keyboard.press("Tab")
    assert page.evaluate("document.activeElement.matches('.study-stage select:focus-visible')")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    check_contrast(page, ["#adult", "#minor", ".study-stage small", "select", "#statistics"])
    page.select_option(".study-stage select", "student")
    page.click("#adult")
    assert "проекты" in page.inner_text("#log")
    check_contrast(page, ["#privacy", "#log p"])
    assert not page.locator(".suggestion").count()
    assert not page.input_value("textarea")
    field = page.locator("textarea")
    field.fill("Первая карта")
    with page.expect_request("**/chat") as first:
        field.press("Enter")
    assert first.value.post_data_json == {"message":"Первая карта"}
    page.click(".about")
    page.wait_for_selector(".map-note")
    check_contrast(page, [".map-note"])
    page.keyboard.press("Escape")
    page.locator(".openPlan").first.click()
    check_contrast(page, [".orbitPlan .count"])
    page.click(".backPlan")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.click(".download")
    page.evaluate("""() => {
        const original = window.fetch
        window.fetch = (url, opts) => {
            if (!String(url).includes('/catalog/')) return original(url, opts)
            window.exportSignal = opts.signal
            return new Promise((_,reject) => opts.signal.addEventListener('abort',()=>reject(opts.signal.reason)))
        }
    }""")
    page.locator(".formats button").filter(has_text="CSV").click()
    page.wait_for_function("!!window.exportSignal")
    field.fill("Вторая карта")
    field.press("Enter")
    page.wait_for_function("window.exportSignal.aborted")
    page.wait_for_selector(".download:enabled")
    assert not downloads and "Не удалось скачать" not in page.inner_text("#map")
    page.close()
