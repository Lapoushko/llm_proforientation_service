const $=selector=>document.querySelector(selector)
const endpoint='/admin/analytics/studies'
const methods={A:'А · Опросник',B:'Б · Пульс'}
const criteria=['Направление','Личная причина','Первый шаг']
const fields={observation:'Наблюдение',problem:'Проблема',proposal:'Предлагаемое изменение',verification:'Как проверить'}
const statuses={draft:'Черновик',planned:'Запланировано',testing:'Проверяем',confirmed:'Подтверждено'}
const blank=()=>({seconds:null,started:null,checks:[false,false,false],failure:false})
const archive=$('#archive')
const setup=$('#setup')
let study, records=[], dirty=false, saving=false, delay
const text=(parent,tag,value,cls='')=>{
  const el=document.createElement(tag)
  el.textContent=value
  el.className=cls
  parent.append(el)
  return el
}
const order=p=>p.order==='AB'?'А → Б':'Б → А'
const code=i=>'У'+(i+1)
const seconds=a=>a.started?Math.max(0,Math.floor((Date.now()-a.started)/1000)):a.seconds
const complete=a=>!a.failure&&!a.started&&a.seconds!==null&&a.checks.every(Boolean)
function status(a){
  if(a.failure)return 'Технический сбой'
  if(a.started)return 'Идёт замер'
  if(complete(a))return 'Завершено'
  return a.seconds===null&&!a.checks.some(Boolean)?'Нет замера':'Не завершено'
}
function notice(msg,error=false){
  const box=$('#notice')
  box.textContent=msg
  box.className=error?'error':''
  if(error&&study)text(box,'button','Повторить сохранение').onclick=save
}
function options(){
  archive.length=1
  for(const r of records)archive.add(new Option([r.day,r.version,r.name].join(' · '),r.id))
  archive.value=study?.id||''
}
function changed(immediate=false){
  dirty=true
  clearTimeout(delay)
  notice('Сохраняем…')
  if(immediate)void save()
  else delay=setTimeout(save,450)
}
async function save(){
  if(!dirty||saving)return
  clearTimeout(delay)
  saving=true
  const creating=!study.id
  dirty=false
  try{
    const response=await fetch(endpoint,{method:'PUT',headers:{'Content-Type':'application/json','X-Puls-Admin':'study'},body:JSON.stringify(study)})
    if(!response.ok)throw Error(({400:'Проверьте поля и наблюдения для подтверждённых улучшений.',401:'Сеанс истёк. Войдите в админку в другой вкладке.',409:'Протокол изменён в другой вкладке. Сохраните копию через печать и обновите страницу.'})[response.status]||'Ошибка записи.')
    const saved=await response.json()
    study.id=saved.id
    study.revision=saved.revision
    if(creating){records.unshift(study);options();render()}
    if(!dirty)notice('Сохранено в протоколе')
  }catch(e){
    dirty=true
    notice('Не сохранено. '+e.message,true)
    if(creating){study=null;dirty=false;setup.querySelector('button').disabled=false;$('#notice button')?.remove()}
    return
  }finally{saving=false}
  if(dirty)void save()
}
window.addEventListener('beforeunload',e=>{if(dirty||saving){e.preventDefault();e.returnValue=true}})
archive.onchange=()=>{
  const id=archive.value
  if(dirty||saving){archive.value=study?.id||'';return}
  study=records.find(r=>r.id===id)
  notice('')
  render()
}
setup.onsubmit=e=>{
  e.preventDefault()
  const {day,version,name,url,size,order}=Object.fromEntries(new FormData(setup))
  const participants=Array.from({length:Number(size)},(_,i)=>({
    order:i%2?[...order].reverse().join(''):order,A:blank(),B:blank(),notes:''
  }))
  study={day,version,name,url,participants,improvements:Array.from({length:3},()=>({status:'draft'}))}
  setup.querySelector('button').disabled=true
  changed(true)
}
function tick(){
  document.querySelectorAll('.attempt').forEach(el=>{
    const a=study.participants[el.dataset.index][el.dataset.method]
    const time=seconds(a)
    el.querySelector('.clock').textContent=time===null?'—':Math.floor(time/60)+':'+String(time%60).padStart(2,'0')
    const state=el.querySelector('.state')
    state.textContent=status(a)
    state.className='state '+(a.failure?'fault':complete(a)?'done':'')
  })
}
setInterval(tick,500)
function attempt(pair,i,key,a){
  const el=text(pair,'div','','attempt')
  el.dataset.index=i
  el.dataset.method=key
  el.innerHTML='<div class="row"><strong>'+methods[key]+'</strong><output class="clock"></output></div>'+
    '<div class="timer"><button></button><label>Секунды<input type="number" min="0" max="86400" step="1" inputmode="numeric"></label></div>'
  const btn=el.querySelector('button'), input=el.querySelector('input')
  function sync(){
    btn.textContent=a.started?'Завершить':'Начать'
    btn.classList.toggle('running',!!a.started)
    btn.disabled=a.failure
    input.disabled=!!a.started
    input.value=a.seconds??''
  }
  function stop(){
    a.seconds=Math.min(seconds(a),86400)
    a.started=null
  }
  btn.onclick=()=>{
    if(a.started)stop()
    else{
      if((a.seconds!==null||a.checks.some(Boolean))&&!confirm('Заменить предыдущий замер и снять отметки?'))return
      a.seconds=null
      a.started=Date.now()
      a.checks.fill(false)
      el.querySelectorAll('.tick input').forEach(c=>c.checked=false)
    }
    sync();results();changed(true)
  }
  input.oninput=()=>{
    if(!input.validity.valid){input.reportValidity();return}
    a.seconds=input.value===''?null:input.valueAsNumber
    results();changed()
  }
  input.onblur=()=>{if(!input.validity.valid)sync()}
  ;[...criteria,'Технический сбой'].forEach((title,j)=>{
    const label=text(el,'label',title,'tick')
    const box=document.createElement('input')
    box.type='checkbox'
    box.checked=j===3?a.failure:a.checks[j]
    label.prepend(box)
    box.onchange=()=>{
      if(j===3){
        if(a.started)stop()
        a.failure=box.checked
      }else a.checks[j]=box.checked
      sync();results();changed(true)
    }
  })
  text(el,'div','','state')
  sync()
}
function note(parent,title,item,field){
  const label=text(parent,'label',title)
  const area=text(label,'textarea','')
  area.maxLength=1200
  area.value=item[field]||''
  area.oninput=()=>{item[field]=area.value;changed()}
}
function render(){
  setup.hidden=!!study
  $('#invite').hidden=!!study
  $('#archive').hidden=!records.length
  $('#heading').textContent=study?'Замеры':'Новое исследование'
  for(const id of ['active','reports','csv','print'])$('#'+id).hidden=!study
  for(const el of document.querySelectorAll('#reports details'))el.open=false
  $('#people').replaceChildren()
  setup.reset()
  setup.elements.namedItem('day').value=new Date(Date.now()+18000000).toISOString().slice(0,10)
  setup.querySelector('button').disabled=false
  $('#csv').disabled=$('#print').disabled=!study
  for(const id of ['meta','attempts','notes','ideas'])$('#'+id).replaceChildren()
  if(study){
    const meta=$('#meta')
    text(meta,'span',study.day+' · Пульс '+study.version+' · ')
    const link=text(meta,'a',study.name+' ↗')
    link.href=study.url
    link.target='_blank'
    link.rel='noopener noreferrer'
    study.participants.forEach((p,i)=>{
      const pair=text($('#attempts'),'div','','pair')
      const tab=text($('#people'),'button',code(i)+' · '+order(p))
      tab.onclick=()=>{
        for(const group of $('#attempts').children)group.hidden=group!==pair
        for(const b of $('#people').children)b.setAttribute('aria-pressed',String(b===tab))
      }
      for(const k of p.order)attempt(pair,i,k,p[k])
      note($('#notes'),code(i)+' · Наблюдения',p,'notes')
    })
    const running=study.participants.findIndex(p=>p.A.started||p.B.started)
    $('#people').children[Math.max(0,running)].click()
    study.improvements.forEach((idea,i)=>{
      const card=text($('#ideas'),'details','','idea')
      text(card,'summary','Улучшение '+(i+1))
      for(const [key,label] of Object.entries(fields))note(card,label,idea,key)
      const select=text(text(card,'label','Статус'),'select','')
      for(const [v,title] of Object.entries(statuses))select.add(new Option(title,v))
      select.value=idea.status
      select.onchange=()=>{
        if(select.value==='confirmed'&&(!study.participants.some(p=>p.notes.trim())||Object.keys(fields).some(k=>!idea[k]?.trim()))){
          select.value=idea.status
          notice('Сначала запишите наблюдения участника и заполните четыре поля улучшения.')
          return
        }
        idea.status=select.value
        changed(true)
      }
    })
  }
  results()
}
const fmt=n=>n==null?'—':n.toLocaleString('ru-RU',{maximumFractionDigits:2,useGrouping:false})
function pairs(){
  return (study?.participants||[]).map((p,i)=>{
    const {A,B}=p
    const delta=complete(A)&&complete(B)?A.seconds-B.seconds:null
    const pct=delta!==null&&A.seconds>0?100*delta/A.seconds:null
    return {p,i,delta,pct}
  })
}
function results(){
  tick()
  const rows=$('#rows'),bars=$('#bars'),totals=$('#results')
  rows.replaceChildren();bars.replaceChildren();totals.replaceChildren()
  if(!study)return
  const data=pairs()
  const max=Math.max(1,...data.flatMap(({p})=>[p.A.seconds,p.B.seconds]))
  for(const {p,i,delta,pct} of data){
    const tr=text(rows,'tr','')
    for(const v of [code(i),order(p),fmt(p.A.seconds),fmt(p.B.seconds),fmt(delta),pct===null?'—':fmt(pct)+'%'])text(tr,'td',v)
    for(const k of 'AB'){
      const a=p[k],bar=text(bars,'div','','bar')
      text(bar,'b',code(i)+' '+methods[k][0])
      const fill=text(bar,'i','')
      fill.style.width=100*(a.seconds||0)/max+'%'
      fill.style.opacity=complete(a)?'1':'0.4'
      bar.title=status(a)
      text(bar,'span',fmt(a.seconds)+' с')
    }
  }
  const sorted=data.map(r=>r.delta).filter(n=>n!==null).sort((a,b)=>a-b)
  const n=sorted.length
  const median=n?(sorted[Math.floor((n-1)/2)]+sorted[Math.floor(n/2)])/2:null
  for(const k of 'AB')text(text(totals,'div',methods[k]+' · завершено'),'strong',data.filter(({p})=>complete(p[k])).length+' / '+data.length)
  text(text(totals,'div','Медиана разниц · пар '+n),'strong',fmt(median)+' с')
}
$('#csv').onclick=()=>{
  const rows=[['Код','Порядок',...Object.values(methods).flatMap(m=>['Секунды','Статус',...criteria].map(v=>m+' / '+v)),'А − Б, с','Выигрыш, %']]
  for(const {p,i,delta,pct} of pairs()){
    const cells=[code(i),order(p)]
    for(const a of [p.A,p.B])cells.push(a.seconds,status(a),...a.checks.map(v=>v?'Да':'Нет'))
    rows.push([...cells,delta,pct===null?'':fmt(pct)])
  }
  const csv=rows.map(row=>row.join(';')).join('\r\n')
  const url=URL.createObjectURL(new Blob(['\uFEFF',csv],{type:'text/csv;charset=utf-8'}))
  const a=document.createElement('a')
  a.download='puls-'+study.day+'.csv'
  a.href=url
  a.click()
  setTimeout(()=>URL.revokeObjectURL(url),5000)
}
function paper(){
  const root=$('#paper')
  root.replaceChildren()
  if(!study)return
  text(root,'h1','Пульс · Протокол исследования')
  text(root,'p',study.day+' · Версия '+study.version+'\nОпросник «'+study.name+'»\n'+study.url)
  text(root,'p','А — опросник, Б — «Пульс». Добровольцы из других команд. '+$('.intro').textContent)
  root.append($('table').cloneNode(true))
  for(const tile of $('#results').children)text(root,'p',tile.firstChild.textContent+' — '+tile.lastChild.textContent)
  text(root,'h2','Наблюдения')
  study.participants.forEach((p,i)=>{
    const row=text(root,'div','')
    text(row,'h3',code(i)+' · '+order(p))
    for(const k of p.order)text(row,'p',methods[k]+' · '+status(p[k])+' · '+criteria.map((s,j)=>s+' '+(p[k].checks[j]?'✓':'—')).join(' / '))
    text(row,'p',p.notes||'—')
  })
  study.improvements.forEach((item,i)=>{
    const row=text(root,'div','')
    text(row,'h3','Улучшение '+(i+1)+' · '+statuses[item.status])
    for(const [k,label] of Object.entries(fields))text(row,'p',label+' — '+(item[k]||'—'))
  })
}
window.onbeforeprint=paper
$('#print').onclick=()=>window.print()
async function load(){
  setup.querySelector('button').disabled=true
  try{
    const response=await fetch(endpoint)
    if(!response.ok)throw Error()
    records=await response.json()
    study=records[0]
    options()
    render()
  }catch{notice('Не удалось открыть протоколы. Проверьте вход и обновите страницу.',true)}
}
load()
