import {useEffect, useRef, useState} from 'react'

type Recognition = {
  lang:string
  start():void
  stop():void
  abort():void
  onresult:(event:{results:ArrayLike<ArrayLike<{transcript:string}>>})=>void
  onerror:(event:{error:string})=>void
  onend:()=>void
}
type Constructor = new () => Recognition
const browser = window as Window & {SpeechRecognition?:Constructor; webkitSpeechRecognition?:Constructor}
const Recognizer = browser.SpeechRecognition ?? browser.webkitSpeechRecognition

export function useVoice(append:(words:string)=>void) {
  const active = useRef<Recognition | undefined>(undefined)
  const [listening,setListening] = useState(false)
  const [notice,setNotice] = useState('')
  function cancel() {
    const current = active.current
    active.current = undefined
    current?.abort()
  }
  useEffect(() => cancel, [])
  function clear() {
    cancel()
    setListening(false)
    setNotice('')
  }
  function toggle() {
    if (!Recognizer) {
      setNotice('Этот браузер не поддерживает голосовой ввод.')
      return
    }
    try {
      if (active.current) {
        active.current.stop()
        return
      }
      const mic = new Recognizer()
      mic.lang = 'ru-RU'
      mic.onresult = e => {
        if (active.current === mic) append(e.results[0][0].transcript.trim())
      }
      mic.onerror = e => {
        if (active.current !== mic) return
        setNotice(e.error === 'not-allowed' ? 'Разрешите доступ к микрофону в браузере.' :
          'Не удалось распознать речь. Попробуйте ещё раз или введите текст.')
      }
      mic.onend = () => {
        if (active.current !== mic) return
        active.current = undefined
        setListening(false)
      }
      active.current = mic
      setNotice('')
      mic.start()
      setListening(true)
    } catch {
      clear()
      setNotice('Не удалось включить микрофон.')
    }
  }
  return {listening, notice, toggle, clear}
}
