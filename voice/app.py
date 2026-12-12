"""One utterance per request. Audio and transcripts never go to disk."""
import asyncio
import io
import json
import struct
import wave
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

RATE = 16000
MAX_FRAMES = RATE * 30
MAX_BYTES = MAX_FRAMES * 2 + 4096


def pcm(data):
    with wave.open(io.BytesIO(data), "rb") as audio:
        if (audio.getnchannels(), audio.getsampwidth(), audio.getframerate()) != (1, 2, RATE):
            raise ValueError
        n = audio.getnframes()
        if n > MAX_FRAMES:
            raise OverflowError
        raw = audio.readframes(n)
        if not n or len(raw) != n * 2:
            raise ValueError
        return raw


def transcribe(model, raw):
    from vosk import KaldiRecognizer
    decoder = KaldiRecognizer(model, RATE)
    parts = []
    for pos in range(0, len(raw), 8000):
        if decoder.AcceptWaveform(raw[pos:pos + 8000]):
            parts.append(json.loads(decoder.Result())["text"])
    parts.append(json.loads(decoder.FinalResult())["text"])
    return " ".join(" ".join(parts).split())


@asynccontextmanager
async def startup(app):
    from vosk import Model, SetLogLevel
    SetLogLevel(-1)
    app.state.model = Model("/model")
    yield


app = FastAPI(lifespan=startup, docs_url=None, redoc_url=None, openapi_url=None)
lock = asyncio.Lock()


def error(status, code, message):
    return JSONResponse({"error": {"code": code, "message": message}}, status_code=status)


@app.get("/ready")
async def ready():
    return {"ready": True}


@app.post("/api/v1/voice/transcribe")
async def recognize(request: Request):
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "audio/wav":
        return error(415, "unsupported_audio", "Ожидается audio/wav.")
    if request.headers.get("x-voice-consent") != "adult-confirmed":
        return error(403, "consent_required", "Нужно подтверждение совершеннолетия и согласие на обработку записи.")
    data = bytearray()
    try:
        async with asyncio.timeout(12):
            async for chunk in request.stream():
                if len(data) + len(chunk) > MAX_BYTES:
                    raise OverflowError
                data.extend(chunk)
        raw = pcm(data)
    except TimeoutError:
        return error(408, "timeout", "Повторите загрузку.")
    except OverflowError:
        return error(413, "too_long", "Запишите до 30 секунд.")
    except (ValueError, wave.Error, EOFError, struct.error):
        return error(400, "invalid_audio", "Нужен корректный WAV PCM16, моно, 16000 Гц.")
    if lock.locked():
        return error(503, "busy", "Распознавание занято. Повторите через несколько секунд.")
    async with lock:
        try:
            text = await asyncio.to_thread(transcribe, app.state.model, raw)
        except Exception:
            return error(503, "unavailable", "Распознавание временно недоступно.")
    if not text:
        return error(422, "no_speech", "Не удалось разобрать речь. Попробуйте ещё раз.")
    return JSONResponse({"text": text}, headers={"Cache-Control": "no-store"})
