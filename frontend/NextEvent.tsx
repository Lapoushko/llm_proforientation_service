import {useEffect,useRef,useState} from 'react'
import {base} from './api'

type Meeting = {id:string;title:string;start:string;end:string;location?:string}
type Schedule = {demo:boolean;event:Meeting|null}
const local = new Intl.DateTimeFormat('ru-RU',{
  day:'numeric',month:'long',year:'numeric',hour:'2-digit',minute:'2-digit'
})
const zoned = (date:string)=>typeof date==='string' && /(?:Z|[+-]\d\d:\d\d)$/i.test(date) && Number.isFinite(Date.parse(date))

function validate(data:Schedule) {
  const e = data.event
  if (typeof data.demo!=='boolean' || (e!==null && (
    typeof e.id!=='string' || !/^[a-zA-Z0-9_-]{1,120}$/.test(e.id) ||
    typeof e.title!=='string' || !e.title.trim() || !zoned(e.start) || !zoned(e.end) ||
    Date.parse(e.end)<=Date.parse(e.start) || (e.location!=null && typeof e.location!=='string')
  ))) throw Error()
  return data
}

export function NextEvent() {
  const [schedule,setSchedule] = useState<Schedule>()
  const [busy,setBusy] = useState(true)
  const [failed,setFailed] = useState(false)
  const [denied,setDenied] = useState(false)
  const [expired,setExpired] = useState(false)
  const [saved,setSaved] = useState(false)
  const active = useRef<AbortController|null>(null)

  async function request(event?:Meeting) {
    if (active.current) return
    const controller = new AbortController()
    active.current = controller
    const signal = AbortSignal.any([controller.signal,AbortSignal.timeout(15000)])
    setBusy(true)
    setFailed(false)
    setDenied(false)
    setSaved(false)
    try {
      const path = event ? encodeURIComponent(event.id)+'.ics' : 'next'
      const response = await fetch(new URL('/api/v1/events/'+path,base),{
        signal,redirect:'error',cache:'no-store',credentials:'same-origin',referrerPolicy:'no-referrer'
      })
      signal.throwIfAborted()
      if (event && response.status===404) {
        setExpired(true)
        setSchedule(undefined)
        active.current = null
        return request()
      }
      if (!response.ok) {
        setDenied(response.status===401 || response.status===403)
        throw Error()
      }
      if (!event) {
        const data = validate(await response.json())
        signal.throwIfAborted()
        setSchedule(data)
      } else {
        const mime = response.headers.get('Content-Type')?.split(';')[0].trim().toLowerCase()
        if (mime!=='text/calendar') throw Error()
        const blob = await response.blob()
        signal.throwIfAborted()
        if (!blob.size) throw Error()
        const a = document.createElement('a')
        const url = URL.createObjectURL(blob)
        a.href = url
        a.download = 'puls-event.ics'
        try {a.click()} finally {window.setTimeout(()=>URL.revokeObjectURL(url),1000)}
        setExpired(false)
        setSaved(true)
      }
    } catch {
      if (!controller.signal.aborted) setFailed(true)
    } finally {
      if (active.current===controller) {
        active.current = null
        setBusy(false)
      }
    }
  }

  useEffect(()=>{
    void request()
    return ()=>{
      active.current?.abort()
      active.current = null
    }
  },[])

  const event = schedule?.event
  return <aside className="next-event" aria-label="Ближайшее событие">
    <h4>Ближайшее событие</h4>
    <div role="status">
      {expired && <p>Предыдущая дата недоступна. Проверьте обновлённое расписание.</p>}
      {busy && <p>{event?'Скачиваем файл…':'Загружаем расписание…'}</p>}
      {failed && <p>{denied?'Нет доступа к календарю. Проверьте вход на сайт и повторите попытку.':event?'Не удалось скачать файл.':'Не удалось загрузить расписание.'}</p>}
      {saved && <p>Откройте файл в календаре и подтвердите добавление</p>}
      {event===null && <p>В каталоге пока нет предстоящих мероприятий</p>}
    </div>
    {schedule?.demo && <p className="sample-event">Пример</p>}
    {event && <>
      {!schedule.demo && <b>{event.title}</b>}
      <time dateTime={event.start}>{local.formatRange(new Date(event.start),new Date(event.end)).replace(/(\d{2}:\d{2})–/g,'$1–\u2060')}</time>
      {event.location && <p>{event.location}</p>}
      <button type="button" disabled={busy} onClick={()=>request(event)}>
        <svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="5" width="18" height="16" rx="3"/>
          <path d="M7 3v4m10-4v4M3 10h18m-9 3v5m-2.5-2.5h5"/></svg>
        {failed?'Повторить скачивание':'Добавить в календарь'}
      </button>
    </>}
    {failed && !event && <button type="button" onClick={()=>request()}>Повторить</button>}
  </aside>
}
