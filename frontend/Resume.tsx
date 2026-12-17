import {useEffect, useRef, useState} from 'react'
import {createPortal} from 'react-dom'
import {healthReference} from './privacy'

async function extract(file:File) {
  if (file.size > 5*1024*1024) throw Error('Размер файла превышает 5 МБ.')
  const bytes = new Uint8Array(await file.arrayBuffer())
  const format = file.name.split('.').pop()?.toLowerCase()
  if (format==='txt') return new TextDecoder('utf-8',{fatal:true}).decode(bytes)
  if (format==='docx') {
    const {unzipSync} = await import('fflate')
    const name = 'word/document.xml'
    const xml = unzipSync(bytes,{filter:entry=>entry.name===name && entry.originalSize<=4*1024*1024})[name]
    if (!xml) throw Error()
    const doc = new DOMParser().parseFromString(new TextDecoder().decode(xml),'application/xml')
    if (doc.querySelector('parsererror')) throw Error()
    const ns = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
    return Array.from(doc.getElementsByTagNameNS(ns,'p'),p=>
      Array.from(p.getElementsByTagNameNS(ns,'t'),t=>t.textContent).join('')
    ).join('\n')
  }
  if (format!=='pdf') throw Error('Выберите PDF, DOCX или TXT.')
  const pdf = await import('pdfjs-dist')
  pdf.GlobalWorkerOptions.workerSrc = (await import('pdfjs-dist/build/pdf.worker.min.mjs?url')).default
  const task = pdf.getDocument({data:bytes, useSystemFonts:true})
  try {
    const doc = await task.promise
    if (doc.numPages>15) throw Error('Выберите PDF до 15 страниц.')
    const pages = []
    for (let i=1;i<=doc.numPages;i++) {
      const page = await doc.getPage(i)
      const content = await page.getTextContent()
      pages.push(content.items.map(item=>'str' in item ? item.str+(item.hasEOL?'\n':' ') : '').join(''))
      page.cleanup()
    }
    return pages.join('\n')
  } finally { await task.destroy() }
}

const contact = /[^\s@]+@[^\s@]+|(?:\+?\d[\s().-]*){10,}|https?:\/\/\S+|@\w+/gi

function Preview({file,draft,close,add}:{file:File,draft:string,close:()=>void,add:(value:string)=>void}) {
  const ref = useRef<HTMLDialogElement>(null)
  const [value,setValue] = useState('')
  const [error,setError] = useState('')
  const [loading,setLoading] = useState(true)
  useEffect(()=>{
    ref.current?.showModal()
    let active = true
    extract(file).then(raw=>{
      if (!active) return
      const text = raw.replace(contact,' ').replace(/[ \t]+/g,' ').replace(/\n\s*\n/g,'\n').trim()
      if (!/\p{L}/u.test(text) || text.includes('\0')) {
        setError('Не найден текст. Для скана сначала распознайте текст или вставьте его вручную.')
      } else if (text.length>50000) setError('Слишком много текста. Выберите сокращённое резюме.')
      else setValue(text)
    }).catch(e=>{
      if (active) setError(/^(Размер файла|Выберите )/.test(e.message) ? e.message :
        'Не удалось прочитать файл. Проверьте формат и пароль или вставьте текст вручную.')
    }).finally(()=>{if(active)setLoading(false)})
    return ()=>{active=false}
  },[file])
  const message = [draft.trim(),'Подбери карьерные направления по моему резюме. Если данных мало, задай вопрос.',value.trim()].filter(Boolean).join('\n\n')
  const excess = message.length-4000
  return createPortal(<dialog className="resume" ref={ref} onCancel={close} aria-label="Резюме">
    <h2>Резюме</h2>
    {loading ? <p role="status">Читаем файл…</p> : error ? <p role="alert">{error}</p> : <>
      <p>Файл остаётся на устройстве. После отправки сообщения ИИ получит текст. Удалите ФИО, контакты, адрес и сведения о здоровье. Автоматическая очистка может пропустить их.</p>
      <textarea aria-label="Текст резюме" value={value} onChange={e=>setValue(e.target.value)}/>
      <p role="status">{excess>0 ? 'Сократите текст на '+excess+' симв.' : 'С учётом черновика и запроса — '+message.length+' из 4000'}</p>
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
    <input hidden ref={picker} type="file" accept=".pdf,.docx,.txt" onChange={e=>{
      setFile(e.target.files?.[0])
      e.target.value=''
    }}/>
    <button type="button" className="clip" title="Добавить резюме · PDF, DOCX, TXT до 5 МБ"
      aria-label="Добавить резюме" disabled={disabled} onClick={()=>picker.current?.click()}>
      <svg viewBox="0 0 24 24" fill="none" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
        <path d="M21 11 12 20a6 6 0 0 1-8.5-8.5l9-9a4 4 0 0 1 5.7 5.7l-9 9a2 2 0 0 1-2.8-2.8L15 6"/>
      </svg>
    </button>
    {file && <Preview file={file} draft={draft} close={()=>setFile(undefined)} add={add}/>}
  </>
}
