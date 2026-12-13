import {type Hypothesis} from './api'
import {headers,prototypeCards,rows,saveBlob} from './exportData'

function quote(value:string) {
  // Keep spreadsheet applications from interpreting user text as formulas.
  const text = /^\s*[=+@-]/.test(value) ? "'"+value : value
  return '"'+text.replaceAll('"','""')+'"'
}

export async function downloadMap(roles:Hypothesis[],signal:AbortSignal) {
  const cards = await prototypeCards(roles,signal)
  const data = rows(roles).map(row=>row.flatMap(cell=>{
    if (cell === null) return ['','']
    if (typeof cell==='string') return [cell]
    return [cell.url,cards.get(cell.id)?.description || '']
  }))
  const titles = [...headers]
  titles.splice(4,0,'Карточка прототипа роли')
  titles.push('Карточка прототипа шага')
  const csv = [titles,...data].map(row=>row.map(quote).join(';')).join('\r\n')
  saveBlob(new Blob(['\uFEFF',csv],{type:'text/csv;charset=utf-8'}),'trajectories.csv',signal)
}
