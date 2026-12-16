import {useId, useLayoutEffect, useRef, useState} from 'react'

import {mock} from './api'
import studentGuide from './admin/student.pdf?url'

export function StudentGuide() {
  return <details className="student-guide">
    <summary>Как пользоваться «Пульсом»?</summary>
    <ol>
      <li>Выберите возрастную группу и ознакомьтесь с условиями.</li>
      <li>Нажмите вопрос под полем ввода, чтобы сразу отправить его. Или напишите свой вопрос и нажмите стрелку отправки.</li>
      <li>Расскажите об интересах и опыте. Не указывайте имя, контакты и сведения о здоровье.</li>
      <li>Сравните варианты на карте развития. Нажмите «Примерить роль» и выберите первый шаг.</li>
    </ol>
    <a href={studentGuide} download="Пульс-инструкция.pdf">Скачать инструкцию · PDF, 1 страница ↓</a>
  </details>
}

export function CareerTitle() {
  return <h1 className="career-title">
    <svg aria-hidden="true" viewBox="0 0 48 48" fill="url(#career-glow)">
      <linearGradient id="career-glow" x1="0" y1="1" x2="1" y2="0">
        <stop stopColor="#009aff"/>
        <stop offset="1" stopColor="#9041ff"/>
      </linearGradient>
      <path d="M24 4 Q26 22 44 24 Q26 26 24 44 Q22 26 4 24 Q22 22 24 4"/>
      <path d="M7 1 Q8 7 14 8 Q8 9 7 15 Q6 9 0 8 Q6 7 7 1 M41 33 Q42 39 48 40 Q42 41 41 47 Q40 41 34 40 Q40 39 41 33"/>
    </svg>
    <span>Карьерный <span className="career-accent">помощник</span></span>
  </h1>
}

export function AnalyticsChoice({enabled,change}:{enabled:boolean;change:(on:boolean)=>void}) {
  const [expanded, setExpanded] = useState(false)
  const descriptionId = useId()
  const anchor = useRef<HTMLDivElement>(null)
  const tooltip = useRef<HTMLElement>(null)

  useLayoutEffect(() => {
    const host = anchor.current
    const box = tooltip.current
    if (!expanded || !host || !box) return

    function position() {
      if (!host || !box) return
      const rect = host.getBoundingClientRect()
      const center = rect.left + rect.width / 2
      const left = Math.max(12, Math.min(center - box.offsetWidth / 2, innerWidth - box.offsetWidth - 12))
      box.style.left = (left - rect.left) + 'px'
      const below = innerHeight - rect.bottom
      const above = rect.top >= box.scrollHeight + 24 || rect.top >= below
      box.dataset.side = above ? 'above' : 'below'
      box.style.maxHeight = Math.max(60, (above ? rect.top : below) - 24) + 'px'
    }
    function dismiss(event: PointerEvent) {
      if (!host?.contains(event.target as Node)) setExpanded(false)
    }
    function escape(event: KeyboardEvent) {
      if (event.key === 'Escape') {
        event.stopPropagation()
        setExpanded(false)
      }
    }
    position()
    window.addEventListener('resize', position)
    window.addEventListener('scroll', position, true)
    document.addEventListener('pointerdown', dismiss)
    document.addEventListener('keydown', escape, true)
    return () => {
      window.removeEventListener('resize', position)
      window.removeEventListener('scroll', position, true)
      document.removeEventListener('pointerdown', dismiss)
      document.removeEventListener('keydown', escape, true)
    }
  }, [expanded])
  if (mock) return null
  return <div className="analytics">
    <label>
      <input type="checkbox" checked={enabled} aria-describedby={descriptionId}
        onChange={e => change(e.target.checked)}/>
      Разрешить аналитику (18+)
    </label>
    <div className="analytics-info" ref={anchor}
      onPointerEnter={e => { if (e.pointerType === 'mouse') setExpanded(true) }}
      onPointerLeave={e => { if (e.pointerType === 'mouse') setExpanded(false) }}
      onBlur={() => setExpanded(false)}>
      <button type="button" aria-label="Какие данные собираются" aria-expanded={expanded}
        aria-describedby={descriptionId} aria-controls={descriptionId}
        onFocus={e => { if (e.currentTarget.matches(':focus-visible')) setExpanded(true) }}
        onClick={() => {
          if (matchMedia('(hover: hover)').matches) setExpanded(true)
          else setExpanded(!expanded)
        }}>
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor"
          strokeWidth="2" strokeLinecap="round" aria-hidden="true">
          <circle cx="12" cy="12" r="9"/>
          <path d="M12 11v5M12 8h.01"/>
        </svg>
      </button>
      <small ref={tooltip} id={descriptionId} role="tooltip" aria-hidden={!expanded}>Передаём только названия действий, включая оценки, клики и использование диктовки. Без текста и звука. Можно отказаться в любой момент без потери функций.</small>
    </div>
  </div>
}

export type Stage = '' | 'applicant' | 'student'

export function Access({start}:{start:(minor:boolean,stage:Stage,allow?:boolean)=>void}) {
  const [stage,setStage] = useState<Stage>('')
  const [analytics,setAnalytics] = useState(false)
  const [minor,choose] = useState(false)
  return <section className="chat access" aria-labelledby="access-title">
    <CareerTitle/>
    <StudentGuide/>
    <h2 id="access-title">{minor ? 'Согласие представителя' : 'Выберите возрастную группу'}</h2>
    {!minor ? <>
      <p>Поможем выбрать профессию по интересам и навыкам. Дата рождения не нужна.</p>
      <label className="study-stage">Этап учёбы (по желанию)
        <select value={stage} onChange={e=>setStage(e.target.value as Stage)}>
          <option value="">Не указывать</option>
          <option value="applicant">Абитуриент</option>
          <option value="student">Студент</option>
        </select>
        <small>Выбор меняет подсказки в чате. Ассистент узнает об учёбе, только если вы напишете об этом.</small>
      </label>
      <AnalyticsChoice enabled={analytics} change={setAnalytics}/>
      <div className="choices">
        <button id="adult" className="primary" onClick={()=>start(false,stage,analytics)}>Мне есть 18</button>
        <button id="minor" onClick={()=>{setAnalytics(false);choose(true)}}>Мне нет 18</button>
      </div>
    </> : <Consent accept={()=>start(true,stage)} decline={()=>choose(false)}/>}
    <p className="hint">Выбор действует до конца беседы. В открытом профиле он не появится.</p>
  </section>
}

export function Consent({accept,decline}:{accept:()=>void;decline:()=>void}) {
  const [agreed,agree] = useState(false)
  return <>
      <p>Попроси родителя или законного представителя прочитать этот текст.</p>
      <form onSubmit={e=>{e.preventDefault(); if (agreed) accept()}}>
        <p>Чат отправляет сообщения серверу и сервису ИИ для подбора профессий. Не указывайте имя, контакты и сведения о здоровье. Голосовой ввод отключён.</p>
        <label><input autoFocus type="checkbox" required checked={agreed}
          onChange={e=>agree(e.target.checked)}/>
          Я родитель или законный представитель и разрешаю ребёнку участвовать в этой беседе.</label>
        <button id="accept" className="primary" disabled={!agreed}>Начать беседу</button>
        <button type="button" onClick={decline}>Отказаться и вернуться</button>
      </form>
  </>
}

export function simpleReply(status:string, message:string) {
  if (status === 'ready') return 'Вот варианты, которые можно попробовать. Выбери одну и попробуй первый шаг.'
  if (status === 'insufficient_catalog') return 'Пока не удалось найти подходящие варианты в каталоге. Что ещё тебе интересно?'
  if (/какие инструменты вы пробовали/i.test(message)) return 'С какими программами ты уже работал или работала?'
  return message.replace(/что вы уже пробовали/gi,'что ты уже пробовал или пробовала')
    .replace(/Расскажите/gi,'Расскажи').replace(/Уточните/gi,'Скажи')
    .replace(/какими навыками вы обладаете/gi,'что ты уже умеешь')
    .replace(/профессиональные предпочтения/gi,'интересы в работе')
    .replace(/компетенции/gi,'навыки')
    .replace(/Какие задачи вам нравятся/gi,'Какие дела тебе нравятся')
    .replace(/что для вас важно/gi,'что для тебя важно')
    .replace(/чем вы увлекаетесь/gi,'что тебе нравится делать')
    .replace(/какой у вас опыт/gi,'что ты уже пробовал или пробовала')
}
