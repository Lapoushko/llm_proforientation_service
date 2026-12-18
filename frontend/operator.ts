import {useEffect, useRef, useState, type Dispatch, type SetStateAction} from 'react'
import {ApiError, labels, request, type Hypothesis, type Task} from './api'
import {questionableAdvice} from './privacy'

type Line = {mine:boolean; text:string}
type Update = {
  ticket:string
  state:'waiting'|'active'|'closed'
  messages:{role:'operator'|'student'; text:string; status?:'clarify'|'insufficient_catalog'; hypotheses?:Hypothesis[]; checklist?:Task[]}[]
}

export function useOperator(session:string, append:Dispatch<SetStateAction<Line[]>>,
                            fail:(error:ApiError|undefined)=>void,
                            showMap:(roles:Hypothesis[],checklist?:Task[])=>void) {
  const [current,setCurrent] = useState<Update>()
  const [feedback,setFeedback] = useState<{ticket:string; status:'open'|'saving'|'saved'|'failed'}>()
  const answered = useRef(false)
  const [offline,setOffline] = useState(false)
  const offset = useRef(0)
  const pending = useRef({message:'',nonce:''})
  const generation = useRef(0)

  function reset() {
    generation.current++
    answered.current = false
    setFeedback(undefined)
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
      const lines = update.messages.map(row=>{
        if (row.role==='student') return {mine:true,text:row.text}
        const advice = [row.text,...(row.hypotheses || []).flatMap(h=>[
          h.role.title,h.reason,...h.skill_gaps,...h.steps.flatMap(s=>[s.item.title,s.skill,s.why])
        ])]
        if (advice.some(questionableAdvice)) {
          return {mine:false,text:'Пульс\nОтвет скрыт. Попросите оператора уточнить рекомендацию.'}
        }
        answered.current = true
        if (row.hypotheses) showMap(row.hypotheses,row.checklist)
        const status = row.hypotheses ? 'ready' : row.status
        const title = status ? 'Оператор · '+labels[status] : 'Оператор'
        return {mine:false,text:title+'\n'+row.text}
      })
      offset.current += lines.length
      if (update.state==='closed') {
        lines.push({mine:false,text:'Пульс\nДиалог с оператором завершён. Снова отвечает помощник.'})
        const canRate = answered.current
        reset()
        if (canRate) setFeedback({ticket:update.ticket,status:'open'})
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
  async function rate(rating:number) {
    if (!feedback || feedback.status==='saving') return
    const ticket = feedback.ticket
    setFeedback({ticket,status:'saving'})
    try {
      await request('operator',{
        method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({session_id:session,ticket,action:'rate',rating,offset:200}),
        signal:AbortSignal.timeout(8000)
      })
      setFeedback(previous=>previous?.ticket===ticket ? {ticket,status:'saved'} : previous)
    } catch {
      setFeedback(previous=>previous?.ticket===ticket ? {ticket,status:'failed'} : previous)
    }
  }
  return {state:current?.state,offline,working,act,reset,join,rate,feedback:feedback?.status,
    dismiss:()=>setFeedback(undefined)}
}
