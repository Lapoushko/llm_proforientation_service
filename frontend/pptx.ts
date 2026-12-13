import PptxGenJS from 'pptxgenjs'
import {exportCard,saveBlob} from './exportData'
import {type Entry, type Hypothesis} from './api'

type Page = {label:string; title:string; body:string; entry?:Entry; card?:string}

// Split long catalog descriptions before assigning slide numbers to links.
function paginate(text:string) {
  const pages:string[] = []
  let page = ''
  let lines = 0
  for (const paragraph of text.split(/\n+/)) {
    let rest = paragraph.trim()
    while (rest) {
      let end = Math.min(78,rest.length)
      if (end < rest.length && rest.lastIndexOf(' ',end)>0) end = rest.lastIndexOf(' ',end)
      page += rest.slice(0,end) + '\n'
      rest = rest.slice(end).trimStart()
      if (++lines === 9) {
        pages.push(page.trim())
        page = ''
        lines = 0
      }
    }
  }
  if (page) pages.push(page.trim())
  return pages
}

export async function downloadMap(roles:Hypothesis[],signal:AbortSignal) {
  const deck = new PptxGenJS()
  deck.layout = 'LAYOUT_WIDE'
  deck.title = 'Карта развития'
  deck.author = 'Пульс'
  const pages:Page[] = []
  const destinations = new Map<string,number>()
  function add(page:Page) {
    if (page.entry?.link_kind === 'prototype') destinations.set(page.entry.id,0)
    paginate(page.body).forEach((body,i)=>pages.push({...page,body,
      label:page.label+(i ? '   /   Продолжение' : '')}))
  }
  roles.forEach(({role,reason,skill_gaps,steps},index)=>{
    const label = 'Траектория '+(index+1)+' из '+roles.length
    add({label,title:role.title,entry:role,
      body:'Почему подходит\n'+reason+'\nЧто подтянуть\n'+(skill_gaps.join(' · ') || 'Пробелы не указаны')})
    steps.forEach(({item,skill,why},i)=>add({
      label:label+'   /   Шаг '+(i+1)+' из '+steps.length,
      title:item.title,entry:item,body:role.title+'\n'+skill+'\n'+why
    }))
  })
  const cards = await Promise.all([...destinations.keys()].map(id=>exportCard(id,signal)))
  cards.forEach(({id,title,description})=>{
    destinations.set(id,pages.length+1)
    add({label:'Карточка прототипа',title,body:description,card:id})
  })

  pages.forEach(({label,title,body,entry,card},i)=>{
    const slide = deck.addSlide()
    const blue = '004BB8'
    const base = {fontFace:'Arial',margin:0,color:'172842',fit:'shrink' as const}
    slide.background = {color:'F5F8FF'}
    slide.addText('Пульс', {...base,x:0.7,y:0.44,w:2,h:0.45,fontSize:23,bold:true,color:blue})
    slide.addText(label,{...base,x:3,y:0.44,w:9.6,h:0.45,fontSize:15,align:'right',color:blue})
    slide.addText(title,{...base,x:0.7,y:1.04,w:11.9,h:1.15,fontSize:31,bold:true})
    slide.addText(body,{...base,x:0.7,y:2.45,w:11.9,h:3.88,fontSize:18,valign:'top',paraSpaceAfter:4})
    const link = {...base,x:0.7,y:6.52,w:6,h:0.48,fontSize:16,bold:true,color:blue}
    if (entry?.link_kind === 'platform') {
      slide.addText('Открыть в Пульсе',{...link,hyperlink:{url:entry.url}})
    } else if (entry) {
      slide.addText('Карточка прототипа',{...link,hyperlink:{slide:destinations.get(entry.id)}})
    } else if (card) {
      const source = pages.findIndex(p=>p.entry?.id===card)
      slide.addText('К траектории',{...link,hyperlink:{slide:source+1}})
    }
    slide.addText((i+1)+' / '+pages.length,{...base,x:10.6,y:6.52,w:2,h:0.48,fontSize:14,align:'right'})
  })
  saveBlob(await deck.write({outputType:'blob'}) as Blob,'trajectories.pptx',signal)
}
