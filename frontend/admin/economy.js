const $ = s=>document.querySelector(s)
const all = s=>Array.from(document.querySelectorAll(s))
const url='/admin/analytics/budget'
const esc = s=>String(s).replace(/[&<>"']/g,c=>'&#'+c.charCodeAt(0)+';')
const num = n=>n==null?'—':n.toLocaleString('ru-RU',{maximumFractionDigits:2})
const money = n=>n==null?'—':n.toLocaleString('ru-RU',{maximumFractionDigits:8})+' ₽'
const date = ts=>new Date(ts*1000).toLocaleString('ru-RU',{timeZone:'Asia/Yekaterinburg',dateStyle:'short',timeStyle:'short'})
const tile=(name,value,note='')=>`<div class="tile panel"><span>${name}</span><strong>${value}</strong><small>${note}</small></div>`
const table=(cols,rows)=>`<div class="scroll"><table><thead><tr>${cols.map(x=>'<th>'+x+'</th>').join('')}</tr></thead><tbody>${rows.map(r=>'<tr>'+r.map(v=>'<td>'+v+'</td>').join('')+'</tr>').join('')}</tbody></table></div>`
const labels={start:'Начало',interests:'Интересы',profile:'Профиль',profile_complete:'Профиль заполнен',refine:'Уточнение',other:'Прочее',decision:'Генерация',review:'Модерация',guide:'Подбор карты',explore:'Знакомство',standard:'Стандартный',compact:'Сжатие',map:'Приоритет карты',economy:'Экономия'}
let config, report, daily=false
function timeline(){
  const points={}
  for(const series of [report.ai.hourly,report.ai.historic]){
    for(const [ts,row] of Object.entries(series)){
      const key=daily?Math.floor((+ts+18000)/86400)*86400-18000:+ts
      const p=points[key]??={input:0,output:0,tokens:0}
      for(const field of Object.keys(p))p[field]+=row[field]
    }
  }
  const max=Math.max(1,...Object.values(points).map(p=>p.tokens))
  $('#timeline').innerHTML=Object.keys(points).length?table([daily?'День':'Час','Вход / выход','Вход','Выход','Всего'],
    Object.entries(points).sort(([a],[b])=>b-a).map(([k,p])=>[
      daily?date(k).split(',')[0]:date(k),`<div class="bars" aria-hidden="true"><i style="width:${100*p.input/max}%"></i><b style="width:${100*p.output/max}%"></b></div>`,num(p.input),num(p.output),num(p.tokens)
    ])):'<p class="note">За период нет измерений.</p>'
  all('[data-grain]').forEach(b=>b.ariaPressed=String((b.dataset.grain==='day')===daily))
}
export function renderAI(d){
  report=d
  const a=d.ai
  if(!a){$('#economy').textContent='Журнал недоступен';$('#costStrip').replaceChildren();return}
  const p=a.period
  const old=Object.values(a.historic).reduce((s,r)=>s+r.tokens,0)
  const total=tile('Учтено токенов',num(p.tokens+old),old?'Из них до журнала · '+num(old):'Генерация и модерация')
  const direct=tile('До первой карты',money(a.direct),'Средняя стоимость успешной беседы до первой карты включительно')
  const full=tile('Полная стоимость карты',money(a.full),'Все расходы когорты / первые карты')
  $('#costStrip').innerHTML=total+direct+full
  const groups=Object.entries({model:'Модели',kind:'Тип обращения',phase:'Задача модели',dialog_stage:'Этап диалога до запроса',mode:'Режим бюджета'}).map(([key,title])=>{
    const rows=Object.entries(a.groups[key]).map(([k,r])=>[esc(key==='model'?k:key==='dialog_stage'&&k==='map'?'После карты':labels[k]||k),num(r.calls),num(r.input),num(r.output),num(r.tokens),money(r.cost)])
    return '<section class="panel"><h2>'+title+'</h2>'+(rows.length?table(['Группа','Вызовы','Вход','Выход','Всего','Стоимость'],rows):'<p class="note">Ещё нет обращений</p>')+'</section>'
  }).join('')
  const share=(a,b)=>b?num(100*a/b)+'%':'—'
  $('#economy').innerHTML=`<div class="statgrid">${total}${tile('Входные',num(p.input),'По журналу вызовов')}${tile('Выходные',num(p.output),'По журналу вызовов')}${tile('Стоимость вызовов',money(p.cost),'По тарифам на момент вызова')}</div>
    <section class="panel"><div class="ai-head"><h2>Потребление токенов</h2><div class="period"><button data-grain="hour">По часам</button><button data-grain="day">По дням</button></div></div>
    <p class="note">Синий — вход, зелёный — выход. Только интервалы с данными, UTC+5. Журнал с ${date(a.since)}. Старые агрегаты входят только в динамику и общий расход токенов.</p>
    <p class="note">Неполные данные о токенах · ${num(p.missing)}. Без точной цены · ${num(p.unpriced)}. Сумма известных начислений · ${money(p.known)}. Прочерк означает, что расчёт недоступен.</p>
    <div id="timeline"></div></section>
    <h2>Экономика диалогов</h2><p class="note">По дате начала сессии с момента внедрения журнала. Сессий · ${num(a.sessions)}, с картой · ${num(a.maps)}. Учитываются последующие обращения, даже за пределами периода.</p>
    <div class="statgrid">${tile('Токенов на сессию',num(a.avg_tokens))}${tile('Цена сессии',money(a.avg_session))}${direct}${full}${tile('Незавершённые',money(a.incomplete),'Без карты, час бездействия')}${tile('Активные без карты',money(a.active))}</div>
    <div class="statgrid">${tile('Попадания в кэш',share(d.hits,d.hits+d.misses),num(d.hits)+' из '+num(d.hits+d.misses))}${tile('Локальные ответы',share(d.local,d.responses),num(d.local)+' из '+num(d.responses))}${tile('Ограничения бюджета',num(a.blocked),'Затронуто сессий · '+num(a.limited))}</div>${groups}`
  all('[data-grain]').forEach(b=>b.onclick=()=>{daily=b.dataset.grain==='day';timeline()})
  timeline()
}

function rate(r={}){
  const row=document.createElement('div')
  row.className='inputs price'
  row.innerHTML='<label>Модель<input required maxlength="128"></label><label>Вход, ₽<input inputmode="decimal" placeholder="Нет цены"></label><label>Выход, ₽<input inputmode="decimal" placeholder="Нет цены"></label><button type="button">Убрать</button>'
  const fields=row.querySelectorAll('input')
  ;['model','input','output'].forEach((key,i)=>fields[i].value=r[key]??'')
  row.querySelector('button').onclick=()=>row.remove()
  $('#rates').append(row)
}
let pending=false
function lockSettings(busy){
  pending=busy
  $('#undo').disabled=busy
  $('#budgetFields').disabled=$('#submitBudget').disabled=busy||!config
}
async function settings(){
  if(pending)return
  lockSettings(true)
  try{await readSettings('')}
  finally{lockSettings(false)}
}
async function readSettings(message){
  try{
    const res=await fetch(url,{cache:'no-store',signal:AbortSignal.timeout(15000)})
    if(res.status===401)return location.reload()
    if(!res.ok)throw Error()
    const {config:c,history,models}=await res.json()
    const warnings=[]
    if(c.limit==null)warnings.push('Лимит токенов не задан.')
    if(c.limit===0)warnings.push('Модель отключена.')
    if(!c.reserve && c.limit!==0)warnings.push('Нет резерва для карты.')
    if(!c.rates.length)warnings.push('Тарифы не заданы. Стоимость вызовов неизвестна.')
    else if(models.some(model=>!c.rates.some(r=>r.model===model)))warnings.push('Для части моделей нет тарифов.')
    $('#budgetStatus').textContent=warnings.length?'Текущие настройки. '+warnings.join(' '):''
    config=c
    $('#version').textContent='Версия '+c.version
    $('#cap').value=c.limit??''
    $('#reserve').value=c.reserve
    c.thresholds.forEach((v,i)=>$('#t'+i).value=v)
    $('#rates').replaceChildren()
    c.rates.forEach(rate)
    models.filter(m=>!c.rates.some(r=>r.model===m)).forEach(model=>rate({model}))
    $('#versions').innerHTML=history.length?table(['Версия','Сохранено','Модель','Вход','Выход'],history.map(r=>[r.version,date(r.changed),esc(r.model),money(+r.input),money(+r.output)])):'Тарифы ещё не заданы'
    $('#notice').textContent=message
  }catch{
    config=null
    $('#budgetStatus').textContent=''
    $('#notice').textContent=(message ? 'Настройки сохранены, но не удалось обновить версию.' : 'Не удалось прочитать настройки.')+' Нажмите «Загрузить заново».'
  }
}
$('#addRate').onclick=()=>rate()
$('#undo').onclick=()=>settings()
$('#settings').onsubmit=async e=>{
  e.preventDefault()
  if(pending||!config)return
  const thresholds=[0,1,2].map(i=>+$('#t'+i).value)
  const limit=$('#cap').value===''?null:+$('#cap').value
  const reserve=+$('#reserve').value
  const rates=all('.price').map(row=>{
    const [model,input,output]=[...row.querySelectorAll('input')].map(el=>el.value.trim())
    return {model,input:input.replace(',','.'),output:output.replace(',','.')}
  }).filter(r=>r.input||r.output)
  const notice=$('#notice')
  if(reserve>(limit??0)||thresholds[0]>=thresholds[1]||thresholds[1]>=thresholds[2]){
    notice.textContent='Пороги должны возрастать. Для резерва задайте лимит не меньше резерва.'
    return
  }
  lockSettings(true)
  try{
    const res=await fetch(url,{method:'PUT',signal:AbortSignal.timeout(15000),headers:{'Content-Type':'application/json','X-Puls-Admin':'budget'},body:JSON.stringify({version:config.version,limit,reserve,thresholds,rates})})
    if(res.status===401)return location.reload()
    if(res.status===409){config=null;$('#budgetStatus').textContent='';notice.textContent='Настройки уже изменились. Загрузите заново.';return}
    if(!res.ok){notice.textContent='Проверьте имена моделей и обе ставки (до 8 знаков после запятой).';return}
    await readSettings('Настройки сохранены')
  }catch{notice.textContent='Не удалось сохранить. Проверьте соединение.'}
  finally{lockSettings(false)}
}
all('[data-page]').forEach(b=>b.onclick=()=>{
  const page=b.dataset.page
  all('[data-page]').forEach(el=>{
    el.ariaPressed=String(el===b)
    $('#'+el.dataset.page).hidden=el!==b
  })
  $('.toolbar').hidden=page==='manage'
  if(page==='manage'&&!config)settings()
})
