from urllib.parse import urlparse
from pathlib import Path


def check_budget(browser, root):
    page = browser.new_page()
    page.set_default_timeout(5000)
    config = dict(limit=5000, reserve=100, thresholds=[20,40,70], rates=[], version=1)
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
    page.click("[data-page=manage]")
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
    page.click("#adult")
    field = page.locator("textarea")
    field.fill("Первая карта")
    field.press("Enter")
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
