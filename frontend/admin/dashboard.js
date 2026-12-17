const $ = s => document.querySelector(s)
const all = s => [...document.querySelectorAll(s)]
import {renderAI} from './economy.js'
const base = '/admin/analytics'
const glyphs = {
  chat:'M20 15a3 3 0 0 1-3 3H9l-6 4V6a3 3 0 0 1 3-3h11a3 3 0 0 1 3 3z M7 9h9M7 13h5',
  map:'m3 5 6-2 6 2 6-2v16l-6 2-6-2-6 2zM9 3v16m6-14v16',
  trend:'m3 17 6-6 4 4 8-10m-7 0h7v7',
  lines:'M4 6h16M4 12h12M4 18h8',
  clock:'M12 3a9 9 0 1 1 0 18 9 9 0 1 1 0-18M12 7v5l3 2',
  calendar:'M5 5h14q2 0 2 2v12q0 2-2 2H5q-2 0-2-2V7q0-2 2-2M7 3v4m10-4v4M3 10h18',
  exit:'M10 4H4v16h6m-1-8h12m-5-5 5 5-5 5',
  info:'M12 3a9 9 0 1 1 0 18 9 9 0 1 1 0-18M12 11v5M12 8v.2',
  reload:'M20 10a8 8 0 1 0-1 7M20 4v6h-6',
  spark:'M10 4q0 9 8 9-8 0-8 9 0-9-8-9 8 0 8-9M19 2v6m-3-3h6'
}
const icon = n => `<svg class="ico" aria-hidden="true" viewBox="0 0 24 24"><path d="${glyphs[n]}"/></svg>`
all('[data-icon]').forEach(el => el.insertAdjacentHTML('afterbegin', icon(el.dataset.icon)))
const number = n => n == null ? '—' : n.toLocaleString('ru-RU',{maximumFractionDigits:1})
const pct = (a,b) => b ? number(100*a/b)+' %' : '—'
const stamp = (s,opts) => new Date(s*1000).toLocaleString('ru-RU',{timeZone:'Asia/Yekaterinburg',...opts})
const iso = ms => new Date(ms+18000000).toISOString().slice(0,10)
const day = {day:'2-digit',month:'short'}
const time = {hour:'2-digit',minute:'2-digit'}
const colors = ['#0965f3','#04a47b','#7560d5','#eca044','#ce5a8c','#5295d4']
const help = text => `<button class="info" data-hint="${text}" aria-label="${text}">${icon('info')}</button>`
const tip = document.createElement('div')
tip.className='pop'
tip.hidden=true
tip.setAttribute('role','tooltip')
document.body.append(tip)
function show(html,x,y) {
  tip.innerHTML=html
  tip.hidden=false
  tip.style.left=Math.max(8,Math.min(x-tip.offsetWidth/2,innerWidth-tip.offsetWidth-8))+'px'
  tip.style.top=(y>tip.offsetHeight+18 ? y-tip.offsetHeight-10 : y+26)+'px'
}
const hide = () => tip.hidden=true
function hints(){
  all('[data-hint]').forEach(el=>{
    const open=()=>{
      const box=el.getBoundingClientRect()
      show(el.dataset.hint,box.x+box.width/2,box.y)
    }
    el.onpointerenter=el.onfocus=el.onclick=open
    el.onpointerleave=el.onblur=hide
  })
}
window.addEventListener('scroll',hide)
document.addEventListener('keydown',e=>{if(e.key==='Escape'){hide();closeRange()}})
document.addEventListener('pointerdown',e=>{
  if(!e.target.closest('[data-hint],#plot'))hide()
  if(!e.target.closest('#range,#custom'))closeRange()
})
function bar(label,n,total,color,hint,detail=''){
  const width=total?100*n/total:0
  const value=detail ? pct(n,total) : number(n)+` <small>${pct(n,total)}</small>`
  return `<div class="stage" tabindex="0" data-hint="${hint}"><div class="row">${label}<strong>${value}</strong></div>
   <div class="track"><i style="--c:${color};width:${width}%"></i></div>${detail?'<div class="note">'+detail+'</div>':''}</div>`
}
function line(name,value,color){
  return `<div class="details"><span>${color?'<i class="dot" style="--c:'+color+'"></i>':''}${name}</span><strong>${number(value)}</strong></div>`
}
let data, interval, days=1, sequence=0
function render(d){
  renderOperators(d.operators)
  const starts=d.starts||{}
  const counts=[1,2,3,4].map(i=>starts[i]||0)
  const prompted=counts.reduce((a,b)=>a+b,0)
  const known=prompted+(starts.manual||0)
  $('#starts').innerHTML='<h2>Начало диалога</h2>'+
    line('С подсказки',pct(prompted,known))+
    '<p class="note">'+prompted+' из '+known+' диалогов с известным источником старта. Ручной ввод — '+(starts.manual||0)+'.</p>'+
    ["Я пока не знаю, кем хочу стать. С чего начать?","Как подобрать профессию по моим увлечениям?","Как понять, в чём мои сильные стороны?","Как сравнить два направления, если мне нравятся оба?"].map((q,i)=>line(q,counts[i])).join('')
  const rows=d.role_days||[]
  const completed=rows.reduce((s,r)=>s+r.total,0)
  const totals=rows.flatMap(r=>r.ratings).reduce((s,n)=>s+n,0)
  const positive=rows.reduce((s,r)=>s+r.ratings[2]+r.ratings[3],0)
  const panel=$('#impressions')
  panel.innerHTML='<h2>Впечатления от ролей</h2>'+
    line('Прохождения',completed)+line('Оценки',totals)+line('Положительные среди оценок',pct(positive,totals))+
    line('Без оценки',completed-totals)+'<div class="note">Одно прохождение на роль и диалог. Учитывается последняя реакция.</div>'
  for(const row of rows){
    const title=document.createElement('h3')
    title.textContent=row.title
    panel.append(title)
    const dist=document.createElement('div')
    dist.style.cssText='display:flex;gap:16px;flex-wrap:wrap'
    row.ratings.forEach((n,i)=>{
      const item=document.createElement('span')
      item.textContent=['😕 Не понравилось','😐 Нейтрально','🙂 Понравилось','🤩 Очень понравилось'][i]+' · '+n
      dist.append(item)
    })
    panel.append(dist)
  }
  renderAI(d)
  const telemetry=d.telemetry
  if(telemetry){
    const latency=(label,s)=>line(label,s.avg_ms==null?'—':number(s.avg_ms)+' мс · '+number(s.samples)+' ответов')
    const f=telemetry.features
    $('#telemetry').innerHTML='<h2>Скорость, функции и онлайн</h2>'+
      latency('Среднее время генерации',telemetry.latency.decision)+
      latency('Среднее время модерации',telemetry.latency.review)+
      line('Пик активных вкладок',telemetry.peak_online??'—')+
      '<p class="note">Видимые вкладки с согласием на аналитику, от которых поступил сигнал за последние 75 секунд.</p>'+
      line('Просмотры карты',f.map_view)+line('Открытия карточек',f.card_open)+
      line('Открытия подарка',f.gift_open)+line('Применения темы',f.theme_apply)+
      line('Успешные распознавания голоса',f.voice_browser_success+f.voice_server_success)+
      line('Скачивания PDF',f.export_pdf)+
      line('Скачивания других форматов',f.export_docx+f.export_csv+f.export_pptx+f.export_xlsx)
  }
  const n=d.dialogs
  const cards=[
    ['chat','Диалоги',number(n),'Все диалоги с ответом, начатые за выбранный период. Включены незавершённые.',colors[0],'#eaf2ff'],
    ['map','Беседы с картой',number(d.maps),'Сервер сформировал хотя бы одну карту. Повторные выдачи не учитываются. Просмотр в браузере не подтверждён.',colors[1],'#e0f8ef'],
    ['trend','Конверсия в карту',pct(d.maps,n),'Доля диалогов, в которых выдана карта.'],
    ['lines','Реплик в среднем',number(d.average),'Все реплики студентов и ассистента, включая уточнения и шаблоны, делённые на число диалогов.',colors[2],'#f0ebff'],
    ['clock','Диалоги без карты',number(d.without),'Беседы, в которых ещё не получена первая карта, включая активные.','#d27a0d','#fff2dd']
  ]
  $('#kpis').innerHTML=cards.map(([ic,name,value,hint,c,b],i)=>`
    <article class="kpi ${i===2?'hero':''}"><div class="row"><span class="badge" style="--accent:${c};--tint:${b}">${icon(ic)}</span>${help(hint)}</div>
    <strong>${value}</strong><div class="label">${name}</div></article>`).join('')
  $('#fhelp').innerHTML=help('Строгая последовательность шагов. Карты без явной записи об интересах учитываются отдельно.')
  $('#funnel').innerHTML=
    bar('Начали диалог',n,n,colors[0],'Есть хотя бы один ответ ассистента')+
    bar('Указали интересы',d.interests,n,'#639aff','Зафиксирован хотя бы один интерес студента')+
    bar('Получили карту',d.via,n,colors[1],'Получили карту и указали интересы. Доля от всех диалогов.')+
    `<div class="note">Без указания интересов выдано карт: ${number(d.maps-d.via)}<br>Полностью заполнили профиль: ${number(d.filled)}</div>`
  $('#shelp').innerHTML=help('Последний этап бесед без карты. Сессия остаётся активной в течение часа после последнего сообщения.')
  const labels={active:'Ещё активны',start:'Знакомство',profile:'Сбор профиля',interests:'Выбор интересов',profile_complete:'Профиль заполнен',refine:'Уточнение запроса',other:'Другой этап'}
  const stops=Object.entries(labels).filter(([k])=>d.stages[k]).map(([k,label],i)=>[label,d.stages[k],colors[i%colors.length]])
  $('#stages').innerHTML=d.without?
    `<div class="note">Неактивны больше часа: ${number(d.without-(d.stages.active||0))}</div><div class="split">`+
    stops.map(([label,v,c])=>`<div tabindex="0" style="flex:${v};--c:${c}" data-hint="${label} · ${pct(v,d.without)}"></div>`).join('')+
    '</div>'+stops.map(([label,v,c])=>line(label,v,c)).join(''):'<div class="empty">'+(n?'Все диалоги завершились картой':'Нет диалогов за период')+'</div>'
  if(d.stages.active){
    const active=Object.entries(d.active_stages).map(([k,v])=>labels[k]+' · '+number(v))
    $('#stages').insertAdjacentHTML('beforeend','<div class="note">Сейчас в чате<br>'+active.join('<br>')+'</div>')
  }
  $('#ehelp').innerHTML=help('Отдельно учитываются запросы к поисковому кэшу и ответы по шаблонам. Это не оценка расходов.')
  $('#eff').innerHTML=bar('Кэш RAG',d.hits,d.hits+d.misses,colors[0],'Доля попаданий среди поисков ролей и материалов.',number(d.hits)+' попаданий · '+number(d.misses)+' промахов')+
    bar('Локальные ответы',d.local,d.responses,colors[1],'Доля шаблонных ответов среди всех реплик ассистента.',number(d.local)+' из '+number(d.responses)+' ответов')
  $('#ghelp').innerHTML=help('Все обращения за период по времени запроса, включая повторы. Почасовые счётчики хранятся до 30 дней.')
  const g=d.giga
  $('#giga').innerHTML=g?
    '<strong>'+number(g.decisions+g.reviews)+'</strong><div class="sub">Обращений к модели</div>'+line('Генерация',g.decisions,colors[2])+line('Модерация',g.reviews,colors[0])+
    '<div class="note">Доступные часы с '+stamp(g.since,{...day,...time})+'</div>':
    '<div class="empty">Нет данных об обращениях<br>за выбранный период</div>'
  $('#stamp').textContent='Обновлено в '+stamp(d.updated,{...time,second:'2-digit'})
  $('#content').hidden=false
  hints()
  chart()
}
const plot=$('#plot')
function chart(){
  if(!data || $('#content').hidden || $('#overview').hidden)return
  const {series,step,dialogs}=data
  $('#interval').textContent=step===86400?'По дням':step===3600?'По часам':'По '+step/60+' мин'
  if(!dialogs){plot.innerHTML='<div class="empty">За выбранный период нет диалогов</div>';plot.onpointermove=plot.onfocus=plot.onkeydown=null;return}
  const w=plot.clientWidth, h=plot.clientHeight
  const bottom=h-31, left=38, right=w-24
  const active=all('#legend button').map(el=>el.ariaPressed==='true')
  const tick=Math.max(1,Math.ceil(Math.max(...series.map(r=>Math.max(active[0]?r[1]:0,active[1]?r[2]:0)))/4))
  const x=i=>left+(right-left)*i/(series.length-1),y=v=>bottom-(bottom-14)*v/(tick*4)
  let svg='<svg xmlns="http://www.w3.org/2000/svg" aria-hidden="true">'
  for(let j=0;j<=4;j++){
    const pos=y(tick*j)
    svg+=`<path d="M${left} ${pos}H${right}" stroke="#dfe6ef" stroke-dasharray="4 4"/><text x="${left-11}" y="${pos+4}" text-anchor="end">${tick*j}</text>`
  }
  const ticks=Math.min(series.length,Math.max(2,Math.floor((w-54)/68)))
  for(let j=0;j<ticks;j++){
    const i=Math.round(j*(series.length-1)/(ticks-1))
    svg+=`<text x="${x(i)}" y="${h-6}" text-anchor="middle">${stamp(series[i][0],step===86400?{day:'2-digit',month:'2-digit'}:time)}</text>`
  }
  active.forEach((on,k)=>{
    if(!on)return
    const c=colors[k]
    const points=series.map((r,i)=>[x(i),y(r[k+1])])
    let path='M'+points[0].join(' ')
    for(let i=1;i<points.length;i++){
      const [ax,ay]=points[i-1],[bx,by]=points[i]
      const dx=(bx-ax)*.4
      path+='C'+[ax+dx,ay,bx-dx,by,bx,by].join(' ')
    }
    svg+=`<defs><linearGradient id="area${k}" x2="0%" y2="100%"><stop stop-color="${c}" stop-opacity=".18"/><stop offset="100%" stop-color="${c}" stop-opacity=".01"/></linearGradient></defs>
     <path d="${path}V${bottom}H${left}Z" fill="url(#area${k})"/><path d="${path}" fill="none" stroke="${c}" stroke-width="${k?2.6:3.2}"/>`
    if(points.length<=40)points.forEach(([a,b])=>svg+=`<circle cx="${a}" cy="${b}" r="${k?3:4.2}" fill="white" stroke="${c}" stroke-width="2"/>`)
  })
  plot.innerHTML=svg+`<path id="cursor" stroke="#74859c" stroke-dasharray="3 4"/></svg><span aria-live="polite" class="sr"></span>`
  let pos=0
  function select(i){
    pos=Math.min(series.length-1,Math.max(0,i))
    const [ts,a,b]=series[pos]
    const title=stamp(ts,step===86400?{...day,year:'numeric'}:{...day,...time})
    const box=plot.getBoundingClientRect()
    $('#cursor').setAttribute('d',`M${x(pos)} 8V${bottom}`)
    $('#plot .sr').textContent=title+', диалоги '+a+', карты '+b
    show(title+'<b> Диалоги · '+number(a)+'</b><b> Карты · '+number(b)+'</b>',box.x+x(pos),box.y+82)
  }
  plot.onpointermove=plot.onpointerdown=e=>select(Math.round((e.clientX-plot.getBoundingClientRect().x-left)/(right-left)*(series.length-1)))
  plot.onblur=plot.onpointerleave=()=>{hide();$('#cursor')?.removeAttribute('d')}
  plot.onfocus=()=>select(pos)
  plot.onkeydown=e=>{if(['ArrowLeft','ArrowRight'].includes(e.key)){e.preventDefault();select(pos+(e.key==='ArrowLeft'?-1:1))}}
}
new ResizeObserver(chart).observe(plot)
all('#legend button').forEach(b=>b.onclick=()=>{
  if(b.ariaPressed==='true' && all('#legend [aria-pressed=true]').length===1)return
  b.ariaPressed=String(b.ariaPressed!=='true')
  chart()
})
function closeRange(){
  $('#custom').hidden=true
  $('#range').ariaExpanded='false'
}
$('#range').onclick=()=>{
  if(!$('#custom').hidden)return closeRange()
  $('#custom').hidden=false
  $('#range').ariaExpanded='true'
  $('#start').value=interval[0]
  $('#end').value=interval[1]
  $('#end').max=$('#start').max=iso(Date.now())
  $('#end').setCustomValidity('')
}
$('#custom').oninput=()=>$('#end').setCustomValidity('')
$('#custom').onsubmit=e=>{
  e.preventDefault()
  const a=$('#start').value,b=$('#end').value
  if(a>b || Date.parse(b)-Date.parse(a)>365*86400000){
    $('#end').setCustomValidity('Выберите от 1 до 366 дней.')
    return $('#end').reportValidity()
  }
  days=0
  interval=[a,b]
  load()
}
all('[data-days]').forEach(b=>b.onclick=()=>{days=Number(b.dataset.days);load()})
$('#reload').onclick=()=>load()
async function load(){
  hide()
  closeRange()
  const id=++sequence
  if(days)interval=[iso(Date.now()-(days-1)*86400000),iso(Date.now())]
  all('[data-days]').forEach(b=>b.ariaPressed=String(Number(b.dataset.days)===days))
  $('#range').classList.toggle('chosen',!days)
  $('#range').innerHTML=icon('calendar')+(days?'Период':interval.map(x=>x.split('-').reverse().join('.')).join(' – '))
  $('#reload').disabled=true
  $('#error').hidden=true
  $('#stamp').textContent='Обновляем данные…'
  try{
    const res=await fetch(base+'/data?'+new URLSearchParams({start:interval[0],end:interval[1]}),{cache:'no-store',signal:AbortSignal.timeout(15000)})
    if(res.status===401||res.status===404)return location.replace(base)
    if(!res.ok)throw Error()
    const result=await res.json()
    if(id!==sequence)return
    data=result
    render(data)
  }catch{
    if(id!==sequence)return
    $('#content').hidden=true
    $('#stamp').textContent='Данные недоступны'
    $('#error').textContent='Не удалось загрузить отчёт. Проверьте подключение и нажмите «Обновить данные».'
    $('#error').hidden=false
  }finally{if(id===sequence)$('#reload').disabled=false}
}
window.addEventListener('pageshow',e=>{if(e.persisted)location.reload()})
load()

function duration(seconds) {
  if (seconds==null) return '—'
  if (seconds<1) return 'менее 1 с'
  const value = Math.round(seconds)
  if (value<60) return value+' с'
  if (value<3600) return Math.floor(value/60)+' мин '+value%60+' с'
  return Math.floor(value/3600)+' ч '+Math.floor(value%3600/60)+' мин'
}

function renderOperators(report) {
  const panel = $('#operators')
  if (!report) {
    panel.textContent = 'Данные об операторах недоступны.'
    return
  }
  const {live,totals:t,outcomes:o,ratings,series,accepted,answered,completed} = report
  const n = t.requests || 0
  const rated = ratings.reduce((sum,value)=>sum+value,0)
  const average = rated ? ratings.reduce((sum,value,i)=>sum+value*(i+1),0)/rated : null
  const closed = Object.values(o).reduce((sum,value)=>sum+value,0)
  const kpi = (title,value,note,hero='')=>`<article class="kpi ${hero}">
    <div class="row">${title}</div><strong>${value}</strong><div class="label">${note}</div></article>`
  const stat = (title,key)=>line(title,t[key] || 0)
  const outcomes = [['operator','Завершил оператор'],['student','Завершил студент'],
    ['expired','Истекло время сессии'],['interrupted','Прервано перезапуском']]
  const peak = Math.max(1,...series.map(row=>row[1]))
  const rows = series.filter(row=>row[1]).map(([ts,requests,replies,maps])=>`
    <tr><th scope="row">${stamp(ts,report.step===3600 ? time : {...day,year:'numeric'})}</th>
      <td><div class="op-volume"><i style="width:${100*requests/peak}%"></i>${number(requests)}</div></td>
      <td>${number(replies)}</td><td>${pct(replies,requests)}</td><td>${number(maps)}</td></tr>`).join('')
  panel.innerHTML = `
    <div class="panel op-live">
      <h2>Сейчас</h2>
      <span>В очереди <b>${live.waiting}</b></span><span>В работе <b>${live.active}</b></span>
      <span>Ждут первого ответа <b>${live.unanswered}</b></span>
      <span>Дольше всего ждут <b>${duration(live.longest)}</b></span>
      <a href="/operator">Открыть чаты →</a>
    </div>
    <p class="op-caption">За выбранный период по времени вызова оператора. Повторный вызов считается отдельным обращением.</p>
    <div class="op-kpis">
      ${kpi('Обращения',number(n),number(t.repeated||0)+' повторных в том же чате','hero')}
      ${kpi('Получили ответ',pct(answered,n),number(answered)+' из '+number(n)+' обращений')}
      ${kpi('Первый ответ',duration(report.first),'Медиана от вызова')}
      ${kpi('Получили карту',pct(t.with_map||0,answered),number(t.with_map||0)+' из '+number(answered)+' с ответом')}
      ${kpi('Оценка из 5',number(average),'Оценок — '+number(rated))}
    </div>
    ${!n ? '<div class="panel empty">За выбранный период обращений нет. Сбор данных начинается с установки этой версии.</div>' : `
    <div class="lower">
      <section class="panel"><h2>Обработка обращений</h2>
        ${bar('Приняты',accepted,n,colors[0],'Оператор хотя бы один раз принял обращение.')}
        ${bar('Получили ответ',answered,n,colors[1],'Любая отправленная оператором реплика или карта.')}
        ${bar('С картой',t.with_map||0,n,colors[2],'Доля от всех обращений. Повторная отправка карты не увеличивает число обращений.')}
        ${stat('Возвращались в работу','reassigned')}
        ${line('Открыты на момент отчёта',n-closed)}
      </section>
      <section class="panel"><h2>Скорость ответа</h2>
        ${line('До принятия · медиана',duration(report.wait))}
        ${line('До первого ответа · медиана',duration(report.first))}
        ${line('До первого ответа · среднее',duration(report.first_mean))}
        ${line('До первого ответа · P90',duration(report.first_p90))}
        ${line('Следующие ответы · среднее',duration(t.reply_count ? t.reply_seconds/t.reply_count : null))}
        ${line('В работе · медиана',duration(report.duration))}
        <p class="note">P90 — время, за которое ответили на 90% обращений с ответом. Следующие ответы считаются от первой реплики студента в серии. Время в работе — от принятия до явного завершения беседы с ответом.</p>
      </section>
      <section class="panel"><h2>Завершение</h2>
        ${outcomes.map(([key,title])=>line(title,o[key]||0)).join('')}
        ${line('Закрыты без ответа',number(t.unanswered||0)+' из '+number(closed))}
        ${stat('Студент ушёл до ответа','abandoned')}
        <p class="note">Уход до ответа учитывается, когда студент сам вернулся к боту. Открытые обращения исключены из числа закрытых.</p>
      </section>
    </div>
    <div class="lower">
      <section class="panel"><h2>Переписка</h2>
        ${stat('Реплики студентов','student')}${stat('Ответы операторов','replies')}
        ${stat('Уточняющие вопросы','questions')}${stat('Нет совпадений','misses')}
        ${line('Ответов на беседу с ответом',answered ? t.replies/answered : null)}
      </section>
      <section class="panel"><h2>Рекомендации</h2>
        ${stat('Отправлено карт','maps')}${line('Повторные отправки',(t.maps||0)-(t.with_map||0))}
        ${stat('Направления','roles')}${stat('Шаги развития','steps')}
        ${line('Шагов на карту',t.maps ? t.steps/t.maps : null)}
      </section>
      <section class="panel"><h2>Оценки студентов</h2>
        ${line('Поставили 4 или 5',pct(ratings[3]+ratings[4],rated))}
        ${line('Оценили после завершения',number(rated)+' из '+number(completed))}
        <p class="note">Оценки доступны участникам 18+ с включённой аналитикой. Доля высоких оценок считается среди ответивших.</p>
        <div class="op-ratings">${ratings.map((v,i)=>`<div><b>${v}</b><div><i style="height:${100*v/Math.max(1,...ratings)}%"></i></div>${i+1} ★</div>`).join('')}</div>
      </section>
    </div>
    <section class="panel"><h2>Нагрузка по ${report.step===3600?'часам':'дням'}</h2>
      <div class="op-table"><table><thead><tr><th>Начало</th><th>Обращения</th><th>С ответом</th><th>Доля ответов</th><th>С картой</th></tr></thead>
      <tbody>${rows}</tbody></table></div>
      <p class="note">Показаны только интервалы с обращениями. Статистика общая для всей команды.</p>
    </section>`}`
}
