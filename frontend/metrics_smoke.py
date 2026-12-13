"""Isolated browser checks. All API traffic goes to Playwright fixtures."""
import os
import secrets
import subprocess
import time
from urllib.parse import urlsplit, parse_qs

ORIGIN = "http://127.0.0.1:5191"


def check_metrics(browser, root, contract, ready):
    env = dict(os.environ, VITE_API_BASE_URL=ORIGIN)
    server = subprocess.Popen(["node", "node_modules/vite/bin/vite.js", "--host", "127.0.0.1",
                               "--port", "5191", "--strictPort"], cwd=root, env=env)
    try:
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        page.set_default_timeout(6000)
        for _ in range(100):
            if server.poll() is not None:
                raise RuntimeError("Metrics test server failed")
            try:
                page.request.get(ORIGIN)
                break
            except Exception:
                time.sleep(.1)
        exercise(page, contract, ready)
        page.close()
    finally:
        server.terminate()
        server.wait()


def exercise(page, contract, ready):
    key = secrets.token_hex(18)
    seen, batches, calls, catalog, pending = [], [], [], [], []
    mode = "empty"
    path = "/api/v1/metrics"
    allowed = contract["paths"][path+"/events"]["post"]["requestBody"]["content"]["application/json"]
    allowed = allowed["schema"]["properties"]["events"]["items"]["enum"]
    page.on("request", lambda r: seen.append((r.method, r.url, r.headers, r.post_data)))

    def respond(route):
        req = route.request
        url = urlsplit(req.url)
        if url.path == path+"/events":
            batch = req.post_data_json
            assert list(batch) == ["events"] and 1 <= len(batch["events"]) <= 20
            assert all(name in allowed for name in batch["events"])
            batches.append(batch["events"])
            return route.abort() if mode == "fail-events" else route.fulfill(status=204)
        if url.path == "/api/v1/events/next":
            return route.fulfill(json={"event":None,"demo":False})
        if url.path.endswith("/chat"):
            return route.fulfill(json=ready)
        if "/catalog/" in url.path:
            catalog.append(url.path)
            entries = [item for h in ready["hypotheses"] for item in [h["role"], *(s["item"] for s in h["steps"])]]
            entry = next(item for item in entries if url.path.endswith("/"+item["id"]))
            return route.fulfill(json=dict(entry, type="role", description="Описание", source="fixture"))
        assert url.path == path and req.method == "GET"
        hours = int(parse_qs(url.query)["hours"][0])
        private = req.headers.get("x-metrics-key")
        calls.append((hours, bool(private)))
        if private and mode == "redirect":
            return route.fulfill(status=307, headers={"Location": ORIGIN + "/api/forbidden"})
        if private and private != key:
            return route.fulfill(status=403)
        if mode == "stall":
            pending.append(route)
            return
        report = dict(hours=hours, start="2026-01-01T00:00:00Z", sessions=0, converted=0,
                      messages=0, conversion=None, maps=0, roles=0, steps=0)
        if mode != "empty":
            report.update(sessions=8, converted=5, conversion=.625, messages=24, maps=10, roles=21, steps=47)
        if private:
            report.update(avg_chat_ms=1200, avg_turns_to_map=3, avg_seconds_to_map=90, error_rate=0,
                          counters={"role.role-1": 4, "llm.usage_missing": 1, "ui.export_csv": 2,
                                    "llm.decision.total_tokens": 157, "llm.review.total_tokens": 43},
                          hourly=[dict(hour=f"2026-01-01T{i:02}:00Z", counters={"sessions": n, "first_map": m})
                                  for i, (n, m) in enumerate([(1, 0), (3, 2), (1, 1), (3, 2)])])
        route.fulfill(json=report)

    page.route("**/api/**", respond)
    page.clock.install()
    page.goto(ORIGIN)
    page.click("#statistics")
    page.wait_for_selector("text=Пока нет данных")
    assert calls == [(24, False)] and not page.locator("input[type=password]").count()
    assert "0 из 0" in page.inner_text(".conversion")
    assert page.locator(".conversion strong").evaluate("el=>getComputedStyle(el).color==='rgb(255, 255, 255)'")
    mode = "stall"
    with page.expect_request("**/metrics?hours=1"):
        page.get_by_role("button", name="1 ч", exact=True).click()
    page.clock.fast_forward(16000)
    page.wait_for_selector("text=Сервер не ответил")
    mode = "normal"
    page.click("text=Повторить")
    page.wait_for_selector("text=5 из 8")
    assert "62,5" in page.inner_text(".conversion")
    page.click("text=24 ч")
    page.wait_for_selector("text=5 из 8")
    page.click("text=Для команды")
    password = page.locator("input[type=password]")
    password.fill("invalid")
    password.press("Enter")
    page.wait_for_selector("text=Ключ не принят")
    assert password.input_value() == ""
    password.fill(key)
    password.press("Enter")
    page.wait_for_selector(".chart")
    assert "частичный учёт" in page.inner_text(".metrics") and not catalog
    assert "200" in page.inner_text(".metric-grid >> nth=0")
    page.click("text=Загрузить названия")
    page.wait_for_selector("text=Data Analyst")
    page.click(".metrics summary")
    assert page.locator(".hour-table tbody tr").count() == 4
    page.click(".metrics summary")
    page.click("text=Обновить")
    page.wait_for_selector(".metrics button:has-text('Обновить'):enabled")
    assert len(catalog) == 1 and not page.locator("text=Загрузить названия").count()
    page.set_viewport_size({"width": 360, "height": 740})
    page.click("text=Крупный текст")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.click("text=Крупный текст")
    mode = "redirect"
    page.click("text=Обновить")
    page.wait_for_selector("text=Не удалось загрузить статистику")
    assert not any("/api/forbidden" in url for _, url, _, _ in seen)
    mode = "normal"
    page.click("text=Выйти из панели")
    page.wait_for_selector("text=5 из 8")
    assert not page.locator(".chart").count() and not calls[-1][1]
    page.click("text=Для команды")
    assert password.input_value() == ""
    page.click(".metrics button:has-text('Отмена')")
    page.wait_for_selector("text=5 из 8")
    count = len(calls)
    page.evaluate("""() => {Object.defineProperty(document,'hidden',{value:true,configurable:true});
        document.dispatchEvent(new Event('visibilitychange'))}""")
    page.clock.fast_forward(61000)
    assert len(calls) == count
    with page.expect_request("**/metrics?hours=24"):
        page.evaluate("delete document.hidden;document.dispatchEvent(new Event('visibilitychange'))")
    with page.expect_request("**/metrics?hours=24"):
        page.clock.fast_forward(61000)
    page.keyboard.press("Escape")
    assert not page.locator(".metrics").count()
    page.set_viewport_size({"width": 1280, "height": 900})
    page.click("#adult")
    page.fill("textarea", "Анализ данных")
    page.press("textarea", "Enter")
    page.wait_for_selector("#map article")
    page.fill("textarea", "Черновик")
    page.click("#statistics")
    page.wait_for_selector("text=5 из 8")
    page.keyboard.press("Escape")
    assert page.input_value("textarea") == "Черновик" and "Анализ данных" in page.inner_text("#log")
    closed_count = len(calls)
    page.clock.fast_forward(61000)
    assert not batches and len(calls) == closed_count
    page.reload()
    page.check(".analytics input")
    page.click("#minor")
    page.check(".access input")
    page.click("#accept")
    assert not page.locator(".analytics").count()
    page.fill("textarea", "Анализ данных")
    page.press("textarea", "Enter")
    page.wait_for_selector("#map article")
    page.clock.fast_forward(6000)
    assert not batches
    page.reload()
    page.check(".analytics input")
    page.click("#adult")
    page.fill("textarea", "Анализ данных")
    page.press("textarea", "Enter")
    page.wait_for_selector("#map article")
    page.click("#statistics")
    page.keyboard.press("Escape")
    page.click(".feedback button:first-of-type")
    assert page.locator(".feedback button").last.is_disabled()
    page.click(".download")
    page.keyboard.press("Escape")
    page.click(".download")
    with page.expect_download():
        page.click(".formats button:has-text('CSV')")
    with page.expect_response("**/metrics/events"):
        page.clock.fast_forward(5100)
    assert batches == [["visit", "chat_open", "map_view", "feedback_up", "export_csv"]], batches
    option = page.locator(".export-choice input").first
    page.click(".download")
    option.uncheck()
    page.keyboard.press("Escape")
    page.uncheck(".analytics input")
    page.clock.fast_forward(6000)
    assert len(batches) == 1
    page.check(".analytics input")
    mode = "fail-events"
    with page.expect_event("requestfailed", predicate=lambda req: req.url.endswith("/metrics/events")):
        option.evaluate("el=>{for(let i=0;i<20;i++)el.click()}")
    assert len(batches[-1]) == 20
    page.clock.fast_forward(6000)
    assert len(batches) == 2
    page.fill("textarea", "Ещё")
    page.press("textarea", "Enter")
    page.wait_for_selector("#log .mine >> nth=1")
    with page.expect_event("requestfailed", predicate=lambda req: req.url.endswith("/metrics/events")):
        page.evaluate("window.dispatchEvent(new Event('pagehide'))")
    assert batches[-1] == ["map_view"]
    assert key not in page.evaluate("JSON.stringify([localStorage,sessionStorage])")
    for method, url, headers, body in seen:
        if "x-metrics-key" in headers:
            assert method == "GET" and url.split("?")[0] == ORIGIN + path
        assert key not in url and key not in (body or "")
        assert key not in str({k:v for k,v in headers.items() if k != "x-metrics-key"})
