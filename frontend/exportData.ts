import {catalogDetails,type Hypothesis} from './api'

export function exportCard(id:string,signal:AbortSignal) {
  return catalogDetails(id,AbortSignal.any([signal,AbortSignal.timeout(30000)]))
}

export async function prototypeCards(roles:Hypothesis[],signal:AbortSignal) {
  const ids = new Set(roles.flatMap(h=>[h.role,...h.steps.map(s=>s.item)])
    .filter(e=>e.link_kind==='prototype').map(e=>e.id))
  const cards = await Promise.all([...ids].map(id=>exportCard(id,signal)))
  return new Map(cards.map((card,i)=>[card.id,{...card,index:i}]))
}

export const headers = ['Роль','Почему подходит','Что подтянуть','Ссылка на роль',
  '№ шага','Ближайший шаг','Навык','Зачем','Ссылка на шаг']

export function rows(roles:Hypothesis[]) {
  return roles.flatMap(({role,reason,skill_gaps,steps})=>{
    const base = [role.title,reason,skill_gaps.join(' · ') || 'Пробелы не указаны',role]
    return steps.length ? steps.map(({item,skill,why},i)=>[...base,String(i+1),item.title,skill,why,item])
      : [[...base,'','','','',null]]
  })
}

export function saveBlob(blob:Blob,name:string,signal:AbortSignal) {
  signal.throwIfAborted()
  const anchor = document.createElement('a')
  anchor.href = URL.createObjectURL(blob)
  anchor.download = name
  anchor.click()
  setTimeout(()=>URL.revokeObjectURL(anchor.href),60000)
}
