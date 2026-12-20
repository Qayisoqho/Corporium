/* Calibrate shared CJK text boundaries from the rendered font chain. Latin
   controls use the engine's cap-height/alphabetic metrics. No family-name or
   per-button offsets, and no measurements during scrolling or ordinary edits. */
(()=>{
 const choose=read=>['text alphabetic','text','cap alphabetic'].map(edge=>({edge,error:Math.abs(read(edge))})).filter(x=>Number.isFinite(x.error)).sort((a,b)=>a.error-b.error)[0]?.edge||'text alphabetic';
 globalThis.CorporiumUIFontMetrics={choose};
 if(typeof document==='undefined')return;
 const root=document.documentElement,cache=new Map();let last='',pending=false;
 function update(){
  pending=false;if(!document.body||!CSS.supports('text-box-trim','trim-both'))return;
  const s=getComputedStyle(root),key=['--global-font-stack','--ui-style','--ui-weight','--ui-text-size','--text-scale'].map(k=>s.getPropertyValue(k)).join('|')+'|'+s.fontSize;
  if(key===last)return;last=key;
  let edge=cache.get(key);
  if(!edge){
   const probe=document.createElement('span');probe.className='ui-font-metrics-probe';probe.textContent='国';probe.setAttribute('aria-hidden','true');document.body.append(probe);
   try{
    const font=getComputedStyle(probe),canvas=document.createElement('canvas').getContext('2d');canvas.font=[font.fontStyle,font.fontWeight,font.fontSize,font.fontFamily].join(' ');
    const m=canvas.measureText(probe.textContent),range=document.createRange();range.selectNodeContents(probe);
    edge=choose(value=>{
     probe.style.textBoxEdge=value;
     const box=probe.getBoundingClientRect(),line=range.getBoundingClientRect();
     const baseline=line.top+(line.height-m.fontBoundingBoxAscent-m.fontBoundingBoxDescent)/2+m.fontBoundingBoxAscent;
     return baseline+(m.actualBoundingBoxDescent-m.actualBoundingBoxAscent)/2-(box.top+box.height/2);
    });
   }catch{edge='text alphabetic';}finally{probe.remove();}
   if(cache.size>=32)cache.clear();cache.set(key,edge);
  }
  if(root.style.getPropertyValue('--ui-cjk-edges')!==edge)root.style.setProperty('--ui-cjk-edges',edge);
 }
 const schedule=()=>{if(!pending){pending=true;queueMicrotask(update);}};
 const stamp=()=>['--global-font-stack','--ui-font','--ui-style','--ui-weight','--ui-text-size','--text-scale','font-size','font-family'].map(k=>root.style.getPropertyValue(k)).join('|');
 const ready=()=>{update();let previous=stamp();new MutationObserver(()=>{const next=stamp();if(next!==previous){previous=next;schedule();}}).observe(root,{attributes:true,attributeFilter:['style']});};
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',ready,{once:true});else ready();
 const fontsChanged=()=>{cache.clear();last='';schedule();};
 document.fonts?.addEventListener('loadingdone',fontsChanged);
 document.fonts?.ready.then(fontsChanged);
})();
