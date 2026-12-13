import {useState} from 'react'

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

export function AnalyticsChoice({enabled,change}:{enabled:boolean;change:(on:boolean)=>void}) {
  if (mock) return null
  return <label className="analytics"><input type="checkbox" checked={enabled}
    onChange={e=>change(e.target.checked)}/>
    <span>Разрешить аналитику действий (18+)
      <small>Передаём только названия действий, включая оценки, клики и использование диктовки. Без текста и звука. Можно отказаться в любой момент без потери функций.</small>
    </span>
  </label>
}

export type Stage = '' | 'applicant' | 'student'

export function Access({start}:{start:(minor:boolean,stage:Stage,allow?:boolean)=>void}) {
  const [stage,setStage] = useState<Stage>('')
  const [analytics,setAnalytics] = useState(false)
  const [minor,choose] = useState(false)
  return <section className="chat access" aria-labelledby="access-title">
    <h1>Карьерный помощник</h1>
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
