import {Guide, GuideSettings} from './Guide'
import {OrbitPlan} from './OrbitPlan'
import {Resume, FileCard, useResume} from './Resume'
import {ApplicantResources, InternshipLink} from './ApplicantResources'
import {createPortal} from 'react-dom'
import {EmailResults} from './EmailResults'
import {NextEvent} from './NextEvent'
import {bindTasks,type Tasks} from './nextStep'
import {RoleDay} from './RoleDay'
import {consent,track,actionTracker} from './events'
import {useCallback, useEffect, useLayoutEffect, useRef, useState} from 'react'
import {createRoot} from 'react-dom/client'
import {mock, chat, details, labels, ApiError, type Entry, type Hypothesis, type Task} from './api'
import {Description} from './Description'
import './style.css'
import './nextStep.css'
import './panel.css'
import {Gift, matchTheme, savedTheme, themes} from './Gift'
import {CareerTitle, Access, type Stage, Consent, AnalyticsChoice, simpleReply} from './Access'
import {healthReference, questionableAdvice} from './privacy'
import {useOperator} from './operator'
import {useVoice} from './voice'

function Orbit({minor=false}:{minor?:boolean}) {
  const paths = [
    'M5 21v-7m7 7V4m7 17V9',
    'M2 9l10-5 10 5-10 5z M6 11v6q6 5 12 0v-6 M22 9v7',
    'M4 7h16q2 0 2 2v10H2V9q0-2 2-2 M8 7V4h8v3 M2 11q10 6 20 0 M12 13v3',
    'M8 6l-6 6 6 6m8-12 6 6-6 6M14 3l-4 18'
  ]
  return <div className="orbit">
    <div className="rings" aria-hidden="true">
      {paths.map((d,i) => <div className="track" key={i}><span><svg viewBox="0 0 24 24"><path d={d}/></svg></span></div>)}
    </div>
    <div className="intro"><h2>Карта развития</h2>
      <p>{minor ? 'Здесь появятся профессии и задания для тебя.' : 'Расскажите о себе в чате, чтобы увидеть подходящие роли и первые шаги.'}</p></div>
  </div>
}

const greeting = {text:'Какие задачи вам нравятся? Расскажите, что уже пробовали и чему хотите научиться.', mine:false}
const useSample = new URLSearchParams(location.search).get('profile') === 'partial-data-profile'

function Card({cardId, close}: {cardId:string; close:()=>void}) {
  const ref = useRef<HTMLDialogElement>(null)
  const [item, setItem] = useState<Awaited<ReturnType<typeof details>>>()
  const [failure, setFailure] = useState('')
  useEffect(() => {
    ref.current?.showModal()
    details(cardId).then(setItem).catch(e => setFailure(e instanceof ApiError ? e.message : 'Карточка недоступна.'))
  }, [cardId])
  return <dialog ref={ref} onClose={close} aria-label="Карточка прототипа">
    <div className="card-bar">
      <span>Карточка прототипа</span>
      <button id="close" aria-label="Закрыть" onClick={() => ref.current?.close()}>×</button>
    </div>
    <article aria-live="polite">{item ? <>
      <h3>{item.title}</h3>
      <Description text={item.description}/>
    </> : failure || 'Загружаем карточку…'}</article>
  </dialog>
}

function CatalogLink({entry, open}: {entry:Entry; open:(id:string)=>void}) {
  if (entry.link_kind === 'prototype') {
    return <button onClick={() => {track('card_open');open(entry.id)}}>Карточка прототипа</button>
  }
  return <a onClick={()=>track('platform_click')} href={entry.url} target="_blank" rel="noopener noreferrer">
    {entry.id.startsWith('openedu-')?'Открыть на OpenEdu':
     entry.id.startsWith('trudvsem-')?'Посмотреть вакансию':
     entry.id.startsWith('stepik-')?'Открыть на Stepik':'Открыть в Пульсе'} ↗</a>
}

const formats = [
  {name:'PDF',label:'Документ для чтения и печати',load:()=>import('./pdf')},
  {name:'PPTX',label:'Презентация PowerPoint',load:()=>import('./pptx')},
  {name:'XLSX',label:'Таблица Excel',load:()=>import('./xlsx')},
  {name:'CSV',label:'Данные для импорта',load:()=>import('./csv')},
  {name:'DOCX',label:'Документ Word',load:()=>import('./docx')}
] as const

type PanelMode = 'split' | 'full' | 'closed'
const tabs = ['Профессии','События']
function Trajectory({applicant,chatActions,mode,changeMode,session,roles,tasks,version,minor,busy,visible,analytics}: {
  applicant: boolean
  chatActions:HTMLDivElement|null
  mode:PanelMode; changeMode:(mode:PanelMode)=>void
  session:string; tasks:Tasks; version:number
  visible:boolean; analytics:boolean;
  roles:Hypothesis[]; minor:boolean; busy:boolean
}) {
  const [planId,setPlanId]=useState('')
  const [orbit,setOrbit]=useState(-1)
  const [direction,chooseDirection] = useState('')
  useEffect(()=>chooseDirection(''),[version])
  const practice = tasks.find(t=>t.action==='practice')
  const viewed = useRef<Hypothesis[]>([])
  const [vote,setVote] = useState('')
  useEffect(()=>{
    if (visible && roles.length && viewed.current!==roles) {
      viewed.current = roles
      track('map_view')
    }
  },[visible,roles])
  const [selected,select] = useState<string[]>([])
  const [saving,setSaving] = useState(false)
  const [notice,setNotice] = useState('')
  useEffect(()=>{
    setVote('')
    select(roles.map(h=>h.role.id))
    setNotice('')
  },[roles])
  const activeExport = useRef<AbortController|null>(null)
  useLayoutEffect(()=>{
    setSaving(false)
    return ()=>{
      activeExport.current?.abort()
      activeExport.current = null
    }
  },[version])
  const picker = useRef<HTMLDialogElement>(null)
  async function save({name:format,load}:typeof formats[number],all=false) {
    const report = actionTracker()
    if (activeExport.current) return
    const controller = new AbortController()
    activeExport.current = controller
    const {signal} = controller
    picker.current?.close()
    setSaving(true)
    setNotice('Готовим '+format+'…')
    try {
      const {downloadMap} = await load()
      signal.throwIfAborted()
      await downloadMap(all ? roles : roles.filter(h=>selected.includes(h.role.id)),signal)
      if (signal.aborted) return
      const events = {PDF:'export_pdf',DOCX:'export_docx',CSV:'export_csv',PPTX:'export_pptx',XLSX:'export_xlsx'} as const
      report(events[format])
      setNotice(format+' готов. Проверьте загрузки браузера.')
    } catch {
      if (signal.aborted) return
      report('export_error')
      setNotice('Не удалось скачать '+format+'. Попробуйте ещё раз.')
    } finally {
      if (activeExport.current===controller) {
        activeExport.current = null
        setSaving(false)
      }
    }
  }
  const [cardId,setCardId] = useState('')
  const info = useRef<HTMLDialogElement>(null)
  const [tab,setTab] = useState(0)
  const [inPlan,setInPlan]=useState(false)
  const launchPlan=useRef<HTMLButtonElement|null>(null)
  const backPlan=useRef<HTMLButtonElement>(null)
  // Keep the plan mounted so browser navigation preserves exercises and the chat draft.
  useEffect(()=>{
    const sync=()=>{
      const active=location.hash==='#plan' && history.state?.planVersion===version && roles.some(h=>h.role.id===history.state?.planRole)
      setInPlan(active)
      if(active) {
        setTab(0)
        setPlanId(history.state.planRole)
        setOrbit(-1)
      }
      else if(location.hash==='#plan') history.replaceState(null,'',location.pathname+location.search)
    }
    const escape=(e:KeyboardEvent)=>{
      if(e.key==='Escape' && !document.querySelector('.guide-panel') && location.hash==='#plan' && !document.querySelector('dialog[open]')){
        e.stopPropagation()
        history.back()
      }
    }
    sync()
    window.addEventListener('popstate',sync)
    window.addEventListener('keydown',escape,true)
    return ()=>{
      window.removeEventListener('popstate',sync)
      window.removeEventListener('keydown',escape,true)
    }
  },[version,roles])
  useLayoutEffect(()=>{
    if(inPlan) backPlan.current?.focus()
    else launchPlan.current?.focus({preventScroll:true})
  },[inPlan])
  const full = mode==='full'
  const topic = inPlan ? 'plan' : roles.length ? 'roles' : 'chat'
  return <>
    <Guide key={topic} topic={topic}/>
    <section className={'trajectory'+(roles.length?' panel':'')} id="trajectory" tabIndex={-1}
    aria-label="Карта развития" hidden={mode==='closed'}>
    {!!roles.length && <>
      {chatActions && createPortal(<>
        <button type="button" className="quick-pdf" disabled={saving || busy} onClick={()=>save(formats[0],true)}>
          <svg aria-hidden="true" viewBox="0 0 24 24"><path d="M12 3v12m-5-5 5 5 5-5M4 16v4h16v-4"/></svg>
          Скачать PDF
        </button>
        {mode==='closed' && notice && <span role="status">{notice}</span>}
      </>,chatActions)}
      <div className="export-bar">
        <h2>Карта развития</h2>
        <button className="panel-icon about" aria-label="О рекомендациях" aria-haspopup="dialog" onClick={()=>info.current?.showModal()}>
          <svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M12 11v5m0-9v.5"/></svg>
        </button>
        <button className="panel-icon expand" aria-label={full?'Вернуться к чату':'Развернуть карту'} onClick={()=>changeMode(full?'split':'full')}>
          <svg viewBox="0 0 24 24"><path d={full?'M9 3v6H3m12 12v-6h6M9 9 3 3m12 12 6 6':'M14 4h6v6M4 14v6h6M20 4l-6 6M4 20l6-6'}/></svg>
        </button>
        <button type="button" className="download" aria-label="Скачать выбранные траектории" aria-haspopup="dialog"
          title="Выбрать формат скачивания" disabled={saving || busy} onClick={()=>picker.current?.showModal()}>
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3v12m-5-5 5 5 5-5M4 16v4h16v-4"/></svg>
        </button>
        <button className="panel-icon close-panel" aria-label="Закрыть карту" onClick={()=>changeMode('closed')}>
          <svg viewBox="0 0 24 24"><path d="M6 6l12 12M6 18 18 6"/></svg>
        </button>
      </div>
      <dialog className="map-info" ref={info} aria-label="О рекомендациях">
        <h3>Как читать карту</h3>
        <p className="map-note">{minor ? 'Это возможные направления. Попробуй задание и реши, нравится ли оно тебе.' : 'Это гипотезы по вашим ответам. Попробуйте первый шаг, чтобы проверить, подходит ли вам направление.'}</p>
        <button onClick={()=>info.current?.close()}>Понятно</button>
      </dialog>
      <div className="map-tabs" role="tablist" aria-label="Разделы карты">
        {tabs.map((name,i)=><button key={name} id={'tab-'+i} role="tab" aria-selected={tab===i}
          aria-controls={'pane-'+i} tabIndex={tab===i?0:-1} onClick={()=>setTab(i)}
          onKeyDown={e=>{
            const next = ({ArrowRight:1-i,ArrowLeft:1-i,Home:0,End:1} as Record<string,number>)[e.key]
            if (next===undefined) return
            e.preventDefault()
            setTab(next)
            document.getElementById('tab-'+next)?.focus()
          }}>{name}</button>)}
      </div>
      {createPortal(<div className="planPage" hidden={!inPlan} role="main" aria-label="План развития">
        <button ref={backPlan} className="backPlan" onClick={()=>orbit>=0?setOrbit(-1):history.back()}>
          {orbit>=0?'← К обзору плана':'← К карте развития'}
        </button>
        <h1>План развития</h1>
        {roles.map(h=><OrbitPlan applicant={applicant} key={JSON.stringify([h.role.id,h.learning,h.steps])} h={h} active={inPlan && planId===h.role.id}
          page={orbit} show={setOrbit} tasks={tasks.filter(t=>t.role.id===h.role.id)}
          link={item=><CatalogLink entry={item} open={setCardId}/>} />)}
        {inPlan && applicant && orbit===2 && <ApplicantResources/>}
        {inPlan && cardId && <Card cardId={cardId} close={()=>setCardId("")}/>}
      </div>,document.body)}
      <div id="pane-1" role="tabpanel" aria-labelledby="tab-1" hidden={tab!==1}>
        <NextEvent/>
      </div>
      <dialog ref={picker} className="formats" aria-labelledby="format-title">
        <h3 id="format-title">Скачать карту развития</h3>
        <p aria-live="polite">Выбрано для экспорта: {selected.length} из {roles.length}</p>
        {roles.map(hypothesis=>
        <label key={hypothesis.role.id} className="export-choice"><input type="checkbox" disabled={saving}
          checked={selected.includes(hypothesis.role.id)}
          aria-label={'Включить в экспорт: ' + hypothesis.role.title}
          onChange={e=>{
            setNotice('')
            const id = hypothesis.role.id
            track(e.target.checked?'role_select':'role_unselect')
            select(e.target.checked ? [...selected,id] : selected.filter(value=>value!==id))
          }}/>{hypothesis.role.title}</label>)}
        <p>{selected.length?'Выберите формат файла':'Выберите хотя бы одну профессию'}</p>
        {formats.map(format=><button type="button" key={format.name} disabled={!selected.length} onClick={()=>save(format)}>
          <strong>{format.name}</strong>{format.label}
        </button>)}
        <button type="button" onClick={()=>picker.current?.close()}>Отмена</button>
      </dialog>
      <p role="status">{notice}</p>
    </>}
    <div id="pane-0" role={roles.length?'tabpanel':undefined} aria-labelledby={roles.length?'tab-0':undefined} hidden={tab!==0}>
    <div id="map" aria-live="polite">
      {!roles.length && <Orbit minor={minor}/>}
      {roles.map((hypothesis,i) => <article key={i}>
        <details>
          <summary>
            <span className="role-number">0{i+1}</span>
            <span className="role-copy"><strong>{hypothesis.role.title}</strong>{hypothesis.reason}</span>
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m6 9 6 6 6-6"/></svg>
          </summary>
        <CatalogLink entry={hypothesis.role} open={setCardId}/>
        <b>Что подтянуть</b><p>{hypothesis.skill_gaps.join(' · ') || 'Пробелы не указаны'}</p>
        <b>Ближайшие шаги</b>
        {hypothesis.steps.map(({item,skill,why}) => <div className="step" key={item.id}>
          <strong>{item.title}</strong>
          <p>{skill} · {why}</p>
          <CatalogLink entry={item} open={setCardId}/>
          {practice && practice.role.id===hypothesis.role.id && practice.item.id===item.id &&
            <p className="practice"><b>Практика по материалу</b>{practice.title}</p>}
        </div>)}
        {applicant && <InternshipLink title={hypothesis.role.title}/>}
        <RoleDay key={version+':'+hypothesis.role.id} session={session} h={hypothesis} busy={busy}
          chosen={direction===hypothesis.role.id} choose={()=>{
            chooseDirection(hypothesis.role.id)
            select([hypothesis.role.id])
            track('role_select')
          }}/>
        </details>
        <button className="openPlan" aria-label={'План развития · '+hypothesis.role.title} onClick={e=>{
          launchPlan.current=e.currentTarget
          const planRole=hypothesis.role.id
          history.pushState({planVersion:version,planRole},'','#plan')
          setPlanId(planRole)
          setOrbit(-1)
          setInPlan(true)
        }}>
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true"><circle cx="12" cy="5" r="3"/><circle cx="5" cy="19" r="3"/><circle cx="19" cy="19" r="3"/><path d="M12 8v4M5 16v-4h14v4"/></svg>
          План развития
        </button>
      </article>)}
    </div>
    {!!roles.length && <div className="feedback" role="group" aria-label="Карта была полезна?">
      <span role="status">{vote ? 'Ваш выбор — '+vote : !analytics && 'Выбор останется только на экране.'}</span>
      <p>Карта была полезна?</p>
      {['Да','Нет'].map(value=><button key={value} disabled={!!vote} aria-pressed={vote===value}
        onClick={()=>{if (!vote) {setVote(value);track(value==='Да'?'feedback_up':'feedback_down')}}}>{value}</button>)}
    </div>}
    </div>
    {!!roles.length && !minor && <EmailResults key={version} roles={roles} session={session}/>}
    {!inPlan && cardId && <Card cardId={cardId} close={() => setCardId('')}/>}
  </section></>
}

function App() {
  const [stage,setStage] = useState<Stage>('')
  const [minor,start] = useState<boolean>()
  const [analytics,allow] = useState(false)
  function change(on:boolean) {
    consent(on)
    allow(on)
  }
  const [paused,pause] = useState(false)
  const [large,enlarge] = useState(false)
  const [settingsOpen, setSettingsOpen] = useState(false)
  const settings = useRef<HTMLDivElement>(null)
  const toggleSettings = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    if (!settingsOpen) return
    const desktop = matchMedia('(min-width: 851px)')
    const close = () => setSettingsOpen(false)
    function outside(event: PointerEvent) {
      if (!settings.current?.contains(event.target as Node)) close()
    }
    function escape(event: KeyboardEvent) {
      if (event.key === 'Escape') {
        close()
        toggleSettings.current?.focus()
      }
    }
    desktop.addEventListener('change', close)
    document.addEventListener('pointerdown', outside)
    document.addEventListener('keydown', escape)
    return () => {
      desktop.removeEventListener('change', close)
      document.removeEventListener('pointerdown', outside)
      document.removeEventListener('keydown', escape)
    }
  }, [settingsOpen])
  return <GuideSettings.Provider value={{paused,large}}><div className={large ? 'large' : ''} data-paused={paused}>
    <header>
      <a className="brand" href="/" aria-label="Пульс для студентов — на главную"
        onClick={event=>{
          if (minor!==undefined && !window.confirm('Вернуться на главную? Текущая беседа закроется.')) event.preventDefault()
        }}>пульс<small>для студентов</small></a>
      <div className="access-settings" ref={settings}
        onBlur={event => {
          if (!event.currentTarget.contains(event.relatedTarget)) setSettingsOpen(false)
        }}>
        <button type="button" className="access-toggle" ref={toggleSettings}
          aria-expanded={settingsOpen} aria-controls="access-options"
          onClick={() => setSettingsOpen(!settingsOpen)}>
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <circle cx="12" cy="4" r="2"/>
            <path d="M3 8q9 3 18 0M12 10v4m-5 7 5-7 5 7"/>
          </svg>
          Доступность
        </button>
        <div id="access-options" className="accessibility-controls" role="group" aria-label="Настройки доступности">
          <button type="button" role="switch" aria-checked={large} onClick={()=>enlarge(!large)}>
            Крупный текст<i aria-hidden="true"/>
          </button>
          <button type="button" role="switch" aria-checked={paused} onClick={()=>pause(!paused)}>
            Без движения<i aria-hidden="true"/>
          </button>
        </div>
      </div>
    </header>
    <div>
      {minor === undefined ? <main><Guide topic="age"/><Access start={(young,level,on)=>{
        setStage(level)
        change(!young && !!on)
        track('chat_open')
        start(young)
      }}/><Orbit/></main> :
        <Conversation stage={stage} minor={minor} paused={paused} visible={true} analytics={analytics} change={change}/>}
    </div>
  </div></GuideSettings.Provider>
}

const starters = [
  {label: 'С чего начать?', question: 'Я пока не знаю, кем хочу стать. С чего начать?'},
  {label: 'Профессия по интересам', question: 'Как подобрать профессию по моим увлечениям?'},
  {label: 'Мои сильные стороны', question: 'Как понять, в чём мои сильные стороны?'},
  {label: 'Сравнить направления', question: 'Как сравнить два направления, если мне нравятся оба?'}
]

function Conversation({stage,minor,paused,visible,analytics,change}:{
  stage:Stage
  minor:boolean;paused:boolean;visible:boolean;analytics:boolean;change:(on:boolean)=>void
}) {
  const [mode,setMode] = useState<PanelMode>('split')
  const [gift,setGift] = useState(false)
  const [theme,setTheme] = useState(() => minor ? 0 : savedTheme())
  function applyTheme(value:number) {
    track('theme_apply')
    setTheme(value)
    if (!minor) {
      try { localStorage.setItem('pulse-theme', String(value)) } catch { /* Только в этой вкладке */ }
    }
    setGift(false)
  }
  const [noMatch,setNoMatch] = useState(false)
  const [askedAboutTest,setAskedAboutTest] = useState(false)
  const applicant = stage==='applicant'
  const first = stage ? {mine:false,text:applicant
    ? (minor ? 'Какие предметы или занятия тебе нравятся? Что тебе важно при выборе учёбы?' : 'Какие предметы вам нравятся? Что важно при выборе направления учёбы?')
    : (minor ? 'Какое задание или проект тебе понравился? Чему хочешь научиться?' : 'Какие учебные проекты вам понравились? Что для вас важно в будущей работе?')}
    : minor ? {text:'Что тебе нравится делать? Расскажи об одном занятии.',mine:false} : greeting
  const [messages,setMessages] = useState<{mine:boolean,text:string,files?:File[]}[]>([first])
  const [text,setText] = useState('')
  const resume=useResume(text)
  const [dragging,setDragging]=useState(false)
  const [overflow,setOverflow] = useState(false)
  const voice = useVoice(words => {
    const field = input.current
    if (!field) return
    const combined = [field.value.trimEnd(),words].filter(Boolean).join(' ')
    const tooLong = combined.length > field.maxLength
    setOverflow(tooLong)
    if (!tooLong) setText(combined)
  })
  function cancelVoice() {
    if (voice.listening || ['opening','recording','processing'].includes(voice.server.state)) track('voice_cancel')
    voice.clear()
  }
  useEffect(()=>{if ((!visible || mode==='full') && voice.blocked) cancelVoice()},[visible,mode])
  const [session,setSession] = useState('')
  const server = voice.server
  const [demo,setDemo] = useState(!minor && useSample && !stage)
  const [busy,setBusy] = useState(false)
  const [error,setError] = useState<ApiError>()
  const [renew,setRenew] = useState(false)
  const expired = error?.code === 'session_not_found' || error?.code === 'advice'
  const [{roles,tasks,version},setMap] = useState<{roles:Hypothesis[];tasks:Tasks;version:number}>({
    roles:[],tasks:[],version:0
  })
  function showMap(hypotheses:Hypothesis[], checklist?:Task[]) {
    const tasks = bindTasks(hypotheses,checklist)
    setMode('split')
    setMap(prev=>({roles:hypotheses,tasks,version:prev.version+1}))
  }
  const operator = useOperator(session,setMessages,setError,showMap)
  const filesDisabled=busy || expired || voice.blocked || operator.working || !!operator.state
  const [chatActions,setChatActions] = useState<HTMLDivElement|null>(null)
  const log = useRef<HTMLDivElement>(null)
  const lock = useRef(false)
  const input = useRef<HTMLTextAreaElement>(null)
  useLayoutEffect(() => {
    const field = input.current
    if (!field || CSS.supports('field-sizing', 'content')) return
    const resize = () => {
      field.style.height = 'auto'
      field.style.height = field.scrollHeight + 'px'
    }
    resize()
    window.addEventListener('resize', resize)
    return () => window.removeEventListener('resize', resize)
  }, [text,visible])
  useEffect(() => {
    const node = log.current
    if (!node) return
    const revealLatest = () => { node.scrollTop = node.scrollHeight }
    revealLatest()
    window.addEventListener('resize', revealLatest)
    return () => window.removeEventListener('resize', revealLatest)
  }, [messages,visible])
  useEffect(() => {
    if (!busy) input.current?.focus({preventScroll:true})
  }, [busy])

  function reset() {
    operator.reset()
    voice.clear()
    setNoMatch(false)
    setAskedAboutTest(false)
    setSession('')
    setMessages([first])
    setMode('split')
    setMap(prev=>({roles:[],tasks:[],version:prev.version+1}))
    setError(undefined)
    setDemo(false)
    setRenew(false)
    setOverflow(false)
    input.current?.focus()
  }

  async function send(starter?:number, callOperator=false) {
    if (starter && (text || session || messages.length!==1)) return
    const attachment = !callOperator && !operator.state && resume.items.length ? resume.items : undefined
    if (attachment && (resume.blocked || starter)) return
    const message = attachment ? resume.message : callOperator ? 'Вызвать оператора' : starter ? starters[starter-1]?.question : text.trim()
    if (!message || operator.working || lock.current || voice.blocked || expired) return
    voice.clear()
    setOverflow(false)
    if (healthReference(message)) {
      setError(new ApiError('private','Сообщение не отправлено. Убери сведения о здоровье. Напиши об интересах и навыках.'))
      return
    }
    lock.current = true
    if(starter)setText(message)
    setBusy(true)
    setError(undefined)
    try {
      if (operator.state) {
        if (await operator.act('send',message)) setText('')
        return
      }
      const mine = {mine:true,text:attachment ? text.trim() : message,files:attachment?.map(item=>item.file)}
      const reply = await chat(message, session, demo, starter)
      if (reply.operator_ticket) {
        setSession(reply.session_id)
        operator.join(reply.operator_ticket)
        setNoMatch(false)
        setMessages(prev=>[...prev,mine,{mine:false,text:'Пульс\n'+reply.message}])
        if (attachment) resume.remove()
        if (!callOperator) setText('')
        return
      }
      const tasks = bindTasks(reply.hypotheses,reply.checklist)
      const advice = [reply.message, ...reply.hypotheses.flatMap(h =>
        [h.role.title,h.reason, ...h.skill_gaps, ...h.steps.flatMap(s=>[s.item.title,s.skill,s.why])]),
        ...tasks.map(task=>task.title)]
      if (advice.some(questionableAdvice)) {
        setError(new ApiError('advice','Ответ скрыт. Начни заново с рассказа об интересах и навыках.'))
        return
      }
      setNoMatch(reply.status==='insufficient_catalog')
      if (/(?:^|[^\p{L}])тест(?:ы|а|ов|ах|ам|ами|е|ом|у)?(?!\p{L})/iu.test(message)) setAskedAboutTest(true)
      setSession(reply.session_id)
      if (attachment) resume.remove()
      setMessages(prev => [...prev, mine,
        {text:(minor ? (reply.status === 'clarify' ? 'Вопрос' : 'Пульс') : labels[reply.status]) + '\n' +
          (minor ? simpleReply(reply.status,reply.message) : reply.message),mine:false}])
      if (reply.status!=='clarify') {
        showMap(reply.hypotheses,reply.checklist)
      }
      setText('')
    } catch (e) {
      if(starter)setText('')
      setError(e instanceof ApiError ? e : new ApiError('network', 'Не удалось получить ответ.'))
    } finally {
      lock.current = false
      setBusy(false)
    }
  }

  const launch = useRef<HTMLButtonElement>(null)
  const changeMode = useCallback((next:PanelMode)=>{
    setMode(next)
    requestAnimationFrame(()=>{
      if (next==='closed') launch.current?.focus()
      else document.querySelector<HTMLElement>('#trajectory [aria-selected=true]')?.focus()
    })
  },[])
  useEffect(()=>{
    if (mode!=='full' || !visible) return
    const escape = (e:KeyboardEvent)=>{
      if (e.key==='Escape' && !document.querySelector('dialog[open]')) changeMode('split')
    }
    document.addEventListener('keydown',escape)
    return ()=>document.removeEventListener('keydown',escape)
  },[mode,visible,changeMode])

  return <>
    <main data-panel={roles.length?mode:undefined}>
      <section className={dragging ? 'chat drop-active' : 'chat'}
        onDragOver={e=>{
          if (!e.dataTransfer.types.includes('Files')) return
          e.preventDefault()
          e.dataTransfer.dropEffect=filesDisabled?'none':'copy'
          setDragging(!filesDisabled)
        }}
        onDragLeave={e=>{
          if (!(e.relatedTarget instanceof Node && e.currentTarget.contains(e.relatedTarget))) setDragging(false)
        }}
        onDrop={e=>{
          setDragging(false)
          if (!e.dataTransfer.types.includes('Files')) return
          e.preventDefault()
          if (!filesDisabled && e.dataTransfer.files.length) resume.attach(Array.from(e.dataTransfer.files))
        }}
        hidden={mode==='full'} style={{'--accent':themes[theme][1]} as React.CSSProperties}>
        <CareerTitle/>
        {(mock || demo) && <p className="sample-note">{mock ? 'Учебный режим. Ответы и каталог синтетические.' : 'Учебный профиль с примером результата теста.'}</p>}
        <div ref={setChatActions} className="chat-actions">
          {roles.length > 0 && <button type="button" className="jump" ref={launch} aria-controls="trajectory"
            onClick={()=>changeMode(matchMedia('(max-width:850px)').matches?'full':'split')}>
            <svg aria-hidden="true" viewBox="0 0 24 24"><path d="M2 5l7-3 6 3 7-3v17l-7 3-6-3-7 3zM9 2v17M15 5v17"/></svg>
            Открыть карту развития
            <svg aria-hidden="true" viewBox="0 0 24 24"><path d="M2 12h20m-7-7 7 7-7 7"/></svg>
          </button>}
        </div>
        <div id="log" ref={log} role="log" tabIndex={0} aria-label="История беседы">{messages.map((m,i) =>
          <p key={i} className={m.mine ? 'mine' : ''}>
            {m.files && <span className="file-list">{m.files.map((file,j)=><FileCard key={j} file={file}/>)}</span>}
            {!m.mine && <strong>{i ? m.text.split('\n')[0] : 'Пульс'}</strong>}
            {m.mine || !i ? m.text : m.text.slice(m.text.indexOf('\n')+1)}</p>)}</div>
        {!expired && !minor && analytics && operator.feedback && <div className="operator-rating" role="group" aria-label="Оценка оператора">
          {operator.feedback==='saved' ? <span role="status">Спасибо за оценку оператора!</span> : <>
            <span>Как вам помощь оператора? От 1 до 5</span>
            <div>{[1,2,3,4,5].map(score=><button type="button" key={score}
              aria-label={score+' из 5'} disabled={operator.feedback==='saving'}
              onClick={()=>void operator.rate(score)}>{score}</button>)}
              <button type="button" onClick={operator.dismiss}>Пропустить</button>
            </div>
            {operator.feedback==='failed' && <span role="alert">Оценку не удалось сохранить. Попробуйте ещё раз.</span>}
          </>}
        </div>}
        {!expired && !mock && <div className="operator">
          {operator.state ? <>
            <span role="status">{operator.offline ? 'Восстанавливаем связь…' :
              operator.state==='active' ? 'Оператор в чате' : 'Ждём оператора. Уже можно писать.'}</span>
            <button disabled={busy || operator.working} onClick={()=>void operator.act('close')}>Вернуться к боту</button>
          </> : <>
            <button className="call-operator" disabled={busy || operator.working || voice.blocked}
              onClick={()=>void send(undefined,true)}>Вызвать оператора</button>
            {session && <small>При вызове оператор увидит до 12 последних сообщений и ответы помощника.</small>}
          </>}
        </div>}
        {!expired && noMatch && !askedAboutTest && <div className="suggestion">
          <p>Можно уточнить интересы или спросить, есть ли в каталоге дополнительный тест.</p>
          <button type="button" disabled={busy || voice.blocked || !!text || !!resume.items.length} onClick={()=>{
            setText('Есть ли в каталоге тест, который поможет уточнить мои интересы?')
            input.current?.focus()
          }}>Спросить о тесте · в черновик</button>
        </div>}
        {roles.length > 0 && !expired && <button className="reward" disabled={busy || voice.blocked}
          onClick={() => {track('gift_open');setGift(true)}} aria-haspopup="dialog">
          <span aria-hidden="true">🎁</span>Открыть подарок · Цвет чата <span aria-hidden="true">→</span>
        </button>}
        {gift && <Gift paused={paused} close={() => setGift(false)} apply={applyTheme}
          color={matchTheme(messages.filter(m => m.mine).map(m => m.text), roles.map(h => h.role.title))}/>}
        {!session && messages.length===1 && !expired && <div className="starters" role="group" aria-label="Начать с вопроса">
          {starters.map(({label,question},i)=><button key={label} title={question} type="button"
            disabled={busy || voice.blocked || !!text || !!resume.items.length} onClick={()=>send(i+1)}>{label}</button>)}
        </div>}
        <p id="privacy" hidden={!minor} className="hint">{minor ? 'Не пиши имя, контакты и сведения о здоровье.' :
          'Не указывайте имя, контакты и сведения о здоровье. При диктовке браузер может передавать звук сервису распознавания.'}</p>
        {!minor && <AnalyticsChoice enabled={analytics} change={change}/>}
        <form onSubmit={e => {e.preventDefault(); send()}}>
          {dragging && <span className="drop-hint">Отпустите файлы, чтобы прикрепить их</span>}
          {resume.warning && !operator.state && <small role="alert">{resume.warning}</small>}
          {!!resume.items.length && !operator.state && <>
            <span className="file-list">{resume.items.map(({file,status,error},i)=>
              <FileCard key={i} file={file} status={error||status} remove={busy?undefined:()=>resume.remove(file)}/>
            )}</span>
            {resume.tooLong && <small className="file-note" role="alert">Сократите сообщение.</small>}
          </>}
          <textarea ref={input} value={text} disabled={busy} onChange={e => {setOverflow(false);setText(e.target.value)}}
            aria-label="Сообщение" aria-describedby="privacy" placeholder={minor ? 'Напиши ответ' : 'Напишите сообщение'} required={!resume.items.length || !!operator.state} maxLength={4000}
            onKeyDown={e => {
              if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
                e.preventDefault()
                send()
              }
            }}/>
            <span className="voice-status" role="status">{voice.listening ? 'Слушаю…' : voice.notice}</span>
          {overflow && <span role="alert">Диктовка не добавлена. Лимит сообщения — 4000 символов. Сократите текст или продиктуйте меньше.</span>}
          {!minor && voice.offer && <div className="dictation">
            {server.state === 'idle' ? <>
              <button type="button" disabled={busy || expired || server.wait > 0} onClick={server.ask}>
                Продиктовать через сервер
              </button>
              {server.wait > 0 && <p>Повтор через {server.wait} с.</p>}
            </> : <>
              {server.state === 'consent' && <>
                <p id="voice-consent">Записать до 30 секунд и отправить звук через Cloudflare на сервер проекта для распознавания?
                  Сервис не сохраняет запись. Вы сможете исправить текст до отправки в чат.</p>
                <button type="button" aria-describedby="voice-consent" onClick={server.start}>Согласен, начать запись</button>
              </>}
              <span role="status">{server.state === 'opening' ? 'Ожидаем доступ к микрофону…' :
                server.state === 'processing' ? 'Распознаём речь…' : server.state === 'recording' ? 'Идёт запись' : ''}</span>
              {server.state === 'recording' && <>
                <strong role="timer">00:{String(server.seconds).padStart(2,'0')} / 00:30</strong>
                <button type="button" onClick={server.stop}>Остановить и распознать</button>
              </>}
              <button type="button" onClick={cancelVoice}>Отменить</button>
            </>}
          </div>}
          <footer>
            {!operator.state && <Resume disabled={filesDisabled} attach={resume.attach}/>}
            {!minor && voice.listening && <button type="button" className="cancel-voice" onClick={cancelVoice}>Отменить</button>}
            {!minor && server.state === 'idle' && <button type="button" className="mic" disabled={busy || expired}
              aria-pressed={voice.listening} aria-label={voice.listening ? 'Остановить запись' : 'Голосовой ввод'}
              aria-describedby="privacy" title="При диктовке браузер может передавать звук сервису распознавания."
              onClick={voice.toggle}>
              <svg viewBox="0 0 24 24" aria-hidden="true">
                {voice.listening ? <rect x="5" y="5" width="14" height="14" rx="3" fill="currentColor"/> :
                  <><rect x="9" y="2" width="6" height="13" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v4M9 22h6"/></>}
              </svg>
            </button>}
            <button disabled={busy || operator.working || expired || voice.blocked || (resume.items.length && !operator.state ? resume.blocked : !text.trim())} className="primary"
              aria-busy={busy} aria-label={busy ? 'Ждём ответ' : 'Отправить'}>
              {!busy && <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 20V4m-7 7 7-7 7 7"/></svg>}
            </button>
          </footer>
        </form>
        <p id="status" role="status">{busy ? 'Ждём ответ…' : error &&
          <>{error.message} {text || (resume.items.length && !operator.state) ? 'Сообщение сохранено.' : 'Попробуйте снова.'}</>}</p>
        {renew ? <div className="access">
          <h2>Согласие представителя на новую беседу</h2>
          <Consent accept={reset} decline={()=>{setRenew(false);input.current?.focus()}}/>
        </div> : expired && <button onClick={() => {
          if (minor) setRenew(true)
          else {track('reset');reset()}
        }}>
          Начать новую беседу с этим текстом
        </button>}
      </section>
      <Trajectory applicant={applicant} key={version} chatActions={chatActions} mode={mode} changeMode={changeMode} session={session} tasks={tasks} version={version} analytics={analytics} visible={visible} roles={roles} minor={minor} busy={busy}/>
    </main>
  </>
}

createRoot(document.getElementById('root')!).render(<App/>)
