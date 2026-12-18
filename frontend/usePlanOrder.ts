import {useEffect,useRef,useState,type PointerEvent,type KeyboardEvent} from 'react'

type Drag = {
 id:number; x:number; y:number; source:HTMLElement; targets:HTMLElement[]
 ghost?:HTMLElement; target?:HTMLElement; frame?:number
}
function clear(d?:Drag){
 if(!d)return
 if(d.frame)cancelAnimationFrame(d.frame)
 d.source.classList.remove('moving')
 d.target?.classList.remove('landing')
 d.ghost?.remove()
}

export function usePlanOrder(enabled:boolean,lengths:number[]){
 // Row and task IDs stay fixed. Only their display positions change.
 const [order,setOrder]=useState(()=>[lengths.map((_,i)=>i),
   ...lengths.map(length=>Array.from({length},(_,i)=>i))])
 const drag=useRef<Drag|null>(null)
 const blockClick=useRef(false)
 const [message,announce]=useState('')
 useEffect(()=>()=>{clear(drag.current??undefined);drag.current=null},[enabled])

 function controls(group:number,id:number){
  const list=order[group]
  const from=list.indexOf(id)
  function move(to:number){
   if(to===from||to<0||to>=list.length)return
   const next=list.slice()
   next.splice(from,1)
   next.splice(to,0,id)
   setOrder(order.map((items,i)=>i===group?next:items))
   announce((group?'Задача':'Ветка')+' перемещена на позицию '+(to+1)+' из '+list.length)
  }
  return {
   'data-order':group,
   'aria-description':'Перетащите или используйте Alt и стрелки для перемещения',
   onKeyDown(e:KeyboardEvent<HTMLButtonElement>){
    if(e.key==='Escape'&&drag.current){clear(drag.current);drag.current=null;return}
    if(!e.altKey||!e.key.startsWith('Arrow'))return
    e.preventDefault()
    move(from+(['ArrowLeft','ArrowUp'].includes(e.key)?-1:1))
   },
   onClickCapture(e:React.MouseEvent<HTMLButtonElement>){
    if(blockClick.current&&e.detail){e.preventDefault();e.stopPropagation()}
    blockClick.current=false
   },
   onPointerDown(e:PointerEvent<HTMLButtonElement>){
    if(!e.isPrimary||e.button!==0)return
    blockClick.current=false
    if(e.pointerType==='touch'&&!(e.target as HTMLElement).closest('.grip'))return
    const button=e.currentTarget
    const root=button.closest('.routeRows')!
    const source=group?button:button.closest<HTMLElement>('.lane')!
    const targets=Array.from(root.querySelectorAll<HTMLElement>(group?'[data-order="'+group+'"]':'.lane'))
    button.setPointerCapture(e.pointerId)
    drag.current={id:e.pointerId,x:e.clientX,y:e.clientY,source,targets}
   },
   onPointerMove(e:PointerEvent<HTMLButtonElement>){
    const d=drag.current
    if(!d||d.id!==e.pointerId)return
    const dx=e.clientX-d.x,dy=e.clientY-d.y
    if(!d.ghost){
     if(Math.hypot(dx,dy)<6)return
     blockClick.current=true
     const ghost=document.createElement('div')
     ghost.className='planDragGhost'
     ghost.textContent=e.currentTarget.innerText.replaceAll('\n',' · ')
     ghost.setAttribute('aria-hidden','true')
     document.body.append(ghost)
     d.ghost=ghost
     d.source.classList.add('moving')
    }
    const {clientX:x,clientY:y}=e
    d.ghost.style.left=Math.max(8,Math.min(innerWidth-d.ghost.offsetWidth-8,x+12))+'px'
    d.ghost.style.top=Math.max(8,Math.min(innerHeight-d.ghost.offsetHeight-8,y+12))+'px'
    if(d.frame)cancelAnimationFrame(d.frame)
    function update(){
     if(!d||drag.current!==d)return
     const velocity=y<60?-10:y>innerHeight-60?10:0
     if(velocity){window.scrollBy(0,velocity);d.frame=requestAnimationFrame(update)}
     d.target?.classList.remove('landing')
     d.target=d.targets.find(el=>{
      const r=el.getBoundingClientRect()
      return y>=r.top-4&&y<=r.bottom+4&&x>=r.left-5&&x<=r.right+5
     })
     if(d.target!==d.source)d.target?.classList.add('landing')
    }
    update()
   },
   onPointerUp(e:PointerEvent<HTMLButtonElement>){
    const d=drag.current
    if(!d||d.id!==e.pointerId)return
    if(d.target)move(d.targets.indexOf(d.target))
    clear(d)
    drag.current=null
   },
   onLostPointerCapture(e:PointerEvent<HTMLButtonElement>){
    if(drag.current?.id===e.pointerId){clear(drag.current);drag.current=null}
   }
  }
 }
 return {order,controls,message}
}
