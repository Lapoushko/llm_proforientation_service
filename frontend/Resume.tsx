import {useEffect, useRef, useState} from 'react'
import {createPortal} from 'react-dom'
import {healthReference} from './privacy'

import {extract,formats} from './resumeReader'

const professional = /опыт|навык|образован|проект|работал|курс|стажиров|разработ|анализ|достижен|университет|experience|skill|education|project|python|excel|sql|java|figma|портфолио/i

function shorten(value:string,limit:number) {
  const parts=value.split(/\n+|(?<=[.!?])\s+/).flatMap(line=>line.match(/.{1,350}(?:\s|$)|.{1,350}/gu)??[])
  const ranked=parts.map((text,i)=>({text,i,score:Number(professional.test(text))}))
    .sort((a,b)=>b.score-a.score)
  let left=limit
  return ranked.filter(({text})=>{
    if (text.length+1>left) return false
    left-=text.length+1
    return true
  }).sort((a,b)=>a.i-b.i).map(p=>p.text).join('\n') || value.slice(0,limit)
}
const contact = /[^\s@]{1,128}@[^\s@]+|(?:\+?\d[\s().-]*){10,}|https?:\/\/\S+|@\w+/gi

function Preview({file,draft,close,add}:{file:File,draft:string,close:()=>void,add:(value:string)=>void}) {
  const ref = useRef<HTMLDialogElement>(null)
  const [value,setValue] = useState('')
  const [error,setError] = useState('')
  const [loading,setLoading] = useState(true)
  const [status,setStatus] = useState('Читаем файл…')
  const [original,setOriginal] = useState('')
  useEffect(()=>{
    const controller=new AbortController()
    ref.current?.showModal()
    let active = true
    extract(file,controller.signal,setStatus).then(raw=>{
      if (!active) return
      if (raw.length>100000) {setError("Слишком много текста. Выберите сокращённое резюме.");return}
      const text = raw.replace(contact,' ').replace(/[ \t]+/g,' ').replace(/\n\s*\n/g,'\n').trim()
      if (!/\p{L}/u.test(text) || text.includes('\0')) {
        setError('Не найден текст. Попробуйте более чёткий скан или вставьте текст вручную.')
      } else if (text.length>50000) setError('Слишком много текста. Выберите сокращённое резюме.')
      else setValue(text)
    }).catch(e=>{
      if (active) setError(/^(Размер файла|Выберите )/.test(e.message) ? e.message :
        'Не удалось прочитать файл. Проверьте формат и пароль или вставьте текст вручную.')
    }).finally(()=>{if(active)setLoading(false)})
    return ()=>{active=false;controller.abort()}
  },[file])
  const message = [draft.trim(),'Подбери карьерные направления по моему резюме. Если данных мало, задай вопрос.',value.trim()].filter(Boolean).join('\n\n')
  const excess = message.length-4000
  return createPortal(<dialog className="resume" ref={ref} onCancel={close} aria-label="Резюме">
    <h2>Резюме и портфолио</h2>
    {loading ? <p role="status">{status}</p> : error ? <p role="alert">{error}</p> : <>
      <p>Файл остаётся на устройстве. После отправки сообщения ИИ получит текст. Удалите ФИО, контакты, адрес и сведения о здоровье. Проверьте распознавание и личные данные, включая скрытые листы таблиц.</p>
      {!professional.test(value) && <p role="status">Не удалось определить опыт или навыки. Проверьте документ и добавьте описание своих задач.</p>}
      <textarea aria-label="Текст резюме" value={value} onChange={e=>setValue(e.target.value)}/>
      <p role="status">{excess>0 ? 'Сократите текст на '+excess+' симв.' : 'С учётом черновика и запроса — '+message.length+' из 4000'}</p>
      {excess>0 && value.length-excess>100 && <button onClick={()=>{
        setOriginal(original || value)
        setValue(shorten(value,value.length-excess))
      }}>Отобрать фрагменты об опыте и навыках</button>}
      {original && <button onClick={()=>{setValue(original);setOriginal('')}}>Вернуть полный текст</button>}
      {healthReference(value) && <p role="alert">Удалите сведения о здоровье.</p>}
      <button className="primary" disabled={!value.trim() || excess>0 || healthReference(value)}
        onClick={()=>{add(message);close()}}>Добавить в сообщение</button>
    </>}
    <button onClick={close}>Отмена</button>
  </dialog>,document.body)
}

export function Resume({disabled,draft,add}:{disabled:boolean,draft:string,add:(value:string)=>void}) {
  const picker = useRef<HTMLInputElement>(null)
  const [file,setFile] = useState<File>()
  return <>
    <input hidden ref={picker} type="file" accept={formats} onChange={e=>{
      setFile(e.target.files?.[0])
      e.target.value=''
    }}/>
    <button type="button" className="clip" title="Добавить резюме · PDF, DOC, DOCX, XLSX, PPTX, CSV, TXT, PNG, JPG до 10 МБ"
      aria-label="Добавить резюме" disabled={disabled} onClick={()=>picker.current?.click()}>
      <svg viewBox="0 0 24 24" fill="none" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
        <path d="M21 11 12 20a6 6 0 0 1-8.5-8.5l9-9a4 4 0 0 1 5.7 5.7l-9 9a2 2 0 0 1-2.8-2.8L15 6"/>
      </svg>
    </button>
    {file && <Preview file={file} draft={draft} close={()=>setFile(undefined)} add={add}/>}
  </>
}
