/* Shared, project-independent font preferences. Loaded before styles on every
   entry page so the first paint and the workspace use the same saved order. */
(()=>{
 const builtins=new Set(['IPAPANNEW','Junicode','STIX Two Text','Microsoft JhengHei','Noto Sans','Source Han Sans SC','SimSun','KaiTi','Microsoft YaHei','serif','sans-serif']);
 function systemFontName(value){
  if(typeof value!=='string'||!/^systemfont-(?:[0-9a-f]{2}){1,1024}$/.test(value))return '';
  try{const name=decodeURIComponent(value.slice(11).replace(/../g,'%$&'));return name.length<=256&&name.trim()===name&&!/^@|[\u0000-\u001f\u007f-\u009f]/.test(name)?name:'';}catch{return '';}
 }
 const valid=value=>typeof value==='string'&&(builtins.has(value)||/^localfont-[0-9a-f]{24}$/.test(value)||!!systemFontName(value));
 const normalize=values=>Array.isArray(values)?[...new Set(values.filter(valid))].slice(0,32):[];
 const saved=(settings={})=>normalize(Array.isArray(settings?.uiFonts)?settings.uiFonts:[settings?.ui]);
 const css=(values,resolveSystem=false)=>[...new Set([...normalize(values).map(v=>resolveSystem?(systemFontName(v)||v):v),'system-ui','sans-serif'])].map(v=>['serif','sans-serif','system-ui'].includes(v)?v:JSON.stringify(v)).join(',');
 function restore(){
  try{
   const root=document.documentElement,style=root.style;
   const scale=localStorage.getItem('ordos-text-scale');
   if(['0.9','1','1.1','1.2','1.3','1.5'].includes(scale))style.setProperty('--text-scale',scale);
   if(localStorage.getItem('corporium-density')==='compact')root.dataset.density='compact';
   let settings={};try{settings=JSON.parse(localStorage.getItem('corporium-typography')||'{}')||{};}catch{}
   const stack=saved(settings);
   root.dataset.uiFontMode=stack.length?'custom':'system';
   style.setProperty('--global-font-stack',css(stack,true));
   style.setProperty('--ui-style',['italic','bolditalic'].includes(settings.uiVariant)?'italic':'normal');
   style.setProperty('--ui-weight',['bold','bolditalic'].includes(settings.uiVariant)?'700':'400');
  }catch{} // Storage restrictions still leave the CSS system default available.
 }
 globalThis.CorporiumFontPreferences={systemFontName,valid,normalize,saved,css,restore};
 if(typeof document!=='undefined')restore();
})();
