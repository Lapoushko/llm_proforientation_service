import {useEffect,useRef,useState} from 'react'
import {actionTracker} from './events'
import {permission,transcribe} from './serverVoice'

type State = 'idle'|'consent'|'opening'|'recording'|'processing'
const release = (stream:MediaStream)=>stream.getTracks().forEach(track=>track.stop())

export function useServerVoice(append:(words:string)=>void, notify:(message:string)=>void) {
  const [state,setState] = useState<State>('idle')
  const [seconds,setSeconds] = useState(0)
  const [until,setUntil] = useState(0)
  const [wait,setWait] = useState(0)
  const current = useRef<AbortController|null>(null)
  const stop = useRef(()=>{})
  useEffect(()=>{
    if (!until) return
    const tick = ()=>{
      const left = Math.max(0,Math.ceil((until-Date.now())/1000))
      setWait(left)
      if (!left) setUntil(0)
    }
    tick()
    const timer = window.setInterval(tick,1000)
    return ()=>clearInterval(timer)
  },[until])
  useEffect(()=>{
    const leave = ()=>cancel()
    window.addEventListener('pagehide',leave)
    return ()=>{
      window.removeEventListener('pagehide',leave)
      current.current?.abort()
    }
  },[])
  function cancel() {
    current.current?.abort()
    current.current = null
    stop.current = ()=>{}
    setState('idle')
    setSeconds(0)
  }
  async function start() {
    if (state !== 'consent' || current.current || Date.now()<until) return
    const report = actionTracker()
    if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder || !window.OfflineAudioContext) {
      cancel()
      report('voice_server_error')
      notify('Запись недоступна. Откройте сайт по HTTPS или на localhost в современном браузере.')
      return
    }
    const controller = new AbortController()
    current.current = controller
    const {signal} = controller
    function finish(message:string,success=false) {
      if (signal.aborted) return
      report(success?'voice_server_success':'voice_server_error')
      cancel()
      notify(message)
    }
    setState('opening')
    try {
      const stream = await navigator.mediaDevices.getUserMedia({audio:true})
      if (signal.aborted) return release(stream)
      signal.addEventListener('abort',()=>release(stream),{once:true})
      const recorder = new MediaRecorder(stream)
      const chunks:Blob[] = []
      const reset = ()=>{
        recorder.onstop = recorder.ondataavailable = recorder.onerror = null
        chunks.length = 0
        if (recorder.state !== 'inactive') recorder.stop()
      }
      signal.addEventListener('abort',reset,{once:true})
      stream.getAudioTracks()[0].onended = ()=>finish('Микрофон отключён. Повторите запись.')
      recorder.onerror = ()=>finish('Ошибка записи. Проверьте микрофон и повторите попытку.')
      recorder.ondataavailable = e=>{if (e.data.size) chunks.push(e.data)}
      recorder.onstop = async ()=>{
        clearInterval(clock)
        clearTimeout(deadline)
        release(stream)
        if (signal.aborted) return
        setState('processing')
        const blob = new Blob(chunks,{type:recorder.mimeType})
        reset()
        const timeout = window.setTimeout(()=>finish('Сервер не ответил вовремя. Повторите попытку.'),45000)
        signal.addEventListener('abort',()=>clearTimeout(timeout),{once:true})
        try {
          const result = await transcribe(blob,signal,setUntil)
          if (signal.aborted) return
          if (result.text) append(result.text)
          finish(result.error || 'Проверьте текст перед отправкой.',!!result.text)
        } catch {
          finish('Не удалось связаться с сервером. Введите текст вручную.')
        }
      }
      stop.current = ()=>{
        if (recorder.state === 'recording') {
          recorder.stop()
          release(stream)
          setState('processing')
        }
      }
      recorder.start()
      report('voice_server_start')
      const started = performance.now()
      const clock = window.setInterval(()=>setSeconds(Math.min(30,Math.floor((performance.now()-started)/1000))),250)
      const deadline = window.setTimeout(stop.current,30000)
      signal.addEventListener('abort',()=>{clearInterval(clock); clearTimeout(deadline)},{once:true})
      setState('recording')
    } catch (e) {
      finish(e instanceof DOMException && e.name === 'NotAllowedError' ? permission :
        'Не удалось включить запись. Проверьте подключение микрофона.')
    }
  }
  return {state,seconds,wait,start,cancel,stop:()=>stop.current(),ask:()=>{notify('');setState('consent')}}
}
