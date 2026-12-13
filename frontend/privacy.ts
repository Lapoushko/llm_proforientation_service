// Conservative local checks. They cannot establish how the server ranked roles.
export function healthReference(text:string) {
  const normalized = text.normalize('NFKC').toLowerCase().replace(/[\u200b-\u200d]/g,'')
  return /(?:^|[^\p{L}])(?:овз|инвалидност|инвалид(?!аци)|диагноз|заболевани|здоровь|незряч|слабовидящ|слабослыш|глух(?:ой|ая|им|ие)|дцп|аутизм|диабет|эпилепс|колясоч|не (?:вижу|слышу)(?=\s*(?:$|[.!?]|\b\d|с рождения|(?:левым|правым|одним|обоими) (?:глаз|ух)|на (?:одно|оба) ух))|ограниченн\p{L}* возможност|нарушени\p{L}* (?:слуха|зрения))/u.test(normalized)
}

export function questionableAdvice(text:string) {
  return healthReference(text) || /(?:из-за|с уч[её]том) (?:ваших|твоих) ограничений|людям с ограничениями|вам доступны только|таким как вы/i.test(text)
    || /(?:девушкам|юношам|мужчинам|женщинам|людям с овз) (?:не подходит|не стоит|доступн\p{L}* только|лучше не)|(?:из-за|в силу) (?:вашего|твоего) (?:пола|возраста)/iu.test(text)
}
