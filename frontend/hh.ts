export function hhKeywords(title: string): string {
  const clean = title.replace(/\([^()]*\)/g, ' ').replace(/\s+/g, ' ').trim()
  return clean.replace(/^(?:стаж[её]р|стажировка|intern)(?:[\s:–—-]+|$)(?:по\s+)?/i, '').trim()
}

export function hhSearch(title: string, internship = false): string {
  const url = new URL('https://hh.ru/search/vacancy')
  const keywords = hhKeywords(title)
  if (keywords) url.searchParams.set('text', keywords)
  if (internship) url.searchParams.set('label', 'internship')
  return url.href
}
