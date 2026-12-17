import base64
import subprocess
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile


def check_formats(browser, url):
    page = browser.new_page()
    page.set_default_timeout(30000)
    posts = []
    unavailable = "Сервис временно недоступен. Попробуйте ещё раз."
    def fail(route):
        posts.append(route.request.post_data_json["message"])
        route.fulfill(status=503, json={"error":{"code":"provider_unavailable","message":unavailable}})
    page.route("**/chat", fail)
    page.goto(url)
    page.click("#adult")

    def read(ext, data):
        before = len(posts)
        page.locator(".clip").click()
        page.locator("input[type=file]").set_input_files({
            "name": "cv."+ext, "mimeType": "application/octet-stream", "buffer": data})
        page.wait_for_selector("footer .primary:enabled")
        assert len(posts)==before and not page.input_value("form textarea")
        with page.expect_response("**/chat"):
            page.click("footer .primary")
        page.wait_for_selector("#status:has-text('Сообщение сохранено')")
        assert page.inner_text("#status") == unavailable + " Сообщение сохранено."
        page.wait_for_selector("footer .primary:enabled")
        assert page.inner_text(".file-card bdi") == "cv."+ext
        return posts[-1]

    def verify(ext, data):
        value = read(ext, data)
        assert "Excel" in value and "cv."+ext not in value, (ext, value[:80])
        if ext in ("jpg","png"):
            page.click(".file-open")
            page.wait_for_function("document.querySelector('.file-preview img')?.naturalWidth > 0")
            page.click(".file-preview button")
        elif ext != "pdf":
            with page.expect_download() as download:
                page.click(".file-open")
            assert download.value.path().read_bytes() == data
        page.click(".file-card .file-remove")

    for ext, files in [
        ("xlsx", {"xl/sharedStrings.xml": "<sst><si><t>Excel</t></si></sst>",
                  "xl/worksheets/sheet1.xml": '<sheet><row><c t="s"><v>0</v></c></row></sheet>'}),
        ("pptx", {"ppt/slides/slide1.xml": '<a:p xmlns:a="urn:a"><a:r><a:t>Excel</a:t></a:r></a:p>'})
    ]:
        buf = BytesIO()
        with ZipFile(buf, "w") as archive:
            for name, xml in files.items():
                archive.writestr(name, xml)
        verify(ext, buf.getvalue())
    verify("csv", b"Skill,Excel")
    doc = subprocess.check_output(["node", "-e", """
        const c=require('cfb'), f=c.utils.cfb_new(), w=Buffer.alloc(1024), t=Buffer.alloc(32)
        w.writeUInt16LE(0xa5ec);w.writeUInt32LE(5,76);w.write('Excel',512,'utf16le')
        t[0]=2;t.writeUInt32LE(16,1);t.writeUInt32LE(5,9);t.writeUInt32LE(512,15)
        c.utils.cfb_add(f,'WordDocument',w);c.utils.cfb_add(f,'0Table',t)
        process.stdout.write(c.write(f,{type:'buffer'}))
    """], cwd=Path(__file__).parent)
    verify("doc", doc)
    source = browser.new_page(viewport={"width":900,"height":220})
    source.set_content('<p style="font:50px Arial">Навыки Excel Python</p>')
    image = source.screenshot()
    verify("png", image)
    verify("jpg", source.screenshot(type="jpeg"))
    source.set_content('<img src="data:image/png;base64,'+base64.b64encode(image).decode()+'">')
    verify("pdf", source.pdf())
    source.close()
    original = read("txt", b"Project Excel\n"*500)
    assert len(original)<=4000 and "Excel" in original
    with page.expect_response("**/chat"):
        page.click("footer .primary")
    assert posts[-1]==original
    page.click(".file-card .file-remove")
    files = [dict(name=f"{i}.txt", mimeType="text/plain", buffer=(f"Skill{i} "*400).encode()) for i in range(6)]
    picker = page.locator("input[type=file]")
    picker.set_input_files(files[:2])
    for selector, batch in [("#log", [2,3]), ("form textarea", [4])]:
        transfer = page.evaluate_handle("""ids => {
            const dt = new DataTransfer()
            for (const id of ids) dt.items.add(new File([('Skill'+id+' ').repeat(400)],id+'.txt'))
            return dt
        }""", batch)
        target = page.locator(selector)
        target.dispatch_event("dragover", {"dataTransfer":transfer})
        page.wait_for_selector(".drop-hint")
        target.dispatch_event("drop", {"dataTransfer":transfer})
        page.wait_for_selector(".drop-hint", state="detached")
    assert page.locator(".file-card .file-remove").count()==5
    for width in (1280,390):
        page.set_viewport_size({"width":width,"height":850})
        assert page.locator(".file-card .file-remove").evaluate_all(
            "buttons=>buttons.every(b=>b.offsetWidth===44 && b.offsetHeight===44)")
    picker.set_input_files(files[5])
    assert page.get_by_text("Можно прикрепить до 5 файлов.").is_visible()
    page.locator(".file-card .file-remove").nth(2).click()
    with page.expect_response("**/chat"):
        page.click("footer .primary")
    assert len(posts[-1])<=4000 and "Skill2" not in posts[-1]
    assert all(f"Skill{i}" in posts[-1] for i in (0,1,3,4))
    page.close()


if __name__ == "__main__":
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge")
        check_formats(browser, "http://127.0.0.1:5188/")
        print("OK")
