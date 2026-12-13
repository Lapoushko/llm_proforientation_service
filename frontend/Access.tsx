import {useState} from 'react'

import {mock} from './api'

export function AnalyticsChoice({enabled,change}:{enabled:boolean;change:(on:boolean)=>void}) {
  if (mock) return null
  return <label className="analytics"><input type="checkbox" checked={enabled}
    onChange={e=>change(e.target.checked)}/>
    <span>Разрешить аналитику действий (18+)
      <small>Передаём только названия действий, включая оценки, клики и использование диктовки. Без текста и звука. Можно отказаться в любой момент без потери функций.</small>
    </span>
  </label>
}

export function Access({start}:{start:(minor:boolean,allow?:boolean)=>void}) {
  const [analytics,setAnalytics] = useState(false)
  const [minor,choose] = useState(false)
  return <section className="chat access" aria-labelledby="access-title">
    <h1>Карьерный помощник</h1>
    <h2 id="access-title">{minor ? 'Согласие представителя' : 'Выберите возрастную группу'}</h2>
    {!minor ? <>
      <p>Поможем выбрать профессию по интересам и навыкам. Дата рождения не нужна.</p>
      <AnalyticsChoice enabled={analytics} change={setAnalytics}/>
      <div className="choices">
        <button id="adult" className="primary" onClick={()=>start(false,analytics)}>Мне есть 18</button>
        <button id="minor" onClick={()=>{setAnalytics(false);choose(true)}}>Мне нет 18</button>
      </div>
    </> : <Consent accept={()=>start(true)} decline={()=>choose(false)}/>}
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
  if (status === 'ready') return 'Посмотри, какие профессии тебе подходят. Выбери одну и попробуй первый шаг.'
  if (status === 'insufficient_catalog') return 'Такого варианта пока нет. Что ещё тебе интересно?'
  if (/какие инструменты вы пробовали/i.test(message)) return 'С какими программами ты уже работал или работала?'
  return message.replace(/Расскажите/gi,'Расскажи').replace(/Уточните/gi,'Скажи')
    .replace(/какими навыками вы обладаете/gi,'что ты уже умеешь')
    .replace(/профессиональные предпочтения/gi,'интересы в работе')
    .replace(/компетенции/gi,'навыки')
}
