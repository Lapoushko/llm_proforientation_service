import json
import os
import subprocess
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

root = Path(__file__).parent
contract = json.loads((root.parent / "API-CONTRACT.json").read_text(encoding="utf8"))
responses = contract["paths"]["/api/v1/chat"]["post"]["responses"]
def example(status, name):
    return responses[str(status)]["content"]["application/json"]["examples"][name]["value"]

def check_resume(browser, url):
    from io import BytesIO
    from zipfile import ZipFile

    page = browser.new_page(viewport={"width":390,"height":840})
    page.set_default_timeout(12000)
    posts = []
    def capture(route):
        posts.append(route.request.post_data_json)
        route.continue_()
    page.route("**/chat", capture)
    page.goto(url)
    page.click("#adult")
    page.fill("textarea", "Мой вопрос")
    source = browser.new_page()
    source.set_content("<p>SQL Excel</p>")
    pdf = source.pdf()
    source.close()
    doc = BytesIO()
    with ZipFile(doc, "w") as archive:
        archive.writestr("word/document.xml", '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:p><w:r><w:t>SQL Excel</w:t></w:r></w:p></w:document>')
    for name, data in [("bad.pdf", b"broken"), ("cv.pdf", pdf), ("cv.docx", doc.getvalue()),
                       ("cv.txt", b"SQL Excel test@example.org +79991234567")]:
        with page.expect_file_chooser() as picker:
            page.click(".clip")
        picker.value.set_files({"name":name, "mimeType":"application/octet-stream", "buffer":data})
        assert page.inner_text(".file-card bdi") == name
        assert page.input_value("form textarea") == "Мой вопрос"
        assert not posts
        if name == "bad.pdf":
            page.wait_for_selector("text=Не удалось прочитать файл")
            assert page.is_disabled("footer .primary")
        else:
            page.wait_for_selector("footer .primary:enabled")
        if name == "cv.pdf":
            page.click("form .file-open")
            page.wait_for_selector(".file-preview iframe")
            assert page.get_attribute(".file-preview a","download")==name
            page.click(".file-preview button")
        elif name != "bad.pdf":
            with page.expect_download() as download:
                page.click("form .file-open")
            assert download.value.suggested_filename == name
            assert download.value.path().read_bytes() == data
            assert not page.locator(".file-preview").count() and not posts
        if name == "cv.txt":
            page.press("form textarea", "Enter")
            page.wait_for_selector("#log .file-card")
            assert len(posts)==1 and posts[0]["message"].startswith("Мой вопрос")
            assert posts[0]["message"].endswith("SQL Excel")
            assert "SQL Excel" not in page.inner_text("#log")
            with page.expect_download() as download:
                page.click("#log .file-open")
            assert download.value.path().read_bytes() == data
            assert len(posts)==1
        else:
            page.click(".file-card .file-remove")
            assert page.input_value("form textarea") == "Мой вопрос"
    page.close()


server = subprocess.Popen(["node", "node_modules/vite/bin/vite.js", "--mode", "mock", "--host", "127.0.0.1", "--port", "5187", "--strictPort"], cwd=root)
try:
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=os.getenv("BROWSER_CHANNEL", "msedge") or None)
        page = browser.new_page(viewport={"width":1280,"height":850})
        page.set_default_timeout(5000)
        metric_requests = []
        page.on("request", lambda r: metric_requests.append(r.url) if "/api/v1/metrics" in r.url else None)
        posts = []
        def intercept(route):
            posts.append(route.request.post_data_json)
            if len(posts) == 2:
                route.fulfill(status=503, json=example(503, "provider_unavailable"))
            elif len(posts) == 5:
                route.fulfill(status=404, json=example(404, "session_not_found"))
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
        page.goto("http://127.0.0.1:5187/?profile=partial-data-profile")
        assert page.locator("button").filter(has_text="демо").count() == 0
        assert page.locator("h1").evaluate("e => getComputedStyle(e).fontSize") == "32px"
        def text_size(selector):
            return page.locator(selector).first.evaluate("e => parseFloat(getComputedStyle(e).fontSize)")

        page.set_viewport_size({"width":1440,"height":850})
        brand = page.locator(".brand")
        original_logo = brand.screenshot()
        title_size = text_size(".career-title")
        hint_size = text_size(".hint")
        large_text = page.get_by_text("Крупный текст", exact=True)
        large_text.click()
        assert brand.screenshot() == original_logo
        assert text_size(".career-title") >= title_size
        assert text_size(".hint") > hint_size
        large_text.click()
        page.set_viewport_size({"width":1280,"height":850})
        tracks = page.locator(".track")
        assert tracks.count() == 4
        page.wait_for_function("getComputedStyle(document.querySelector('.rings')).opacity === '1'")
        assert tracks.first.evaluate("e => getComputedStyle(e).animationPlayState") == "running"
        page.emulate_media(reduced_motion="reduce")
        assert tracks.first.evaluate("e => getComputedStyle(e).animationPlayState") == "paused"
        page.emulate_media(reduced_motion="no-preference")
        page.wait_for_function("getComputedStyle(document.querySelector('.rings')).opacity === '1'")
        adult = page.get_by_role("button", name="Мне есть 18", exact=True)
        assert adult.is_visible()
        assert adult.evaluate("e => getComputedStyle(e).backgroundColor === 'rgb(0, 79, 196)'")
        page.select_option(".study-stage select","applicant")
        page.locator("#minor").press("Enter")
        assert page.is_disabled("#accept") and not page.locator("textarea").count()
        page.locator("input[type=checkbox]").press("Space")
        page.locator("#accept").press("Enter")
        assert not page.locator(".mic").count()
        assert "предметы" in page.inner_text("#log")
        assert not page.locator(".suggestion").count()
        assert not page.input_value("textarea") and not posts
        page.fill("textarea","У меня диагноз")
        page.press("textarea","Enter")
        page.wait_for_selector("text=Сообщение не отправлено")
        assert not posts
        page.reload()
        page.click("#adult")
        field = page.locator("textarea")
        initial = field.bounding_box()["height"]
        assert field.evaluate("e => getComputedStyle(e).resize") == "none"
        field.fill("Строка\n" * 6)
        assert field.bounding_box()["height"] > initial
        field.fill("Текст " * 400)
        assert field.evaluate("e => e.scrollHeight > e.clientHeight && e.clientHeight <= 240")
        field.fill("")
        assert field.bounding_box()["height"] == initial
        page.screenshot(path="start.png", full_page=True)
        check_resume(browser, page.url)
        from resume_smoke import check_formats
        check_formats(browser, page.url)
        unsupported = browser.new_page()
        unsupported.add_init_script("window.SpeechRecognition = window.webkitSpeechRecognition = undefined")
        unsupported.goto(page.url)
        unsupported.click("#adult")
        unsupported.click(".mic")
        unsupported.wait_for_selector("text=Продиктовать через сервер", timeout=5000)
        unsupported.close()
        page.add_init_script("""window.SpeechRecognition = class {
            start(){window.testMic=this}
            stop(){this.onresult({results:[[{transcript:'текст'}]]});this.onend()}
            abort(){this.onend()}
        }""")
        page.reload()
        page.click("#adult")
        page.fill("textarea", "Мой")
        page.click(".mic")
        assert page.is_disabled(".primary")
        page.click(".mic")
        assert page.input_value("textarea") == "Мой текст" and not posts
        field.fill("а" * 3999)
        page.click(".mic")
        page.click(".mic")
        page.wait_for_selector("text=Диктовка не добавлена")
        assert field.input_value() == "а" * 3999
        field.fill("Мой текст")
        page.click(".mic")
        page.evaluate("testMic.onerror({error:'not-allowed'}); testMic.onend()")
        page.wait_for_selector("text=Разрешите доступ к микрофону в браузере.")
        assert not page.locator(".dictation").count()
        page.click(".mic")
        page.evaluate("testMic.onerror({error:'network'})")
        page.wait_for_selector("text=Продиктовать через сервер")
        assert not posts
        page.evaluate("""() => {
            window.captures = []
            navigator.mediaDevices.getUserMedia = async () => {
                const ctx = new AudioContext()
                const output = ctx.createMediaStreamDestination()
                const tone = ctx.createOscillator()
                tone.connect(output)
                tone.start()
                captures.push(output.stream)
                output.stream.getAudioTracks()[0].onended = () => ctx.close()
                return output.stream
            }
        }""")
        recordings = []
        def voice_api(route):
            request = route.request
            assert request.headers["x-voice-consent"] == "adult-confirmed"
            assert request.headers["content-type"] == "audio/wav"
            import io, wave
            body = request.post_data_buffer
            with wave.open(io.BytesIO(body)) as audio:
                assert audio.getparams()[:3] == (1, 2, 16000)
                assert 0 < audio.getnframes() <= 480000 and len(body) <= 964096
            recordings.append(len(body))
            status = [200, 422, 503, 429][len(recordings)-1]
            if status == 200:
                route.fulfill(json={"text":"о данных"})
            else:
                route.fulfill(status=status, headers={"Retry-After":"15"}, body="proxy error")
        page.route("**/api/v1/voice/transcribe", voice_api)
        def record():
            page.click("text=Продиктовать через сервер")
            page.click("text=Согласен, начать запись")
            page.wait_for_selector("[role=timer]")
            page.wait_for_timeout(450)
        page.click("text=Продиктовать через сервер")
        assert page.evaluate("captures.length") == 0
        page.click("text=Отменить")
        page.click(".mic")
        page.evaluate("testMic.onerror({error:'network'})")
        record()
        page.wait_for_selector("text=00:01 / 00:30")
        page.click("text=Отменить")
        assert page.evaluate("captures[0].getTracks().every(t=>t.readyState==='ended')")
        assert not recordings and not posts
        page.click(".mic")
        page.evaluate("testMic.onerror({error:'network'})")
        pending = []
        page.route("**/api/v1/voice/transcribe", lambda route: pending.append(route), times=1)
        record()
        with page.expect_request("**/api/v1/voice/transcribe"):
            page.click("text=Остановить и распознать")
        page.click("text=Отменить")
        pending[0].fulfill(json={"text":"устаревший результат"})
        assert page.input_value("textarea") == "Мой текст"
        page.click(".mic")
        page.evaluate("testMic.onerror({error:'network'})")
        for message in ["Проверьте текст", "Речь не распознана", "Сервис диктовки", "Повтор через"]:
            record()
            assert page.is_disabled("footer .primary")
            page.click("text=Остановить и распознать")
            page.wait_for_selector("text="+message)
            assert page.input_value("textarea") == "Мой текст о данных" and not posts
        assert page.is_disabled("text=Продиктовать через сервер")
        page.fill("textarea", "С чего начать?")
        page.click(".primary")
        page.wait_for_selector("text=Уточнение")
        assert posts[0] == {"message":"С чего начать?", "demo_profile_id":"partial-data-profile"}
        message = "В Excel я анализировал опрос студентов о выборе курсов."
        page.fill("textarea", message)
        page.click(".primary")
        page.wait_for_selector("text=Сообщение сохранено")
        assert page.input_value("textarea") == message
        assert "Сервис временно недоступен" in page.inner_text("#status")
        page.click(".primary")
        page.wait_for_selector("#map article")
        feedback = page.get_by_role("group", name="Карта была полезна?")
        original_size = page.viewport_size
        for width in (1440, 375):
            page.set_viewport_size({"width":width,"height":850})
            feedback.wait_for()
            assert feedback.evaluate("""el => {
                const [note, question, yes, no] = Array.from(el.children, child => child.getBoundingClientRect())
                return note.height > 0 && note.bottom <= question.top &&
                    no.left - yes.right >= 15 && yes.top === no.top && el.scrollWidth <= el.clientWidth
            }""")
        page.set_viewport_size(original_size)
        assert posts[1] == posts[2] and "demo_profile_id" not in posts[2]
        assert page.locator("#map article").count() == 2
        page.fill("textarea", "Черновик")
        page.click(".reward")
        page.wait_for_selector(".winter .apply")
        assert "Морозное утро" in page.inner_text(".winter")
        page.locator(".reveal").evaluate("el => Promise.all(el.getAnimations().map(a => a.finished))")
        page.screenshot(path="gift.png")
        page.click(".apply")
        assert page.input_value("textarea") == "Черновик"
        assert page.evaluate("localStorage.getItem('pulse-theme')") == "2"
        assert page.locator("#map article").count() == 2
        page.fill("textarea", "")
        page.click(".mic")
        page.wait_for_selector(".mic[aria-pressed=true]")
        page.click(".expand")
        page.wait_for_selector(".mic[aria-pressed=false]",state="attached")
        page.keyboard.press("Escape")
        page.screenshot(path="map.png", full_page=True)
        mails = []
        def accept_mail(route):
            mails.append(route.request.post_data_json)
            route.fulfill(json={"accepted": True})
        page.route("**/map/email", accept_mail)
        page.click(".email-results")
        address = page.locator(".email-dialog input")
        address.fill("invalid")
        page.click(".compose")
        assert not mails
        address.fill("student+test@example.org")
        page.click(".compose")
        page.wait_for_selector("text=Письмо отправлено")
        assert len(mails)==1 and mails[0]["recipient"]=="student+test@example.org"
        assert set(mails[0])=={"recipient","session_id","digest"}
        body = page.locator(".letter-preview").text_content()
        import hashlib
        assert mails[0]["digest"] == hashlib.sha256(body.encode()).hexdigest()
        assert "Data Analyst" in body and "VBA" in body and message not in body
        page.keyboard.press("Escape")
        page.click(".email-results")
        assert not address.input_value()
        page.keyboard.press("Escape")
        page.click(".about")
        assert "гипотезы" in page.inner_text(".map-note")
        page.keyboard.press("Escape")
        page.click(".download")
        choices = page.locator(".export-choice input")
        assert choices.first.is_checked() and choices.last.is_checked()
        choices.last.uncheck()
        choices.first.uncheck()
        assert page.is_disabled(".formats button:first-of-type")
        choices.first.check()
        page.keyboard.press("Escape")
        assert not page.locator(".formats").is_visible()
        for fmt in ("PDF", "PPTX", "XLSX", "CSV", "DOCX"):
            page.locator(".download").press("Enter")
            with page.expect_download(timeout=15000) as download:
                page.locator(".formats button").filter(has_text=fmt).press("Enter")
            assert download.value.suggested_filename == "trajectories." + fmt.lower()
            if fmt == "PDF":
                assert download.value.path().read_bytes().startswith(b"%PDF-")
            elif fmt == "CSV":
                import csv
                with download.value.path().open(encoding="utf-8-sig", newline="") as file:
                    table = list(csv.reader(file, delimiter=";"))
                assert all(len(row) == 11 for row in table)
                assert "Data Analyst" in table[1][0] and "VBA" not in str(table)
                assert "/catalog/role-1" in table[1] and "/catalog/item-1" in table[1]
            else:
                from zipfile import ZipFile
                from xml.etree import ElementTree
                with ZipFile(download.value.path()) as archive:
                    if fmt in ("XLSX", "DOCX"):
                        filename = "xl/sharedStrings.xml" if fmt == "XLSX" else "word/document.xml"
                        content = archive.read(filename)
                        text = "".join(ElementTree.fromstring(content).itertext())
                        assert "Data Analyst" in text and "SQL" in text and "VBA" not in text
                        if fmt == "XLSX":
                            assert b"hyperlink" in archive.read("xl/worksheets/sheet1.xml")
                            assert "xl/worksheets/sheet2.xml" in archive.namelist()
                        else:
                            assert b'w:anchor="card0"' in content and b'w:name="card0"' in content
                        continue
                    slides = [n for n in archive.namelist() if n.startswith("ppt/slides/slide") and n.endswith(".xml")]
                    texts = ["".join(ElementTree.fromstring(archive.read(n)).itertext()) for n in slides]
                    assert "Data Analyst" in texts[0] and "VBA" not in "".join(texts)
                    assert "Карточка прототипа" in texts[-1]
                    assert b"slide3.xml" in archive.read("ppt/slides/_rels/slide1.xml.rels")
        page.click(".download")
        choices.last.check()
        page.keyboard.press("Escape")
        page.set_viewport_size({"width":375,"height":812})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.wait_for_function("document.querySelector('#log').scrollTop > 0 && document.querySelector('#log').scrollTop + document.querySelector('#log').clientHeight >= document.querySelector('#log').scrollHeight - 1")
        page.screenshot(path="mobile.png", full_page=True)
        page.emulate_media(reduced_motion="reduce")
        page.click(".reward")
        page.wait_for_selector(".winter .apply")
        assert not page.locator(".parcel").count()
        assert page.locator(".gift-dialog").evaluate("e => e.scrollWidth <= e.clientWidth")
        page.keyboard.press("Escape")
        page.wait_for_selector(".gift-dialog", state="detached")
        page.emulate_media(reduced_motion="no-preference")
        page.set_viewport_size({"width":1280,"height":850})
        page.locator("#trajectory").evaluate("el=>Promise.all(el.getAnimations().map(a=>a.finished))")
        for summary in page.locator("#map summary").all():
            summary.press("Enter")
        assert "Закрепить навык на практике" in page.inner_text("#map")
        # The UI follows the supplied tree and persists only the chosen indices.
        def scene(route):
            body = route.request.post_data_json
            tree = dict(morning="Начало дня", branches=[
                dict(action="Вариант "+str(i), consequence="Эффект "+str(i), task="Что дальше?",
                     options=[dict(action="Шаг "+str(j), result=f"Итог {i}-{j}") for j in range(2)])
                for i in range(2)])
            route.fulfill(json=dict(id="example", tree=tree, path=body.get("path", []), rating=body.get("rating")))
        page.route("**/role-day", scene)
        assert page.locator(".map-tabs button").count()==2
        page.locator(".openPlan").first.click()
        plan = page.locator(".orbitPlan")
        assert plan.locator(".planet").count() == 3
        plan.locator(".planet").first.click()
        for goal in plan.locator(".aim").all():
            goal.click()
        assert plan.locator(".aim[aria-pressed=true]").count() == 4
        assert not page.locator(".planMaterials,.hh-resources").count()
        task = plan.locator(".tile:not(.aim):not(.branchToggle)").first
        task.click()
        assert task.get_attribute("aria-pressed") == "true"
        branch = plan.locator(".branchToggle").first
        assert branch.get_attribute("aria-pressed") == "mixed"
        branch.click()
        assert branch.get_attribute("aria-pressed") == "true"
        branch.click()
        assert task.get_attribute("aria-pressed") == "false"
        plan.locator(".bar button").click()
        plan.locator(".planet").nth(1).click()
        assert plan.locator(".jobCard").count()==4
        actions = plan.locator(".jobActions").first.locator("button")
        actions.nth(0).click()
        actions.nth(1).click()
        plan.locator(".jobNote textarea").fill("Проверить требования")
        plan.locator(".jobNote .primary").click()
        actions.nth(2).click()
        assert all(actions.nth(i).get_attribute("aria-pressed")=="true" for i in range(3))
        plan.locator(".jobRail").press("ArrowDown")
        page.wait_for_function("document.querySelector('.jobRail').scrollTop>100")
        plan.locator(".jobRail").press("ArrowUp")
        page.wait_for_function("document.querySelector('.jobRail').scrollTop<1")
        assert actions.nth(2).get_attribute("aria-pressed")=="true"
        plan.locator(".bar button").click()
        plan.locator(".planet").last.click()
        assert page.locator(".planMaterials").is_visible()
        assert "Дополнительные ресурсы" in plan.inner_text()
        page.click(".backPlan")
        page.click("#tab-0")
        assert page.locator(".tryRole").count() == len(example(200, "ready")["hypotheses"])
        for width in (320, 375, 768, 1024, 1440, 1280):
            page.set_viewport_size({"width":width,"height":850})
            assert page.locator(".tryRole").evaluate_all("""buttons=>buttons.every(button=>{
                const card=button.closest('article'), style=getComputedStyle(card)
                const available=card.clientWidth-parseFloat(style.paddingLeft)-parseFloat(style.paddingRight)
                const b=button.getBoundingClientRect()
                return Math.abs(b.width-available)<1 && button.scrollWidth<=button.clientWidth &&
                    button.querySelector('svg').getBoundingClientRect().width===22 &&
                    b.top>=card.querySelector('.step:last-of-type').getBoundingClientRect().bottom
            })"""), width
        page.locator(".tryRole").first.click()
        day = page.locator("dialog.workday:visible")
        day.locator(".option").first.click()
        day.get_by_text("Шаг 1").click()
        day.get_by_text("Итог 0-1").wait_for()
        assert day.evaluate("e => e.scrollWidth <= e.clientWidth")
        for index, width in ((0,1280),(3,375),(1,375)):
            page.set_viewport_size({"width":width,"height":812})
            if index == 1:
                page.emulate_media(reduced_motion="reduce")
            day.locator(".reactions button").nth(index).click()
            day.locator(f".reactions button:nth-child({index+1})[aria-pressed=true]").wait_for()
            particles = day.locator(".emojiRain span")
            if index == 1:
                assert not particles.count()
                page.emulate_media(reduced_motion="no-preference")
            else:
                assert set(particles.all_text_contents()) == {"😕" if index == 0 else "🤩"}
                assert day.locator(".emojiRain").evaluate("e=>e.clientWidth===innerWidth && e.clientHeight===innerHeight")
                assert day.locator(".dayPanel").evaluate("""e=>e.scrollWidth<=e.clientWidth &&
                    e.contains(document.elementFromPoint(innerWidth/2,innerHeight/2)) &&
                    getComputedStyle(e).zIndex==='1'""")
        page.set_viewport_size({"width":1280,"height":850})
        day.get_by_text("Пройти повторно").click()
        day.get_by_text("1 из 5").wait_for()
        page.keyboard.press("Escape")
        for selector, item_id in [("#map button", "role-1"), (".step button", "item-1")]:
            with page.expect_response("**/api/v1/catalog/" + item_id) as response:
                page.locator(selector).first.click()
            assert response.value.status == 200
            page.wait_for_selector("dialog .description")
            assert response.value.json()["source"] not in page.inner_text("dialog[open]")
            page.click("#close")
        # Synthetic role in the format emitted by catalog_rag.importers.read_roles.
        role = example(200, "ready")["hypotheses"][0]["role"]
        description = (
            "Hard: SQL, Excel, построение диаграмм и сводных таблиц.\n"
            "Soft: Умение объяснять выводы и работать в команде.\n"
            "Образование: Студент старших курсов.\n"
            "Знание языков: Английский для чтения документации.\n"
            "Должностные обязанности: Проверять данные опросов на ошибки; "
            "Готовить отчёты в Excel; Обсуждать результаты с командой."
        )
        page.route("**/catalog/role-1", lambda r: r.fulfill(json={
            **role, "type":"role", "description":description, "source":"Синтетический пример / роль 1"
        }))
        page.locator("#map button").first.click()
        page.wait_for_selector("dialog h4")
        assert page.locator("dialog h4").count() == 5
        assert page.locator("dialog li").count() == 3
        assert "Источник" not in page.inner_text("dialog[open]")
        for width, height in [(1280,850),(375,812)]:
            page.set_viewport_size({"width":width,"height":height})
            assert page.locator("dialog[open]").evaluate("d => d.scrollWidth <= d.clientWidth")
            if os.getenv("CARD_PREVIEW"):
                page.screenshot(path=f"card-{width}.png")
        page.keyboard.press("Escape")
        page.set_viewport_size({"width":1280,"height":850})
        page.fill("textarea", "Есть вакансии в Екатеринбурге?")
        page.click(".primary")
        page.wait_for_selector("text=В каталоге нет подходящего элемента")
        page.click(".suggestion button")
        assert "тест" in field.input_value() and len(posts)==4
        assert page.is_disabled(".suggestion button")
        assert posts[3]["session_id"] == posts[1]["session_id"]
        assert page.locator("#map article").count() == 0
        page.fill("textarea", "Продолжим")
        page.click(".primary")
        page.click("text=Начать новую беседу с этим текстом")
        assert page.input_value("textarea") == "Продолжим"
        page.click(".primary")
        page.wait_for_selector("text=Уточнение")
        assert posts[5] == {"message":"Продолжим"}
        page.goto("http://127.0.0.1:5187/")
        page.click("#adult")
        page.fill("textarea", "Привет")
        page.click(".primary")
        page.wait_for_selector("text=Уточнение")
        assert posts[6] == {"message":"Привет"}
        page.set_viewport_size({"width":375,"height":800})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert page.locator("h1").evaluate("e => getComputedStyle(e).fontSize") == "22px"
        for seconds in (0, 15, 50, 90, 130):
            page.evaluate("""seconds => {
                for (const a of document.querySelector('.rings').getAnimations({subtree:true}))
                    a.currentTime = 1000 * (1 + seconds)
            }""", seconds)
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            assert page.locator(".rings").evaluate("""rings => {
                const box = rings.getBoundingClientRect()
                const icon = rings.querySelector('.track:nth-child(4) span').getBoundingClientRect()
                const line = getComputedStyle(rings, '::after')
                const radius = box.width/2 - parseFloat(getComputedStyle(rings).borderWidth)
                    - parseFloat(line.left) - parseFloat(line.borderWidth)/2
                return Math.abs(Math.hypot(icon.x + icon.width/2 - box.x - box.width/2,
                    icon.y + icon.height/2 - box.y - box.height/2) - radius) < 1
            }""")
        page.goto("http://127.0.0.1:5187/")
        page.click(".access-toggle")
        page.click("text=Крупный текст")
        page.click("text=Без движения")
        page.keyboard.press("Escape")
        assert page.locator(".accessibility-controls").is_hidden()
        page.click("#minor")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.check("input[type=checkbox]")
        page.click("#accept")
        page.fill("textarea","Мне нравятся таблицы")
        page.press("textarea","Enter")
        page.wait_for_selector("text=С какими программами")
        assert posts[-1] == {"message":"Мне нравятся таблицы"}
        blocked = json.loads(json.dumps(example(200, "ready")))
        blocked["hypotheses"][0]["reason"] = "Из-за инвалидности вам доступны только простые задачи"
        page.route("**/chat", lambda r: r.fulfill(json=blocked))
        page.fill("textarea","Excel")
        page.press("textarea","Enter")
        page.wait_for_selector("text=Ответ скрыт")
        assert not page.locator("#map article").count()
        assert "Мне нравятся таблицы" in page.inner_text("#log")
        assert page.is_disabled("button[aria-label=Отправить]")
        for reason in ("blocked", "expired"):
            page.click("text=Начать новую беседу")
            assert not page.locator("#accept").is_enabled()
            page.check(".access input[type=checkbox]")
            page.click("#accept")
            assert field.input_value() == "Excel"
            assert not page.locator(".mic").count()
            if reason == "blocked":
                page.route("**/chat", lambda r: r.fulfill(json=example(200, "clarify")), times=1)
                with page.expect_request("**/chat") as first_request:
                    field.press("Enter")
                assert first_request.value.post_data_json == {"message":"Excel"}
                page.wait_for_function("document.querySelector('textarea').value === ''")
                page.route("**/chat", lambda r: r.fulfill(status=404,json=example(404,"session_not_found")), times=1)
                field.fill("Excel")
                field.press("Enter")
                page.wait_for_selector("text=Начать новую беседу")
        filter_results = page.evaluate("""async () => {
            const {healthReference,questionableAdvice} = await import('/privacy.ts')
            return [healthReference('Не вижу смысла в маркетинге'), questionableAdvice('Не вижу подходящей роли.'),
                    healthReference('Не слышу с рождения'), healthReference('Не вижу левым глазом'),questionableAdvice('Девушкам не стоит изучать SQL')]
        }""")
        assert filter_results == [False,False,True,True,True]
        page.click("#statistics")
        page.wait_for_selector("text=В режиме mock статистика отключена")
        assert not page.locator("input[type=password]").count()
        assert not metric_requests
        page.close()
        from review_smoke import check_budget, check_export
        check_budget(browser, root)
        check_export(browser, example(200, "ready"))
        from next_step_smoke import check_next_step
        check_next_step(browser, example(200, "ready"), example(200, "clarify"))
        from metrics_smoke import check_metrics
        check_metrics(browser, root, contract, example(200, "ready"))
        browser.close()
        print("OK")
finally:
    server.terminate()
    server.wait()
