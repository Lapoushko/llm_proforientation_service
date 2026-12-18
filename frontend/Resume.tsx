import {createPortal} from 'react-dom'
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
type Attachment={file:File,body?:string,error?:string,status:string}
const mb=1024*1024

export function useResume(draft:string) {
  const [items,setItems]=useState<Attachment[]>([])
  const [warning,warn]=useState('')
  function attach(files:File[]) {
    const next=[...items.map(item=>item.file),...files]
    if (next.length>5) return warn('Можно прикрепить до 5 файлов.')
    if (files.some(f=>f.size>10*mb)) return warn('Один файл может занимать до 10 МБ.')
    if (next.reduce((sum,f)=>sum+f.size,0)>25*mb) return warn('Общий размер файлов ограничен 25 МБ.')
    warn('')
    setItems(prev=>[...prev,...files.map(file=>({file,status:'В очереди…'}))])
  }
  function remove(file?:File) {
    warn('')
    setItems(prev=>prev.filter(item=>file && item.file!==file))
  }
  // Run only one OCR worker at a time, even for a batch of scans.
  const file=items.find(item=>!item.body && !item.error)?.file
  useEffect(()=>{
    if (!file) return
    const controller=new AbortController()
    const {signal}=controller
    const update=(fields:Partial<Attachment>)=>{
      if (!signal.aborted) setItems(prev=>prev.map(item=>item.file===file?{...item,...fields}:item))
    }
    update({status:"Читаем файл…"})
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
  const request=items.length>1 ? 'Подбери карьерные направления по всем моим документам. Если данных мало, задай вопрос.' : prompt
  const prefix=[draft.trim(),request].filter(Boolean).join('\n\n')+'\n\n'
  const bodies=items.map(item=>item.body??'')
  const labels=items.map((_,i)=>items.length>1?'Документ '+(i+1)+'\n':'')
  let left=4000-prefix.length-labels.join('').length-2*(items.length-1)
  const tooLong=left<bodies.reduce((sum,b)=>sum+Math.min(150,b.length),0)
  const blocked=tooLong || items.some(item=>!item.body)
  const parts:string[]=[]
  if (!blocked) {
    // Allocate short files first so long files can share the unused space.
    const order=bodies.map((_,i)=>i).sort((a,b)=>bodies[a].length-bodies[b].length)
    order.forEach((i,n)=>{
      const limit=Math.floor(left/(order.length-n))
      const body=bodies[i]
      const text=body.length>limit?shorten(body,limit):body
      left-=text.length
      parts[i]=labels[i]+text
    })
  }
  return {items,attach,remove,blocked,message:prefix+parts.join('\n\n'),warning,tooLong}
}

function previewMime(name:string) {
  switch(name.split('.').pop()?.toLowerCase()) {
    case 'pdf': return 'application/pdf'
    case 'png': return 'image/png'
    case 'jpg':
    case 'jpeg': return 'image/jpeg'
    default: return ''
  }
}

function downloadOriginal(file:File) {
  const link=document.createElement('a')
  link.href=URL.createObjectURL(file.slice(0,file.size,'application/octet-stream'))
  link.download=file.name
  link.click()
  window.setTimeout(()=>URL.revokeObjectURL(link.href),30000)
}

function FilePreview({file,close}:{file:File,close:()=>void}) {
  const ref=useRef<HTMLDialogElement>(null)
  const [url,setUrl]=useState('')
  const mime=previewMime(file.name)
  useEffect(()=>{
    ref.current?.showModal()
    const src=URL.createObjectURL(file.slice(0,file.size,mime))
    setUrl(src)
    return ()=>URL.revokeObjectURL(src)
  },[file,mime])
  return createPortal(<dialog className="file-preview" ref={ref} aria-label={file.name} onClose={close}>
    <div><strong>{file.name}</strong>
      <button type="button" aria-label="Закрыть просмотр" onClick={()=>ref.current?.close()}>×</button>
    </div>
    {url && (mime==='application/pdf' ? <iframe title={file.name} src={url}/> :
      <img src={url} alt={file.name}/>)}
    {url && <a href={url} download={file.name}>Скачать оригинал</a>}
  </dialog>,document.body)
}

export function FileCard({file,status,remove}:{file:File,status?:string,remove?:()=>void}) {
  const [open,setOpen]=useState(false)
  const name=file.name
  const preview=!!previewMime(name)
  const action=(preview?"Открыть ":"Скачать оригинал ")+name
  return <span className="file-card">
    <button type="button" className="file-open" aria-label={action} title={action} aria-haspopup={preview?"dialog":undefined}
      onClick={()=>preview?setOpen(true):downloadOriginal(file)}>
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden="true">
      <path d="M6 2h8l5 5v13a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2ZM14 2v6h5M8 13h7M8 17h5"/>
    </svg>
    <span><bdi>{name}</bdi>{status && <small role="status">{status}</small>}</span>
    </button>
    {open && <FilePreview file={file} close={()=>setOpen(false)}/>}
    {remove && <button type="button" className="file-remove" aria-label="Удалить файл" onClick={remove}>×</button>}
  </span>
}

export function Resume({disabled,attach}:{disabled:boolean,attach:(files:File[])=>void}) {
  const picker=useRef<HTMLInputElement>(null)
  return <>
    <input hidden multiple ref={picker} type="file" accept={formats} onChange={e=>{
      const files=Array.from(e.target.files??[])
      if (files.length) attach(files)
      e.target.value=''
    }}/>
    <button type="button" className="clip" title="Добавить резюме · PDF, DOC, DOCX, XLSX, PPTX, CSV, TXT, PNG, JPG · до 5 файлов, 10 МБ каждый, всего 25 МБ"
      aria-label="Добавить резюме" disabled={disabled} onClick={()=>picker.current?.click()}>
      <svg viewBox="0 0 24 24" fill="none" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
        <path d="M21 11 12 20a6 6 0 0 1-8.5-8.5l9-9a4 4 0 0 1 5.7 5.7l-9 9a2 2 0 0 1-2.8-2.8L15 6"/>
      </svg>
    </button>
  </>
}
