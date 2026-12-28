// Display-only preferences and registered grammatical tag typography.
function grammarLabel(s,lid=activeLanguage){const description=grammarDefinitions(lid).get(String(s).toLowerCase());return `<span class="grammar-label"${description?` title="${esc(description)}"`:''}>${esc(s).replace(/#sub\[([^\[\]]*)\]/g,'<sub>$1</sub>').replace(/#(?:super|sup)\[([^\[\]]*)\]/g,'<sup>$1</sup>')}</span>`;}
function phonologicalBoundary(form){return /^(#+)$/.test(String(form).trim().replace(/\\#/g,'#'));}
function boundaryName(form,lid){const hashes=String(form).trim().replace(/\\#/g,'#'),m=JSON.parse(languageList.find(l=>l.id===lid)?.metadata||'{}');return m.phonological_boundaries?.[hashes]||(globalThis.CorporiumI18n?.f("d738c4eae1b27d",()=>[hashes.length])??`音系单位边界（${hashes.length} 个 #）`);}
function boundaryGloss(w,lid){return '';}
const grammarDisplayCache=new Map(),renderedGlossCache=new Map();
let grammarDisplayVersion=0,renderedGlossLocale,renderedGlossFormatter;
function registeredTags(lid){
 const metadata=languageList.find(l=>l.id===lid)?.metadata||'{}',cached=grammarDisplayCache.get(lid);
 if(cached?.metadata===metadata)return cached.names;
 const definitions=new Map(Object.entries(JSON.parse(metadata).glossary||{}).map(([name,description])=>[name.toLowerCase(),description]));
 const names=new Set(definitions.keys()),spellings=new Set(Object.keys(JSON.parse(metadata).glossary||{}));grammarDisplayCache.set(lid,{metadata,names,definitions,spellings,version:++grammarDisplayVersion});return names;
}
function grammarDefinitions(lid){registeredTags(lid);return grammarDisplayCache.get(lid).definitions;}
function hasRegisteredTag(s,lid,explicit=false){const names=registeredTags(lid);return names.has(s.toLowerCase())&&(explicit||!['a','all','art','pass'].includes(s.toLowerCase())||s===s.toUpperCase()||grammarDisplayCache.get(lid).spellings.has(s));}
function isRegisteredTag(s,lid){const m=s.match(/^([123])([A-Za-z]+)$/);return hasRegisteredTag(s,lid)||!!(m&&hasRegisteredTag(m[2],lid));}
function glossAtomParts(text){
 const scripts=[];let marker='\ue000';while(text.includes(marker))marker+='\ue000';
 const masked=text.replace(/#(?:sub|super|sup)\[[^\[\]]*\]/g,s=>{scripts.push(s);return marker+(scripts.length-1)+marker;});
 return masked.split(/([\s.\-=:+~/;\\,!?，。；：！？\[\](){}<>«»“”"']+)/).map(p=>p.replace(new RegExp(marker+'(\\d+)'+marker,'g'),(_,n)=>scripts[Number(n)]));
}
function richGloss(s,lid=activeLanguage,grammatical=false){
 const known=registeredTags(lid);
 const locale=globalThis.CorporiumI18n?.locale,formatter=globalThis.CorporiumI18n?.f;
 if(locale!==renderedGlossLocale||formatter!==renderedGlossFormatter){renderedGlossCache.clear();renderedGlossLocale=locale;renderedGlossFormatter=formatter;}
 const text=String(s||'').replace(/\\([~?\[\]#])/g,'$1');
 const cacheKey=text.length<=512?JSON.stringify([grammarDisplayCache.get(lid).version,Boolean(grammatical),text]):null;
 if(cacheKey!==null&&renderedGlossCache.has(cacheKey)){const value=renderedGlossCache.get(cacheKey);renderedGlossCache.delete(cacheKey);renderedGlossCache.set(cacheKey,value);return value;}
 function token(t,bracketed){if(!t)return '';if(hasRegisteredTag(t,lid,bracketed))return grammarLabel(t,lid);const m=t.match(/^([123])([A-Za-z]+)$/);return m&&hasRegisteredTag(m[2],lid,bracketed)?m.slice(1).map(p=>hasRegisteredTag(p,lid,bracketed)?grammarLabel(p,lid):esc(p)).join(''):esc(t);}
 const plain=(t,bracketed=false)=>t.split(/([\s.\-=:+~/;\\,!?，。；：！？\[\](){}<>«»“”"']+)/).map((p,i)=>i%2?p.split('>').map(esc).join((globalThis.CorporiumI18n?.f("1c10f9928c8ba6",()=>[])??'<span class="gloss-relation" title="语义与论元关系：左侧 → 右侧">&gt;</span>')):token(p,bracketed)).join('');
 function fragment(t,bracketed=false){
  if(t.includes('_'))return glossAtomParts(t).map(p=>{
   if(!p.includes('_'))return fragment(p,bracketed);
   if(hasRegisteredTag(p,lid,bracketed))return grammarLabel(p,lid);
   return p.split(/(#(?:sub|super|sup)\[[^\[\]]*\])/g).map(v=>/^#(?:sub|super|sup)\[/.test(v)?(v.startsWith('#sub[')?'<sub>':'<sup>')+esc(v.slice(v.indexOf('[')+1,-1))+(v.startsWith('#sub[')?'</sub>':'</sup>'):esc(v)).join('');
  }).join('');
  return t.split(/([A-Za-z0-9]+(?:#(?:sub|super|sup)\[[^\[\]]*\])+|#(?:sub|super|sup)\[[^\[\]]*\])/g).map(p=>{
   if(!/#(?:sub|super|sup)\[/.test(p))return plain(p,bracketed);
   if(known.has(p.toLowerCase()))return grammarLabel(p,lid);
   return p.split(/(#(?:sub|super|sup)\[[^\[\]]*\])/g).map(v=>/^#(?:sub|super|sup)\[/.test(v)?(v.startsWith('#sub[')?'<sub>':'<sup>')+plain(v.slice(v.indexOf('[')+1,-1))+(v.startsWith('#sub[')?'</sub>':'</sup>'):plain(v)).join('');
  }).join('');
 }
 // Identify grammatical brackets before rendering script runs. Splitting a
 // decorated tag first would detach it from <...> and lose the infix context.
 let out='',buffer='',at=0;
 for(const m of text.matchAll(/#(?:sub|super|sup)\[[^\[\]]*\]|<[^<]*>|\[(?:#(?:sub|super|sup)\[[^\[\]]*\]|[^\[\]])*\]/g)){
  buffer+=text.slice(at,m.index);at=m.index+m[0].length;
  if(m[0].startsWith('#')){buffer+=m[0];continue;}
  out+=fragment(buffer,grammatical);buffer='';const infix=m[0].startsWith('<');
  out+='<span class="'+(infix?'gloss-infix':'gloss-bracket')+'">'+(infix?'&lt;':'[')+fragment(m[0].slice(1,-1),true)+(infix?'&gt;':']')+'</span>';
 }
 const html=out+fragment(buffer+text.slice(at),grammatical);
 if(cacheKey!==null&&html.length<=8192){renderedGlossCache.set(cacheKey,html);if(renderedGlossCache.size>1024)renderedGlossCache.delete(renderedGlossCache.keys().next().value);}
 return html;
}
// Display a gloss outside its sentence/entry container using its own language.
function glossDisplay(value,lid=activeLanguage){
 const metadata=JSON.parse(languageList.find(l=>l.id===lid)?.metadata||'{}');
 return `<span class="gloss" style="${languageTypography(metadata)}">${richGloss(value,lid)}</span>`;
}
function senseDisplay(sense,lid=activeLanguage){
 const gloss=senseGloss(sense);
 return gloss?glossDisplay(gloss,lid):rich(sense.definition||'');
}
function glossEditParts(text,gloss=true){
 const parts=[],ranges=[...text.matchAll(/<[^<]*>/g)].map(m=>[m.index,m.index+m[0].length]);let start=0,depth=0;
 for(let i=0;i<text.length;i++){const c=text[i];if(c==='[')depth++;else if(c===']')depth=Math.max(0,depth-1);else if(c==='\\'&&text[i+1]==='~')i++;else if(!depth&&!ranges.some(([a,b])=>a<=i&&i<b)&&(gloss?'~-.＝=:+/>;\\':'~-＝=+').includes(c)){parts.push(text.slice(start,i),c);start=i+1;}}
 parts.push(text.slice(start));return parts;
}

function lexemeLabel(x){return rich(x.headword)+(x.body?.homonym_number?'<sub>'+esc(x.body.homonym_number)+'</sub>':'');}
function lexemePlainLabel(x){return x.headword+(x.body?.homonym_number?String(x.body.homonym_number).replace(/[0-9]/g,n=>'₀₁₂₃₄₅₆₇₈₉'[+n]):'');}
// Shared by text titles and dictionary headwords; only clipped text pans on hover/focus.
function setupSidebarTitlePan(host,{row,mask,text}){
 function measure(el){const title=el.querySelector(text);if(!title)return;const overflow=Math.max(0,title.scrollWidth-el.clientWidth);el.style.setProperty('--title-travel',(-overflow)+'px');el.style.setProperty('--title-duration',Math.max(6,overflow/28*2+2)+'s');el.classList.toggle('title-overflows',overflow>1);}
 // Offscreen titles only need measurement when hovered or focused. Measuring every
 // title after each row mutation forces layout thousands of times in large lists.
 let frame=0;function refresh(){if(!frame)frame=requestAnimationFrame(()=>{frame=0;host.querySelectorAll(row+':hover '+mask+','+row+':focus-within '+mask).forEach(measure);});}
 host.addEventListener('pointerover',e=>{const el=e.target.closest(mask);if(el&&!el.contains(e.relatedTarget))measure(el);});
 host.addEventListener('focusin',e=>e.target.closest(row)?.querySelectorAll(mask).forEach(measure));
 new ResizeObserver(refresh).observe(host);
 new MutationObserver(refresh).observe(host,{childList:true,subtree:true});
 document.fonts?.ready.then(refresh);document.fonts?.addEventListener('loadingdone',refresh);
 refresh();
}
let briefMode=false;
try{briefMode=localStorage.getItem('corporium-brief')==='true';}catch{}
document.documentElement.classList.toggle('brief-mode',briefMode);
function briefBody(e,kind='corpus'){return renderBody({...e,words:e.words.map(w=>({...w,unit_id:null,extra_layers:[]})),annotation_review_count:0,sentence_layers:[]},kind);}

function usageLabel(u){return (u.pos||(globalThis.CorporiumI18n?.f("fb89ce96fec48e",()=>[])??'词类待定'))+(u.subclass?' · '+u.subclass:'');}
function dictionaryTargetDescription(x){return x.target_kind==='morpheme'?[...new Set((x.body?.usages||[]).flatMap(u=>u.senses||[]).map(s=>s.short_gloss||s.definition||'').filter(Boolean))].join(' / '):(x.body?.usages||[]).map(usageLabel).join(' / ');}
function dictionaryCandidateLabel(x){const form=lexemePlainLabel({headword:x.headword,body:{homonym_number:x.homonym_number}});return x.target_kind==='morpheme'?(globalThis.CorporiumI18n?.f("0e0d695823d03f",()=>[form])??'语素 · '+form):form+' / '+(x.pos||(globalThis.CorporiumI18n?.f("a817187226de22",()=>[])??'词类未定'));}

function uiIcon(name){const paths={list:'M4 5h2 M10 5h10 M4 12h2 M10 12h10 M4 19h2 M10 19h10',settings:'M9.5 2.5h5l.5 2 2 1.2 2-.6 2.5 4.4-1.5 1.4v2.2l1.5 1.4-2.5 4.4-2-.6-2 1.2-.5 2h-5l-.5-2-2-1.2-2 .6-2.5-4.4 1.5-1.4v-2.2L2.5 9.5 5 5.1l2 .6 2-1.2.5-2 M15.5 12a3.5 3.5 0 1 1-7 0 3.5 3.5 0 0 1 7 0',copy:'M9 8h11v13H9z M5 16H3V3h12v2',delete:'M4 6h16 M9 6V3h6v3 M6 6l1 15h10l1-15 M10 10v7 M14 10v7',import:'M4 15v5h16v-5 M12 3v12 M7 10l5 5 5-5',export:'M4 15v5h16v-5 M12 15V3 M7 8l5-5 5 5',intervalDelete:'M3 6h18v12H3z M9 9l6 6 M15 9l-6 6',merge:'M2 6h7v12H2z M15 6h7v12h-7z M5 12h14 M10 9l3 3-3 3',plus:'M12 4v16 M4 12h16',refresh:'M20 8a8 8 0 1 0 0 8 M20 3v5h-5',check:'M4 12l5 5L20 6',record:'M12 5a7 7 0 1 0 0 14a7 7 0 0 0 0-14Z',context:'M4 4h16 M4 8h16 M4 16h16 M4 20h16 M3 11h18v2H3z'};return `<svg class="ui-icon" viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${paths[name]||''}"${name==='record'?' fill="currentColor"':''}/></svg>`;}
