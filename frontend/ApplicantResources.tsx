import type {ReactNode} from 'react'

const icons = {
  course: 'M2 9l10-5 10 5-10 5z M6 11v6q6 5 12 0v-6 M22 9v7',
  work: 'M8 7V4h8v3 M3 7h18v13H3z M3 12h18 M12 11v3',
  book: 'M12 6Q7 3 2 5v14q5-2 10 1 5-3 10-1V5q-5-2-10 1v14'
}

function ResourceLink({icon, url, children}: {
  icon: keyof typeof icons
  url: string
  children: ReactNode
}) {
  return <a className="hh-link" href={url} target="_blank" rel="noopener noreferrer">
    <svg viewBox="0 0 24 24" aria-hidden="true"><path d={icons[icon]}/></svg>
    <span>{children}</span>
    <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 19 19 5M6 5h13v13"/></svg>
  </a>
}

export function ApplicantResources() {
  return <section className="hh-resources" aria-label="Дополнительные ресурсы">
    <h3>Профориентация и стажировки</h3>
    <p>Для абитуриентов · hh.ru</p>
    <ResourceLink icon="course" url="https://career.hh.ru/collection/edprogram/kursy-po-proforientacii">
      Курсы по профориентации
    </ResourceLink>
    <ResourceLink icon="work" url="https://hh.ru/stazhirovki">
      Стажировки и практика
    </ResourceLink>
    <ResourceLink icon="book" url="https://career.hh.ru/article/kakie-byvayut-vidy-obrazovaniya-v-rossii-i-v-mire">
      Образование и поступление
    </ResourceLink>
  </section>
}

export function InternshipLink({title}: {title: string}) {
  const subject = title.trim().replace(/^стаж[её]р[\s:–—-]+/i, '').trim()
  const query = new URLSearchParams({text: subject, label: 'internship'})
  return <ResourceLink icon="work" url={'https://hh.ru/search/vacancy?' + query}>
    Стажировки по {subject} на hh.ru
  </ResourceLink>
}
