import {chat, details, mock, profile} from './api.js'

const $ = selector => document.querySelector(selector)
const log = $('#log'), map = $('#map'), input = $('textarea'), dialog = $('dialog')
const status = $('#status')
let session, busy = false, demoPending = false, cardRequest = 0

function add(parent, tag, text, cls = '') {
  const node = document.createElement(tag)
  node.textContent = text
  node.className = cls
  parent.append(node)
  return node
}

function reset() {
  session = null
  demoPending = false
  input.value = status.textContent = ''
  log.replaceChildren()
  map.replaceChildren()
  $('#mode').textContent = mock ? 'Разработка · синтетические данные' : 'API'
  add(log, 'p', 'Какие задачи вам нравятся? Расскажите, что уже пробовали и чему хотите научиться.')
  add(map, 'p', 'Здесь появятся подходящие роли и первые шаги, когда мы уточним ваши интересы и опыт.')
}

async function openCard(path) {
  const request = ++cardRequest
  const body = $('dialog article')
  body.textContent = 'Загружаем карточку…'
  dialog.showModal()
  try {
    const item = await details(path)
    if (request !== cardRequest) return
    body.replaceChildren()
    add(body, 'b', 'Карточка прототипа')
    add(body, 'h3', item.title)
    add(body, 'p', item.description)
    add(body, 'small', item.source || 'Источник не указан')
  } catch {
    if (request === cardRequest) body.textContent = 'Карточка недоступна. Закройте окно и попробуйте снова.'
  }
}

function buildMap(roles) {
  const result = document.createDocumentFragment()
  for (const role of roles.slice(0, 3)) {
    const card = add(result, 'article', '')
    add(card, 'h3', role.title)
    add(card, 'p', role.reason)
    add(card, 'b', 'Что подтянуть')
    add(card, 'p', role.skill_gaps.join(' · ') || 'Пробелы не указаны')
    add(card, 'b', 'Ближайшие шаги')
    for (const step of role.steps) {
      add(card, 'div', step.title)
      if (step.link_kind === 'prototype' && step.url) {
        add(card, 'button', 'Карточка прототипа').onclick = () => openCard(step.url)
      } else if (step.link_kind === 'platform' && /^https:\/\//i.test(step.url)) {
        const link = add(card, 'a', 'Открыть в Пульсе ↗')
        link.href = step.url
        link.target = '_blank'
        link.rel = 'noopener noreferrer'
      }
    }
  }
  return result
}

async function send() {
  const message = input.value.trim()
  if (busy || !message) return
  busy = true
  const controls = [...document.querySelectorAll('header button, form button, textarea')]
  controls.forEach(node => node.disabled = true)
  status.textContent = 'Ждём ответ…'
  try {
    const reply = await chat({message, ...(session ? {session_id: session} :
      demoPending ? {demo_profile_id: profile} : {})})
    const labels = {clarify: 'Уточнение', ready: 'Карта готова', insufficient_catalog: 'В каталоге нет подходящего элемента'}
    if (!reply.session_id || !reply.message || !Object.hasOwn(labels, reply.status)) throw Error()
    const cards = reply.status === 'ready' ? buildMap(reply.roles) : null
    if (cards && cards.childElementCount < 2) throw Error()
    session = reply.session_id
    demoPending = false
    add(log, 'p', message, 'mine')
    add(log, 'p', labels[reply.status] + '\n' + reply.message)
    log.scrollTop = log.scrollHeight
    if (cards) map.replaceChildren(cards)
    input.value = status.textContent = ''
  } catch {
    status.textContent = 'Не удалось получить ответ. Сообщение сохранено. Нажмите «Отправить» ещё раз.'
  } finally {
    busy = false
    controls.forEach(node => node.disabled = false)
    input.focus({preventScroll:true})
  }
}

$('#demo').onclick = () => {
  reset()
  demoPending = true
  $('#mode').textContent += ' · синтетический профиль'
  input.value = 'Мне нравится искать закономерности в данных. С чего начать?'
  send()
}
$('#reset').onclick = reset
$('#close').onclick = () => dialog.close()
$('form').onsubmit = event => { event.preventDefault(); send() }
input.onkeydown = event => {
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
    event.preventDefault()
    send()
  }
}
reset()
