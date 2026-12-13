import {useEffect,useRef,useState} from 'react'
import {base,mock} from './api'
import {percent, numberText} from './TeamReport'
import './metrics.css'

type Summary = {
  hours:number; start:string; sessions:number; converted:number; conversion:number|null
  messages:number; maps:number; roles:number; steps:number
}
type Result = {summary:Summary; time:string}
const periods = [1,24,168,720]
function metricsEndpoint() {
  try {return new URL('/api/v1/metrics',base)} catch {return null}
}
const endpoint = metricsEndpoint()
export function Metrics({close}:{close:()=>void}) {
  const [hours,period] = useState(24)
  const [revision,reload] = useState(0)
  const [result,display] = useState<Result>()
  const [problem,error] = useState('')
  const [busy,loading] = useState(false)
  const title = useRef<HTMLHeadingElement>(null)
  const request = useRef<AbortController|null>(null)
  useEffect(()=>{
    title.current?.focus()
    const escape = (e:KeyboardEvent)=>{if (e.key==='Escape') close()}
    window.addEventListener('keydown',escape)
    window.addEventListener('pagehide',close)
    return ()=>{
      window.removeEventListener('keydown',escape)
      window.removeEventListener('pagehide',close)
    }
  },[close])
  useEffect(()=>{
    if (mock) return
    let interval:number|undefined
    async function read() {
      if (document.hidden) return
      request.current?.abort()
      const controller = new AbortController()
      request.current = controller
      const {signal} = controller
      loading(true)
      error('')
      const timeout = window.setTimeout(()=>{
        controller.abort()
        loading(false)
        error('Сервер не ответил за 15 секунд.')
      },15000)
      signal.addEventListener('abort',()=>clearTimeout(timeout),{once:true})
      try {
        if (!endpoint) throw Error()
        const url = new URL(endpoint)
        url.searchParams.set('hours',String(hours))
        const response = await fetch(url,{method:'GET',signal,cache:'no-store',redirect:'error',
          credentials:'omit',referrerPolicy:'no-referrer'})
        if (signal.aborted) return
        if (!response.ok) throw Error()
        const data = await response.json()
        if (signal.aborted) return
        const {start,sessions,converted,conversion,messages,maps,roles,steps} = data
        if (data.hours!==hours || !Number.isFinite(Date.parse(start)) ||
          ![sessions,converted,messages,maps,roles,steps].every(n=>Number.isInteger(n) && n>=0) ||
          !(conversion===null || Number.isFinite(conversion))) throw Error()
        display({summary:{start,hours,sessions,converted,conversion,messages,maps,roles,steps},
          time:new Date().toLocaleString('ru-RU')})
      } catch {
        if (!signal.aborted) error('Не удалось загрузить статистику.')
      } finally {
        clearTimeout(timeout)
        if (!signal.aborted) loading(false)
      }
    }
    function visibility() {
      clearInterval(interval)
      request.current?.abort()
      if (!document.hidden) {
        void read()
        interval = window.setInterval(read,60000)
      }
    }
    visibility()
    document.addEventListener('visibilitychange',visibility)
    return ()=>{
      document.removeEventListener('visibilitychange',visibility)
      clearInterval(interval)
      request.current?.abort()
    }
  },[hours,revision])

  const s = result?.summary
  return <main className="metrics">
    <div className="metrics-row">
      <h1 tabIndex={-1} ref={title}>Статистика</h1>
    </div>
    {mock ? <p role="status">В режиме mock статистика отключена.</p> : <>
      <div className="metrics-row">
        <div role="group" aria-label="Период">{periods.map(h=>
          <button key={h} aria-pressed={hours===h} onClick={()=>{
            if (hours!==h) {request.current?.abort(); display(undefined); period(h)}
          }}>{h} ч</button>)}</div>
        <button disabled={busy} onClick={()=>reload(n=>n+1)}>{problem?'Повторить':'Обновить'}</button>
      </div>
      <p className="metric-note">Текущий час неполный. {result && 'Обновлено '+result.time+' по местному времени.'}</p>
      <div role="status">{busy?'Загружаем статистику…':problem}</div>
      {s && <>
        <section className="conversion">
          <h2>Сколько бесед дошло до первой карты?</h2>
          <strong>{percent(s.conversion)}</strong>
          <p>{numberText(s.converted)} из {numberText(s.sessions)} бесед</p>
        </section>
        <dl className="totals">{Object.entries({'Успешные реплики':s.messages,'Выданные карты':s.maps,
          'Предложенные роли':s.roles,'Предложенные шаги':s.steps}).map(([label,n])=>
          <div key={label}><dt>{label}</dt><dd>{numberText(n)}</dd></div>)}</dl>
        <p className="metric-note">Беседы считаются по первому успешному ответу. Выдачу карты фиксирует сервер. Просмотр в браузере учитывается отдельно при согласии на аналитику. Карт может быть больше, потому что учитываются повторные выдачи и карты из бесед, начатых раньше. Роли и шаги тоже считаются с повторами.</p>
      </>}
    </>}
  </main>
}
