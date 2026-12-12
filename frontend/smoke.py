import os
import subprocess
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

root = Path(__file__).parent
server = subprocess.Popen(["node", "node_modules/vite/bin/vite.js", "--mode", "mock", "--host", "127.0.0.1", "--port", "5187", "--strictPort"], cwd=root)
try:
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=os.getenv("BROWSER_CHANNEL", "msedge") or None)
        page = browser.new_page(viewport={"width":1280,"height":850})
        page.set_default_timeout(5000)
        posts = []
        def intercept(route):
            posts.append(route.request.post_data_json)
            if len(posts) == 2:
                route.fulfill(status=503)
            else:
                route.continue_()
        page.route("**/chat", intercept)
        for _ in range(100):
            if server.poll() is not None:
                raise RuntimeError("Vite failed")
            try:
                page.request.get("http://127.0.0.1:5187/")
                break
            except Exception:
                time.sleep(0.1)
        page.goto("http://127.0.0.1:5187/")
        page.screenshot(path="start.png", full_page=True)
        page.click("#demo")
        page.wait_for_selector("text=Уточнение")
        assert "demo_profile_id" in posts[0] and "session_id" not in posts[0]
        message = "В Excel я анализировал опрос студентов о выборе курсов."
        page.fill("textarea", message)
        page.click(".primary")
        page.wait_for_selector("text=Сообщение сохранено")
        assert page.input_value("textarea") == message
        page.click(".primary")
        page.wait_for_selector("#map article")
        assert posts[1] == posts[2] and "demo_profile_id" not in posts[2]
        assert page.locator("#map article").count() == 2
        page.screenshot(path="map.png", full_page=True)
        page.set_viewport_size({"width":375,"height":812})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.wait_for_function("document.querySelector('#log').scrollTop > 0 && document.querySelector('#log').scrollTop + document.querySelector('#log').clientHeight >= document.querySelector('#log').scrollHeight - 1")
        page.screenshot(path="mobile.png", full_page=True)
        page.set_viewport_size({"width":1280,"height":850})
        page.locator("#map button").first.click()
        page.wait_for_selector("text=Синтетический каталог")
        page.click("#close")
        page.fill("textarea", "Есть вакансии в Екатеринбурге?")
        page.click(".primary")
        page.wait_for_selector("text=В каталоге нет подходящего элемента")
        assert posts[3]["session_id"] == posts[1]["session_id"]
        page.click("#reset")
        page.fill("textarea", "Привет")
        page.click(".primary")
        page.wait_for_selector("text=Уточнение")
        assert posts[4] == {"message":"Привет"}
        page.set_viewport_size({"width":375,"height":800})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        browser.close()
        print("OK")
finally:
    server.terminate()
    server.wait()
