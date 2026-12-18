import {useEffect, useState} from 'react'
import {mock, request} from './api'

type Program = {
  id:string; university:string; code:string; specialty:string; profile:string
  level:string; form:string; source:string; topics:string[]; plans:string[]; subjects:string[]
}
type Page = {universities:Record<string,string>; total:number; items:Program[]}

function Profile({item:p}:{item:Program}) {
  function label(url:string) {
    if(p.id.startsWith('nsu:')&&url.includes('#'))return 'Раздел дисциплин'
    if(p.id.startsWith('urfu:')||(['msu','mephi'].includes(p.id.split(':')[0])&&p.level==='Магистратура'))return 'О программе'
    return 'Учебный план'
  }
  return <details className="uniProfile">
    <summary>
      <span>{p.university} · {p.code} · {p.level}{p.form && ' · '+p.form}</span>
      <strong>{p.profile}</strong>
      {p.topics.length>0 && <span className="match">По навыкам профессии · {p.topics.join(', ')}</span>}
    </summary>
    {p.profile!==p.specialty && <p>{p.specialty}</p>}
    {p.subjects.length>0 && <details><summary>Дисциплины из реестра · {p.subjects.length}</summary>
      <ul>{p.subjects.map(s=><li key={s}>{s}</li>)}</ul></details>}
    <div className="uniDocs">
      <a href={p.source} target="_blank" rel="noopener noreferrer">Источник ↗</a>
      {p.plans.map((url,i)=><a key={url} href={url} target="_blank" rel="noopener noreferrer">
        {label(url)}{p.plans.length>1?' '+(i+1):''} ↗
      </a>)}
    </div>
  </details>
}

export function Programs({role}:{role:string}) {
  const [university,setUniversity]=useState('')
  const [q,search]=useState('')
  const [offset,move]=useState(0)
  const [result,set]=useState<Page>()
  const [failed,fail]=useState(false)
  const [busy,wait]=useState(true)
  useEffect(()=>{
    if(mock)return
    const abort=new AbortController()
    const timer=setTimeout(()=>{
      const params=new URLSearchParams({university,q,offset:String(offset)})
      request('programs/'+encodeURIComponent(role)+'?'+params,{
        signal:AbortSignal.any([abort.signal,AbortSignal.timeout(10000)])
      }).then((page:Page)=>{
        if(!page.items.every(p=>[p.source,...p.plans].every(url=>url.startsWith('https://'))))throw Error()
        if(!abort.signal.aborted)set(page)
      }).catch(()=>{if(!abort.signal.aborted)fail(true)})
        .finally(()=>{if(!abort.signal.aborted)wait(false)})
    },200)
    wait(true)
    fail(false)
    return ()=>{clearTimeout(timer);abort.abort()}
  },[role,university,q,offset])
  if(mock || (result && !Object.keys(result.universities).length))return null
  return <section className="university programs" aria-label="Программы вузов">
    <h3>Программы вузов</h3>
    <p>Сначала программы с совпадениями по навыкам. Откройте профиль, чтобы посмотреть документы или описание на сайте вуза.</p>
    <div className="uniFilters">
      <select aria-label="Вуз программы" value={university} onChange={e=>{setUniversity(e.target.value);move(0)}}>
        <option value="">Все вузы</option>
        {Object.entries(result?.universities??{}).map(([key,label])=><option key={key} value={key}>{label}</option>)}
      </select>
      <input type="search" aria-label="Поиск программы" placeholder="Профиль или код направления" maxLength={100}
        value={q} onChange={e=>{search(e.target.value);move(0)}}/>
    </div>
    <small role="status">{busy?'Подбираем программы…':failed?'Программы временно недоступны.':'Найдено программ · '+result?.total}</small>
    {!busy&&!failed&&result&&<>
      {result.items.map(p=><Profile key={p.id} item={p}/>)}
      {result.total>6&&<div className="uniDocs">
        <button type="button" disabled={!offset} onClick={()=>move(offset-6)}>Назад</button>
        <span>{offset/6+1} из {Math.ceil(result.total/6)}</span>
        <button type="button" disabled={offset+6>=result.total} onClick={()=>move(offset+6)}>Далее</button>
      </div>}
    </>}
  </section>
}
