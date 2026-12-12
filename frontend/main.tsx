import {useEffect, useRef, useState, Fragment} from 'react'
import {createRoot} from 'react-dom/client'
import {chat, details, labels, mock, type Role} from './api'
import './style.css'

const greeting = {text:'Какие задачи вам нравятся?', mine:false}
const example = 'Мне нравится искать закономерности в данных. С чего начать?'

function Card({path, close}: {path:string; close:()=>void}) {
  const ref = useRef<HTMLDialogElement>(null)
  const [item, setItem] = useState<Awaited<ReturnType<typeof details>>>()
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    ref.current?.showModal()
    details(path).then(setItem).catch(() => setFailed(true))
  }, [path])
  return <dialog ref={ref} onClose={close} aria-label="Карточка прототипа">
    <button id="close" onClick={() => ref.current?.close()}>Закрыть ×</button>
    <article aria-live="polite">{item ? <>
      <b>Карточка прототипа</b><h3>{item.title}</h3>
      <p>{item.description}</p><small>{item.source}</small>
    </> : failed ? 'Карточка недоступна. Закройте окно и попробуйте снова.' : 'Загружаем карточку…'}</article>
  </dialog>
}

function Trajectory({roles}: {roles:Role[]}) {
  const [path,setPath] = useState('')
  return <section>
    <h2>Карта развития</h2>
    <div id="map" aria-live="polite">
      {!roles.length && <p>Здесь появятся подходящие роли и первые шаги, когда мы уточним ваши интересы и опыт.</p>}
      {roles.map((role,i) => <article key={i}>
        <h3>{role.title}</h3><p>{role.reason}</p>
        <b>Что подтянуть</b><p>{role.skill_gaps.join(' · ') || 'Пробелы не указаны'}</p>
        <b>Ближайшие шаги</b>
        {role.steps.map(({title,url,link_kind},j) => <Fragment key={j}>
          <div>{title}</div>
          {url && link_kind === 'prototype' && <button onClick={() => setPath(url)}>Карточка прототипа</button>}
          {url && link_kind === 'platform' && /^https:\/\//i.test(url) &&
            <a href={url} target="_blank" rel="noopener noreferrer">Открыть в Пульсе ↗</a>}
        </Fragment>)}
      </article>)}
    </div>
    {path && <Card path={path} close={() => setPath('')}/>}
  </section>
}

function App() {
  const [messages,setMessages] = useState([greeting])
  const [text,setText] = useState('')
  const [session,setSession] = useState('')
  const [demo,setDemo] = useState(false)
  const [busy,setBusy] = useState(false)
  const [error,setError] = useState(false)
  const [roles,setRoles] = useState<Role[]>([])
  const log = useRef<HTMLDivElement>(null)
  const lock = useRef(false)
  const input = useRef<HTMLTextAreaElement>(null)
  useEffect(() => {
    if (log.current) log.current.scrollTop = log.current.scrollHeight
  }, [messages])
  useEffect(() => {
    if (!busy) input.current?.focus({preventScroll:true})
  }, [busy])

  function reset(isDemo = false) {
    setSession('')
    setMessages([greeting])
    setRoles([])
    setError(false)
    setDemo(isDemo)
    setText(isDemo ? example : '')
  }

  async function send(startDemo = false) {
    const message = startDemo ? example : text.trim()
    if (!message || lock.current) return
    lock.current = true
    if (startDemo) reset(true)
    setBusy(true)
    setError(false)
    try {
      const reply = await chat(message, startDemo ? '' : session, startDemo || demo)
      setSession(reply.session_id)
      setMessages(prev => [...prev, {text:message,mine:true},
        {text:labels[reply.status] + '\n' + reply.message,mine:false}])
      if (reply.status === 'ready' && reply.roles) setRoles(reply.roles)
      setText('')
    } catch {
      setError(true)
    } finally {
      lock.current = false
      setBusy(false)
    }
  }

  return <>
    <header><strong>∿ Пульс</strong>
      <span>{mock ? 'Разработка · синтетические данные' : 'API'}{demo && ' · синтетический профиль'}</span>
      <button id="reset" disabled={busy} onClick={() => reset()}>＋ Новая беседа</button>
    </header>
    <main>
      <section>
        <h1>Карьерный помощник</h1>
        <div id="log" ref={log} role="log">{messages.map((m,i) =>
          <p key={i} className={m.mine ? 'mine' : ''}>{m.text}</p>)}</div>
        <form onSubmit={e => {e.preventDefault(); send()}}>
          <textarea ref={input} value={text} disabled={busy} onChange={e => setText(e.target.value)}
            aria-label="Сообщение" placeholder="Что вам интересно?" required maxLength={4000}
            onKeyDown={e => {
              if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
                e.preventDefault()
                send()
              }
            }}/>
          <footer>
            <button type="button" disabled={busy} id="demo" onClick={() => send(true)}>Начать демо</button>
            <button disabled={busy || !text.trim()} className="primary">Отправить ↑</button>
          </footer>
        </form>
        <p id="status" role="status">{busy ? 'Ждём ответ…' : error &&
          'Не удалось получить ответ. Сообщение сохранено. Нажмите «Отправить» ещё раз.'}</p>
      </section>
      <Trajectory roles={roles}/>
    </main>
  </>
}

createRoot(document.getElementById('root')!).render(<App/>)
