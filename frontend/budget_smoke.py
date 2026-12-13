"""Isolated browser check for the budget form. Never writes to a running instance."""

import os
import secrets
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path

import uvicorn
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main():
    with tempfile.TemporaryDirectory() as folder, socket.socket() as sock:
        password = secrets.token_urlsafe(24)
        os.environ.update(
            CAREER_ADMIN_PASSWORD=password,
            CAREER_ADMIN_SECURE="0",
            CAREER_METRICS_DB=":memory:",
            CAREER_ANALYTICS_DB=str(Path(folder) / "test.db"),
        )
        from backend.analytics import Snapshot
        from backend.main import create_app
        from backend.smoke_test import Model

        app = create_app(model=Model())
        sock.bind(("127.0.0.1", 0))
        url = f"http://127.0.0.1:{sock.getsockname()[1]}/admin/analytics"
        server = uvicorn.Server(
            uvicorn.Config(app, access_log=False, log_level="warning")
        )
        worker = threading.Thread(
            target=server.run, kwargs={"sockets": [sock]}, daemon=True
        )
        worker.start()
        try:
            for _ in range(100):
                if server.started:
                    break
                time.sleep(0.05)
            assert server.started
            db = app.state.ledger
            turn = db.begin(Snapshot())
            ticket, _ = db.reserve(turn, "Test-A", "guide", "decision", [], 520)
            db.finish(
                ticket,
                {"prompt_tokens": 35, "completion_tokens": 12, "total_tokens": 47},
                200,
            )
            with sync_playwright() as pw:
                browser = pw.chromium.launch(
                    channel=os.getenv("BROWSER_CHANNEL", "msedge") or None
                )
                page = browser.new_page()
                page.set_default_timeout(5000)
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.goto(url)
                page.fill("input[type=password]", password)
                page.click("form button")
                page.click("[data-page=economy]")
                page.click("[data-grain=day]")
                assert "47" in page.locator("#timeline").inner_text()
                page.click("[data-grain=hour]")
                page.click("[data-page=manage]")
                page.wait_for_selector("#submitBudget:enabled")
                page.fill("#cap", "5000")
                page.fill("#reserve", "900")
                page.click("#addRate")
                for el, value in zip(
                    page.locator(".price input").all(), ["Test-A", "0,25", "0.50"]
                ):
                    el.fill(value)
                page.click("#submitBudget")
                page.wait_for_selector("#version:text('Версия 1')")
                page.reload()
                page.click("[data-page=manage]")
                page.wait_for_selector("#submitBudget:enabled")
                assert page.input_value("#cap") == "5000"
                assert page.input_value("#reserve") == "900"
                assert "Test-A" in page.locator("#versions").text_content()
                page.fill("#t0", "75")
                page.click("#submitBudget")
                page.wait_for_selector("#notice:not(:empty)")
                assert db.config()["version"] == 1
                for width in (390, 1280):
                    page.set_viewport_size({"width": width, "height": 880})
                    for name in ("manage", "economy", "overview"):
                        page.click("[data-page=" + name + "]")
                        assert page.evaluate(
                            "document.body.scrollWidth <= innerWidth"
                        ), (name, width)
                assert not errors, errors
                browser.close()
        finally:
            server.should_exit = True
            worker.join(timeout=5)
    print("Budget dashboard smoke passed")


if __name__ == "__main__":
    main()
