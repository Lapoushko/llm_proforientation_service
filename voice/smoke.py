"""python voice/smoke.py [base_url] [synthetic.wav]"""
import io
import json
import sys
import urllib.error
import urllib.request
import wave
from pathlib import Path

base = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:18091"


def post(data, expected, mime="audio/wav", consent=True):
    headers = {"Content-Type": mime}
    if consent:
        headers["X-Voice-Consent"] = "adult-confirmed"
    req = urllib.request.Request(base + "/api/v1/voice/transcribe", data=data, headers=headers)
    try:
        result = urllib.request.urlopen(req, timeout=30)
    except urllib.error.HTTPError as exc:
        result = exc
    with result:
        assert result.status == expected, (expected, result.status)
        body = json.load(result)
        if expected == 200:
            assert body["text"].strip()
            print(body["text"])
        else:
            print(expected, body["error"]["code"])


def silence(rate=16000, seconds=1):
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setparams((1, 2, rate, 0, "NONE", ""))
        w.writeframes(bytes(rate * seconds * 2))
    return out.getvalue()


if __name__ == "__main__":
    post(b"", 403, consent=False)
    post(b"", 415, "audio/webm")
    post(b"broken", 400)
    post(silence(8000), 400)
    post(silence()[:-2], 400)
    post(silence(seconds=31), 413)
    post(silence(), 422)
    if len(sys.argv) > 2:
        post(Path(sys.argv[2]).read_bytes(), 200)
