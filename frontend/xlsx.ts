import ExcelJS from 'exceljs'
import type {Hypothesis} from './api'
import {headers,prototypeCards,rows,saveBlob} from './exportData'

export async function downloadMap(roles:Hypothesis[],signal:AbortSignal) {
  const cards = await prototypeCards(roles,signal)
  const book = new ExcelJS.Workbook()
  function sheet(name:string,titles:string[],widths:number[]) {
    const tab = book.addWorksheet(name,{views:[{state:'frozen',ySplit:1,xSplit:1}]})
    tab.columns = titles.map((header,i)=>({header,width:widths[i]}))
    tab.autoFilter = {from:{row:1,column:1},to:{row:1,column:titles.length}}
    tab.getRow(1).height = 32
    tab.getRow(1).eachCell(cell=>{
      cell.font = {bold:true,color:{argb:'FFFFFFFF'}}
      cell.fill = {type:'pattern',pattern:'solid',fgColor:{argb:'FF004BB8'}}
      cell.alignment = {vertical:'middle',wrapText:true}
    })
    return tab
  }
  const map = sheet('Траектории',headers,[32,46,32,26,12,38,25,42,26])
  for (const row of rows(roles)) {
    const record = map.addRow(row.map(cell=>{
      if (typeof cell==='string') return cell
      if (cell === null) return ''
      const card = cards.get(cell.id)
      return card ? {text:'Карточка прототипа',hyperlink:"#'Карточки'!A"+(card.index+2)}
        : {text:'Открыть в Пульсе',hyperlink:cell.url}
    }))
    record.eachCell(cell=>{
      cell.alignment = {vertical:'top',wrapText:true}
      if (cell.hyperlink) cell.font = {color:{argb:'FF004BB8'},underline:true}
    })
  }
  if (cards.size) {
    const tab = sheet('Карточки',['Карточка прототипа','Описание'],[42,100])
    cards.forEach(card=>{
      tab.addRow([card.title,card.description]).alignment = {vertical:'top',wrapText:true}
    })
  }
  saveBlob(new Blob([await book.xlsx.writeBuffer()],{
    type:'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
  }),'trajectories.xlsx',signal)
}
