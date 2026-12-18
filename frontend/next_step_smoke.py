from copy import deepcopy
from datetime import datetime, timedelta, timezone


def check_next_step(browser, ready, clarify):
    page = browser.new_page(timezone_id="Asia/Yekaterinburg", viewport={"width": 1440, "height": 960})
    page.set_default_timeout(6000)
    answer = deepcopy(ready)
    answer.pop("checklist", None)
    posts, downloads, schedule = [], [], []

    def chat(route):
        posts.append(route.request.post_data_json)
        route.fulfill(json=answer)

    def send():
        page.fill("textarea", "Анализ данных")
        page.press("textarea", "Enter")
        page.wait_for_function("!document.querySelector('textarea').disabled")
        page.wait_for_selector(".openPlan", state="attached")

    page.route("**/api/v1/chat", chat)
    page.on("request", lambda r: downloads.append(r) if r.url.endswith(".ics") else None)
    page.goto("http://127.0.0.1:5187/")
    page.evaluate("document.cookie='calendar_test=ok;path=/api/v1/events'")
    page.route("**/api/v1/events/*", lambda route: route.continue_()
               if "calendar_test=ok" in (route.request.header_value("cookie") or "")
               else route.fulfill(status=401))
    page.click("#adult")
    send()
    field = page.locator("textarea")
    field.fill("Мой черновик")
    tasks = page.locator(".planMaterials>div")
    marks = tasks.locator("label:first-child input")
    def enter(role=0, orbit=0):
        page.click("#tab-0")
        page.locator(".openPlan").nth(role).click()
        assert page.inner_text(".home h3")==page.locator(".role-copy strong").nth(role).text_content()
        assert not page.locator(".planPage select,.next-step").count()
        page.locator(".planet").nth(orbit).click()
    def leave():
        page.get_by_text("← К обзору плана",exact=True).click()
        page.get_by_text("← К карте развития",exact=True).click()
        page.wait_for_selector(".openPlan")
    def checked(index=0):
        enter()
        result=marks.nth(index).is_checked()
        leave()
        return result
    for role,orbit,item in [(0,0,"item-1"),(1,0,"item-2")]:
        enter(role,orbit)
        assert tasks.count()==1 and not marks.first.is_checked()
        with page.expect_request("**/catalog/"+item):
            tasks.first.locator("button").click()
        page.wait_for_selector("dialog .description")
        page.keyboard.press("Escape")
        marks.first.check()
        leave()
    page.click(".expand")
    assert not field.is_visible()
    page.keyboard.press("Escape")
    page.click(".close-panel")
    assert not page.locator("#trajectory").is_visible()
    page.click(".jump")
    assert field.input_value()=="Мой черновик" and checked()
    page.click(".download")
    page.locator(".export-choice input").first.uncheck()
    with page.expect_download():
        page.click(".formats button:has-text('CSV')")
    assert checked()
    assert page.inner_text(".sample-event") == "Пример"
    assert not page.locator(".next-event b").count()
    page.locator("#tab-0").press("ArrowRight")
    assert page.locator("#tab-1").get_attribute("aria-selected")=="true"
    add = page.locator(".next-event button")
    with page.expect_download() as file:
        add.press("Enter")
    assert file.value.suggested_filename == "puls-event.ics"
    raw = file.value.path().read_text("utf8")
    assert "BEGIN:VEVENT" in raw and "END:VEVENT" in raw and "SUMMARY:Разбор карьерной карты" in raw
    utc = next(line[8:] for line in raw.splitlines() if line.startswith("DTSTART:"))
    local = datetime.strptime(utc, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc).astimezone(timezone(timedelta(hours=5)))
    shown = page.inner_text(".next-event time")
    assert local.strftime("%H:%M") in shown and "GMT" not in shown, shown
    assert len(posts) == len(downloads) == 1
    assert downloads[0].method == "GET" and not downloads[0].post_data
    assert downloads[0].url.endswith("/events/training-day.ics")
    page.wait_for_selector("text=Откройте файл в календаре и подтвердите добавление")
    answer = clarify
    send()
    assert checked()
    page.click("#tab-1")
    page.set_viewport_size({"width": 375, "height": 820})
    assert page.locator(".next-event").is_visible() and not tasks.last.is_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.set_viewport_size({"width": 1280, "height": 900})

    event = dict(id="old", title="Первая дата", start="2030-01-20T13:00:00Z", end="2030-01-20T13:45:00Z")
    def upcoming(route):
        schedule.append(route.request.url)
        if len(schedule) == 1:
            return route.fulfill(status=503)
        route.fulfill(json={"demo":False, "event":event})
    page.route("**/events/next", upcoming)
    page.route("**/events/old.ics", lambda r:r.fulfill(status=404))
    answer = deepcopy(ready)
    roles = answer["hypotheses"]
    for i, role in enumerate(roles):
        step = deepcopy(role["steps"][0])
        item_id = "extra-"+str(i)
        step["item"].update(id=item_id, title="Дополнение "+str(i), url="/catalog/"+item_id)
        role["steps"].append(step)
    answer["checklist"] = [dict(action="step", role_id=h["role"]["id"], item_id=s["item"]["id"],
                                title=s["item"]["title"]) for h in roles for s in h["steps"]][:3]
    send()
    page.click("#tab-1")
    page.wait_for_selector("text=Не удалось загрузить расписание")
    page.click("#tab-0")
    for role,h in enumerate(roles):
        enter(role)
        assert tasks.count()==len(h["steps"]) and not marks.first.is_checked()
        for i,step in enumerate(h["steps"]):
            item=step["item"]
            assert item["title"] in tasks.nth(i).inner_text()
            with page.expect_request("**/catalog/"+item["id"]):
                tasks.nth(i).locator("button").click()
            page.keyboard.press("Escape")
        marks.last.check()
        leave()
    page.click("#tab-1")
    add.click()
    page.wait_for_selector("text=Первая дата")
    event = dict(event,id="new",title="Новая дата")
    add.click()
    page.wait_for_selector("text=Предыдущая дата недоступна")
    page.wait_for_selector("text=Новая дата")
    assert len(downloads)==2 and len(schedule)==3 and checked(-1)
    page.click("#tab-1")
    page.route("**/events/new.ics",lambda r:r.fulfill(status=200,content_type="text/html",body="unavailable"))
    add.click()
    page.wait_for_selector("text=Не удалось скачать файл")
    assert checked(-1)
    page.click("#tab-1")
    event = None
    answer["checklist"][0]["role_id"] = "missing"
    send()
    page.click("#tab-1")
    page.wait_for_selector("text=В каталоге пока нет предстоящих мероприятий")
    assert not add.count() and not checked(-1)
    page.click("#tab-1")
    # Cancel an in-flight download when a new map replaces the old one.
    event = dict(id="pending", title="Встреча", start="2030-01-21T13:00:00Z", end="2030-01-21T13:45:00Z")
    answer.pop("checklist")
    send()
    page.click("#tab-1")
    page.wait_for_selector(".next-event button")
    enter()
    assert tasks.count()==2 and "Дополнение 0" in tasks.nth(1).inner_text()
    leave()
    page.click("#tab-1")
    pending = []
    page.route("**/events/pending.ics", lambda r:pending.append(r))
    with page.expect_request("**/events/pending.ics"):
        add.evaluate("button=>{button.click();button.click()}")
    assert add.is_disabled()
    event = None
    with page.expect_event("requestfailed", predicate=lambda r:r.url.endswith("pending.ics")):
        send()
    page.click("#tab-1")
    page.wait_for_selector("text=В каталоге пока нет предстоящих мероприятий")
    assert len(pending) == 1
    page.close()
