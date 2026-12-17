import {useState, type CSSProperties, type ReactNode} from 'react'
import type {Hypothesis} from './api'
import './orbitPlan.css'

const pages=['Анализ','Автоматизация','Практика']
const icons=['M5 21v-7m7 7V4m7 17V9','M8 6l-6 6 6 6m8-12 6 6-6 6M14 3l-4 18','M4 7h16q2 0 2 2v10H2V9q0-2 2-2 M8 7V4h8v3 M2 11q10 6 20 0 M12 13v3']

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
type Props={roles:Hypothesis[], direction:string, link:(item:Hypothesis['steps'][number]['item'])=>ReactNode,
  mount:(target:HTMLDivElement|null)=>void,practice:(id:string)=>void}

export function OrbitPlan({roles,direction,link,mount,practice}:Props){
 const [role,setRole]=useState("")
 const h=roles.find(r=>r.role.id===role)||roles.find(r=>r.role.id===direction)||roles[0]
 const [page,show]=useState(-1)
 const [step,pick]=useState(0)
 const [flags,setFlags]=useState<Record<string,boolean>>({})
 const [stages,setStages]=useState<Record<string,number>>({})
 const id=h.role.id
 const key=(name:string,n:number)=>JSON.stringify([id,name,n])
 const toggle=(k:string)=>setFlags(prev=>({...prev,[k]:!prev[k]}))
 const data=/аналит|analyst|data science/i.test(h.role.title)
 const routes=data?dataRoutes:otherRoutes
 const row=Math.floor(step/3), col=step%3
 const lane=routes[row]
 const material=data?h.steps.find(s=>s.skill.toLowerCase().includes(lane[0].toLowerCase())):h.steps[row%h.steps.length]
 const stage=stages[key('flow',0)]||0
 const completed=routes.reduce((n,_,i)=>n+[0,1,2].filter(j=>flags[key('step',3*i+j)]).length,0)
 const goals=routes.filter((_,i)=>flags[key('goal',i)])
 const flow=data?['Загрузить CSV','Убрать повторы','Собрать отчёт']:['Выбрать задачу','Описать алгоритм','Проверить результат']
 const sample=[['101','Новая'],['102','Закрыта'],['102','Закрыта'],['103','Новая']]
 const unique=Array.from(new Map(sample.map(r=>[r[0],r])).values())
 const rows=stage===3?['Новая','Закрыта'].map(s=>[s,String(unique.filter(r=>r[1]===s).length)]):stage===2?unique:sample
 return <><div className="orbitPlan">
  <div className="bar">
   {page>=0&&<button onClick={()=>show(-1)}>← Все орбиты</button>}
   <select aria-label="Профессия для плана" value={id} onChange={e=>{setRole(e.target.value);pick(0);practice(e.target.value)}}>
    {roles.map(r=><option key={r.role.id} value={r.role.id}>{r.role.title}</option>)}
   </select>
  </div>
  {page<0?<div className="home">
   <div><h3>{h.role.title}</h3><p>{h.reason}</p>
    <p className="count">Шагов анализа выполнено · {completed}</p>
    <small>Мои цели · {goals.map(g=>g[4]).join(', ')||'Пока не выбраны'}</small>
   </div>
   <div className="space"><div className="planRing"><i/><i/><i/></div><div className="core">Мой план<small>{goals.length} из 4 целей</small></div>
    {pages.map((p,i)=><button key={p} className="planet" onClick={()=>{practice(id);show(i)}}>
     <i className="disk"><svg viewBox="0 0 24 24" aria-hidden><path d={icons[i]}/></svg></i><span>{p}</span>
    </button>)}
   </div>
  </div>:<h3>{pages[page]}</h3>}
  {page===0&&<>
   <p>Выберите одну или несколько целей. Это учебные маршруты, их можно менять.</p>
   <div className="fork"><div className="origin">Основы</div><div>
    {routes.map((r,i)=><div key={r[0]} className="lane" style={{'--h':colors[i]} as CSSProperties}>
     {[0,1,2].map(j=><button key={j} className="tile" aria-pressed={step===3*i+j} onClick={()=>pick(3*i+j)}>
      <small>{r[0]} · 0{j+1}</small>{flags[key('step',3*i+j)]?'✓ ':''}{r[j+1]}</button>)}
     <button className="tile aim" aria-pressed={!!flags[key('goal',i)]} onClick={()=>{toggle(key('goal',i));pick(3*i+2)}}>
      <small>{flags[key('goal',i)]?'✓ Моя цель':'+ Выбрать цель'}</small>{r[4]}</button>
    </div>)}
   </div></div>
   <div className="exercise action"><div><small>{lane[4]} · {lane[col+1]}</small><p>{lane[col+5]}</p>
    {material&&<>{material.item.title} {link(material.item)}</>}</div>
    <button className="primary" onClick={()=>toggle(key('step',step))}>{flags[key('step',step)]?'✓ Готово · отменить':'Отметить выполненным'}</button>
   </div>
  </>}
  {page===1&&<>
   <div className="planFlow">{flow.map((s,i)=><button key={s} disabled={i!==stage} aria-pressed={stage===i} onClick={()=>setStages({...stages,[key('flow',0)]:i+1})}>{i<stage?'✓ ':''}{s}</button>)}</div>
   {data?<table><caption>{['Учебный CSV','Импортировано 4 строки','Осталось 3 уникальные заявки','Сводный отчёт'][stage]}</caption>
    <thead><tr><th>{stage===3?'Статус':'№ заявки'}</th><th>{stage===3?'Количество':'Статус'}</th></tr></thead>
    <tbody>{rows.map((r,i)=><tr key={i}><td>{r[0]}</td><td>{r[1]}</td></tr>)}</tbody></table>:
    <p>{['Найдите повторяющееся действие в материале.','Запишите входные данные и последовательность действий.','Пройдите алгоритм на двух примерах и сравните результат.','Сохраните алгоритм для повторного использования.'][stage]} {h.steps[0].item.title} {link(h.steps[0].item)}</p>}
   {stage===3&&<button onClick={()=>setStages({...stages,[key('flow',0)]:0})}>Повторить</button>}
  </>}
  {page===2&&<p>{h.role.title} · Рабочий день с двумя решениями</p>}
 </div>
  {page===2&&<div className="practiceLaunch" ref={mount}/>}
 </>
}
