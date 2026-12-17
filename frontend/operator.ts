import {useEffect, useRef, useState, type Dispatch, type SetStateAction} from 'react'
import {ApiError, request} from './api'

type Line = {mine:boolean; text:string}
type Update = {
  ticket:string
  state:'waiting'|'active'|'closed'
  messages:{role:'operator'|'student'; text:string}[]
}

export function useOperator(session:string, append:Dispatch<SetStateAction<Line[]>>,
                            fail:(error:ApiError|undefined)=>void) {
  const [current,setCurrent] = useState<Update>()
  const [offline,setOffline] = useState(false)
  const offset = useRef(0)
  const pending = useRef({message:'',nonce:''})
  const generation = useRef(0)

  function reset() {
    generation.current++
    offset.current = 0
    pending.current = {message:'',nonce:''}
    setCurrent(undefined)
    setOffline(false)
  }

  async function exchange(action:'send'|'poll'|'close', message?:string) {
    // A user action supersedes any older poll, which may contain the same lines.
    const version = ++generation.current
    if (message && message !== pending.current.message) {
      pending.current = {message,nonce:crypto.randomUUID()}
    }
    const body = {action,session_id:session,ticket:current?.ticket,offset:offset.current,
      ...(message ? pending.current : {})}
    try {
      const update:Update = await request('operator', {
        method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body),
        signal:AbortSignal.timeout(8000)
      })
      if (version !== generation.current) return false
      const lines = update.messages.map(row=>({
        mine:row.role==='student', text:row.role==='student' ? row.text : 'Оператор\n'+row.text
      }))
      offset.current += lines.length
      if (update.state==='closed') {
        lines.push({mine:false,text:'Пульс\nДиалог с оператором завершён. Снова отвечает помощник.'})
        reset()
      } else {
        setCurrent(update)
      }
      if (lines.length) append(previous=>[...previous,...lines])
      if (message) pending.current = {message:'',nonce:''}
      if (action!=='poll') fail(undefined)
      setOffline(false)
      return true
    } catch (error) {
      if (version !== generation.current) return false
      if (error instanceof ApiError && error.code==='session_not_found') {
        reset()
        fail(error)
      } else if (action==='poll') setOffline(true)
      else fail(error instanceof ApiError ? error : new ApiError('network','Нет связи. Повторите попытку.'))
      return false
    }
  }

  const [working,setWorking] = useState(false)
  async function act(action:'close'|'send', message?:string) {
    setWorking(true)
    try { return await exchange(action,message) }
    finally { setWorking(false) }
  }
  useEffect(()=>{
    if (!current || working) return
    let stopped = false
    async function poll() {
      await exchange('poll')
      if (!stopped) timer = window.setTimeout(poll,2000)
    }
    let timer = window.setTimeout(poll,2000)
    return ()=>{stopped = true; window.clearTimeout(timer)}
  },[current,working,offline])
  function join(ticket:string) {
    reset()
    setCurrent({ticket,state:'waiting',messages:[]})
  }
  return {state:current?.state,offline,working,act,reset,join}
}
