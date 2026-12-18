import type {Job} from './Directory'
import {resourceKey} from './splitPlan'
import {useState,type ReactNode} from 'react'
import {mock,type Hypothesis} from './api'
import './opportunities.css'

type Item=Hypothesis['steps'][number]['item']
type Offer={id:string; title:string; kind:string; text:string; skills:string[]; item?:Item; goal?:string}

// Only the local preview uses sample openings. They never enter the catalogue or export.
const samples=[
 ['Аналитик данных','Стажёр по анализу данных','Сравнить потоки заявок по каналам и выяснить, где снизилась конверсия.','SQL','Excel'],
 ['Бизнес-аналитик','Стажёр по автоматизации отчётности','Собрать план и факт по отделам и заменить ручную сводку макросом.','VBA','Excel'],
 ['BI-аналитик','Младший BI-аналитик','Собрать дашборд для команды продаж и проверить расчёт показателей.','BI','SQL'],
 ['Продуктовый аналитик','Стажёр в продуктовой команде','Найти этап, на котором пользователи уходят из формы, и предложить эксперимент.','Воронки','Статистика']
]

export function offersFor(h:Hypothesis,goals:string[],work:Hypothesis["steps"],jobs:Job[]):Offer[]{
 const offers:Offer[]=work
  .map(({item,skill,why})=>({id:resourceKey(item),title:item.title,kind:item.type==='vacancy'?'Вакансия':'Стажировка',skills:[skill],text:why,item}))
 for(const job of jobs){
  const pay=job.salary&&/[1-9]/.test(job.salary)?job.salary:'Зарплата не указана'
  offers.push({id:job.url.replace(/\/$/,''),title:job.title,kind:'Работа России · '+job.updated.split('-').reverse().join('.'),
   text:job.region+' · '+pay,skills:[job.experience?'Опыт от 1 года':'Без опыта'],
   item:{id:'trudvsem-'+job.url.split('/').at(-1),title:job.title,type:'vacancy',url:job.url,link_kind:'platform'}})
 }
 if(!offers.length && mock && /аналит|analytics|analyst/i.test(h.role.title)){
  samples.forEach(([goal,title,text,...skills])=>offers.push({goal,title,text,skills,id:goal,kind:'Учебный пример'}))
 }
 const context=[h.role.title,...h.steps.map(s=>s.skill)].join(' ').toLowerCase()
 const score=(o:Offer)=> (o.goal&&goals.includes(o.goal)?100:0)+
  o.skills.filter(s=>context.includes(s.toLowerCase())).length+
  goals.filter(g=>o.title.toLowerCase().includes(g.toLowerCase())).length*10
 return [...new Map(offers.map(o=>[o.id,o])).values()].sort((a,b)=>score(b)-score(a))
}

export function OpportunityFeed({jobs=[],work,h,goals,link}:{
 jobs?:Job[];work:Hypothesis["steps"];h:Hypothesis;goals:string[];link:(item:Item)=>ReactNode
}){
 const [query,search]=useState('')
 const [beginner,choose]=useState(false)
 const list=offersFor(h,goals,work,jobs)
 const shown=list.filter(o=>(!beginner||o.skills.includes('Без опыта'))&&
   [o.title,o.text,...o.skills].join(' ').toLowerCase().includes(query.trim().toLowerCase()))
 return <section className="university jobs" aria-label="Каталог вакансий">
  <h3>Подборка по профессии</h3>
  <div className="uniFilters">
   <input type="search" aria-label="Поиск вакансий" placeholder="Должность, регион или навык" value={query} onChange={e=>search(e.target.value)}/>
   <label><input type="checkbox" checked={beginner} onChange={e=>choose(e.target.checked)}/>Без опыта</label>
  </div>
  <small role="status">Найдено · {shown.length}</small>
  {!shown.length&&<p>{list.length?'Попробуйте изменить запрос или снять фильтры.':'Пока нет подходящих вакансий. Можно поискать на площадках ниже.'}</p>}
  <div className="uniGrid">{shown.map(o=>{
   return <article key={o.id}>
    <small>{o.kind}</small><strong>{o.title}</strong>
    <p>{o.text}</p>
    <div className="jobTags">{o.skills.map(s=><span key={s}>{s}</span>)}</div>
    {o.item&&<div className="jobLink">{link(o.item)}</div>}
   </article>
  })}</div>
 </section>
}
