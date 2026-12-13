import {base} from './api'

const rate = 16000
const path = '/api/v1/voice/transcribe'

async function wav(blob:Blob) {
  const decoder = new OfflineAudioContext(1,1,rate)
  const audio = await decoder.decodeAudioData(await blob.arrayBuffer())
  // Containers may include padding, and background tabs can delay the stop timer.
  const length = Math.min(audio.length,30*rate)
  if (!length) throw Error()
  const data = new DataView(new ArrayBuffer(44 + 2*length))
  function tag(offset:number, value:string) {
    Array.from(value).forEach((c,i)=>data.setUint8(offset+i,c.charCodeAt(0)))
  }
  tag(0,'RIFF')
  data.setUint32(4,36+2*length,true)
  tag(8,'WAVEfmt ')
  data.setUint32(16,16,true)
  data.setUint16(20,1,true)
  data.setUint16(22,1,true)
  data.setUint32(24,rate,true)
  data.setUint32(28,rate*2,true)
  data.setUint16(32,2,true)
  data.setUint16(34,16,true)
  tag(36,'data')
  data.setUint32(40,2*length,true)
  const channels = Array.from({length:audio.numberOfChannels},(_,i)=>audio.getChannelData(i))
  for (let i=0;i<length;i++) {
    const sample = channels.reduce((sum,c)=>sum+c[i],0)/channels.length
    data.setInt16(44+2*i,Math.max(-32768,Math.min(32767,Math.round(sample*32768))),true)
  }
  return data.buffer
}

export const permission = 'Разрешите доступ к микрофону в браузере. Откройте настройки сайта рядом с адресом страницы.'
const errors:Record<number,string> = {
  400:'Не удалось прочитать запись. Запишите ещё раз.',
  403:'Согласие не подтверждено. Начните диктовку заново.',
  408:'Время ожидания истекло. Попробуйте ещё раз.',
  413:'Слишком длинная запись. Продиктуйте более короткую фразу.',
  415:'Формат записи не поддерживается. Введите текст вручную.',
  422:'Речь не распознана. Попробуйте продиктовать ещё раз.',
  503:'Сервис диктовки сейчас недоступен. Введите текст вручную.'
}

export async function transcribe(blob:Blob, signal:AbortSignal, limit:(until:number)=>void) {
  const body = await wav(blob).catch(()=>null)
  signal.throwIfAborted()
  if (!body) return {error:errors[400]}
  const response = await fetch(new URL(path,import.meta.env.DEV ? location.origin : base), {
    method:'POST', body, signal, redirect:'error', cache:'no-store',
    headers:{'Content-Type':'audio/wav','X-Voice-Consent':'adult-confirmed'}
  })
  signal.throwIfAborted()
  if (response.status === 429) {
    const retry = response.headers.get('Retry-After') || '60'
    const until = /^\d+$/.test(retry) ? Date.now()+Number(retry)*1000 : Date.parse(retry)
    limit(Number.isFinite(until) ? until : Date.now()+60000)
    return {error:'Достигнут лимит запросов.'}
  }
  if (!response.ok) return {error:errors[response.status] || errors[503]}
  const data = await response.json().catch(()=>null)
  return typeof data?.text === 'string' && data.text.trim() ? {text:String(data.text).trim()} : {error:errors[422]}
}
