import {useRef,useState} from 'react'
import {ApiError,request,type Entry,type Hypothesis} from './api'

function material(entry:Entry) {
  return entry.link_kind==='platform' ? entry.title+' — '+entry.url : entry.title
}

function letter(roles:Hypothesis[]) {
  return roles.map((h,i)=>[
    (i+1)+'. '+material(h.role),
    h.reason,
    ...(h.skill_gaps.length ? ['Что подтянуть — '+h.skill_gaps.join(', ')] : []),
    'Ближайшие шаги',
    ...h.steps.map(s=>'• '+material(s.item)+' — '+s.why)
  ].join('\r\n')).join('\r\n\r\n')
}

export function EmailResults({roles,session}:{roles:Hypothesis[],session:string}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const address = useRef<HTMLInputElement>(null)
  const preview = useRef<HTMLDivElement>(null)
  const [status,setStatus] = useState('')
  const [sending,setSending]=useState(false)
  const [sent,setSent]=useState(false)
  const body = letter(roles)
  async function send() {
    if (sending || sent) return
    const recipient=address.current!.value.trim()
    setSending(true)
    setStatus('')
    try {
      const hash=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(body))
      const digest=Array.from(new Uint8Array(hash),n=>n.toString(16).padStart(2,'0')).join('')
      const reply=await request('map/email',{
        method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({session_id:session,recipient,digest})
      })
      if (reply.accepted!==true) throw Error()
      setSent(true)
      setStatus('Почтовый сервер принял письмо. Проверьте входящие и папку «Спам».')
    } catch (e) {
      setStatus(e instanceof ApiError ? e.message : 'Не удалось подтвердить отправку. Проверьте почту.')
    } finally {setSending(false)}
  }
  async function copy() {
    try {
      await navigator.clipboard.writeText(body)
      if (dialog.current?.open) setStatus('Текст карты скопирован.')
    } catch {
      preview.current?.focus()
      if (preview.current) window.getSelection()?.selectAllChildren(preview.current)
      setStatus('Скопируйте выделенный текст вручную.')
    }
  }
  return <>
    <button className="email-results" aria-haspopup="dialog" onClick={()=>dialog.current?.showModal()}>
      <svg viewBox="0 0 24 24" aria-hidden="true"><rect x="2" y="5" width="20" height="14" rx="3"/><path d="m3 7 9 6 9-6"/></svg>
      Отправить карту на почту
    </button>
    <dialog className="email-dialog" ref={dialog} aria-labelledby="email-title" onCancel={e=>{if(sending)e.preventDefault()}} onClose={()=>{
      setSent(false)
      if (address.current) address.current.value=''
      setStatus('')
    }}>
      <form autoComplete="off" onSubmit={e=>{e.preventDefault();void send()}}>
        <h3 id="email-title">Карта развития на почту</h3>
        <p>Отправим все направления и шаги на указанный адрес через Yandex Cloud Postbox. История чата и файлы в письмо не войдут.</p>
        <label>Электронная почта
          <input disabled={sending || sent} ref={address} type="email" placeholder="name@example.com" required maxLength={254} autoComplete="off" onChange={()=>setStatus('')}/>
        </label>
        <div>Текст письма<div className="letter-preview" ref={preview} tabIndex={0} role="region" aria-label="Текст письма">{body}</div></div>
        <button className="compose" disabled={sending || sent}>{sending ? 'Отправляем…' : sent ? 'Письмо отправлено' : 'Отправить карту'}</button>
        <div className="email-actions">
          <button type="button" disabled={sending} onClick={copy}>Скопировать карту</button>
          <button type="button" disabled={sending} onClick={()=>dialog.current?.close()}>Закрыть</button>
        </div>
        <p role="status">{status}</p>
      </form>
    </dialog>
  </>
}
