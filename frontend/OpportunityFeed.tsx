import type {Job} from './Directory'
import {hhKeywords, hhSearch} from './hh'
import type {Dispatch,SetStateAction} from 'react'
import {useRef,useState,type ReactNode} from 'react'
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

function offersFor(h:Hypothesis,goals:string[],applicant:boolean,jobs:Job[]):Offer[]{
 const offers:Offer[]=h.steps.filter(s=>['vacancy','internship'].includes(s.item.type))
  .map(({item,skill,why})=>({id:item.id,title:item.title,kind:item.type==='vacancy'?'Вакансия':'Стажировка',skills:[skill],text:why,item}))
 for(const job of jobs){
  const pay=job.salary&&/[1-9]/.test(job.salary)?job.salary:'Зарплата не указана'
  offers.push({id:job.url,title:job.title,kind:'Работа России · '+job.updated.split('-').reverse().join('.'),
   text:job.region+' · '+pay,skills:[job.experience?'Опыт от 1 года':'Без опыта'],
   item:{id:'trudvsem-'+job.url.split('/').at(-1),title:job.title,type:'vacancy',url:job.url,link_kind:'platform'}})
 }
 if(!offers.length && mock && /аналит|analytics|analyst/i.test(h.role.title)){
  samples.forEach(([goal,title,text,...skills])=>offers.push({goal,title,text,skills,id:goal,kind:'Учебный пример'}))
 }
 const role=hhKeywords(h.role.title)
 if(!offers.length && applicant && role){
  const terms = new Set([role, ...h.steps.map(s => hhKeywords(role + ' ' + s.skill))])
  for(const term of terms){
   offers.push({id:term,title:term,kind:'Поиск на hh.ru',skills:h.skill_gaps.slice(0,3),
    text:'В карте пока нет открытых позиций. Посмотрите предложения работодателей по этому запросу.'})
  }
 }
 const context=[h.role.title,...h.steps.map(s=>s.skill)].join(' ').toLowerCase()
 const score=(o:Offer)=> (o.goal&&goals.includes(o.goal)?100:0)+
  o.skills.filter(s=>context.includes(s.toLowerCase())).length+
  goals.filter(g=>o.title.toLowerCase().includes(g.toLowerCase())).length*10
 return [...new Map(offers.map(o=>[o.id,o])).values()].sort((a,b)=>score(b)-score(a))
}

export function OpportunityFeed({jobs=[],applicant,h,goals,link,saved,setSaved,likes,setLikes,notes,setNotes}:{jobs?:Job[];applicant:boolean;likes:string[];setLikes:Dispatch<SetStateAction<string[]>>;notes:Record<string,string>;setNotes:Dispatch<SetStateAction<Record<string,string>>>;saved:string[];setSaved:Dispatch<SetStateAction<string[]>>;h:Hypothesis;goals:string[];link:(item:Item)=>ReactNode}){
 const list=offersFor(h,goals,applicant,jobs)
 const rail=useRef<HTMLDivElement>(null)
 const [index,setIndex]=useState(0)

 const dialog=useRef<HTMLDialogElement>(null)
 const [draft,setDraft]=useState('')
 const [editing,setEditing]=useState('')
 const [notice,setNotice]=useState('')
 const icon=(path:string)=><svg viewBox="0 0 24 24" aria-hidden="true"><path d={path}/></svg>
 function shareUrl(o:Offer){
  if(o.item?.link_kind==='platform' && o.item.url.startsWith('https://')) return o.item.url
  return applicant ? hhSearch(o.goal ?? o.title) : undefined
 }
 async function share(o:Offer){
  const url=shareUrl(o)
  if(!url) return
  const direct=o.item?.link_kind==='platform'
  try{
   if(navigator.share)await navigator.share({title:o.title,text:direct?o.title:'Поиск на hh.ru · '+o.title,url})
   else{
    await navigator.clipboard.writeText(url)
    setNotice(direct?'Ссылка скопирована':'Ссылка на поиск hh.ru скопирована')
   }
  }catch(e){
   if(!(e instanceof DOMException&&e.name==='AbortError'))window.prompt('Скопируйте ссылку',url)
  }
 }
 function move(i:number){
  const el=rail.current
  if(el)el.scrollTo({top:i*el.clientHeight,behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth'})
 }
 if(!list.length) return <p>В карте пока нет открытых вакансий по этому направлению.</p>
 return <div className="jobs">
  <div className="jobsHead"><span>По соответствию плану</span><span aria-live="polite">{index+1} из {list.length}</span></div>
  <div className="jobRail" ref={rail} tabIndex={0} role="region" aria-label="Вакансии по направлению"
   onScroll={e=>{const el=e.currentTarget;setNotice("");setIndex(Math.max(0,Math.min(list.length-1,Math.round(el.scrollTop/el.clientHeight))))}}
   onKeyDown={e=>{if(['ArrowUp','ArrowDown'].includes(e.key)){e.preventDefault();move(index+(e.key==='ArrowUp'?-1:1))}}}>
   {list.map(o=><div className="jobFrame" key={o.id}>
    <div className="jobCard">
     <div className="jobTop">{o.kind}</div>
     <div className="jobBody">
      {o.goal&&goals.includes(o.goal)&&<small>Совпадает с вашей целью</small>}
      <h4>{o.title}</h4>
      <p>{o.text}</p>
      <div className="jobSkills">{o.skills.map(s=><span key={s}>{s}</span>)}</div>
     </div>
     <div className="jobLink">{o.item?link(o.item):applicant && <a target="_blank" rel="noopener noreferrer" href={hhSearch(o.goal ?? o.title)}>Найти на hh.ru ↗</a>}</div>
    </div>
    <div className="jobActions">
     <button aria-label="Нравится" aria-pressed={likes.includes(o.id)} onClick={()=>setLikes(old=>old.includes(o.id)?old.filter(v=>v!==o.id):[...old,o.id])}>
      {icon('M12 21 3 12C-2 5 7 0 12 6C17 0 26 5 21 12Z')}<span>Нравится</span></button>
     <button aria-label="Личный комментарий" aria-pressed={!!notes[o.id]} onClick={()=>{setEditing(o.id);setDraft(notes[o.id]||'');dialog.current?.showModal()}}>
      {icon('M5 3H19Q22 3 22 6V15Q22 18 19 18H12L6 22V18H5Q2 18 2 15V6Q2 3 5 3ZM7 8H17M7 12H13')}<span>Комментарий</span></button>
     <button aria-label="Сохранить вакансию" aria-pressed={saved.includes(o.id)} onClick={()=>setSaved(old=>old.includes(o.id)?old.filter(v=>v!==o.id):[...old,o.id])}>
      {icon('M5 3H19V21L12 16L5 21Z')}<span>{saved.includes(o.id)?'Сохранено':'Сохранить'}</span></button>
     {shareUrl(o) && <button aria-label="Поделиться" onClick={()=>share(o)}>
      {icon('M14 4L22 12L14 20V15Q6 15 2 21Q2 9 14 9Z')}<span>Поделиться</span></button>}
    </div>
   </div>)}
  </div>
  <small role="status">{notice}</small>
  <dialog ref={dialog} className="jobNote" aria-label="Личный комментарий">
   <h4>Личный комментарий</h4><p>Виден только вам до обновления страницы.</p>
   <textarea aria-label="Комментарий" maxLength={700} value={draft} onChange={e=>setDraft(e.target.value)}/>
   <div><button onClick={()=>dialog.current?.close()}>Отмена</button>
    <button className="primary" onClick={()=>{setNotes(old=>({...old,[editing]:draft.trim()}));dialog.current?.close()}}>{!draft.trim()&&notes[editing]?'Удалить':'Сохранить'}</button></div>
  </dialog>
 </div>
}
