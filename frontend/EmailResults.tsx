import {useRef,useState} from 'react'
import type {Entry,Hypothesis} from './api'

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

export function EmailResults({roles}:{roles:Hypothesis[]}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const address = useRef<HTMLInputElement>(null)
  const preview = useRef<HTMLDivElement>(null)
  const [status,setStatus] = useState('')
  const body = letter(roles)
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
    <dialog className="email-dialog" ref={dialog} aria-labelledby="email-title" onClose={()=>{
      if (address.current) address.current.value=''
      setStatus('')
    }}>
      <form autoComplete="off" onSubmit={e=>{
        e.preventDefault()
        const recipient = address.current!.value.trim()
        const link = document.createElement('a')
        const subject = encodeURIComponent('Пульс — карта развития')
        link.href = 'mailto:'+encodeURIComponent(recipient).replace('%40','@')+'?subject='+subject+'&body='+encodeURIComponent(body)
        link.click()
        setStatus('Проверьте письмо и нажмите «Отправить» в почте. Если почта не открылась или текст обрезан, скопируйте карту вручную.')
      }}>
        <h3 id="email-title">Карта развития на почту</h3>
        <p>Откроется черновик со всеми направлениями без истории чата. Отправку вы подтвердите в почтовом приложении.</p>
        <label>Электронная почта
          <input ref={address} type="email" placeholder="name@example.com" required maxLength={254} autoComplete="off" onChange={()=>setStatus('')}/>
        </label>
        <div>Текст письма<div className="letter-preview" ref={preview} tabIndex={0} role="region" aria-label="Текст письма">{body}</div></div>
        <button className="compose">Открыть почту</button>
        <div className="email-actions">
          <button type="button" onClick={copy}>Скопировать карту</button>
          <button type="button" onClick={()=>dialog.current?.close()}>Закрыть</button>
        </div>
        <p role="status">{status}</p>
      </form>
    </dialog>
  </>
}
