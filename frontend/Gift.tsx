import {Winter} from './Winter'
import {useEffect, useRef, useState, type CSSProperties} from 'react'
import './gift.css'

export const themes = [
  ['Хвойный лес','#00674f',162,/команд|общен|помога|наставни|психолог|обучен|общат|людьми|поддержив|учить/g,'leaves'],
  ['Северное сияние','#6043ae',264,/програм|разработ|код|python|java|android|kotlin|алгоритм|сайт|приложен|робот|скрипт/g,'orbits'],
  ['Морозное утро','#225caa',215,/аналит|анализ|данны|таблиц|excel|sql|метрик|статистик|числ|график|отчёт|отчет/g,'crystal'],
  ['Зимняя вишня','#ad3056',342,/дизайн|творч|рисов|интерфейс|визуал|музык|иллюстр|рисую|рисова|фото|видео|анимац/g,'bloom'],
  ['Пряная корица','#994321',22,/бизнес|управл|проект|продукт|продаж|маркет|стратег|руковод|организ|предприним|стартап/g,'sun']
  ,
  ['Ледяной щит','#004e78',202,/кибер|безопасност|шифров|защит/g,'crystal'],
  ['Морская глубина','#005965',187,/океан|водолаз|морск|судоход/g,'orbits'],
  ['Снежная вершина','#405785',221,/спорт|туризм|поход|тренир/g,'leaves'],
  ['Янтарный свет','#855000',36,/финанс|банк|инвест|бюджет/g,'sun'],
  ['Полярная звезда','#443988',248,/космос|астроном|планет/g,'bloom'],
  ['Лесная тропа','#326325',108,/эколог|природ|растен|биолог/g,'crystal'],
  ['Черничный лёд','#513987',258,/исслед|наук|лаборатор|эксперимент/g,'orbits'],
  ['Лунный металл','#405260',206,/инженер|механик|электрон|техник/g,'leaves'],
  ['Клюквенный чай','#982343',344,/медицин|врач|лечить|фармац/g,'sun'],
  ['Вечерний город','#383f86',235,/архитектур|строит|городск/g,'bloom'],
  ['Северный ветер','#00617a',193,/логист|транспорт|доставк/g,'crystal'],
  ['Мандариновый закат','#a33b00',22,/кулин|готовить|ресторан|выпеч/g,'orbits'],
  ['Бархатная сцена','#86275c',326,/театр|актёр|актер|выступ|сцене/g,'leaves'],
  ['Сиреневый иней','#743782',288,/литератур|писать тексты|журналист|редакт/g,'sun'],
  ['Еловая ветка','#006044',162,/волонт|благотвор|добровол/g,'bloom'],
  ['Сапфировая ночь','#243d98',227,/право|юрист|закон|договор/g,'crystal'],
  ['Изумрудный лёд','#006952',167,/бухгалтер|аудит|налог/g,'orbits'],
  ['Звёздная пыль','#643693',269,/нейросет|машинное обучение|искусственн|llm/g,'leaves'],
  ['Зимний рассвет','#a12f36',356,/язык|перевод|лингвист/g,'sun'],
  ['Мятный снег','#006768',181,/тестиров|качество|баги|автотест/g,'bloom'],
] as const

export function matchTheme(answers:string[], roles:string[]) {
  const text = answers.join(' ').toLowerCase().trim().replace(/\s+/g,' ')
  const titles = roles.join(' ').toLowerCase()
  const scores = themes.map(([,,,pattern]) =>
    3 * new Set(text.match(pattern)).size + new Set(titles.match(pattern)).size)
  const best = Math.max(...scores)
  const tied = scores.flatMap((score,i) => score === best ? [i] : [])
  // Stable tie-breaker, including conversations without recognised keywords.
  let hash = 0
  for (const c of text + titles) hash = (Math.imul(hash,31) + c.charCodeAt(0)) >>> 0
  return tied[hash % tied.length]
}

export function savedTheme() {
  try {
    const n = Number(localStorage.getItem('pulse-theme'))
    return themes[n] ? n : 0
  } catch { return 0 }
}

export function Gift({color,apply,close,paused}:{color:number;close:()=>void;paused:boolean;apply:(n:number)=>void}) {
  const [name,accent,hue,,effect] = themes[color]
  const dialog = useRef<HTMLDialogElement>(null)
  const [open,reveal] = useState(() => paused || matchMedia('(prefers-reduced-motion: reduce)').matches)
  useEffect(() => {
    dialog.current?.showModal()
    const timer = setTimeout(()=>reveal(true),3100)
    return ()=>clearTimeout(timer)
  },[])
  return <dialog ref={dialog} className="gift-dialog" aria-label="Цвет чата" onClose={close}><div className="winter">
    <button className="back" onClick={close}>← К беседе</button>
    <Winter/>
    <div className="surprise" aria-live="polite">
      {!open ? <>
        <h1>Вам подарок!</h1>
        <div className="parcel" aria-hidden="true">
          <div className="lid"><i/><i/></div>
          {Array.from({length:64},(_,i)=>{
            const a = i*2.4
            return <b key={i} style={{
              '--x':Math.sin(a)*(95+i%9*19)+'px','--y':-130+Math.cos(a)*110+'px',
              background:['#ffd76c','#ff7d99','#83ffe1','#adc0ff'][i%4],
              animationDelay:1+i%7*.04+'s'
            } as CSSProperties}/>
          })}
        </div>
        <button onClick={()=>reveal(true)}>Показать цвет</button>
      </> : <div className="reveal" style={{'--h':hue,'--ink':accent} as CSSProperties}>
        <div className={`aurora ${effect}`} aria-hidden="true">
          <div className="flow"><i/><i/><i/></div>
          <div className="traces">
            {Array.from({length:12},(_,i)=><i key={i} style={{
              '--angle':i*30+'deg', animationDelay:-i*.45+'s'
            } as CSSProperties}/>)}
          </div>
        </div>
        <small>Ваш цвет чата</small>
        <h1>{name}</h1>
        <button className="apply" onClick={()=>apply(color)}>Применить и вернуться в чат →</button>
      </div>}
    </div>
  </div></dialog>
}
