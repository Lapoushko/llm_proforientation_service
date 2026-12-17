import {createPortal} from 'react-dom'
import {useRef,useState} from 'react'
import {base,type Hypothesis} from './api'
import './roleDay.css'

type Branch={action:string;consequence:string;task:string;options:{action:string;result:string}[]}
type Day={id:string;tree:{morning:string;branches:Branch[]};path:number[];rating:number|null}
const reactions=['😕 Не понравилось','😐 Нейтрально','🙂 Понравилось','🤩 Очень понравилось']

// Keep particles in the modal's top layer, outside its scrolling content.
function celebrate(layer:HTMLDivElement,button:HTMLButtonElement,emoji:string){
  layer.replaceChildren()
  if(layer.closest('[data-paused=true]')||matchMedia('(prefers-reduced-motion: reduce)').matches)return
  const rect=button.getBoundingClientRect()
  const x=rect.left+rect.width/2, y=rect.top+rect.height/2
  const count=innerWidth<600?32:56
  for(let i=0;i<count;i++){
    const particle=document.createElement('span')
    particle.textContent=emoji
    particle.style.fontSize=18+Math.random()*19+'px'
    layer.append(particle)
    const target=(i+Math.random())/count*innerWidth
    const peak=innerHeight*(Math.random()*.38-.18)
    const spin=(Math.random()-.5)*360
    // Sample a ballistic arc with a little sideways drift on the way down.
    const frames=Array.from({length:31},(_,n)=>{
      const t=n/30
      const apex=Math.min(y-55,peak)
      const height=Math.sqrt(y-apex)*(1-t)-Math.sqrt(innerHeight+60-apex)*t
      const left=x+(target-x)*(1-(1-t)**3)+Math.sin(t*8+i)*22*t
      return {transform:`translate(${left}px,${apex+height*height}px) translate(-50%,-50%) rotate(${spin*t}deg) scale(${Math.min(1,t*9)})`,
        opacity:Math.min(1,(1-t)*4)}
    })
    const flight=particle.animate(frames,{duration:1500+Math.random()*850,delay:Math.random()*140,fill:'both'})
    flight.onfinish=()=>particle.remove()
  }
}

export function RoleDay({target,session,h,busy,chosen,choose}:{target:HTMLDivElement|null;session:string;h:Hypothesis;busy:boolean;chosen:boolean;choose:()=>void}){
  const panel=useRef<HTMLDivElement>(null)
  const confetti=useRef<HTMLDivElement>(null)
  const modal=useRef<HTMLDialogElement>(null)
  const [day,setDay]=useState<Day>()
  const [error,setError]=useState('')
  const [waiting,setWaiting]=useState(false)
  const step=h.steps[0]
  const path=day?.path||[]
  const branch=day?.tree.branches[path[0]]
  const end=branch?.options[path[1]]
  async function play(next?:number[],rating?:number,button?:HTMLButtonElement){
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
      if(rating&&button&&confetti.current&&modal.current?.open)
        celebrate(confetti.current,button,reactions[rating-1].split(' ')[0])
      if(!rating)panel.current?.scrollTo(0,0)
    }catch(e){setDay(day);setError(e instanceof Error?e.message:'Проверьте соединение')}
    finally{setWaiting(false)}
  }
  function close(){modal.current?.close()}
  const view=<>
    <button className="tryRole" disabled={busy} onClick={()=>{modal.current?.showModal();if(!day)void play()}}>
      <svg aria-hidden="true" width="22" height="22" viewBox="0 0 34 34">
        <circle cx="17" cy="17" r="15" fill="none" stroke="currentColor" strokeWidth="2.5"/>
        <path d="M14 10.5 24 17 14 23.5Z" fill="#0054cf" stroke="#0054cf" strokeLinejoin="round" strokeWidth="2"/>
      </svg>
      <span>{path.length===1?'Продолжить день':'Примерить роль'}
        <small>{chosen?'✓ Направление выбрано':path.length===2?'Посмотреть итоги дня':'Рабочий день · 2 решения'}</small>
      </span>
    </button>
    <dialog onClose={()=>confetti.current?.replaceChildren()} className="workday" ref={modal} aria-label={'Рабочий день · '+h.role.title}>
      <div className="emojiRain" ref={confetti} aria-hidden="true"/>
      <div className="dayPanel" ref={panel}>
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
              <button key={label} aria-pressed={day.rating===i+1} disabled={waiting} onClick={e=>play(path,i+1,e.currentTarget)}>{label}</button>)}</div>
            <small>{day.rating?'Оценка сохранена. Можно изменить.':'Отвечать необязательно.'}</small>
            <button className="primary" disabled={waiting||busy} onClick={()=>{if(!chosen)choose();close()}}>Выбрать это направление</button>
            <button onClick={()=>play([])} disabled={waiting}>Пройти повторно</button>
          </>}
        </>}
        <button onClick={close}>{end?'Примерить другую роль':'← К другим профессиям'}</button>
      </div>
      </div>
    </dialog>
  </>
  return target?createPortal(view,target):view
}
