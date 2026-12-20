const test=require('node:test'),assert=require('node:assert/strict');
const {CorporiumSentencePageCache:Cache}=require('../web/sentence-pages.js');
function setup(options={}){
 let version='one',saved='one',draft=false,reads=0,probes=0;
 const cache=new Cache({identity:()=>version,probe:async owner=>{probes++;if(owner===saved)return true;version=saved;return false;},drafts:()=>draft,...options});
 const read=()=>{reads++;return Promise.resolve({items:[{id:'same',words:[{form:'ŋə',extra:{values:[true,null,4]}}]}]});};
 return {cache,read,reads:()=>reads,probes:()=>probes,setVersion:v=>{saved=v;},draft:v=>{draft=v;}};
}
test('cached pages still validate their revision and give callers independent containers',async()=>{
 const h=setup(),first=await h.cache.read('entries?page=1&text=x',h.read);first.items[0].words[0].extra.values.push('edit');
 const next=await h.cache.read('entries?text=x&page=1',h.read);assert.equal(h.reads(),1);assert.equal(h.probes(),1);
 assert.deepEqual(next.items[0].words[0].extra.values,[true,null,4]);assert.notEqual(first,next);
});
test('another window changing the revision cannot restore stale response or page nodes',async()=>{
 const h=setup();await h.cache.read('entries?page=1',h.read);h.setVersion('two');
 await h.cache.read('entries?page=1',h.read);assert.equal(h.reads(),2);assert.equal(h.cache.entries.size,1);
});
test('drafts bypass reading caches and writes invalidate pending publications',async()=>{
 const h=setup();await h.cache.read('entries?page=1',h.read);h.draft(true);await h.cache.read('entries?page=1',h.read);assert.equal(h.reads(),2);
 h.draft(false);let finish;const pending=h.cache.read('entries?page=2',()=>new Promise(resolve=>finish=resolve));h.cache.invalidate();finish({items:[]});await pending;assert.equal(h.cache.entries.size,0);
});
test('least recently read pages are bounded and oversized responses retain no shadow data',async()=>{
 const h=setup({pages:2});for(let page=1;page<=3;page++)await h.cache.read('entries?page='+page,h.read);
 assert.equal(h.cache.entries.size,2);await h.cache.read('entries?page=1',h.read);assert.equal(h.reads(),4);
 const small=setup({limit:100});await small.cache.read('entries',small.read);assert.equal(small.cache.entries.size,0);
 assert.ok(Cache.cost(Array(200000).fill('x'),1000)>1000);
});
test('simultaneous cache hits share a version check and never merge occurrences',async()=>{
 const h=setup();await h.cache.read('entries?page=1',h.read);await h.cache.read('entries?page=2',h.read);
 const rows=await Promise.all([h.cache.read('entries?page=1',h.read),h.cache.read('entries?page=2',h.read)]);
 assert.equal(h.probes(),1);assert.equal(rows.length,2);assert.notEqual(rows[0].items[0],rows[1].items[0]);
});
test('all reading response contracts prepare their real sources without changing repeated occurrences',()=>{
 const group={kind:'group',group:{language_id:'L',members:[{example_id:'same',record:{body:{words:[]}}},{example_id:'same',record:{body:{words:[]}}}]}};
 const data={items:[group,{entry_id:'corpus',entry:{words:[],text_language_id:'L'}},{kind:'corpus',id:'direct',words:[],text_language_id:'L'},{kind:'independent',record_id:'citation',record:{body:{words:[]},owner_language:'L'}}],vocabulary:{items:[{record:{id:'hit',kind:'corpus',body:{words:[]},owner_language:'L'}}]}};
 const before=structuredClone(data),rows=Cache.references(data);
 assert.deepEqual(rows.map(r=>r.kind+':'+r.id),['independent:same','corpus:corpus','corpus:direct','independent:citation','corpus:hit']);assert.deepEqual(data,before);
});
test('invalidation and remount account each suspended page once',async()=>{
 const h=setup(),priorEvent=global.CustomEvent;global.CustomEvent=class{};
 const root={id:'results',children:[],get childNodes(){return this.children;},set innerHTML(value){this.children=[{dataset:{formattedSource:value}}];},querySelector:()=>null,querySelectorAll(){return this.children;},replaceChildren(...nodes){this.children=nodes;},dispatchEvent(){}};
 try{
  const one=await h.cache.read('entries?page=1',h.read);h.cache.render(root,one,()=>'one');assert.equal(h.cache.nodes,1);
  h.cache.invalidate();assert.equal(h.cache.nodes,0);
  const fresh=await h.cache.read('entries?page=1',h.read);h.cache.render(root,fresh,()=>'fresh');assert.equal(h.cache.nodes,1);
  const two=await h.cache.read('entries?page=2',h.read);h.cache.render(root,two,()=>'two');assert.equal(h.cache.nodes,2);assert.deepEqual([...h.cache.retained],['fresh']);
  h.cache.invalidate();h.cache.render(root,two,()=>'uncached');assert.equal(h.cache.nodes,0);assert.equal(h.cache.retained.size,0);
 }finally{global.CustomEvent=priorEvent;}
});

test('cold pages prepare in workspace context before mounting and cached pages retain their original controls',async()=>{
 class Node{
  constructor(id){this.id=id;this.children=[];this.parentElement=null;}
  get childNodes(){return this.children;}
  cloneNode(){return new Node(this.id);}
  append(...nodes){for(const node of nodes){if(node.parentElement)node.parentElement.children=node.parentElement.children.filter(n=>n!==node);node.parentElement=this;this.children.push(node);}}
  replaceChildren(...nodes){for(const node of this.children)node.parentElement=null;this.children=[];this.append(...nodes);}
  querySelector(){return null;}
  querySelectorAll(){return [];}
  dispatchEvent(){}
 }
 const body=new Node('body'),workspace=new Node('library'),root=new Node('results');body.append(workspace);workspace.append(root);
 const h=setup({document:{body}}),calls=[],first=new Node('first'),second=new Node('second');first.onclick=()=>42;
 for(const name of ['scroll','state','studio','media','structure'])h.cache.register(name,node=>{
  assert.notEqual(node,root);assert.equal(node.parentElement.id,'library');assert.notEqual(node.parentElement,workspace);
  assert.equal(root.childNodes.includes(node.childNodes[0]),false);calls.push(name);
 });
 const prior=global.CustomEvent;global.CustomEvent=class{};
 try{
  const one=await h.cache.read('entries?page=1',h.read);h.cache.render(root,one,()=>[first]);
  assert.deepEqual(calls,['structure','media','studio','state','scroll']);assert.equal(root.childNodes[0],first);assert.equal(first.onclick(),42);
  assert.equal(h.cache.isPrepared(first,'studio'),true);
  const two=await h.cache.read('entries?page=2',h.read);h.cache.render(root,two,()=>[second]);
  const again=await h.cache.read('entries?page=1',h.read);h.cache.render(root,again,()=>{throw Error('Cached nodes must survive');});
  assert.equal(root.childNodes[0],first);assert.equal(first.onclick(),42);assert.equal(calls.length,10);
 }finally{global.CustomEvent=prior;}
});

function slicedHost(){
 class Node{
  constructor(id,card=false){this.id=id;this.card=card;this.children=[];this.dataset={};this.attrs=new Map();this.inert=false;this.isConnected=false;}
  get childNodes(){return this.children;}
  cloneNode(){return new Node(this.id);}
  append(...nodes){for(const n of nodes){n.parentElement=this;this.children.push(n);}}
  replaceChildren(...nodes){this.children=[];this.append(...nodes);}
  getAttribute(k){return this.attrs.get(k)??null;}
  setAttribute(k,v){this.attrs.set(k,v);}
  removeAttribute(k){this.attrs.delete(k);}
  querySelector(){return null;}
  querySelectorAll(q){const all=this.children.flatMap(n=>[n,...n.querySelectorAll('*')]);return q==='*'?all:q==='.editable-example'?all.filter(n=>n.card):q==='[data-formatted-source]'?all.filter(n=>n.dataset.formattedSource):[];}
  closest(){return this;}
  dispatchEvent(){}
 }
 const body=new Node('body'),root=new Node('results');root.isConnected=true;body.append(root);
 const doc={body,documentElement:{dataset:{workbench:'corpus'}}},h=setup({document:doc});
 const cards=prefix=>Array.from({length:45},(_,i)=>{const n=new Node(prefix+i,true);n.dataset.formattedSource=prefix+i;return n;});
 return {...h,root,doc,cards};
}

test('overlapping sliced pages retain copy sources, mount only the newest result and share the busy lease',async()=>{
 const h=slicedHost(),gates=[],prior=global.CustomEvent;global.CustomEvent=class{};
 h.cache.prepareInSlices=(root,current)=>new Promise(resolve=>gates.push(()=>resolve(current())));
 try{
  const old=h.cards('old'),next=h.cards('next');
  const first=h.cache.render(h.root,{},()=>old),second=h.cache.render(h.root,{},()=>next);
  assert.equal(h.root.inert,true);assert.equal(h.root.getAttribute('aria-busy'),'true');assert.equal(h.cache.retained.size,90);
  gates[1]();assert.equal(await second,true);assert.equal(h.root.children[0],next[0]);assert.equal(h.root.inert,true);
  gates[0]();assert.equal(await first,false);assert.equal(h.root.children[0],next[0]);
  assert.equal(h.root.inert,false);assert.equal(h.root.getAttribute('aria-busy'),null);assert.equal(h.cache.retained.size,0);
 }finally{global.CustomEvent=prior;}
});

test('request, workspace, revision and new-draft changes cancel pending pages without replacing the visible page',async()=>{
 const prior=global.CustomEvent;global.CustomEvent=class{};
 try{for(const reason of ['request','workspace','revision','draft','removed']){
  const h=slicedHost();let accept=true,finish;
  h.root.replaceChildren(...h.cards('visible'));
  h.cache.prepareInSlices=(root,current)=>new Promise(resolve=>finish=()=>resolve(current()));
  const pending=h.cache.render(h.root,{},()=>h.cards('stale'),'',()=>accept);
  if(reason==='request')accept=false;if(reason==='workspace')h.doc.documentElement.dataset.workbench='dictionary';
  if(reason==='revision')h.cache.invalidate();if(reason==='draft')h.draft(true);if(reason==='removed')h.root.isConnected=false;
  finish();assert.equal(await pending,false,reason);assert.equal(h.root.children[0].id,'visible0',reason);
  assert.equal(h.root.inert,false);assert.equal(h.cache.retained.size,0);
 }}finally{global.CustomEvent=prior;}
});

test('failed sliced preparation restores existing accessibility state and releases pending copy references',async()=>{
 const h=slicedHost();h.root.inert=true;h.root.setAttribute('aria-busy','false');
 h.cache.prepareInSlices=async()=>{throw Error('adapter failed');};
 await assert.rejects(h.cache.render(h.root,{},()=>h.cards('failed')),/adapter failed/);
 assert.equal(h.root.inert,true);assert.equal(h.root.getAttribute('aria-busy'),'false');assert.equal(h.cache.retained.size,0);
});

test('large page preparation yields between bounded batches and stops before preparing stale controls',async()=>{
 const h=slicedHost(),root=h.root;root.replaceChildren(...h.cards('batch'));
 const previousPerformance=global.performance,previousScheduler=global.scheduler;let now=0,yields=0,live=true,prepared=[];
 global.performance={now:()=>now};global.scheduler={yield:async()=>{yields++;if(yields===3)live=false;}};
 h.cache.prepare=node=>{prepared.push(node.id);now+=9;};
 try{assert.equal(await h.cache.prepareInSlices(root,()=>live),false);assert.equal(yields,3);assert.deepEqual(prepared,['batch0','batch1','batch2']);}
 finally{global.performance=previousPerformance;global.scheduler=previousScheduler;}
});
