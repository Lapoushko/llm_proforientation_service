import {useRef,useState} from 'react'
import {base,type Hypothesis} from './api'
import './roleDay.css'

type Branch={action:string;consequence:string;task:string;options:{action:string;result:string}[]}
type Day={id:string;tree:{morning:string;branches:Branch[]};path:number[];rating:number|null}
const reactions=['😕 Не понравилось','😐 Нейтрально','🙂 Понравилось','🤩 Очень понравилось']

export function RoleDay({session,h,busy,chosen,choose}:{session:string;h:Hypothesis;busy:boolean;chosen:boolean;choose:()=>void}){
  const modal=useRef<HTMLDialogElement>(null)
  const [day,setDay]=useState<Day>()
  const [error,setError]=useState('')
  const [waiting,setWaiting]=useState(false)
  const step=h.steps[0]
  const path=day?.path||[]
  const branch=day?.tree.branches[path[0]]
  const end=branch?.options[path[1]]
  async function play(next?:number[],rating?:number){
    if(waiting)return
    if(day&&next&&!rating)setDay({...day,path:next})
    setWaiting(true)
    setError('')
    try{
      const res=await fetch(base+'/api/v1/role-day',{method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({session_id:session,role_id:h.role.id,scene_id:day?.id,path:next,rating})})
      if(!res.ok)throw Error([404,409].includes(res.status)?'Карта устарела. Получите новую карту в чате.':'Не удалось сохранить выбор. Попробуйте ещё раз.')
      const saved:Day=await res.json()
      setDay(old=>old&&next?{...old,path:next,rating:saved.rating}:saved)
      if(!rating)modal.current?.scrollTo(0,0)
    }catch(e){setDay(day);setError(e instanceof Error?e.message:'Проверьте соединение')}
    finally{setWaiting(false)}
  }
  function close(){modal.current?.close()}
  return <>
    <button className="tryRole" disabled={busy} onClick={()=>{modal.current?.showModal();if(!day)void play()}}>
      {chosen?'✓ Направление выбрано · ':''}{path.length===1?'Продолжить день':'Примерить роль'} →</button>
    <dialog className="workday" ref={modal} aria-label={'Рабочий день · '+h.role.title}>
      <div className="dayHead">
        <button onClick={close} aria-label="Закрыть сценку">×</button>
        <small>ПУЛЬС　 /　 ПРИМЕРЬ РОЛЬ</small>
        <h2>{h.role.title}</h2>
        <div>{['09:00 · Утро','13:30 · После обеда','18:00 · Итоги дня'][path.length]} <span>{path.length*2+1} из 5</span></div>
        <progress value={path.length*2+1} max="5"/>
      </div>
      <div className="dayBody" aria-live="polite">
        {!day&&waiting&&<p>Готовим рабочую задачу по вашей карте…</p>}
        {error&&<p role="alert">{error}</p>}
        {day&&<>
          <p>{day.tree.morning}</p>
          {branch&&<><div className="myDecision">{branch.action}</div><p>{branch.consequence} {branch.task}</p></>}
          {!end?(branch?branch.options:day.tree.branches).map((o,i)=>
            <button className="option" disabled={waiting} key={path.length+':'+i} onClick={()=>play([...path,i])}>{o.action} →</button>):
          <>
            <div className="myDecision">{end.action}</div><p>{end.result}</p>
            <div className="dayNext"><b>Из вашей карты · {step.skill}</b><br/>{step.item.title}<br/>{step.why}</div>
            <b>Как вам понравилось работать в этой роли?</b>
            <div className="reactions">{reactions.map((label,i)=>
              <button key={label} aria-pressed={day.rating===i+1} disabled={waiting} onClick={()=>play(path,i+1)}>{label}</button>)}</div>
            <small>{day.rating?'Оценка сохранена. Можно изменить.':'Отвечать необязательно.'}</small>
            <button className="primary" disabled={waiting||busy} onClick={()=>{if(!chosen)choose();close()}}>Выбрать это направление</button>
            <button onClick={()=>play([])} disabled={waiting}>Пройти повторно</button>
          </>}
        </>}
        <button onClick={close}>{end?'Примерить другую роль':'← К другим профессиям'}</button>
      </div>
    </dialog>
  </>
}
