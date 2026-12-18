import {Programs} from './Programs'
import {Courses,JobSources,useDirectory} from './Directory'
import {usePlanOrder} from './usePlanOrder'
import {OpportunityFeed} from './OpportunityFeed'
import type {Tasks} from './nextStep'
import {useState, type CSSProperties, type ReactNode} from 'react'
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

export function OrbitPlan({applicant,h,active,tasks,page,show,link}:Props){
 const [step,pick]=useState(0)
 const [flags,setFlags]=useState<Record<string,boolean>>({})
 const [likes,setLikes]=useState<string[]>([])
 const [notes,setNotes]=useState<Record<string,string>>({})
 const [saved,setSaved]=useState<string[]>([])
 const topics=h.learning?.length?h.learning:h.learning!==undefined?
   h.steps.map((s,i)=>({key:'task-'+i,skill:s.skill,resources:[s.item]})):undefined
 const data=/аналит|analyst|data science/i.test(h.role.title)
 const routes=topics?.map(topicRoute)??(data?dataRoutes:otherRoutes)
 const {order,controls,message}=usePlanOrder(active&&page===0,routes.length)
 const {data:directory,error}=useDirectory(h.role.id,active&&(page===1||page===2))
 if(!active)return null
 const id=h.role.id
 const key=(name:string,n:number)=>JSON.stringify([id,name,n])
 const toggle=(k:string)=>setFlags(prev=>({...prev,[k]:!prev[k]}))
 const row=Math.floor(step/3), col=step%3
 const lane=routes[row]
 const branchCount=(i:number)=>[0,1,2].filter(j=>flags[key('step',3*i+j)]).length
 function toggleBranch(i:number){
   const checked=branchCount(i)!==3
   setFlags(prev=>({...prev,...Object.fromEntries([0,1,2].map(j=>[key('step',3*i+j),checked]))}))
   pick(i*3)
 }
 const completed=routes.reduce((n,_,i)=>n+branchCount(i),0)
 const goals=routes.filter((_,i)=>flags[key('goal',i)])
 return <><div className="orbitPlan">
  {page>=0&&<div className="bar"><button onClick={()=>show(-1)}>← Все орбиты</button><small>{h.role.title}</small></div>}
  {page<0?<div className="home">
   <div><h3>{h.role.title}</h3><p>{h.reason}</p>
    <p className="count">Выполнено шагов <b>{completed} из {routes.length*3}</b></p>
    <progress value={completed} max={routes.length*3} aria-label="Прогресс анализа"/>
    <small>Мои цели · {goals.map(g=>g[4]).join(', ')||'Пока не выбраны'}</small>
   </div>
   <div className="space"><div className="planRing"><i/><i/><i/></div><div className="core">Мой план<small>Выбрано {goals.length} из {routes.length}</small></div>
    {pages.map((p,i)=><button key={p} className="planet" onClick={()=>show(i)}>
     <i className="disk"><svg viewBox="0 0 24 24" aria-hidden><path d={icons[i]}/></svg></i><span>{p}</span>
    </button>)}
   </div>
  </div>:<h3>{pages[page]}</h3>}
  {page===0&&<>
   <p>Нажмите на шаг или ветку, чтобы отметить выполнение. Задание и материалы — под схемой. Меняйте порядок за точки или клавишами Alt и стрелками.</p>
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
    {order[0].map(i=>{const r=routes[i];return <div key={i} className="lane" data-active={row===i} style={{'--h':colors[i%4]} as CSSProperties}>
     <button {...controls(0,i)} className="tile branchToggle" aria-pressed={branchCount(i)===3?true:branchCount(i)?'mixed':false}
       onClick={()=>toggleBranch(i)}><span className="grip" aria-hidden="true"/>{r[0]}<small>{branchCount(i)} из 3</small></button>
     {order[i+1].map((j,pos)=><button {...controls(i+1,j)} key={j} className="tile" aria-pressed={!!flags[key('step',3*i+j)]} onFocus={()=>pick(3*i+j)} onClick={()=>{pick(3*i+j);toggle(key('step',3*i+j))}}>
      <span className="grip" aria-hidden="true"/><small>Шаг {pos+1}</small>{flags[key('step',3*i+j)]?'✓ ':''}{r[j+1]}</button>)}
     <button className="tile aim" aria-pressed={!!flags[key('goal',i)]} onClick={()=>{toggle(key('goal',i));pick(3*i+2)}}>
      <small>{flags[key('goal',i)]?'✓ Моя цель':'+ Выбрать цель'}</small>{r[4]}</button>
    </div>})}
   </div></div>
   <div className="exercise action"><div><small>{lane[0]} · {lane[col+1]}</small><p>{lane[col+5]}</p>
      {topics&&<TopicLinks topic={topics[row]} link={link}/>}
    </div>
   </div>
  </>}
  {page===1&&<JobSources code={directory?.standard} title={h.role.title}/>}
  {page===1&&error&&<p role="status">Подборка временно недоступна. Воспользуйтесь поиском на сайтах вакансий.</p>}
  {page===1&&<OpportunityFeed jobs={directory?.jobs} applicant={applicant} h={h} goals={goals.map(g=>g[4])} link={link} likes={likes} setLikes={setLikes} notes={notes} setNotes={setNotes} saved={saved} setSaved={setSaved}/>}
 </div>
  {page===2&&<>
    <Courses data={directory} error={error}/>
    <Programs key={id} role={id}/>
    <div className="planMaterials"><h4>Материалы по направлению</h4>
    {h.steps.map(({item,skill,why})=>{
      const practice=tasks.find(t=>t.action==='practice'&&t.item.id===item.id)
      return <div key={item.id}>
        <label><input type="checkbox" checked={!!flags[item.id]} onChange={()=>toggle(item.id)}/> {item.title}</label>
        <p>{skill} · {why}</p>{link(item)}
        {practice&&<label><input type="checkbox" checked={!!flags[practice.key]} onChange={()=>toggle(practice.key)}/>{practice.title}</label>}
      </div>
    })}</div>
    {topics&&<div className="planMaterials"><h4>Дополнительно по навыкам</h4>
      {topics.map(t=>({...t,resources:t.resources.filter(c=>!h.steps.some(s=>s.item.id===c.id))}))
        .filter(t=>t.resources.length||('discipline' in t&&t.discipline))
        .map(t=><div key={t.key}><strong>{t.skill}</strong><TopicLinks topic={t} link={link}/></div>)}
    </div>}
  </>}
 </>
}
