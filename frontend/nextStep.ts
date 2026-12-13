import type {Hypothesis,Task} from './api'

export function bindTasks(roles:Hypothesis[],checklist?:Task[]) {
  const materials = roles.flatMap(({role,steps})=>steps.map(({item,skill})=>({role,item,skill})))
  const targets = materials.slice(0,3).map(material=>({...material,action:'step' as Task['action']}))
  if (materials.length===2) targets.push({...materials[0],action:'practice'})

  return targets.flatMap(({role,item,skill,action})=>{
    const key = JSON.stringify([action,role.id,item.id])
    if (checklist===undefined) {
      const title = action==='step' ? item.title : 'Применить навык «'+skill+'» на примере из учёбы'
      return [{key,action,role,item,title}]
    }
    const task = Array.isArray(checklist) && checklist.find(t=>t?.role_id===role.id &&
      t.item_id===item.id && t.action===action && typeof t.title==='string' && t.title.trim() &&
      (action==='practice' || t.title===item.title))
    return task ? [{key,action,role,item,title:task.title}] : []
  })
}

export type Tasks = ReturnType<typeof bindTasks>
