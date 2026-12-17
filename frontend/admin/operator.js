const queue = document.querySelector('#queue')
const historyBox = document.querySelector('#history')
const heading = document.querySelector('#heading')
const notice = document.querySelector('#notice')
const reply = document.querySelector('#reply')
const input = reply.querySelector('textarea')
const responseType = document.querySelector('#response-type')
const labels = {student:'Студент',bot:'Пульс',operator:'Оператор'}
let selected = ''
let version = 0
let working = false
let pending
let rendered = ''
const drafts = new Map()

function render(data) {
  for (const id of drafts.keys()) {
    if (!data.queue.some(row=>row.ticket===id)) drafts.delete(id)
  }
  queue.replaceChildren()
  if (!data.queue.length) queue.textContent = 'Новых обращений нет'
  for (const row of data.queue) {
    const button = document.createElement('button')
    const waiting = row.state==='waiting'
    const action = row.mine ? 'Открыть' : waiting ? 'Принять' : 'Занят'
    button.textContent = action+' · '+row.ticket.slice(0,6)+' · сообщений '+row.count
    button.disabled = !waiting && !row.mine
    button.setAttribute('aria-pressed',String(row.ticket===selected))
    button.onclick = ()=>update('claim',row.ticket)
    queue.append(button)
  }
  if (selected !== (data.ticket || '')) {
    if (selected) drafts.set(selected,input.value)
    editor.close()
    responseType.value = 'message'
    selected = data.ticket || ''
    input.value = drafts.get(selected) || ''
    pending = undefined
    heading.textContent = selected ? 'Чат '+selected.slice(0,6) : 'Выберите чат в очереди'
    reply.hidden = !selected
  }
  currentMap = data.recommendations || []
  const key = selected+':'+(data.messages?.length || 0)
  if (rendered===key) return
  rendered = key
  historyBox.replaceChildren()
  for (const line of data.messages || []) {
    const item = document.createElement('p')
    item.className = line.role
    const author = document.createElement('b')
    author.textContent = labels[line.role]
    if (line.status) author.textContent += ' · '+responseType.querySelector('option[value="'+line.status+'"]').textContent
    item.append(author,line.text)
    for (const role of line.hypotheses || []) {
      const details = document.createElement('details')
      const title = document.createElement('summary')
      title.textContent = role.role.title
      details.append(title,role.reason+'\nРазвить: '+role.skill_gaps.join(', '))
      for (const step of role.steps) details.append('\n• '+step.item.title+' — '+step.why)
      item.append(details)
    }
    historyBox.append(item)
  }
  historyBox.scrollTop = historyBox.scrollHeight
}

async function update(action='list',ticket=selected) {
  if (working) return
  const serial = ++version
  const message = input.value.trim()
  if (action==='send' && !message) return
  const status = responseType.value
  if (action==='send' && (pending?.message!==message || pending.status!==status)) {
    pending = {message,status,nonce:crypto.randomUUID()}
  }
  working = action!=='list'
  input.disabled = working
  responseType.disabled = working
  try {
    const response = await fetch(location.pathname,{
      method:'POST',headers:{'Content-Type':'application/json','X-Puls-Admin':'operator'},
      body:JSON.stringify({action,ticket,...(action==='send' ? pending : {})}),
      signal:AbortSignal.timeout(6000)
    })
    if (serial!==version) return
    if (response.status===401) {
      location.reload()
      return
    }
    if (response.status===409) {
      render({queue:[]})
      notice.textContent = 'Чат завершён или принят другим оператором.'
      return
    }
    if (!response.ok) throw Error()
    const data = await response.json()
    if (serial!==version) return
    if (action==='send') {
      input.value = ''
      responseType.value = 'message'
      pending = undefined
    }
    if (action!=='list') notice.textContent = ''
    render(data)
  } catch {
    if (serial===version) notice.textContent = 'Не удалось обновить чат. Проверьте связь и повторите действие.'
  } finally {
    if (serial===version) {
      working = false
      input.disabled = false
      responseType.disabled = false
    }
  }
}

reply.onsubmit = event=>{
  event.preventDefault()
  update('send')
}
document.querySelector('#finish').onclick = ()=>update('close')
async function refresh() {
  await update()
  setTimeout(refresh,2000)
}

const editor = document.querySelector('#editor')
const plan = document.querySelector('#plan')
const roles = document.querySelector('#roles')
const addRole = document.querySelector('#add-role')
const feedback = document.querySelector('#feedback')
const publish = document.querySelector('#publish')
let currentMap = []
let editing = ''
let submission

async function deskRequest(action, fields) {
  const response = await fetch(location.pathname,{
    method:'POST',headers:{'Content-Type':'application/json','X-Puls-Admin':'operator'},
    body:JSON.stringify({action,ticket:editing,...fields}),signal:AbortSignal.timeout(15000)
  })
  if (response.status===401) location.reload()
  if (response.status===409) throw Error('Чат уже закрыт или передан другому оператору.')
  if (response.status===400) throw Error('Проверьте выбранные карточки, уникальность ролей и шагов.')
  if (!response.ok) throw Error('Каталог недоступен. Повторите попытку.')
  return response.json()
}

const types = {material:'Все материалы',course:'Курс',article:'Статья',test:'Тест',
  internship:'Стажировка',vacancy:'Вакансия',event:'Мероприятие',other:'Другое'}

function picker(isRole, initial) {
  const box = document.createElement('div')
  box.className = 'picker'
  box.innerHTML = '<strong></strong><div class="plan-row"><input maxlength="300"><button type="button">Найти</button></div><div class="results" aria-live="polite"></div>'
  const query = box.querySelector('input')
  const search = box.querySelector('button')
  const results = box.querySelector('.results')
  const kind = document.createElement('select')
  query.placeholder = isRole ? 'Поиск профессии' : 'Поиск материала'
  query.setAttribute('aria-label',query.placeholder)
  if (!isRole) {
    kind.setAttribute('aria-label','Тип материала')
    for (const [value,name] of Object.entries(types)) kind.add(new Option(name,value))
    query.before(kind)
  }
  function choose(card) {
    box.dataset.id = card.id
    box.querySelector('strong').textContent = isRole ? card.title : types[card.type]+' · '+card.title
    results.replaceChildren()
    query.value = ''
  }
  if (initial) choose(initial)
  query.onkeydown = event=>{
    if (event.key==='Enter') {
      event.preventDefault()
      search.click()
    }
  }
  search.onclick = async ()=>{
    if (!query.value.trim()) return query.focus()
    search.disabled = true
    results.textContent = 'Ищем в каталоге…'
    try {
      const data = await deskRequest('search',{query:query.value.trim(),kind:isRole?'role':kind.value})
      results.textContent = data.items.length ? '' : 'Совпадений нет. Измените запрос.'
      for (const card of data.items) {
        const button = document.createElement('button')
        button.type = 'button'
        button.textContent = isRole ? card.title : types[card.type]+' · '+card.title
        const description = document.createElement('small')
        description.textContent = card.description
        button.append(description)
        button.onclick = ()=>choose(card)
        results.append(button)
      }
    } catch (error) {
      results.textContent = error.message
    } finally { search.disabled = false }
  }
  return box
}

function addDirection(initial) {
  const role = document.querySelector('#direction-template').content.firstElementChild.cloneNode(true)
  role.querySelector('legend').after(picker(true,initial?.role))
  role.querySelector('.reason').value = initial?.reason || ''
  role.querySelector('.gaps').value = initial?.skill_gaps.join(', ') || ''
  const steps = role.querySelector('.steps')
  const more = role.querySelector('.more')
  function addStep(value) {
    const step = document.querySelector('#step-template').content.firstElementChild.cloneNode(true)
    step.querySelector('button').onclick = ()=>{
      if (steps.childElementCount>1) step.remove()
      more.disabled = false
      steps.querySelector('.plan-row button').hidden = steps.childElementCount===1
    }
    step.querySelector('.plan-row').after(picker(false,value?.item))
    step.querySelector('.skill').value = value?.skill || ''
    step.querySelector('.why').value = value?.why || ''
    steps.append(step)
    steps.querySelector('.plan-row button').hidden = steps.childElementCount===1
    more.disabled = steps.childElementCount>=8
  }
  more.onclick = ()=>addStep()
  for (const step of initial?.steps || [null]) addStep(step)
  role.querySelector('.remove').onclick = ()=>{
    role.remove()
    syncRoles()
  }
  roles.append(role)
  syncRoles()
}

function syncRoles() {
  addRole.hidden = roles.childElementCount>=3
  Array.from(roles.children).forEach((role,index)=>{
    role.querySelector('legend').textContent = 'Направление '+(index+1)
    role.querySelector('.remove').hidden = roles.childElementCount<=2
  })
}

addRole.onclick = ()=>addDirection()
document.querySelector('#back').onclick = ()=>editor.close()
document.querySelector('#compose').onclick = ()=>{
  if (working) return
  if (editing!==selected) {
    editing = selected
    submission = undefined
    plan.reset()
    roles.replaceChildren()
    feedback.textContent = ''
    for (const role of currentMap.length ? currentMap : [null,null]) addDirection(role)
  }
  editor.showModal()
}

function readPlan() {
  const hypotheses = Array.from(roles.children,role=>({
    role_id:role.querySelector('.picker').dataset.id,
    reason:role.querySelector('.reason').value.trim(),
    skill_gaps:role.querySelector('.gaps').value.split(',').map(s=>s.trim()).filter(Boolean),
    steps:Array.from(role.querySelectorAll('.step'),step=>({
      item_id:step.querySelector('.picker').dataset.id,
      skill:step.querySelector('.skill').value.trim(),
      why:step.querySelector('.why').value.trim()
    }))
  }))
  const message = document.querySelector('#intro').value.trim()
  if (!message || hypotheses.some(h=>!h.role_id || !h.reason || h.steps.some(s=>!s.item_id || !s.skill || !s.why)))
    throw Error('Выберите роли и материалы из результатов поиска и заполните поля.')
  if (hypotheses.some(h=>h.skill_gaps.length>8 || h.skill_gaps.some(g=>g.length>150)))
    throw Error('Укажите до 8 навыков по 150 символов на направление.')
  return {message,hypotheses}
}

plan.onsubmit = async event=>{
  event.preventDefault()
  if (working || selected!==editing) return
  working = true
  version++
  plan.inert = true
  publish.disabled = true
  feedback.textContent = 'Проверяем карту…'
  try {
    const fields = readPlan()
    const signature = JSON.stringify(fields)
    if (submission?.signature!==signature) submission = {signature,nonce:crypto.randomUUID()}
    const data = await deskRequest('recommend',{...fields,nonce:submission.nonce})
    render(data)
    editing = ''
    editor.close()
    notice.textContent = ''
  } catch (error) {
    feedback.textContent = error.message
  } finally {
    working = false
    plan.inert = false
    publish.disabled = false
  }
}
refresh()
