import {Bookmark,Document,ExternalHyperlink,InternalHyperlink,Packer,Paragraph,TextRun} from 'docx'
import type {Entry,Hypothesis} from './api'
import {prototypeCards,saveBlob} from './exportData'

export async function downloadMap(roles:Hypothesis[],signal:AbortSignal) {
  const cards = await prototypeCards(roles,signal)
  const children:Paragraph[] = []
  const blue = '004BB8'
  function title(text:string,pageBreakBefore=false) {
    return new Paragraph({pageBreakBefore,keepNext:true,spacing:{after:180},
      children:[new TextRun({text,bold:true,size:40,color:'172842'})]})
  }
  function heading(text:string) {
    return new Paragraph({keepNext:true,spacing:{before:230,after:90},
      children:[new TextRun({text,bold:true,size:27,color:blue})]})
  }
  function link(entry:Entry) {
    const card = cards.get(entry.id)
    const children = [new TextRun({text:card?'Карточка прототипа':'Открыть в Пульсе',color:blue,underline:{}})]
    return new Paragraph({spacing:{after:160},children:[card
      ? new InternalHyperlink({anchor:'card'+card.index,children})
      : new ExternalHyperlink({link:entry.url,children})]})
  }
  roles.forEach(({role,reason,skill_gaps,steps},i)=>{
    children.push(title(role.title,i>0),link(role),heading('Почему подходит'),new Paragraph(reason),
      heading('Что подтянуть'),new Paragraph(skill_gaps.join(' · ') || 'Пробелы не указаны'),heading('Ближайшие шаги'))
    steps.forEach(({item,skill,why},j)=>children.push(
      new Paragraph({keepNext:true,children:[new TextRun({bold:true,text:(j+1)+'. '+item.title})]}),
      new Paragraph(skill+' · '+why),link(item)))
  })
  if (cards.size) children.push(title('Карточки прототипов',true))
  cards.forEach(({title,description,index})=>{
    children.push(new Paragraph({keepNext:true,spacing:{before:200,after:100},
      children:[new Bookmark({id:'card'+index,children:[new TextRun({text:title,bold:true,size:28,color:blue})]})]}))
    description.split(/\r?\n/).forEach(line=>children.push(new Paragraph(line)))
  })
  const doc = new Document({title:'Карта развития',creator:'Пульс',sections:[{children}],
    styles:{default:{document:{run:{font:'Arial',size:23,color:'172842'},paragraph:{spacing:{after:100,line:310}}}}}})
  saveBlob(await Packer.toBlob(doc),'trajectories.docx',signal)
}
