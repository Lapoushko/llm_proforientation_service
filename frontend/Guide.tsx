import {createContext, useContext, useEffect, useRef, useState} from 'react'
import {createPortal} from 'react-dom'
import './Guide.css'

export const GuideSettings = createContext({paused: false, large: false})

const lessons = [
  ['age', 'С чего начать', 'Выберите свою возрастную группу. Если вам нет 18 лет, попросите представителя прочитать условия и подтвердить согласие.'],
  ['chat', 'Как задать вопрос', 'Напишите, что вам нравится, и нажмите стрелку. Вопрос над полем ввода отправляется сразу. Не указывайте имя, контакты и сведения о здоровье.'],
  ['roles', 'Как сравнить профессии', 'Нажмите на название профессии, чтобы увидеть навыки и первые шаги. Чтобы узнать больше о профессии, откройте ссылку «Карточка прототипа».'],
  ['plan', 'Как составить план', 'На орбите «Анализ» выберите цель и отмечайте выполненные шаги. Через «Все орбиты» можно перейти к вакансиям и дополнительным ресурсам.'],
  ['export', 'Как скачать карту', 'Нажмите на значок скачивания вверху карты. Отметьте нужные профессии и выберите формат файла. Для всей карты есть кнопка «Скачать PDF» над чатом.']
] as const

type Topic = typeof lessons[number][0]

export function Guide({topic}: {topic: Topic}) {
  const {paused, large} = useContext(GuideSettings)
  const [index, setIndex] = useState<number | null>(null)
  const trigger = useRef<HTMLButtonElement>(null)
  const panel = useRef<HTMLDivElement>(null)
  const open = index !== null
  const [file, title, description] = lessons[index ?? 0]

  function close() {
    setIndex(null)
    requestAnimationFrame(() => trigger.current?.focus({preventScroll:true}))
  }

  useEffect(() => {
    if (!open) return
    panel.current?.focus({preventScroll:true})
    function dismiss(event: PointerEvent) {
      if (!panel.current?.parentElement?.contains(event.target as Node)) setIndex(null)
    }
    function escape(event: KeyboardEvent) {
      if (event.key === 'Escape') {
        event.stopImmediatePropagation()
        close()
      }
    }
    document.addEventListener('pointerdown', dismiss)
    window.addEventListener('keydown', escape, true)
    return () => {
      document.removeEventListener('pointerdown', dismiss)
      window.removeEventListener('keydown', escape, true)
    }
  }, [open])

  return createPortal(<div id="guide-root" className={large ? 'large' : ''}>
    <button className="guide-launch" aria-label="Как пользоваться «Пульсом»?" aria-expanded={open}
      ref={trigger} hidden={open} onClick={() => setIndex(lessons.findIndex(([id]) => id === topic))}>?</button>
    {index !== null && <div role="dialog" ref={panel} tabIndex={-1} aria-label="Как пользоваться Пульсом" className="guide-panel">
      <div className="guide-row">
        <span>Как пользоваться «Пульсом»?</span>
        <button aria-label="Закрыть подсказку" onClick={close}>×</button>
      </div>
      <picture key={file}>
        <source media="(prefers-reduced-motion: reduce)" srcSet={'/guide/'+file+'.png'}/>
        <img src={'/guide/'+file+(paused ? '.png' : '.gif')} alt="" width="630" height="396"/>
      </picture>
      <div aria-live="polite" aria-atomic="true">
        <h2>{title}</h2>
        <p>{description}</p>
      </div>
      <div className="guide-row guide-nav">
        <button onClick={()=>setIndex((index+lessons.length-1)%lessons.length)}>← Назад</button>
        <span>{index+1} из {lessons.length}</span>
        <button onClick={()=>setIndex((index+1)%lessons.length)}>Далее →</button>
      </div>
    </div>}
  </div>, document.body)
}
