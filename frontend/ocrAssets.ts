import {readFileSync} from 'node:fs'
import type {Plugin} from 'vite'

// Stable filenames are required by the OCR worker when loading language packs.
export function ocrAssets():Plugin {
  const assets = new Map([
    ['worker.min.js','tesseract.js/dist/worker.min.js'],
    ['core.js','tesseract.js-core/tesseract-core-lstm.wasm.js'],
    ...['rus','eng'].map(lang=>[lang+'.traineddata.gz',
      '@tesseract.js-data/'+lang+'/4.0.0_best_int/'+lang+'.traineddata.gz'] as const)
  ])
  return {
    name:'local-ocr',
    configureServer(server){
      server.middlewares.use('/ocr',(req,res,next)=>{
        const path = assets.get(req.url?.slice(1) ?? '')
        if (!path) return next()
        res.setHeader('Content-Type',path.endsWith('.js')?'application/javascript':'application/octet-stream')
        res.end(readFileSync('node_modules/'+path))
      })
    },
    generateBundle(){
      for (const [name,path] of assets)
        this.emitFile({type:'asset',fileName:'ocr/'+name,source:readFileSync('node_modules/'+path)})
    }
  }
}
