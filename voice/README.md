# Серверная диктовка для фронтенда

Основной способ остаётся в frontend/voice.ts. При отсутствии Web Speech API или сетевой ошибке предложите отдельную кнопку «Продиктовать через сервер». При запрете микрофона покажите инструкцию по разрешениям. Для несовершеннолетних отключите оба режима.

До записи спросите согласие взрослого пользователя. Пример текста

> Записать до 30 секунд и отправить звук по защищённому соединению на сервер проекта для распознавания? Сервис не сохраняет запись. Вы сможете исправить текст до отправки в чат.

Заголовок подтверждает выбор в UI, возраст сервер не проверяет. При отмене остановите все tracks, сбросьте буфер, отмените fetch и игнорируйте устаревшие ответы. Не отправляйте запись автоматически при сбое браузерной диктовки.

## Контракт

[OpenAPI](openapi.json) отдельного сервиса. В демо используйте тот же origin, что у чата. Локально проксируйте путь через Vite на http://127.0.0.1:18091.

POST /api/v1/voice/transcribe принимает WAV PCM16 little-endian, один канал, 16000 Гц, до 30 секунд и 964096 байт. Тело бинарное, без FormData или base64. WebM, MP4 и Opus требуют декодирования. Пример для завершённой записи MediaRecorder после согласия

```ts
async function dictate(recording: Blob, signal: AbortSignal): Promise<string> {
  const ctx = new OfflineAudioContext(1, 1, 16000)
  const audio = await ctx.decodeAudioData(await recording.arrayBuffer())
  if (!audio.length || audio.length > 480000) throw Error('Запишите до 30 секунд')
  const size = audio.length * 2
  const wav = new DataView(new ArrayBuffer(44 + size))
  const tag = (i: number, s: string) =>
    [...s].forEach((c, j) => wav.setUint8(i + j, c.charCodeAt(0)))
  tag(0,'RIFF')
  wav.setUint32(4,36+size,true)
  tag(8,'WAVEfmt ')
  wav.setUint32(16,16,true)
  wav.setUint16(20,1,true)
  wav.setUint16(22,1,true)
  wav.setUint32(24,16000,true)
  wav.setUint32(28,32000,true)
  wav.setUint16(32,2,true)
  wav.setUint16(34,16,true)
  tag(36,'data')
  wav.setUint32(40,size,true)
  const channels = Array.from({length: audio.numberOfChannels}, (_, i) => audio.getChannelData(i))
  for (let i=0; i<audio.length; i++) {
    const sample = channels.reduce((sum,c) => sum+c[i],0)/channels.length
    wav.setInt16(44+i*2, Math.max(-1,Math.min(1,sample))*32767,true)
  }
  const r = await fetch('/api/v1/voice/transcribe', {
    method:'POST', signal, body:wav.buffer,
    headers:{'Content-Type':'audio/wav','X-Voice-Consent':'adult-confirmed'}
  })
  const data = await r.json().catch(() => null)
  if (!r.ok || !data?.text) throw Error(data?.error?.message ?? 'Введите текст вручную')
  return data.text
}
```

Добавьте text к текущему черновику с ограничением 4000 символов. Сохраните черновик при ошибке. Только после нажатия «Отправить» вызывайте обычный POST /api/v1/chat. Запись не попадает в GigaChat. Распознавание и отправка текста расходуют по одному запросу из общего лимита IP (10 за минуту, 100 за 24 часа). При 429 учитывайте Retry-After. При 422 предложите повторить диктовку, при 503 оставьте ручной ввод. Прокси может вернуть ошибку без JSON.

## Локальная проверка

Из корня проекта в Linux, модель храните вне Git.

```sh
curl -fLo /tmp/ru.zip https://alphacephei.com/vosk/models/vosk-model-small-ru-0.22.zip
echo '961d5ff98a17f4aa6de69864d0aa71fa5bac682301d2b5d17a3f24c5c99a46d4  /tmp/ru.zip' | sha256sum -c - &&
python3 -m zipfile -e /tmp/ru.zip /tmp/voice-model
docker build -t puls-voice:ru voice
docker run -d --name voice-local --read-only --memory 512m --cap-drop ALL -p 127.0.0.1:18091:8091 -v /tmp/voice-model/vosk-model-small-ru-0.22:/model:ro puls-voice:ru
# После готовности GET /ready
python3 voice/smoke.py http://127.0.0.1:18091 /path/to/synthetic.wav
```

Без последнего аргумента проверяются только ошибки. В демо отдельный контейнер puls-voice работает в сети puls-server_default без опубликованных портов. Caddy направляет точный путь на puls-voice:8091 после проверки квоты, перед общим правилом /api/v1/*. Обновление самого контейнера пока ручное.
