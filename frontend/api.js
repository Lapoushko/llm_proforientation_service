import {base, mock, profile} from './config.js'
export {mock, profile}

async function request(path, options = {}) {
  const url = new URL(path, base + '/')
  if (url.origin !== new URL(base).origin) throw Error()
  const response = await fetch(url, {redirect:'error', signal:AbortSignal.timeout(30000), ...options})
  if (!response.ok) throw Error()
  return response.json()
}

export const chat = body => request('chat', {
  method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)
})
export const details = path => {
  if (!/^\/(?!\/)/.test(path)) throw Error()
  return request(path)
}
