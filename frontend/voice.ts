import {useEffect, useRef, useState} from 'react'

import {useServerVoice} from './useServerVoice'
import {permission} from './serverVoice'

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
  const [offer,setOffer] = useState(false)
  const server = useServerVoice(append,setNotice)
  function cancel() {
    const current = active.current
    active.current = undefined
    current?.abort()
  }
  useEffect(() => cancel, [])
  function clear() {
    cancel()
    server.cancel()
    setOffer(false)
    setListening(false)
    setNotice('')
  }
  function toggle() {
    if (!Recognizer) {
      setOffer(true)
      setNotice('Браузер не поддерживает распознавание речи.')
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
        active.current = undefined
        setListening(false)
        setOffer(e.error === 'network')
        setNotice(e.error === 'network' ? 'Сетевая ошибка браузерной диктовки.' :
          ['not-allowed','service-not-allowed'].includes(e.error) ? permission :
          'Не удалось распознать речь. Попробуйте ещё раз или введите текст.')
      }
      mic.onend = () => {
        if (active.current !== mic) return
        active.current = undefined
        setListening(false)
      }
      setOffer(false)
      active.current = mic
      setNotice('')
      mic.start()
      setListening(true)
    } catch {
      clear()
      setNotice('Не удалось включить микрофон.')
    }
  }
  return {listening, notice, toggle, clear, offer, server, blocked:listening || server.state !== 'idle'}
}
