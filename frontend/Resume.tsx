import {useEffect, useRef, useState} from 'react'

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

const prompt='Подбери карьерные направления по моему резюме. Если данных мало, задай вопрос.'
type Attachment={name:string,body?:string,error?:string,status:string}

export function useResume(draft:string) {
  const [file,setFile]=useState<File>()
  const [item,setItem]=useState<Attachment>()
  function attach(next?:File) {
    setFile(next)
    setItem(next ? {name:next.name,status:'Читаем файл…'} : undefined)
  }
  useEffect(()=>{
    if (!file) return
    const controller=new AbortController()
    const {signal}=controller
    const update=(fields:Partial<Attachment>)=>{
      if (!signal.aborted) setItem(prev=>prev && {...prev,...fields})
    }
    extract(file,signal,status=>update({status})).then(raw=>{
      if (signal.aborted) return
      if (raw.length>100000 || /-----BEGIN [\w ]*PRIVATE KEY-----/.test(raw))
        return update({error:'Выберите другой документ без секретных данных.'})
      const body=raw.replace(contact,' ').replace(/[ \t]+/g,' ').replace(/\n\s*\n/g,'\n').trim()
      if (!/\p{L}/u.test(body) || body.includes('\0')) return update({error:'Нет читаемого текста.'})
      if (body.length>50000) return update({error:'Выберите документ до 50 000 символов.'})
      if (healthReference(body)) return update({error:'Удалите сведения о здоровье из документа.'})
      update({body,status:professional.test(body)?'Готово':'Проверьте, что файл содержит резюме'})
    }).catch(e=>update({error:/^(Размер файла|Выберите )/.test(e?.message)?e.message:'Не удалось прочитать файл. Проверьте формат и пароль.'}))
    return ()=>controller.abort()
  },[file])
  const prefix=[draft.trim(),prompt].filter(Boolean).join('\n\n')+'\n\n'
  const limit=4000-prefix.length
  const body=item?.body??''
  const short=body.length>limit
  const blocked=!!item && (!body || limit<Math.min(150,body.length))
  const message=blocked?'':prefix+(short?shorten(body,limit):body)
  const status=item?.error || (!body?item?.status:blocked?'Сократите сообщение':
    short?'Отправим выбранные фрагменты до лимита чата':item?.status)
  return {item,attach,blocked,message,status}
}

export function FileCard({name,status,remove}:{name:string,status?:string,remove?:()=>void}) {
  return <span className="file-card">
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden="true">
      <path d="M6 2h8l5 5v13a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2ZM14 2v6h5M8 13h7M8 17h5"/>
    </svg>
    <span><bdi title={name}>{name}</bdi>{status && <small role="status">{status}</small>}</span>
    {remove && <button type="button" aria-label="Удалить файл" onClick={remove}>×</button>}
  </span>
}

export function Resume({disabled,attach}:{disabled:boolean,attach:(file:File)=>void}) {
  const picker=useRef<HTMLInputElement>(null)
  return <>
    <input hidden ref={picker} type="file" accept={formats} onChange={e=>{
      const file=e.target.files?.[0]
      if (file) attach(file)
      e.target.value=''
    }}/>
    <button type="button" className="clip" title="Добавить резюме · PDF, DOC, DOCX, XLSX, PPTX, CSV, TXT, PNG, JPG до 10 МБ"
      aria-label="Добавить резюме" disabled={disabled} onClick={()=>picker.current?.click()}>
      <svg viewBox="0 0 24 24" fill="none" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
        <path d="M21 11 12 20a6 6 0 0 1-8.5-8.5l9-9a4 4 0 0 1 5.7 5.7l-9 9a2 2 0 0 1-2.8-2.8L15 6"/>
      </svg>
    </button>
  </>
}
