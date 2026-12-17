import {OpportunityFeed} from './OpportunityFeed'
import type {Tasks} from './nextStep'
import {useState, type CSSProperties, type ReactNode} from 'react'
import type {Hypothesis} from './api'
import './orbitPlan.css'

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
const colors=['#005bda','#00765d','#7441bf','#ac540a']
type Props={applicant:boolean; h:Hypothesis; active:boolean; tasks:Tasks; page:number; show:(page:number)=>void
  link:(item:Hypothesis['steps'][number]['item'])=>ReactNode
}

export function OrbitPlan({applicant,h,active,tasks,page,show,link}:Props){
 const [step,pick]=useState(0)
 const [flags,setFlags]=useState<Record<string,boolean>>({})
 const [likes,setLikes]=useState<string[]>([])
 const [notes,setNotes]=useState<Record<string,string>>({})
 const [saved,setSaved]=useState<string[]>([])
 if(!active)return null
 const id=h.role.id
 const key=(name:string,n:number)=>JSON.stringify([id,name,n])
 const toggle=(k:string)=>setFlags(prev=>({...prev,[k]:!prev[k]}))
 const data=/аналит|analyst|data science/i.test(h.role.title)
 const routes=data?dataRoutes:otherRoutes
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
    <p className="count">Выполнено шагов <b>{completed} из 12</b></p>
    <progress value={completed} max={12} aria-label="Прогресс анализа"/>
    <small>Мои цели · {goals.map(g=>g[4]).join(', ')||'Пока не выбраны'}</small>
   </div>
   <div className="space"><div className="planRing"><i/><i/><i/></div><div className="core">Мой план<small>{goals.length} из 4 целей</small></div>
    {pages.map((p,i)=><button key={p} className="planet" onClick={()=>show(i)}>
     <i className="disk"><svg viewBox="0 0 24 24" aria-hidden><path d={icons[i]}/></svg></i><span>{p}</span>
    </button>)}
   </div>
  </div>:<h3>{pages[page]}</h3>}
  {page===0&&<>
   <p>Нажмите на задачу или название ветки, чтобы отметить выполнение. Повторное нажатие снимет отметку.</p>
   <div className="fork"><div className="origin">Основы</div><div>
    {routes.map((r,i)=><div key={r[0]} className="lane" style={{'--h':colors[i]} as CSSProperties}>
     <button className="tile branchToggle" aria-pressed={branchCount(i)===3?true:branchCount(i)?'mixed':false}
       onClick={()=>toggleBranch(i)}>{r[0]}<small>{branchCount(i)} из 3</small></button>
     {[0,1,2].map(j=><button key={j} className="tile" aria-pressed={!!flags[key('step',3*i+j)]} onFocus={()=>pick(3*i+j)} onPointerEnter={()=>pick(3*i+j)} onClick={()=>{pick(3*i+j);toggle(key('step',3*i+j))}}>
      <small>Шаг {j+1}</small>{flags[key('step',3*i+j)]?'✓ ':''}{r[j+1]}</button>)}
     <button className="tile aim" aria-pressed={!!flags[key('goal',i)]} onClick={()=>{toggle(key('goal',i));pick(3*i+2)}}>
      <small>{flags[key('goal',i)]?'✓ Моя цель':'+ Выбрать цель'}</small>{r[4]}</button>
    </div>)}
   </div></div>
   <div className="exercise action"><div><small>{lane[4]} · {lane[col+1]}</small><p>{lane[col+5]}</p>
    </div>

   </div>
  </>}
  {page===1&&<OpportunityFeed applicant={applicant} h={h} goals={goals.map(g=>g[4])} link={link} likes={likes} setLikes={setLikes} notes={notes} setNotes={setNotes} saved={saved} setSaved={setSaved}/>}
 </div>
  {page===2&&<>
    <div className="planMaterials"><h4>Материалы по направлению</h4>
    {h.steps.map(({item,skill,why})=>{
      const practice=tasks.find(t=>t.action==='practice'&&t.item.id===item.id)
      return <div key={item.id}>
        <label><input type="checkbox" checked={!!flags[item.id]} onChange={()=>toggle(item.id)}/> {item.title}</label>
        <p>{skill} · {why}</p>{link(item)}
        {practice&&<label><input type="checkbox" checked={!!flags[practice.key]} onChange={()=>toggle(practice.key)}/>{practice.title}</label>}
      </div>
    })}</div>
  </>}
 </>
}
