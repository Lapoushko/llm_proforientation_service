import {ocrAssets} from './ocrAssets'
import {defineConfig} from 'vite'
import contract from '../API-CONTRACT.json' with { type: 'json' }

export default defineConfig(({mode, command}) => ({
  server:{proxy:{'^/api/v1/voice/transcribe$':'http://127.0.0.1:18091'}},
  plugins: [ocrAssets(), mode === 'mock' && command === 'serve' ? [{
    name: 'synthetic-catalog',
    configureServer(server) {
      const chat = contract.paths['/api/v1/chat'].post.responses
      const examples = chat[200].content['application/json'].examples
      const catalog = contract.paths['/api/v1/catalog/{item_id}'].get.responses
      const article = catalog[200].content['application/json'].examples.article.value
      const cards = new Map<string, unknown>()
      for (const h of examples.ready.value.hypotheses) {
        cards.set(h.role.id, {...h.role, type:'role', description:h.reason,
          source:'Синтетическая фикстура / ' + h.role.id})
        for (const {item,why} of h.steps) {
          cards.set(item.id, {...item, description:why, source:'Синтетическая фикстура / ' + item.id})
        }
      }
      cards.set(article.id, article)
      const start = new Date()
      start.setUTCDate(start.getUTCDate()+1)
      start.setUTCHours(13,0,0,0)
      const event = {id:'training-day',title:'Разбор карьерной карты',start:start.toISOString(),
        end:new Date(start.getTime()+45*60000).toISOString(),location:'Онлайн',
        description:'Учебный пример, не реальное мероприятие Сбера',url:null}
      const utc = (iso:string)=>iso.replace(/[-:]/g,'').split('.')[0]+'Z'
      server.middlewares.use(async (req, res, next) => {
        function send(status:number, body:unknown) {
          res.writeHead(status, {'Content-Type':'application/json'})
          res.end(JSON.stringify(body))
        }
        if (req.url==='/api/v1/map/email') return send(503,{error:{code:'unavailable',message:'В деморежиме отправка писем отключена.'}})
        const path = req.url ?? ''
        if (req.method==='GET' && path==='/api/v1/events/next') return send(200,{demo:true,event})
        if (req.method==='GET' && path==='/api/v1/events/'+event.id+'.ics') {
          res.writeHead(200,{'Content-Type':'text/calendar; charset=utf-8'})
          res.end(['BEGIN:VCALENDAR','VERSION:2.0','PRODID:-//Puls//Mock//RU','BEGIN:VEVENT',
            'UID:'+event.id+'@mock.invalid','DTSTAMP:'+utc(new Date().toISOString()),
            'DTSTART:'+utc(event.start),'DTEND:'+utc(event.end),'SUMMARY:'+event.title,
            'LOCATION:'+event.location,'DESCRIPTION:Учебный пример','END:VEVENT','END:VCALENDAR',''].join('\r\n'))
          return
        }
        if (req.method === 'GET' && path.startsWith('/api/v1/catalog/')) {
          const card = cards.get(path.slice('/api/v1/catalog/'.length))
          return card ? send(200, card) :
            send(404, catalog[404].content['application/json'].examples.catalog_item_not_found.value)
        }
        if (req.method !== 'POST' || path !== '/api/v1/chat') return next()
        try {
          let raw = ''
          for await (const chunk of req) raw += chunk
          const {message, session_id} = JSON.parse(raw)
          const status = /ваканси/i.test(message) ? 'insufficient_catalog' : session_id ? 'ready' : 'clarify'
          send(200, {...examples[status].value, session_id: session_id || crypto.randomUUID()})
        } catch {
          send(400, chat[400].content['application/json'].examples.invalid_request.value)
        }
      })
    }
  }] : []]
}))
