import type {Hypothesis,Topic,Entry} from './api'

// Platform links can arrive under different IDs from the map and directory.
export function resourceKey(item:Entry){
 return item.link_kind==='platform'?item.url.replace(/\/$/,''):item.id
}

export function splitPlan(h:Hypothesis){
 const used=new Set<string>()
 const work=new Map<string,Hypothesis['steps'][number]>()
 const isJob=(item:Topic['resources'][number])=>['vacancy','internship'].includes(item.type)
 const study=h.steps.filter(step=>{
  if(!isJob(step.item))return true
  work.set(resourceKey(step.item),step)
  return false
 })
 const topics=(h.learning??[]).map(t=>({...t,resources:t.resources.filter(item=>{
  const key=resourceKey(item)
  if(isJob(item)){
   if(!work.has(key))work.set(key,{item,skill:t.skill,why:'По навыку «'+t.skill+'»'})
   return false
  }
  if(used.has(key))return false
  used.add(key)
  return true
 })}))
 // Preserve checklist entries that have no equivalent node in the graph.
 const remaining=study.filter(({item})=>{
  const key=resourceKey(item)
  if(used.has(key))return false
  used.add(key)
  return true
 })
 return {topics,remaining,work:[...work.values()],used}
}
