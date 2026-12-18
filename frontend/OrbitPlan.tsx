import {splitPlan} from './splitPlan'
import {Programs} from './Programs'
import {Courses,JobSources,useDirectory} from './Directory'
import {usePlanOrder} from './usePlanOrder'
import {OpportunityFeed} from './OpportunityFeed'
import type {Tasks} from './nextStep'
import {useEffect, useRef, useState, type CSSProperties, type ReactNode} from 'react'
import type {Hypothesis} from './api'
import './orbitPlan.css'
import {topicRoute,TopicLinks} from './TopicRoute'

const pages=['Анализ','Вакансии','Дополнительные ресурсы']
const icons=['M5 21v-7m7 7V4m7 17V9','M3 7h18v13H3zM8 7V4h8v3M3 12q9 5 18 0M12 13v3','M12 6Q7 3 2 5v14q5-2 10 1 5-3 10-1V5q-5-2-10 1v14']

// Цели — учебные упражнения. Ссылки и названия материалов приходят только из карты.
const dataRoutes=[
 ['SQL','Запросы','Связи','Разбор данных','Аналитик данных','Выберите заявки за неделю через SELECT и WHERE.','Соедините заявки и каналы по коду источника.','Выясните, где число заявок снизилось сильнее всего.'],
 ['Excel','Сводные','План и факт','Предложение','Бизнес-аналитик','Сгруппируйте заявки по отделам.','Сравните результат с планом отдела.','Предложите изменение и метрику для его проверки.'],
 ['BI','Метрики','Графики','Дашборд','BI-аналитик','Определите долю принятых заявок.','Покажите динамику по неделям.','Соберите дашборд с фильтром по отделу.'],
 ['Продукт','Воронка','Гипотезы','Эксперимент','Продуктовый аналитик','Посчитайте переходы от открытия формы до отправки.','Предположите, почему пользователи уходят.','Опишите тест гипотезы и критерий успеха.']
]
const otherRoutes=[
 ['Основа','Термины','Пример','Памятка','Освоить навык','Выберите три ключевых понятия.','Найдите пример каждого в материале.','Составьте памятку своими словами.'],
 ['Проект','Задача','Прототип','Показ','Создать проект','Выберите задачу из материала.','Сделайте небольшой рабочий пример.','Покажите, какую проблему он решает.'],
 ['Качество','Критерии','Проверка','Разбор','Улучшить результат','Задайте критерии качества работы.','Проверьте пример из материала по ним.','Опишите ошибки и варианты исправления.'],
 ['Команда','Вопросы','Обсуждение','Доклад','Передать опыт','Подготовьте три вопроса по теме.','Обсудите их с однокурсником.','Объясните полученные выводы за две минуты.']
]
const colors=['#173f9c','#0055ce','#0068b8','#08719e']
type Props={applicant:boolean; h:Hypothesis; active:boolean; tasks:Tasks; page:number; show:(page:number)=>void
  link:(item:Hypothesis['steps'][number]['item'])=>ReactNode
}

function StepDialog({children,done,toggle,close}:{children:ReactNode;done:boolean;toggle:()=>void;close:()=>void}){
 const ref=useRef<HTMLDialogElement>(null)
 useEffect(()=>{ref.current?.showModal()},[])
 return <dialog ref={ref} className="stepDialog" aria-labelledby="planStepTitle" onClose={close}>
   {children}
   <div className="stepActions">
     <button type="button" className="finishStep" onClick={()=>{toggle();ref.current?.close()}}>
       {done?'Снять отметку':'Отметить выполненным'}
     </button>
     <button type="button" onClick={()=>ref.current?.close()}>Закрыть</button>
   </div>
 </dialog>
}

export function OrbitPlan({applicant,h,active,tasks,page,show,link}:Props){
 const [step,pick]=useState<number[]>([])
 const [flags,setFlags]=useState<Record<string,boolean>>({})
 const {topics,remaining,work,used}=splitPlan(h)
 const practiceFor=(itemId:string)=>tasks.find(t=>t.action==='practice'&&t.item.id===itemId)
 const extraKeys=remaining.flatMap(({item})=>{
   const practice=practiceFor(item.id)
   return practice?[item.id,practice.key]:[item.id]
 })
 const templates=/аналит|analyst|data science/i.test(h.role.title)?dataRoutes:otherRoutes
 // Older cards have no learning graph. Preserve their four practice tracks.
 const routes=!topics.length?templates.map(r=>({
   name:r[0],goal:r[4],steps:r.slice(1,4).map((title,i)=>({title,text:r[i+5],topic:undefined}))
 })):topics.map(t=>{
   const practice=tasks.find(task=>task.action==='practice'&&t.resources.some(item=>item.id===task.item.id))
   return topicRoute(t,practice?.title)
 })
 const lengths=routes.map(r=>r.steps.length)
 const total=extraKeys.length+lengths.reduce((n,v)=>n+v,0)
 const {order,controls,message}=usePlanOrder(active&&page===0,lengths)
 const {data:directory,error}=useDirectory(h.role.id,active&&(page===1||page===2))
 if(!active)return null
 const id=h.role.id
 const key=(name:string,n:number)=>JSON.stringify([id,name,n])
 const toggle=(k:string)=>setFlags(prev=>({...prev,[k]:!prev[k]}))
 const [row,col]=step
 const lane=routes[row]
 const selected=lane?.steps[col]
 const stepKey=(i:number,j:number)=>key('step-'+i,j)
 const branchCount=(i:number)=>order[i+1].filter(j=>flags[stepKey(i,j)]).length
 function toggleBranch(i:number){
   const checked=branchCount(i)!==lengths[i]
   setFlags(prev=>({...prev,...Object.fromEntries(order[i+1].map(j=>[stepKey(i,j),checked]))}))
 }
 const completed=extraKeys.filter(k=>flags[k]).length+routes.reduce((n,_,i)=>n+branchCount(i),0)
 const goals=routes.filter((_,i)=>flags[key('goal',i)])
 return <><div className="orbitPlan">
  {page>=0&&<div className="bar"><small>{h.role.title}</small></div>}
  {page<0?<div className="home">
   <div><h3>{h.role.title}</h3><p>{h.reason}</p>
    <p className="count">Выполнено шагов <b>{completed} из {total}</b></p>
    <progress value={completed} max={total} aria-label="Прогресс анализа"/>
    <small>Мои цели · {goals.map(g=>g.goal).join(', ')||'Пока не выбраны'}</small>
   </div>
   <div className="space"><div className="planRing"><i/><i/><i/></div><div className="core">Мой план<small>Выбрано {goals.length} из {routes.length}</small></div>
    {pages.map((p,i)=><button key={p} className="planet" onClick={()=>show(i)}>
     <i className="disk"><svg viewBox="0 0 24 24" aria-hidden><path d={icons[i]}/></svg></i><span>{p}</span>
    </button>)}
   </div>
  </div>:<h3>{pages[page]}</h3>}
  {page===0&&<>
   <p>Откройте шаг, чтобы посмотреть задание и отметить его выполненным. Нажмите на название ветки, чтобы отметить все её шаги. Меняйте порядок за точки или клавишами Alt и стрелками.</p>
   <span className="orderStatus" role="status">{message}</span>
   <div className="fork"><div className="origin">Основы</div>
    {/* Equal grid rows keep the curves aligned as labels wrap. */}
    <svg className="routesFan" aria-hidden="true" viewBox="0 0 100 400" preserveAspectRatio="none">
     {order[0].map((i,pos)=>{
       const y=(.5+pos)*400/routes.length
       return <path key={i} stroke={colors[i%4]} data-active={row===i}
        d={`M0 200 C 54 200 32 ${y} 100 ${y}`}/>
     })}
    </svg>
    <div className="routeRows">
    {order[0].map(i=>{const r=routes[i];return <div key={i} className="lane" data-active={row===i} style={{'--h':colors[i%4],'--steps':lengths[i]} as CSSProperties}>
     <button {...controls(0,i)} className="tile branchToggle" aria-pressed={branchCount(i)===lengths[i]?true:branchCount(i)?'mixed':false}
       onClick={()=>toggleBranch(i)}><span className="grip" aria-hidden="true"/>{r.name}<small>{branchCount(i)} из {lengths[i]}</small></button>
     {order[i+1].map((j,pos)=><button {...controls(i+1,j)} key={j} className="tile" aria-haspopup="dialog" data-done={!!flags[stepKey(i,j)]} onClick={()=>pick([i,j])}>
      <span className="grip" aria-hidden="true"/><small>Шаг {pos+1}</small>
      <span className="stepTitle" title={r.steps[j].title}>{flags[stepKey(i,j)]?'✓ ':''}{r.steps[j].title}</span></button>)}
     <button className="tile aim" aria-pressed={!!flags[key('goal',i)]} onClick={()=>toggle(key('goal',i))}>
      <small>{flags[key('goal',i)]?'✓ Моя цель':'+ Выбрать цель'}</small>{r.goal}</button>
    </div>})}
   </div></div>
   {selected&&<StepDialog done={!!flags[stepKey(row,col)]} toggle={()=>toggle(stepKey(row,col))} close={()=>pick([])}>
     <small>{lane.name} · Шаг {order[row+1].indexOf(col)+1} из {lengths[row]}{flags[stepKey(row,col)]?' · Выполнено':''}</small>
     <h3 id="planStepTitle">{selected.title}</h3>
     <p>{selected.text}</p>
     {selected.topic&&<TopicLinks topic={selected.topic} link={link}/>}
   </StepDialog>}
    {remaining.length>0&&<div className="planMaterials"><h4>Задания из карты</h4>
    {remaining.map(({item,skill,why})=>{
      const practice=practiceFor(item.id)
      return <div key={item.id}>
        <label><input type="checkbox" checked={!!flags[item.id]} onChange={()=>toggle(item.id)}/> {item.title}</label>
        <p>{skill} · {why}</p>{link(item)}
        {practice&&<label><input type="checkbox" checked={!!flags[practice.key]} onChange={()=>toggle(practice.key)}/>{practice.title}</label>}
      </div>
    })}</div>}
  </>}
  {page===1&&error&&<p role="status">Подборка временно недоступна. Воспользуйтесь поиском на сайтах вакансий.</p>}
  {page===1&&<OpportunityFeed jobs={directory?.jobs} h={h} work={work} goals={goals.map(g=>g.goal)} link={link}/>}
  {page===1&&<JobSources applicant={applicant} code={directory?.standard} title={h.role.title}/>}
 </div>
  {page===2&&<>
    <Courses excluded={used} data={directory} error={error}/>
    <Programs key={id} role={id}/>
  </>}
 </>
}
