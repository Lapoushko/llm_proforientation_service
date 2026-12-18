import {useEffect,useState} from 'react'
import {mock,request} from './api'
import {hhKeywords,hhSearch} from './hh'
import './directory.css'

type Course={title:string;university:string;url:string;related:boolean;status:'open'|'closed'|'pending'|'unknown';checked:string}
export type Job={title:string;url:string;salary:string;region:string;experience:number;updated:string}
type Directory={courses:Course[];jobs:Job[];standard:string}
const statuses={open:'Запись открыта',closed:'Набор завершён',pending:'Запись ещё не открыта',unknown:'Уточните на сайте'}
const standards:Record<string,[string,string]>={
 '06.001':['Программист','425094'],
 '06.022':['Системный аналитик','448246'],
 '06.025':['Дизайн пользовательских интерфейсов','366598'],
 '06.042':['Специалист по большим данным','359468']
}

export function useDirectory(role:string,enabled:boolean){
 const [cached,set]=useState<{role:string;result:Directory}>()
 const data=cached?.role===role?cached.result:undefined
 const [error,fail]=useState(false)
 useEffect(()=>{
  if(!enabled||data||mock)return
  const abort=new AbortController()
  fail(false)
  request('directory/'+encodeURIComponent(role),{signal:AbortSignal.any([abort.signal,AbortSignal.timeout(8000)])})
   .then((result:Directory)=>{
    if(!result.courses.every(c=>/^https:\/\/openedu\.ru\/course\//.test(c.url))||
       !result.jobs.every(j=>/^https:\/\/trudvsem\.ru\/vacancy\/card\//.test(j.url)))throw Error()
    if(!abort.signal.aborted)set({role,result})
   }).catch(()=>{if(!abort.signal.aborted)fail(true)})
  return ()=>abort.abort()
 },[role,enabled,data])
 return {data,error}
}

export function Courses({data,error,excluded}:{data?:Directory;error:boolean;excluded:Set<string>}){
 const [uni,choose]=useState('')
 const [query,search]=useState('')
 const [onlyOpen,toggle]=useState(false)
 const [limit,more]=useState(6)
 if(mock)return <p>В деморежиме каталог вузов недоступен.</p>
 if(!data)return <p role="status">{error?'Каталог вузов временно недоступен.':'Загружаем курсы…'}</p>
 if(!data.courses.length)return <p>В каталоге пока нет дополнительных курсов.</p>
 const universities=Array.from(new Set(data.courses.map(c=>c.university))).sort((a,b)=>a.localeCompare(b,'ru'))
 const list=data.courses.filter(c=>!excluded.has(c.url.replace(/\/$/,''))&&(!uni||c.university===uni)&&(!onlyOpen||c.status==='open')&&
   c.title.toLowerCase().includes(query.toLowerCase().trim()))
 const score=(c:Course)=>Number(c.related)+2*Number(c.status==='open')
 list.sort((a,b)=>score(b)-score(a))
 return <section className="university" aria-label="Курсы вузов">
  <h3>Открытое образование</h3>
  <p>Здесь собраны курсы вне вашего плана. Сначала показаны доступные для записи. Проверено {data.courses[0].checked.split('-').reverse().join('.')}.</p>
  <div className="uniFilters">
   <select aria-label="Университет" value={uni} onChange={e=>{choose(e.target.value);more(6)}}>
    <option value="">Все вузы ({universities.length})</option>
    {universities.map(u=><option key={u}>{u}</option>)}
   </select>
   <input type="search" aria-label="Поиск курса" placeholder="Название курса" value={query} onChange={e=>{search(e.target.value);more(6)}}/>
   <label><input type="checkbox" checked={onlyOpen} onChange={e=>toggle(e.target.checked)}/> Запись открыта</label>
  </div>
  <small role="status">Найдено курсов · {list.length}</small>
  <div className="uniGrid">{list.slice(0,limit).map(c=>
   <a key={c.url} href={c.url} target="_blank" rel="noopener noreferrer">
    <small>{c.university} {c.related&&' · По профессии'}</small>
    <strong>{c.title} ↗</strong><span data-open={c.status==='open'}>{statuses[c.status]}</span>
   </a>)}</div>
  {list.length>limit&&<button onClick={()=>more(limit+6)}>Показать ещё</button>}
 </section>
}

export function JobSources({code,title,applicant}:{code?:string;title:string;applicant:boolean}){
 const standard=code&&standards[code]
 const query=hhKeywords(title)
 return <div className="jobSources">
  {applicant&&<a href={hhSearch(title,true)} target="_blank" rel="noopener noreferrer">Стажировки на hh.ru ↗</a>}
  <a href={hhSearch(title)} target="_blank" rel="noopener noreferrer">Поиск на hh.ru ↗</a>
  <a href={'https://trudvsem.ru/vacancy/search?_title='+encodeURIComponent(query)} target="_blank" rel="noopener noreferrer">Работа России ↗</a>
  <a href={standard?'https://www.consultant.ru/document/cons_doc_LAW_'+standard[1]+'/':'https://vcot.info/standards'} target="_blank" rel="noopener noreferrer">
   {standard?'Профстандарт Минтруда '+code+' · '+standard[0]:'Профстандарты Минтруда'} ↗</a>
 </div>
}
