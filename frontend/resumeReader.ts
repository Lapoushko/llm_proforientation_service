import type {Worker} from 'tesseract.js'

export const formats = '.pdf,.docx,.doc,.txt,.xlsx,.pptx,.csv,.png,.jpg,.jpeg'

async function office(bytes:Uint8Array,format:string) {
  const {unzipSync} = await import('fflate')
  const select = format==='docx' ? /^word\/document\.xml$/ : format==='pptx'
    ? /^ppt\/slides\/slide\d+\.xml$/ : /^xl\/(sharedStrings|worksheets\/sheet\d+)\.xml$/
  let remaining = 8*1024*1024, count = 0
  const files = unzipSync(bytes,{filter:entry=>{
    if (!select.test(entry.name)) return false
    if (++count>100 || (remaining-=entry.originalSize)<0) throw Error()
    return true
  }})
  function parse(name:string) {
    const doc = new DOMParser().parseFromString(new TextDecoder().decode(files[name]),'application/xml')
    if (doc.querySelector('parsererror')) throw Error()
    return doc
  }
  const elements = (node:Document|Element,tag:string)=>Array.from(node.getElementsByTagNameNS('*',tag))
  const text = (node:Element)=>elements(node,'t').map(t=>t.textContent).join('')
  const shared = 'xl/sharedStrings.xml'
  const strings = files[shared] ? elements(parse(shared),'si').map(text) : []
  const result:string[] = []
  let length = 0
  for (const name of Object.keys(files).sort((a,b)=>a.localeCompare(b,'en',{numeric:true}))) {
    if (name===shared) continue
    const doc = parse(name)
    for (const row of elements(doc,format==='xlsx'?'row':'p')) {
      if (row.getAttribute('hidden')==='1') continue
      if (format!=='xlsx') result.push(text(row))
      else {
        for (const cell of elements(row,'c')) {
          const value = elements(cell,'v')[0]?.textContent ?? ''
          const item = cell.getAttribute('t')==='s' ? strings[Number(value)] : text(cell)||value
          if (item) {
            if ((length+=item.length)>50000) throw Error('Выберите таблицу меньшего размера.')
            result.push(item,' ')
          }
        }
      }
      result.push('\n')
    }
  }
  return result.join('')
}

// Word 97–2003: read only the main story from the CLX piece table.
async function legacyWord(bytes:Uint8Array) {
  const cfb = await import('cfb')
  const container = cfb.read(bytes,{type:'array'})
  function stream(name:string) {
    const content = cfb.find(container,name)?.content
    if (!content) throw Error()
    return new DataView(Uint8Array.from(content).buffer)
  }
  const word = stream('WordDocument')
  const flags = word.getUint16(10,true)
  if (word.getUint16(0,true)!==0xa5ec || flags&0x100) throw Error()
  const table = stream(flags&0x200?'1Table':'0Table')
  let pos = word.getUint32(418,true)
  while (table.getUint8(pos)===1) pos+=3+table.getUint16(pos+1,true)
  if (table.getUint8(pos)!==2) throw Error()
  const pieces = (table.getUint32(pos+1,true)-4)/12
  const end = word.getUint32(76,true)
  if (!Number.isInteger(pieces) || pieces>50000 || end>50000) throw Error()
  pos+=5
  let result=''
  for (let i=0;i<pieces;i++) {
    const start = table.getUint32(pos+i*4,true)
    if (start>=end) break
    const size = Math.min(end,table.getUint32(pos+i*4+4,true))-start
    const offset = table.getUint32(pos+4*(pieces+1)+8*i+2,true)
    const single = !!(offset&0x40000000)
    const data = new Uint8Array(word.buffer,(offset&0x3fffffff)/(single?2:1),size*(single?1:2))
    result+=new TextDecoder(single?'windows-1252':'utf-16le').decode(data)
    if (result.length>50000) throw Error()
  }
  return result.replace(/\r/g,'\n').replace(/[\x00-\x09\x0b-\x1f]/g,' ')
}

export async function extract(file:File,signal:AbortSignal,status:(text:string)=>void) {
  if (file.size>10*1024*1024) throw Error('Размер файла превышает 10 МБ.')
  const format=file.name.split('.').pop()?.toLowerCase() ?? ''
  if (!formats.split(',').includes('.'+format)) throw Error('Выберите файл одного из форматов '+formats)
  const bytes=new Uint8Array(await file.arrayBuffer())
  signal.throwIfAborted()
  if (['txt','csv'].includes(format)) return new TextDecoder('utf-8',{fatal:true}).decode(bytes)
  if (['docx','xlsx','pptx'].includes(format)) return office(bytes,format)
  if (format==='doc') return legacyWord(bytes)
  let worker:Worker|undefined
  const stop=()=>{void worker?.terminate();worker=undefined}
  signal.addEventListener('abort',stop,{once:true})
  async function recognize(image:HTMLCanvasElement) {
    signal.throwIfAborted()
    if (!worker) {
      const {createWorker}=await import('tesseract.js')
      worker=await createWorker('rus+eng',1,{workerPath:'/ocr/worker.min.js',corePath:'/ocr/core.js',
        langPath:'/ocr',workerBlobURL:false,cacheMethod:'none'})
    }
    signal.throwIfAborted()
    return (await worker.recognize(image)).data.text
  }
  try {
    const canvas=document.createElement('canvas')
    const ctx=canvas.getContext('2d')!
    if (format!=='pdf') {
      status('Распознаём текст на изображении…')
      const bitmap=await createImageBitmap(file)
      const scale=Math.min(1,2400/Math.max(bitmap.width,bitmap.height))
      canvas.width=bitmap.width*scale
      canvas.height=bitmap.height*scale
      ctx.fillStyle='white'
      ctx.fillRect(0,0,canvas.width,canvas.height)
      ctx.drawImage(bitmap,0,0,canvas.width,canvas.height)
      bitmap.close()
      return await recognize(canvas)
    }
    const pdf=await import('pdfjs-dist')
    pdf.GlobalWorkerOptions.workerSrc=(await import('pdfjs-dist/build/pdf.worker.min.mjs?url')).default
    const task=pdf.getDocument({data:bytes,useSystemFonts:true})
    try {
      const doc=await task.promise
      if (doc.numPages>15) throw Error('Выберите PDF до 15 страниц.')
      const pages=[]
      for (let i=1;i<=doc.numPages;i++) {
        signal.throwIfAborted()
        const page=await doc.getPage(i)
        const content=await page.getTextContent()
        let text=content.items.map(item=>'str' in item ? item.str+(item.hasEOL?'\n':' ') : '').join('')
        if (!/\p{L}/u.test(text)) {
          status('Распознаём страницу '+i+' из '+doc.numPages+'…')
          const base=page.getViewport({scale:1})
          const viewport=page.getViewport({scale:2200/Math.max(base.width,base.height)})
          canvas.width=viewport.width
          canvas.height=viewport.height
          await page.render({canvas,viewport}).promise
          text=await recognize(canvas)
        }
        pages.push(text)
        page.cleanup()
      }
      return pages.join('\n')
    } finally {await task.destroy()}
  } finally {signal.removeEventListener('abort',stop);stop()}
}
