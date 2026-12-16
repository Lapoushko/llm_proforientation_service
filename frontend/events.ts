import {base,mock} from './api'

const names = [
  'visit','chat_open','reset','map_view','role_select','role_unselect','card_open','platform_click',
  'gift_open','theme_apply','feedback_up','feedback_down','voice_cancel',
  'voice_browser_start','voice_browser_success','voice_browser_error',
  'voice_server_start','voice_server_success','voice_server_error',
  'export_pdf','export_docx','export_pptx','export_csv','export_xlsx','export_error'
] as const
type Action = typeof names[number]
let permitted = false
let visited = false
let timer:number|undefined
let generation = 0
let presenceTimer:number|undefined
let tab:string|undefined
const queue:Action[] = []

function flush() {
  clearTimeout(timer)
  timer = undefined
  if (!permitted || !queue.length) return
  const body = JSON.stringify({events:queue.splice(0,20)})
  try {
    void fetch(new URL('/api/v1/metrics/events',base),{
      method:'POST',headers:{'Content-Type':'application/json'},body,keepalive:true,
      credentials:'omit',referrerPolicy:'no-referrer',redirect:'error'
    }).catch(()=>{})
  } catch { /* Analytics is optional. Never retry a batch. */ }
}

export function track(name:Action) {
  if (!permitted || !names.includes(name)) return
  queue.push(name)
  if (queue.length===20) flush()
  else timer ??= window.setTimeout(flush,5000)
}

// Async actions must not cross a change in consent.
export function actionTracker() {
  const started = generation
  return (name:Action)=>{if (started===generation) track(name)}
}

export function consent(allow:boolean) {
  permitted = allow && !mock
  generation++
  clearTimeout(timer)
  timer = undefined
  queue.length = 0
  window.removeEventListener('pagehide',flush)
  window.clearInterval(presenceTimer)
  document.removeEventListener('visibilitychange',heartbeat)
  if (permitted) {
    heartbeat()
    presenceTimer = window.setInterval(heartbeat,30000)
    document.addEventListener('visibilitychange',heartbeat)
    window.addEventListener('pagehide',flush)
    if (!visited) track('visit')
    visited = true
  }
}

function heartbeat() {
  if (!permitted || document.hidden || !globalThis.crypto?.randomUUID) return
  tab ??= crypto.randomUUID()
  void fetch(new URL('/api/v1/metrics/presence',base),{
    method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({tab}),credentials:'omit',referrerPolicy:'no-referrer',redirect:'error'
  }).catch(()=>{})
}
