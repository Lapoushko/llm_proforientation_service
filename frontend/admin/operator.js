const queue = document.querySelector('#queue')
const historyBox = document.querySelector('#history')
const heading = document.querySelector('#heading')
const notice = document.querySelector('#notice')
const reply = document.querySelector('#reply')
const input = reply.querySelector('textarea')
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
    selected = data.ticket || ''
    input.value = drafts.get(selected) || ''
    pending = undefined
    heading.textContent = selected ? 'Чат '+selected.slice(0,6) : 'Выберите чат в очереди'
    reply.hidden = !selected
  }
  const key = selected+':'+(data.messages?.length || 0)
  if (rendered===key) return
  rendered = key
  historyBox.replaceChildren()
  for (const line of data.messages || []) {
    const item = document.createElement('p')
    item.className = line.role
    const author = document.createElement('b')
    author.textContent = labels[line.role]
    item.append(author,line.text)
    historyBox.append(item)
  }
  historyBox.scrollTop = historyBox.scrollHeight
}

async function update(action='list',ticket=selected) {
  if (working) return
  const serial = ++version
  const message = input.value.trim()
  if (action==='send' && !message) return
  if (action==='send' && pending?.message!==message) pending = {message,nonce:crypto.randomUUID()}
  working = action!=='list'
  input.disabled = working
  try {
    const response = await fetch(location.pathname,{
      method:'POST',headers:{'Content-Type':'application/json','X-Puls-Admin':'operator'},
      body:JSON.stringify({action,ticket,...(action==='send' ? pending : {})}),
      signal:AbortSignal.timeout(6000)
    })
    if (serial!==version) return
    if (response.status===401) {
      location.replace('/admin/analytics')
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
refresh()
