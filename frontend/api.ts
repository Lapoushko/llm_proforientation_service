export const mock = import.meta.env.DEV && import.meta.env.MODE === 'mock'
const configured = import.meta.env.VITE_API_BASE_URL
// Bundled local UI and API share a server. Keep explicit origins for split deployments.
export const base = mock || configured === 'same-origin' || (!configured && import.meta.env.PROD)
  ? location.origin : configured || 'http://127.0.0.1:8000'

export type Entry = {id:string; title:string; url:string; link_kind:'prototype'|'platform'}
type Step = {item:Entry & {type:string}; skill:string; why:string}
export type Topic = {key:string;skill:string;resources:Step['item'][];discipline?:string;terms?:string}
export type Hypothesis = {role:Entry; reason:string; skill_gaps:string[]; steps:Step[]; learning?:Topic[]}
type Card = Entry & {type:string; description:string; source:string}
export const labels = {
  clarify: 'Уточнение',
  ready: 'Карта готова',
  insufficient_catalog: 'В каталоге нет подходящего элемента'
}
export type Task = {role_id:string; item_id:string; title:string; action:'step'|'practice'}
type Reply = {operator_ticket?:string; checklist?:Task[]; session_id:string; message:string; status:keyof typeof labels; hypotheses:Hypothesis[]}
export class ApiError extends Error {
  code: string
  constructor(code:string, message:string) {
    super(message)
    this.code = code
  }
}

const str = (v:unknown): v is string => typeof v === 'string' && !!v.trim()
const validId = (id:string) => str(id) && /^(?!\.{1,2}$)[a-zA-Z0-9_.-]{1,160}$/.test(id)
function validEntry(entry:Entry) {
  if (!validId(entry.id) || !str(entry.title) || !str(entry.url)) return false
  if (entry.link_kind === 'prototype') return entry.url === '/catalog/' + entry.id
  if (entry.link_kind !== 'platform' || !/^https:\/\/[^/\s]+/.test(entry.url)) return false
  const url = new URL(entry.url)
  return !url.username && !url.password
}

export async function request(path:string, options:RequestInit = {}) {
  const url = new URL('/api/v1/' + path, base)
  const response = await fetch(url, {redirect:'error', signal:AbortSignal.timeout(30000), ...options})
  const data = await response.json()
  if (!response.ok) {
    if (str(data.error?.code) && str(data.error.message)) {
      throw new ApiError(data.error.code, data.error.message)
    }
    throw Error()
  }
  return data
}

function validHypothesis(h:Hypothesis) {
  return validEntry(h.role) && str(h.reason) &&
    (h.learning===undefined || (Array.isArray(h.learning) && h.learning.every(b=>
      str(b.key) && str(b.skill) && (b.discipline===undefined || str(b.discipline)) &&
      (b.terms===undefined || str(b.terms)) && Array.isArray(b.resources) && b.resources.every(validEntry)))) &&
    Array.isArray(h.skill_gaps) && h.skill_gaps.length <= 8 && h.skill_gaps.every(str) &&
    Array.isArray(h.steps) && h.steps.length > 0 && h.steps.length <= 8 &&
    h.steps.every(s => validEntry(s.item) && str(s.item.type) && str(s.skill) && str(s.why))
}

export async function chat(message:string, session:string, demo:boolean, starter?:number) {
  const context = session ? {session_id:session} : demo ? {demo_profile_id:'partial-data-profile'} : {}
  const reply:Reply = await request('chat', {
    method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({message:message.trim(), starter, ...context})
  })
  const list = reply.hypotheses
  if (!str(reply.session_id) || !str(reply.message) || !Object.hasOwn(labels, reply.status)
      || !Array.isArray(list)) throw Error()
  if (reply.status === 'ready') {
    if (list.length < 2 || list.length > 3 || !list.every(validHypothesis)) throw Error()
  } else if (list.length) throw Error()
  return reply
}

export const details = (id:string)=>catalogDetails(id)

export async function catalogDetails(id:string,signal?:AbortSignal):Promise<Card> {
  if (!validId(id)) throw Error()
  const item:Card = await request('catalog/' + encodeURIComponent(id),signal ? {signal} : {})
  if (item.id !== id || !validEntry(item) || !str(item.description) || !str(item.source)) throw Error()
  return item
}
