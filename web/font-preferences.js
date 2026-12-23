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
 // Legacy stack-wide overrides belong to the first family only.
 function featureMap(settings){
  const stack=saved(settings),byFont=settings.uiFeaturesByFont;
  const result={};
  for(const id of stack){
   if(['serif','sans-serif'].includes(id))continue;
   const raw=byFont?byFont[id]:id===stack[0]?settings.uiFeatures:null;
   const pairs=Object.entries(raw||{}).filter(([tag,value])=>
    /^[a-z][a-z0-9]{3}$/.test(tag)&&Number.isInteger(value)&&value>=0&&value<=99);
   if(pairs.length)result[id]=Object.fromEntries(pairs.sort());
  }
  return result;
 }
 // Keep UI, draft and original research faces distinct. Copy only the
 // descriptors from the application's own font rules, never the font data.
 const indexedFaces=new WeakMap();
 function faceIndex(sheet){
  // A catalog refresh replaces the style element's CSSStyleSheet.
  if(indexedFaces.has(sheet))return indexedFaces.get(sheet);
  const index=new Map();
  for(const rule of sheet.cssRules){
   if(rule.type!==CSSRule.FONT_FACE_RULE)continue;
   const name=rule.style.fontFamily.replace(/^["']|["']$/g,'');
   if(!index.has(name))index.set(name,[]);
   index.get(name).push(rule.style.cssText);
  }
  indexedFaces.set(sheet,index);
  return index;
 }
 function styledStack(settings,scope='saved',resolveSystem=false){
  const stack=saved(settings),features=featureMap(settings);
  const sheetId='ui-font-faces-'+scope;
  const previous=document.getElementById?.(sheetId);
  if(!Object.keys(features).length||!document.head){
   previous?.remove();
   return css(stack,resolveSystem);
  }
  const sources=new Map();
  const base=new URL('/style.css',location.href).href;
  for(const sheet of document.styleSheets){
   if(sheet.ownerNode?.id!=='local-font-styles'&&sheet.href!==base)continue;
   const index=faceIndex(sheet);
   for(const id of Object.keys(features)){
    const name=systemFontName(id)||id;
    const systemId='systemfont-'+Array.from(new TextEncoder().encode(name),n=>n.toString(16).padStart(2,'0')).join('');
    const faces=index.get(id)||(!['Junicode','IPAPANNEW','STIX Two Text'].includes(id)&&index.get(systemId));
    if(faces)sources.set(id,faces);
   }
  }
  const rules=[],names=[];
  for(const id of stack){
   const native=systemFontName(id)||id;
   if(features[id]){
    const alias='Corporium-'+scope+'-'+id;
    const descriptor=Object.entries(features[id]).map(([tag,n])=>'"'+tag+'" '+n).join(',');
    const faces=sources.get(id)||[];
    if(!faces.length&&!id.startsWith('localfont-'))faces.push('src:local('+JSON.stringify(native)+');');
    for(const face of faces)rules.push('@font-face{'+face+'font-family:'+JSON.stringify(alias)+';font-feature-settings:'+descriptor+';}');
    if(faces.length)names.push(JSON.stringify(alias));
    if(sources.has(id))continue;
   }
   names.push(['serif','sans-serif'].includes(id)?id:JSON.stringify(resolveSystem?native:id));
  }
  const sheet=previous||document.createElement('style');
  sheet.id=sheetId;
  const content=rules.join('\n');
  if(sheet.textContent!==content)sheet.textContent=content;
  if(!previous)document.head.append(sheet);
  return [...names,'system-ui','sans-serif'].join(',');
 }
 function restore(){
  try{
   const root=document.documentElement,style=root.style;
   const scale=localStorage.getItem('ordos-text-scale');
   if(['0.9','1','1.1','1.2','1.3','1.5'].includes(scale))style.setProperty('--text-scale',scale);
   if(localStorage.getItem('corporium-density')==='compact')root.dataset.density='compact';
   let settings={};try{settings=JSON.parse(localStorage.getItem('corporium-typography')||'{}')||{};}catch{}
   const stack=saved(settings);

   root.dataset.uiFontMode=stack.length?'custom':'system';
   const apply=()=>style.setProperty('--global-font-stack',styledStack(settings,'saved',true));
   apply();
   if(document.readyState==='loading'&&Object.keys(featureMap(settings)).length){
    document.addEventListener('DOMContentLoaded',()=>{if(!document.getElementById('local-font-styles'))apply();},{once:true});
   }
   style.setProperty('--ui-style',['italic','bolditalic'].includes(settings.uiVariant)?'italic':'normal');
   style.setProperty('--ui-weight',['bold','bolditalic'].includes(settings.uiVariant)?'700':'400');
  }catch{} // Storage restrictions still leave the CSS system default available.
 }
 globalThis.CorporiumFontPreferences={systemFontName,valid,normalize,saved,css,restore,featureMap,styledStack};
 if(typeof document!=='undefined')restore();
})();
