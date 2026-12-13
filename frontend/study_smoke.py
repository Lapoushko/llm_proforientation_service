"""Run with Playwright, passing the backend interpreter. Uses only disposable databases."""
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import time

from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1]
url = "http://127.0.0.1:8027"
server = """
import uvicorn
from backend.smoke_test import create_app, Model, demo
from fastapi.staticfiles import StaticFiles
app = create_app(model=Model(),catalog=demo)
app.mount('/',StaticFiles(directory='frontend/dist',html=True))
uvicorn.run(app,host='127.0.0.1',port=8027,log_level='warning')
"""


def verify(p):
    p.set_default_timeout(5000)
    errors = []
    p.on("pageerror", lambda err: errors.append(str(err)))
    posts = []
    def chat(route):
        posts.append(route.request.post_data_json)
        if len(posts)==1:
            route.abort()
        else:
            assert route.request.url == url+"/api/v1/chat"
            route.continue_()
    p.route("**/api/v1/chat", chat)
    for i in range(4):
        p.goto(url)
        if not i:
            p.click(".student-guide summary")
            with p.expect_download() as guide:
                p.click(".student-guide a")
            assert guide.value.path().read_bytes().startswith(b"%PDF")
        p.click("#adult")
        assert p.is_visible(".student-guide summary")
        p.set_viewport_size(dict(width=390 if i%2 else 1360, height=900))
        buttons=p.locator(".starters button")
        assert buttons.count()==4
        assert buttons.first.bounding_box()["y"] >= p.locator(".chat form").evaluate("e=>e.getBoundingClientRect().bottom")
        assert (buttons.nth(0).bounding_box()["y"]==buttons.nth(1).bounding_box()["y"]) == (i%2==0)
        if not i:
            p.fill("textarea","Черновик")
            assert buttons.first.is_disabled() and not posts and p.input_value("textarea")=="Черновик"
            p.fill("textarea","")
            buttons.first.click()
            p.wait_for_selector(".starters button:enabled")
            assert len(posts)==1
        before=len(posts)
        buttons.nth(i).evaluate("e=>{e.click();e.click()}")
        p.wait_for_selector("#log .mine")
        assert len(posts)==before+1 and posts[-1]["starter"]==i+1 and not buttons.count()
        assert p.inner_text("#log .mine")==posts[-1]["message"]
        if not i:
            p.click("#statistics")
            p.click("#statistics")
            assert p.is_visible("#log .mine") and not buttons.count()
    p.goto(url)
    p.click("#adult")
    p.fill("textarea","Мне нравится писать программы на Python")
    p.press("textarea","Enter")
    p.wait_for_selector("#log .mine")
    assert posts[-1]=={"message":"Мне нравится писать программы на Python"}
    assert "SQL" in p.inner_text("#log")
    p.set_viewport_size(dict(width=1360,height=900))
    p.goto(url+"/admin/analytics")
    p.fill("input[type=password]","fixture")
    p.press("input[type=password]","Enter")
    p.wait_for_selector("#starts h2")
    assert "80 %" in p.inner_text("#starts")
    p.click("#tabs a")
    p.wait_for_selector("#setup button:enabled")
    for key,value in dict(day="2026-12-01",name="Fixture",version="v1",url="https://example.org").items():
        p.fill("#setup [name="+key+"]",value)
    p.select_option("[name=size]","3")
    p.click("#setup button")
    p.wait_for_selector(".attempt")
    assert p.locator(".attempt").count()==6
    def saved():
        p.locator("#notice").get_by_text("Сохранено в протоколе").wait_for()
    for i,seconds in enumerate([300,180,300,180,0,15]):
        p.locator("#people button").nth(i//2).click()
        item=p.locator(".attempt").nth(i)
        item.locator("input[type=number]").fill(str(seconds))
        for j in range(3):
            item.locator("input[type=checkbox]").nth(j).check()
    saved()
    p.locator("#reports summary").first.click()
    rows=p.locator("#rows tr")
    assert rows.nth(0).locator("td").all_text_contents()[-2:]==["120","40%"]
    assert rows.nth(1).locator("td").all_text_contents()[-2:]==["-120","-66,67%"]
    assert rows.nth(2).locator("td").all_text_contents()[-2:]==["-15","—"]
    assert p.locator("#results strong").last.inner_text()=="-15 с"
    p.locator(".attempt").last.locator("input").last.check()
    assert p.locator("#results strong").last.inner_text()=="0 с"
    p.click("#protocol > summary")
    p.locator(".idea summary").first.click()
    p.locator(".idea select").first.select_option("confirmed")
    assert p.locator(".idea select").first.input_value()=="draft"
    p.locator("#notes textarea").first.fill("Тестовая запись")
    for field in p.locator(".idea").first.locator("textarea").all():
        field.fill("Только для теста")
    p.locator(".idea select").first.select_option("confirmed")
    saved()
    p.reload()
    p.wait_for_selector(".attempt")
    assert p.locator("#notes textarea").first.input_value()=="Тестовая запись"
    assert p.locator(".idea select").first.input_value()=="confirmed"
    assert p.locator(".state").last.text_content()=="Технический сбой"
    with p.expect_download() as file:
        p.click("#csv")
    data=file.value.path().read_text(encoding="utf-8-sig")
    assert ";120;40" in data and ";-120;-66,67" in data
    with p.expect_download() as file:
        p.click("a[download]")
    assert file.value.path().read_bytes().startswith(b"%PDF")
    p.evaluate("window.print=()=>dispatchEvent(new Event('beforeprint'))")
    p.click("#print")
    assert "Тестовая запись" in p.text_content("#paper")
    assert p.pdf(format="A4").startswith(b"%PDF")
    p.set_viewport_size(dict(width=390,height=850))
    assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")
    p.on("dialog",lambda d:d.accept())
    timer=p.locator(".timer button").first
    timer.click()
    saved()
    p.reload()
    timer.wait_for()
    assert timer.inner_text()=="Завершить"
    timer.click()
    saved()
    assert p.locator(".state").first.inner_text()=="Не завершено"
    assert not errors, errors
    print("Browser OK")


with tempfile.TemporaryDirectory() as folder, sync_playwright() as pw:
    env=dict(os.environ,CAREER_ADMIN_PASSWORD="fixture",CAREER_ADMIN_SECURE="0",
             CAREER_ANALYTICS_DB=folder+"/test.db",CAREER_METRICS_DB=folder+"/hourly.db")
    proc=subprocess.Popen([sys.argv[1],"-c",server],cwd=root,env=env,stdout=subprocess.DEVNULL)
    try:
        browser=pw.chromium.launch(channel=os.getenv("BROWSER_CHANNEL","msedge") or None)
        page=browser.new_page()
        for _ in range(80):
            if proc.poll() is not None:
                raise RuntimeError("server unavailable")
            try:
                page.request.get(url)
                break
            except Exception:
                time.sleep(.1)
        verify(page)
        browser.close()
    finally:
        proc.terminate()
        proc.wait()
