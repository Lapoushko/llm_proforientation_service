export const mock = import.meta.env.DEV && import.meta.env.MODE === 'mock'
const base = mock ? location.origin :
  (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/+$/, '')

export type Step = { title: string; link_kind?: string; url?: string }
export type Role = { title: string; reason: string; skill_gaps: string[]; steps: Step[] }
type Card = { title: string; description: string; source?: string }
export const labels = {
  clarify: 'Уточнение',
  ready: 'Карта готова',
  insufficient_catalog: 'В каталоге нет подходящего элемента'
}
type Reply = { session_id: string; message: string; status: keyof typeof labels; roles?: Role[] }
const str = (v: unknown): v is string => typeof v === 'string' && !!v.trim()

async function request(path: string, options: RequestInit = {}) {
  const url = new URL(path, base + '/')
  if (url.origin !== new URL(base).origin) throw Error()
  const response = await fetch(url, {redirect:'error', signal:AbortSignal.timeout(30000), ...options})
  if (!response.ok) throw Error()
  return response.json()
}

export async function chat(message: string, session: string, demo: boolean) {
  const context = session ? {session_id: session} :
    demo ? {demo_profile_id: import.meta.env.VITE_DEMO_PROFILE_ID || 'partial-data-profile'} : {}
  const raw = await request('api/v1/chat', {
    method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({message, ...context})
  })
  const reply: Reply = {...raw, roles: raw.hypotheses?.map((h: {
    role: Step; reason: string; skill_gaps: string[]; steps: {item: Step}[]
  }) => ({...h.role, reason:h.reason, skill_gaps:h.skill_gaps, steps:h.steps.map(s => s.item)}))}
  if (!str(reply.session_id) || !str(reply.message) || !Object.hasOwn(labels, reply.status)) throw Error()
  if (reply.status === 'ready') {
    const roles = reply.roles
    if (!Array.isArray(roles) || roles.length < 2 || roles.length > 3 ||
        !roles.every(r => str(r.title) && str(r.reason) && Array.isArray(r.skill_gaps)
          && r.skill_gaps.every(str) && Array.isArray(r.steps) && r.steps.length
          && r.steps.every((s: Step) => str(s.title) && (s.url == null || str(s.url))))) throw Error()
  }
  return reply
}

export async function details(path: string): Promise<Card> {
  if (!path.startsWith('/catalog/')) throw Error()
  const item = await request('api/v1' + path)
  if (!str(item.title) || !str(item.description)) throw Error()
  return {...item, source: str(item.source) ? item.source : 'Источник не указан'}
}
