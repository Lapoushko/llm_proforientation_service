const headings: Record<string,string> = {
  hard: 'Профессиональные навыки',
  soft: 'Гибкие навыки',
  'должностные обязанности': 'Обязанности',
}
const fields = /(?:^|\s+)(Hard|Soft|Образование|Опыт работы|Знание языков|Должностные обязанности|Обязанности|Требования|Задачи|Программа|Что вы узнаете|Для кого|Результаты обучения)\s*:\s*/gi

function paragraphs(text:string) {
  if (text.length < 360) return [text]
  // Keep sentences intact when breaking up long, unstructured descriptions.
  const chunks:string[] = []
  for (const sentence of text.split(/(?<=[.!?])\s+(?=[А-ЯЁA-Z])/)) {
    if (!chunks.length || chunks[chunks.length-1].length >= 200) chunks.push(sentence)
    else chunks[chunks.length-1] += ' ' + sentence
  }
  return chunks
}

function Block({label, body}:{label:string; body:string}) {
  const name = label.toLowerCase()
  const lines = body.split(/\n+|\s*[•▪]\s*/).map(s => s.trim()).filter(Boolean)
  const list = ['должностные обязанности','обязанности','задачи','программа'].includes(name)
  const items = list ? lines.flatMap(line => line.split(/;\s+/)) : lines
  const bullets = items.length > 1 && (list || /[•▪]/.test(body) || items.every(s => /^[-–—*]\s/.test(s)))
  return <div className="description-block">
    {label && <h4>{headings[name] ?? label}</h4>}
    {bullets ? <ul>{items.map((s,i) => <li key={i}>{s.replace(/^[-–—*]\s+/, '')}</li>)}</ul> :
      items.flatMap(paragraphs).map((s,i) => <p key={i}>{s}</p>)}
  </div>
}

export function Description({text}:{text:string}) {
  const parts = text.trim().replace(/\r\n?/g, '\n').split(fields)
  const [first, ...rest] = parts[0].split('\n')
  const intro = first.length <= 220 && /^(Статья|Видео|Аудио)\.\s/.test(first)
  const body = intro ? rest.join('\n') : parts[0]
  return <div className="description">
    {intro && <p><em>{first}</em></p>}
    {body && <Block label="" body={body}/>}
    {parts.map((label,i) => i%2 === 1 && <Block key={i} label={label} body={parts[i+1]}/>)}
  </div>
}
