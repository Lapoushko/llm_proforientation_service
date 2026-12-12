import fixtures from './fixtures.json' with { type: 'json' }
import {defineConfig} from 'vite'

export default defineConfig(({mode, command}) => ({
  plugins: mode === 'mock' && command === 'serve' ? [{
    name: 'synthetic-catalog',
    configureServer(server) {

      const cards: Record<string, unknown> = fixtures.cards
      server.middlewares.use(async (req, res, next) => {
        const path = req.url ?? ''
        if (req.method === 'GET' && Object.hasOwn(cards, path)) {
          res.setHeader('Content-Type','application/json')
          return res.end(JSON.stringify(cards[path]))
        }
        if (req.method !== 'POST' || path !== '/api/v1/chat') return next()
        let raw = ''
        for await (const chunk of req) raw += chunk
        const {message, session_id} = JSON.parse(raw)
        const status = /ваканси/i.test(message) ? 'insufficient_catalog' : session_id ? 'ready' : 'clarify'
        res.setHeader('Content-Type','application/json')
        res.end(JSON.stringify({...fixtures[status], status, session_id: session_id || crypto.randomUUID()}))
      })
    }
  }] : []
}))

