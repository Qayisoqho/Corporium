/* Bounded reading pages. Sources remain in SQLite; these are disposable views.
   A suspended page owns its occurrence records until it is resumed or evicted. */
class CorporiumSentencePageCache {
 constructor({identity,probe,clone=value=>structuredClone(value),drafts=()=>false,document:doc,
              limit=64*1024**2,nodeLimit=60000,pages=8}={}){
  this.identity=identity;this.probe=probe;this.clone=clone;this.drafts=drafts;this.doc=doc;
  this.limit=limit;this.nodeLimit=nodeLimit;this.pageLimit=pages;this.entries=new Map();
  this.responses=new WeakMap();this.hosts=new WeakMap();this.retained=new Set();this.processors=new Map();
  this.prepared=new WeakMap();this.mounts=new WeakMap();this.busy=new WeakMap();this.bytes=0;this.nodes=0;this.epoch=0;this.owner=null;this.checking=null;
 }
 static cost(value,limit){
  let size=0;const pending=[value],seen=new Set();
  while(pending.length&&size<=limit){const v=pending.pop();
   if(typeof v==='string')size+=32+v.length*2;
   else if(v&&typeof v==='object'){if(seen.has(v))continue;seen.add(v);size+=96;
    if(Array.isArray(v)){size+=v.length*8;if(size>limit)break;for(const item of v)pending.push(item);}
    else for(const key of Object.keys(v)){size+=32+key.length*2;pending.push(v[key]);}
   }else size+=16;
  }
  return size;
 }
 static references(data){
  const records=new Map(),add=(kind,id,language)=>{if(['corpus','independent'].includes(kind)&&id)records.set(kind+':'+id,{kind,id,language_id:language});};
  const visit=item=>{
   if(!item)return;
   const group=item.group||(item.kind==='independent-group'?item.record?.body:null);
   if(group){for(const member of group.members||[])if(member.record)add('independent',member.example_id,group.language_id||item.record?.language_id);return;}
   const record=item.record||item.data?.record;
   if(record?.body?.words){add(record.kind||item.kind,record.id||item.record_id,record.owner_language||record.language_id);return;}
   if(item.entry?.words){add('corpus',item.entry_id,item.text_language||item.entry.text_language_id);return;}
   const body=item.body||item;
   if(body.words)add(item.kind||'independent',item.id,body.language_id||item.language_id||body.text_language_id);
  };
  for(const item of data?.items||[])visit(item);
  for(const item of data?.vocabulary?.items||[])visit(item);
  for(const item of data?.rows||[])visit(item);
  return [...records.values()];
 }
 register(name,prepare){this.processors.set(name,prepare);}
 isPrepared(node,name){return !!this.prepared.get(node)?.has(name);}
 prepare(root){
  const order={commands:-1,structure:0,media:1,studio:2,state:3,scroll:4};
  for(const [name,run] of [...this.processors].sort((a,b)=>(order[a[0].split(':')[0]]??3)-(order[b[0].split(':')[0]]??3))){
   if(this.isPrepared(root,name))continue;
   run(root);for(const node of [root,...root.children,...root.querySelectorAll('.editable-example')]){let names=this.prepared.get(node);if(!names)this.prepared.set(node,names=new Set());names.add(name);}
  }
 }
 async prepareInSlices(root,current){
  const cards=[...new Set([...root.querySelectorAll('.editable-example')].map(card=>card.closest('.example-group-member,.entry,.lex-example,.analysis-hit,.survey-evidence,.dialogue-entry')||card))];
  let since=performance.now();
  for(const card of cards){
   if(!current())return false;
   this.prepare(card);
   if(performance.now()-since>=8){
    if(globalThis.scheduler?.yield)await globalThis.scheduler.yield();
    else await new Promise(resolve=>setTimeout(resolve,0));
    since=performance.now();
   }
  }
  if(!current())return false;
  // Finish group headers and other page-level controls. Prepared sentences
  // are skipped by their adapters, while their ancestor context stays intact.
  this.prepare(root);return true;
 }
 invalidate(){
  this.epoch++;this.owner=null;this.checking=null;
  for(const entry of this.entries.values())this.dispose(entry);
  this.entries.clear();this.bytes=0;this.nodes=0;
 }
 dispose(entry){
  if(!entry.valid)return;
  entry.valid=false;this.bytes-=entry.cost||0;
  for(const view of entry.views.values()){
   if(view.accounted){this.nodes-=view.count||0;view.accounted=false;}
   for(const key of view.sources||[])this.retained.delete(key);
   view.nodes=null;
  }
  entry.views.clear();
 }
 trim(){
  while(this.entries.size>this.pageLimit||this.bytes>this.limit||this.nodes>this.nodeLimit){
   const [key,entry]=this.entries.entries().next().value;
   this.entries.delete(key);this.dispose(entry);
  }
 }
 scope(){
  const owner=this.identity();
  if(owner!==this.owner){this.invalidate();this.owner=owner;}
  return owner;
 }
 async read(path,read){
  const owner=this.scope();if(!owner||this.drafts())return read();
  const url=new URL(path,'http://corporium.local/');url.searchParams.sort();
  const key=owner+'\0'+url.pathname+'?'+url.searchParams;
  let entry=this.entries.get(key);
  if(entry){
   const epoch=this.epoch;
   const checking=this.checking||(this.checking=Promise.resolve().then(()=>this.probe(owner)));
   let current;try{current=await checking;}finally{if(this.checking===checking)this.checking=null;}
   if(!current||epoch!==this.epoch||this.identity()!==owner){this.invalidate();return this.read(path,read);}
   if(entry.valid&&!this.drafts()){
    this.entries.delete(key);this.entries.set(key,entry);
    const data=this.clone(entry.data);this.responses.set(data,entry);return data;
   }
  }
  const epoch=this.epoch,data=await read();
  if(epoch!==this.epoch||owner!==this.identity()||this.drafts())return data;
  // Budget both the retained response and the independent rendering model.
  const cost=2*CorporiumSentencePageCache.cost(data,this.limit/2);
  if(cost>this.limit)return data;
  entry={key,data:this.clone(data),cost,views:new Map(),valid:true};
  const old=this.entries.get(key);if(old)this.dispose(old);
  this.entries.set(key,entry);this.bytes+=cost;this.responses.set(data,entry);this.trim();return data;
 }
 suspend(root){
  const view=this.hosts.get(root);if(!view)return;
  this.hosts.delete(root);
  if(!view.entry.valid||this.drafts()||root.querySelector('[data-inline-save],[data-inline-refresh],.new-sentence-draft')){
   view.entry.views.delete(view.key);if(view.accounted){this.nodes-=view.count||0;view.accounted=false;}
   for(const key of view.sources||[])this.retained.delete(key);return;
  }
  globalThis.CorporiumFormattedCopy?.suspend?.(root);
  view.nodes=[...root.childNodes];view.sources=[...root.querySelectorAll('[data-formatted-source]')].map(n=>n.dataset.formattedSource);
  for(const key of view.sources)this.retained.add(key);
 }
 async render(root,data,markup,variant='',accept=()=>true){
  this.scope();
  const ticket={},epoch=this.epoch,owner=this.identity(),workspace=this.doc?.documentElement?.dataset.workbench;
  this.mounts.set(root,ticket);
  const current=()=>this.mounts.get(root)===ticket&&root.isConnected!==false&&this.epoch===epoch&&this.identity()===owner&&this.doc?.documentElement?.dataset.workbench===workspace&&accept();
  if(!current())return false;
  const entry=this.responses.get(data),key=variant||root.id||'default';
  const old=this.hosts.get(root),cached=entry?.valid?entry.views.get(key):null;
  // A rebuilt owner has different guards/closures; only its current paging
  // host reuses nodes. Its response can still share the bounded data cache.
  const reusable=cached&&cached.host===root&&cached.nodes&&!this.drafts();
  if(old!==cached||!reusable)this.suspend(root);
  if(reusable){
   if(old!==cached)root.replaceChildren(...cached.nodes);
   this.hosts.set(root,cached);
   for(const source of cached.sources||[])this.retained.delete(source);
  }else{
   const content=markup();
   // Preserve ancestor context for the existing per-workspace adapters, but
   // finish structural writes before observers can see the new page. Original
   // nodes/handlers are moved, never copied, when a cached page is restored.
   if(root.cloneNode&&this.doc){
    const staged=root.cloneNode(false);let branch=staged;
    for(let parent=root.parentElement;parent;parent=parent.parentElement){const shell=parent.cloneNode(false);shell.append(branch);branch=shell;if(parent===this.doc.body)break;}
    if(typeof content==='string')staged.innerHTML=content;else staged.replaceChildren(...content);
    const sliced=!this.drafts()&&staged.querySelectorAll('.editable-example').length>40;
    if(sliced){
     const sources=[...staged.querySelectorAll('[data-formatted-source]')].map(node=>node.dataset.formattedSource);
     for(const source of sources)this.retained.add(source);
     let pending=this.busy.get(root);
     if(!pending){pending={count:0,inert:root.inert,busy:root.getAttribute('aria-busy')};this.busy.set(root,pending);root.inert=true;root.setAttribute('aria-busy','true');}
     pending.count++;
     try{if(!await this.prepareInSlices(staged,()=>current()&&!this.drafts()))return false;}
     finally{for(const source of sources)this.retained.delete(source);if(!--pending.count){this.busy.delete(root);root.inert=pending.inert;if(pending.busy===null)root.removeAttribute('aria-busy');else root.setAttribute('aria-busy',pending.busy);}}
    }else this.prepare(staged);
    if(!current())return false;
    root.replaceChildren(...staged.childNodes);
    this.prepared.set(root,this.prepared.get(staged));
   }else{
    if(typeof content==='string')root.innerHTML=content;else root.replaceChildren(...content);
    this.prepared.delete(root);this.prepare(root);
   }
   if(entry?.valid&&!this.drafts()&&!root.querySelector('[data-inline-save],[data-inline-refresh],.new-sentence-draft')){
    if(cached){if(cached.accounted){this.nodes-=cached.count||0;cached.accounted=false;}for(const source of cached.sources||[])this.retained.delete(source);}
    const view={entry,key,host:root,nodes:[...root.childNodes],sources:[],count:root.querySelectorAll('*').length,accounted:true};
    entry.views.set(key,view);this.hosts.set(root,view);this.nodes+=view.count;this.trim();
    const related=[...this.entries.values()].filter(e=>[...e.views.values()].some(v=>v.host===root));
    while(related.length>3){const prior=related.shift();if(prior!==entry){this.entries.delete(prior.key);this.dispose(prior);}}
   }
  }
  root.dispatchEvent(new CustomEvent('corporium-sentence-page',{bubbles:true}));
  return true;
 }
}
if(typeof module!=='undefined')module.exports={CorporiumSentencePageCache};
function renderSentencePage(root,data,markup,variant='',accept){
 if(globalThis.CorporiumSentencePages)return CorporiumSentencePages.render(root,data,markup,variant,accept);
 const content=markup();if(typeof content==='string')root.innerHTML=content;else root.replaceChildren(...content);
}
if(typeof window!=='undefined'){
 const identity=()=>window.corporiumWorkspaceRevision?JSON.stringify([
  typeof desktopProjectStamp==='string'?desktopProjectStamp:'',activeLanguage,window.corporiumWorkspaceRevision,
  document.documentElement.lang,typeof briefMode==='boolean'?briefMode:false
 ]):null;
 window.CorporiumSentencePages=new CorporiumSentencePageCache({identity,document,
  drafts:()=>typeof inlineDrafts!=='undefined'&&inlineDrafts.size>0,
  probe:async owner=>{
   const state=await originalApi('undo-state');
   if(owner!==identity())return false;
   if(state.workspace_revision&&state.workspace_revision===window.corporiumWorkspaceRevision)return true;
   await window.corporiumRefreshUndoState?.();return false;
  }
 });
 window.CorporiumSentencePages.supports=path=>new Set([
  'entries','example-library','example-groups-library','lexeme-examples','dictionary-examples',
  'analysis-result','analysis-group','vocabulary-occurrences','survey-detail','grammar-audit','dialogue'
 ]).has(path);
 window.CorporiumSentencePages.references=CorporiumSentencePageCache.references;
}
