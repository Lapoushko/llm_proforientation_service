import pdfMake from 'pdfmake/build/pdfmake'
import fonts from 'pdfmake/build/vfs_fonts'
import type {Content} from 'pdfmake/interfaces'
import {exportCard,saveBlob} from './exportData'
import {type Entry, type Hypothesis} from './api'

export async function downloadMap(roles:Hypothesis[],signal:AbortSignal) {
  const content:Content[] = []
  const cards = new Map<string,string>()
  const blue = '#004bb8'
  function link(entry:Entry):Content {
    if (entry.link_kind === 'platform') {
      return {text:'Открыть в Пульсе',link:entry.url,style:'link'}
    }
    if (!cards.has(entry.id)) cards.set(entry.id,'card-'+cards.size)
    return {text:'Карточка прототипа',linkToDestination:cards.get(entry.id),style:'link'}
  }

  roles.forEach(({role,reason,skill_gaps,steps},index)=>{
    content.push(
      {text:'Траектория '+(index+1)+' из '+roles.length,style:'label',pageBreak:index ? 'before' : undefined},
      {text:role.title,style:'title'},link(role),
      {text:'Почему подходит',style:'heading'},reason,
      {text:'Что подтянуть',style:'heading'},skill_gaps.join(' · ') || 'Пробелы не указаны',
      {text:'Ближайшие шаги',style:'heading'}
    )
    steps.forEach(({item,skill,why},i)=>content.push(
      {text:(i+1)+'. '+item.title,bold:true,margin:[0,8,0,4]},
      {text:skill+' · '+why},link(item)
    ))
  })

  // Keep prototype links usable offline, even if the chat session has expired.
  const entries = await Promise.all([...cards.keys()].map(id=>exportCard(id,signal)))
  entries.forEach(({id,title,description},i)=>content.push(
    {text:'Карточка прототипа',id:cards.get(id),style:'label',pageBreak:i===0?'before':undefined,margin:[0,i?24:0,0,6]},
    {text:title,style:'heading'},description
  ))

  const doc = pdfMake.createPdf({
    info:{title:'Карта развития'},pageSize:'A4',pageMargins:[44,68,44,55],
    header:{text:'Пульс    /    Карта развития',bold:true,color:blue,margin:[44,26,0,0]},
    footer:page=>({text:String(page),alignment:'right',margin:[0,12,44,0],color:'#56657c'}),
    defaultStyle:{fontSize:11,lineHeight:1.35,color:'#172842'},
    styles:{
      label:{color:blue,bold:true,fontSize:10},
      title:{fontSize:23,bold:true,margin:[0,6,0,0]},
      heading:{fontSize:15,bold:true,margin:[0,14,0,4]},
      link:{decoration:'underline',color:blue,margin:[0,4,0,6]}
    },content
  },undefined,undefined,fonts)
  const blob = await new Promise<Blob>(resolve=>doc.getBlob(resolve))
  saveBlob(blob,'trajectories.pdf',signal)
}
