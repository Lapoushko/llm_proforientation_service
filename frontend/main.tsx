import {useEffect, useLayoutEffect, useRef, useState} from 'react'
import {createRoot} from 'react-dom/client'
import {chat, details, labels, ApiError, type Entry, type Hypothesis} from './api'
import {Description} from './Description'
import './style.css'
import {useVoice} from './voice'

function Orbit() {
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
      <p>Расскажите о себе в чате, чтобы увидеть подходящие роли и первые шаги.</p></div>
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
    return <button onClick={() => open(entry.id)}>Карточка прототипа</button>
  }
  return <a href={entry.url} target="_blank" rel="noopener noreferrer">Открыть в Пульсе ↗</a>
}

function Trajectory({roles}: {roles:Hypothesis[]}) {
  const [cardId,setCardId] = useState('')
  return <section className="trajectory" id="trajectory">
    {!!roles.length && <h2>Карта развития</h2>}
    <div id="map" aria-live="polite">
      {!roles.length && <Orbit/>}
      {roles.map((hypothesis,i) => <article key={i}>
        <h3><span>0{i+1}</span>{hypothesis.role.title}</h3>
        <p>{hypothesis.reason}</p>
        <CatalogLink entry={hypothesis.role} open={setCardId}/>
        <b>Что подтянуть</b><p>{hypothesis.skill_gaps.join(' · ') || 'Пробелы не указаны'}</p>
        <b>Ближайшие шаги</b>
        {hypothesis.steps.map(({item,skill,why}) => <div className="step" key={item.id}>
          <strong>{item.title}</strong>
          <p>{skill} · {why}</p>
          <CatalogLink entry={item} open={setCardId}/>
        </div>)}
      </article>)}
    </div>
    {cardId && <Card cardId={cardId} close={() => setCardId('')}/>}
  </section>
}

function App() {
  const [messages,setMessages] = useState([greeting])
  const [text,setText] = useState('')
  const voice = useVoice(words => setText(prev => [prev.trimEnd(), words].filter(Boolean).join(' ').slice(0,4000)))
  const [session,setSession] = useState('')
  const [demo,setDemo] = useState(useSample)
  const [busy,setBusy] = useState(false)
  const [error,setError] = useState<ApiError>()
  const expired = error?.code === 'session_not_found'
  const [roles,setRoles] = useState<Hypothesis[]>([])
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
  }, [text])
  useEffect(() => {
    const node = log.current
    if (!node) return
    const revealLatest = () => { node.scrollTop = node.scrollHeight }
    revealLatest()
    window.addEventListener('resize', revealLatest)
    return () => window.removeEventListener('resize', revealLatest)
  }, [messages])
  useEffect(() => {
    if (!busy) input.current?.focus({preventScroll:true})
  }, [busy])

  function reset() {
    voice.clear()
    setSession('')
    setMessages([greeting])
    setRoles([])
    setError(undefined)
    setDemo(false)
    setText('')
  }

  async function send() {
    const message = text.trim()
    if (!message || lock.current || voice.listening || expired) return
    voice.clear()
    lock.current = true
    setBusy(true)
    setError(undefined)
    try {
      const reply = await chat(message, session, demo)
      setSession(reply.session_id)
      setMessages(prev => [...prev, {text:message,mine:true},
        {text:labels[reply.status] + '\n' + reply.message,mine:false}])
      setRoles(reply.hypotheses)
      setText('')
    } catch (e) {
      setError(e instanceof ApiError ? e : new ApiError('network', 'Не удалось получить ответ.'))
    } finally {
      lock.current = false
      setBusy(false)
    }
  }

  return <>
    <header>
      <div className="brand">пульс<small>для студентов</small></div>

      <button id="reset" disabled={busy} onClick={() => reset()}>Новая беседа</button>
    </header>
    <main>
      <section className="chat">
        <h1>Карьерный помощник</h1>
        {roles.length > 0 && <a className="jump" href="#trajectory">К карте развития ↓</a>}
        <div id="log" ref={log} role="log">{messages.map((m,i) =>
          <p key={i} className={m.mine ? 'mine' : ''}>
            {!m.mine && <strong>{i ? m.text.split('\n')[0] : 'Пульс'}</strong>}
            {m.mine || !i ? m.text : m.text.slice(m.text.indexOf('\n')+1)}</p>)}</div>
        <form onSubmit={e => {e.preventDefault(); send()}}>
          <textarea ref={input} value={text} disabled={busy} onChange={e => setText(e.target.value)}
            aria-label="Сообщение" placeholder="Напишите сообщение" required maxLength={4000}
            onKeyDown={e => {
              if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
                e.preventDefault()
                send()
              }
            }}/>
          <footer>
            <span className="voice-status" role="status">{voice.listening ? 'Слушаю…' : voice.notice}</span>
            <button type="button" className="mic" disabled={busy || expired}
              aria-pressed={voice.listening} aria-label={voice.listening ? 'Остановить запись' : 'Голосовой ввод'}
              onClick={voice.toggle}>
              <svg viewBox="0 0 24 24" aria-hidden="true">
                {voice.listening ? <rect x="5" y="5" width="14" height="14" rx="3" fill="currentColor"/> :
                  <><rect x="9" y="2" width="6" height="13" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v4M9 22h6"/></>}
              </svg>
            </button>
            <button disabled={busy || expired || voice.listening || !text.trim()} className="primary"
              aria-busy={busy} aria-label={busy ? 'Ждём ответ' : 'Отправить'}>
              {!busy && <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 20V4m-7 7 7-7 7 7"/></svg>}
            </button>
          </footer>
        </form>
        <p id="status" role="status">{busy ? 'Ждём ответ…' : error &&
          <>{error.message} Сообщение сохранено.</>}</p>
        {expired && <button onClick={() => {reset(); setText(text)}}>
          Начать новую беседу с этим текстом
        </button>}
      </section>
      <Trajectory roles={roles}/>
    </main>
  </>
}

createRoot(document.getElementById('root')!).render(<App/>)
