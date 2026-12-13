import {useEffect,useRef,useState} from 'react'
import {catalogDetails} from './api'

type Counters = Record<string,number>
type Hour = {hour:string; counters:Counters}
export type PrivateReport = {
  hourly:Hour[]; counters:Counters; avg_chat_ms:number|null; avg_turns_to_map:number|null
  avg_seconds_to_map:number|null; error_rate:number|null
}
const empty = 'Пока нет данных'
const fmt = new Intl.NumberFormat('ru-RU',{maximumFractionDigits:2})
export const numberText = (n:number|null,unit='')=>n==null ? empty : fmt.format(n)+unit
export const percent = (n:number|null)=>n==null ? empty : numberText(n*100,' %')
const share = (n:number,d:number)=>percent(d ? n/d : null)
const local = (hour:string)=>new Date(hour).toLocaleString('ru-RU',{day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit',timeZoneName:'short'})

function Chart({hours}:{hours:Hour[]}) {
  if (!hours.length) return <p>{empty}</p>
  const series = ['sessions','first_map']
  const max = Math.max(1,...hours.flatMap(h=>series.map(k=>h.counters[k]??0)))
  return <section className="chart">
    <h3>Беседы и первые карты</h3>
    <p>По часу начала беседы, местное время. Последний час неполный.</p>
    <div className="legend"><span>Беседы</span><span>Первые карты</span></div>
    <div aria-hidden="true">
      <div>{numberText(max)}</div>
      <svg viewBox="0 0 1000 200" preserveAspectRatio="none">
        {series.map((key,j)=>{
          const points = hours.map(({counters},i)=>
            [(i+0.5)*1000/hours.length,196-192*(counters[key]??0)/max])
          return <g key={key} stroke={j?'#7835b5':'#004bb8'}>
            {points.length===1 ? <line x1={j?550:450} x2={j?550:450} y1={196} y2={points[0][1]} strokeWidth="26"/> :
              <polyline points={points.map(p=>p.join(',')).join(' ')} strokeDasharray={j?'6 4':undefined}
                vectorEffect="non-scaling-stroke" strokeWidth="3" fill="none"/>}
          </g>
        })}
      </svg>
      <div>0</div>
      <div className="metrics-row"><span>{local(hours[0].hour)}</span>{hours.length>1 && <span>{local(hours[hours.length-1].hour)}</span>}</div>
    </div>
    <details><summary>Посмотреть таблицу</summary>
      <div className="hour-table" tabIndex={0} role="region" aria-label="Почасовые значения">
        <table><thead><tr><th>Местное время</th><th>Беседы</th><th>Первые карты</th></tr></thead>
          <tbody>{hours.map(h=><tr key={h.hour}><th scope="row">{local(h.hour)}</th>
            <td>{h.counters.sessions??0}</td><td>{h.counters.first_map??0}</td></tr>)}</tbody>
        </table>
      </div>
    </details>
  </section>
}

function TopRoles({counts,cache}:{counts:Counters;cache:Map<string,string>}) {
  const top = Object.entries(counts).filter(([k,n])=>k.startsWith('role.') && n>0)
    .sort((a,b)=>b[1]-a[1]).slice(0,5).map(([k,n])=>({id:k.slice(5),n}))
  const [names,setNames] = useState(()=>new Map(cache))
  const [busy,setBusy] = useState(false)
  const [failed,setFailed] = useState(false)
  const active = useRef<AbortController|null>(null)
  useEffect(()=>()=>active.current?.abort(),[counts])
  async function resolve() {
    const controller = new AbortController()
    active.current = controller
    setBusy(true)
    setFailed(false)
    const next = new Map(names)
    const signal = AbortSignal.any([controller.signal,AbortSignal.timeout(10000)])
    await Promise.all(top.filter(r=>!names.has(r.id)).map(async ({id})=>{
      try {next.set(id,(await catalogDetails(id,signal)).title)}
      catch {if (!controller.signal.aborted) setFailed(true)}
    }))
    if (active.current===controller) {
      if (!controller.signal.aborted) {
        next.forEach((value,id)=>cache.set(id,value))
        setNames(next)
      }
      setBusy(false)
    }
  }
  return <section><h3>Топ-5 предложенных ролей</h3>
    {top.length ? <ol>{top.map(({id,n})=><li key={id}>{names.get(id)??id} · {numberText(n)}</li>)}</ol> : empty}
    {top.some(r=>!names.has(r.id)) && <>
      <p>Загрузка названий добавит запросы к каталогу.</p>
      <button disabled={busy} onClick={resolve}>{busy?'Загружаем…':failed?'Повторить загрузку названий':'Загрузить названия'}</button>
    </>}
  </section>
}

function List({title,items}:{title:string;items:Record<string,string|number>}) {
  return <section><h3>{title}</h3><dl>{Object.entries(items).map(([label,value])=>
    <div key={label}><dt>{label}</dt><dd>{typeof value==='number'?numberText(value):value}</dd></div>)}</dl></section>
}

export function TeamReport({data:d,cache}:{data:PrivateReport;cache:Map<string,string>}) {
  const c = (key:string)=>d.counters[key]??0
  const ui = (key:string)=>c('ui.'+key)
  const tokens = c('llm.decision.total_tokens')+c('llm.review.total_tokens')
  return <>
    <h2>Серверные показатели</h2>
    <Chart hours={d.hourly}/>
    <div className="metric-grid">
      <List title="До первой карты" items={{'Среднее время с паузами':numberText(d.avg_seconds_to_map,' с'),
        'Среднее число ходов':numberText(d.avg_turns_to_map)}}/>
      <List title="Работа чата" items={{'Средняя задержка':numberText(d.avg_chat_ms,' мс'),
        'Ошибки HTTP':c('chat.errors'),'Доля ошибок':percent(d.error_rate),'Тайм-ауты':c('chat.timeout')}}/>
      <List title="Ответы чата" items={{'Уточнение':c('chat.clarify'),'Карта':c('chat.ready'),
        'Нет в каталоге':c('chat.insufficient_catalog')}}/>
      <List title="Поиск и модель" items={{'Поисковые проходы':c('rag.searches'),
        'Доля пустых поисков':share(c('rag.empty'),c('rag.searches')),'Ошибки поиска':c('rag.errors'),
        [c('llm.usage_missing')?'Токены · частичный учёт':'Токены']:tokens,
        'Ответы без данных о токенах':c('llm.usage_missing')}}/>
      <TopRoles counts={d.counters} cache={cache}/>
    </div>
    <h2>События интерфейса</h2>
    <p>Только добровольные отчёты. События могут пропадать или повторяться. Они не показывают число уникальных посетителей.</p>
    <div className="metric-grid">
      <List title="Экспорт" items={{PDF:ui('export_pdf'),PPTX:ui('export_pptx'),XLSX:ui('export_xlsx'),
        CSV:ui('export_csv'),DOCX:ui('export_docx'),'Ошибки':ui('export_error')}}/>
      <List title="Диктовка" items={{'Браузер · запуски':ui('voice_browser_start'),'Успехи браузера':ui('voice_browser_success'),
        'Ошибки браузера':ui('voice_browser_error'),'Сервер · запуски':ui('voice_server_start'),
        'Успехи сервера':ui('voice_server_success'),'Ошибки сервера':ui('voice_server_error'),'Отмены':ui('voice_cancel')}}/>
      <List title="Карты и переходы" items={{'Просмотры карт':ui('map_view'),'Карточки прототипа':ui('card_open'),
        'Переходы на платформу':ui('platform_click'),'Выбор роли':ui('role_select'),'Снятие выбора':ui('role_unselect')}}/>
      <List title="Карта полезна?" items={{'Да':ui('feedback_up'),'Нет':ui('feedback_down'),
        'Доля «Да»':share(ui('feedback_up'),ui('feedback_up')+ui('feedback_down'))}}/>
      <List title="Другие действия" items={{'Посещения':ui('visit'),'Открытия чата':ui('chat_open'),
        'Новые беседы':ui('reset'),'Подарки':ui('gift_open'),'Применения темы':ui('theme_apply')}}/>
    </div>
  </>
}
