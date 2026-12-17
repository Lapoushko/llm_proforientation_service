import hashlib
import smtplib
from unittest.mock import patch

from backend import map_email
from backend.smoke_test import Model, TestClient, create_app, demo, proposal


def test_map_delivery(monkeypatch):
    sender = "puls@example.org"
    monkeypatch.setenv("PULS_POSTBOX_FROM", sender)
    monkeypatch.delenv("PULS_POSTBOX_API_KEY", raising=False)
    monkeypatch.delenv("PULS_POSTBOX_KEY_ID", raising=False)
    model = Model()
    model.decision = dict(status="ready", message="", hypotheses=[
        proposal("role-1", "item-1"), proposal("role-2", "item-2")])
    endpoint = "/api/v1/map/email"
    with TestClient(create_app(model=model, catalog=demo)) as client:
        result = client.post("/api/v1/chat", json={"message":"Дай карту SQL VBA"}).json()
        text = map_email.letter(result["hypotheses"])
        payload = dict(session_id=result["session_id"], recipient="student+test@example.org",
                       digest=hashlib.sha256(text.encode()).hexdigest())

        def send(**changes):
            return client.post(endpoint, json={**payload, **changes})

        assert send(recipient="a@b.ru\r\nBcc: other@example.org").status_code == 400
        assert send(body="arbitrary").status_code == 400
        assert send(session_id="missing").status_code == 404
        assert send(digest="0"*64).status_code == 409
        assert send().status_code == 503
        monkeypatch.setenv("PULS_POSTBOX_API_KEY", "test-only")
        assert send().status_code == 503
        monkeypatch.setenv("PULS_POSTBOX_KEY_ID", "test-id")
        with patch.object(smtplib, "SMTP_SSL") as smtp:
            conn = smtp.return_value.__enter__.return_value
            assert send().json() == {"accepted": True}
            assert smtp.call_args.args == ("postbox.cloud.yandex.net", 465)
            assert smtp.call_args.kwargs["context"].check_hostname
            conn.login.assert_called_once_with("test-id", "test-only")
            message = conn.send_message.call_args.args[0]
            assert message["From"].addresses[0].addr_spec == sender
            assert message["To"] == payload["recipient"]
            assert message.get_content().splitlines() == text.splitlines()
            assert "Дай карту" not in text and "SQL" in text
            assert send().status_code == 429
            assert send(recipient="other@example.org").status_code == 429
            conn.send_message.assert_called_once()

    with TestClient(create_app(model=model, catalog=demo)) as client:
        payload["session_id"] = client.post("/api/v1/chat", json={"message":"Дай карту SQL VBA"}).json()["session_id"]
        with patch.object(smtplib, "SMTP_SSL", side_effect=smtplib.SMTPException("private")):
            response = send()
            assert response.status_code == 503 and "private" not in response.text
