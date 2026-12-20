const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync('web/formatted-copy.js','utf8');
function setup(){
 const nodes=[],records=new Map();let reads=0;
 const c=vm.createContext({records,document:{querySelectorAll:()=>nodes},getComputedStyle:()=>({visibility:'visible',contentVisibility:'auto'})});
 vm.runInContext(source.slice(source.indexOf(' const visible='),source.indexOf(' function idForGroup(')),c);
 function add(key,{root=null,hidden=false,rendered=true,deferred=null}={}){
  const el={dataset:{formattedSource:key},getClientRects(){reads++;return rendered?[{}]:[];},closest:s=>s==='dialog'?root:s.startsWith('#results')?deferred:hidden?{}:null};
  nodes.push(el);records.set(key,{});return el;
 }
 return {c,add,reads:()=>reads};
}
test('passive copy availability uses workspace/fold state without asking for layout',()=>{
 const h=setup();h.add('hidden',{hidden:true});const live=h.add('live');h.add('next');
 assert.deepEqual(Array.from(h.c.cards(null,true,false)),[live]);assert.equal(h.reads(),0);
});
test('actual copy still excludes examples hidden by computed layout',()=>{
 const h=setup();h.add('css-hidden',{rendered:false});const live=h.add('live');
 assert.deepEqual(Array.from(h.c.cards(null)),[live]);assert.equal(h.reads(),2);
});
test('closed dialogs are unavailable and the same source can have separate open occurrences',()=>{
 const h=setup(),dialog={open:false,matches:s=>s==='dialog',querySelectorAll:()=>nodes},nodes=[];
 const one=h.add('one',{root:dialog}),two=h.add('two',{root:dialog});nodes.push(one,two);
 assert.equal(h.c.cards(dialog,true,false).length,0);dialog.open=true;
 assert.deepEqual(Array.from(h.c.cards(dialog,false,false)),[one,two]);assert.equal(h.reads(),0);
});

test('skipped reading contents remain copyable without forcing descendant layout',()=>{
 const h=setup(),deferred={checkVisibility:()=>false,getClientRects:()=>[{}]};const card=h.add('offscreen',{deferred,rendered:false});
 assert.deepEqual(Array.from(h.c.cards(null)),[card]);assert.equal(h.reads(),0);
});

test('a visible summary remains copyable while a folded body stays excluded',()=>{
 const h=setup(),summary=h.add('summary'),body=h.add('body');
 const fold={parentElement:null,querySelector:()=>({contains:el=>el===summary})};
 for(const el of [summary,body])el.closest=s=>s==='details:not([open])'?fold:null;
 assert.deepEqual(Array.from(h.c.cards(null,false,false)),[summary]);assert.equal(h.reads(),0);
});

test('copy availability recovers when an unchanged page finishes its inert reading state',()=>{
 const h=setup(),card=h.add('cached'),observers=[];let inert=false,disabled,updates=0;
 card.closest=s=>s==='[hidden],[inert]'&&inert?{}:null;
 const root={nodeType:1,closest:()=>null,matches:()=>false,querySelector:()=>card};
 Object.assign(h.c,{
  active:false,$:()=>null,frame:0,
  schedule(){updates++;disabled=h.c.cards(null,true,false).length===0;},
  MutationObserver:class{constructor(callback){this.callback=callback;observers.push(this)}observe(target,options){this.options=options;}},
 });
 h.c.document.body=root;h.c.document.documentElement={};h.c.document.addEventListener=()=>{};
 vm.runInContext(source.slice(source.indexOf(' function relevant('),source.indexOf(' window.addEventListener(\'resize\'')),h.c);
 h.c.init();assert.equal(disabled,false);
 const deliver=()=>{for(const observer of observers)if(observer.options.attributeFilter?.includes('inert'))observer.callback([{type:'attributes',attributeName:'inert',target:root}]);};
 inert=true;deliver();assert.equal(disabled,true);
 inert=false;deliver();assert.equal(disabled,false);assert.equal(updates,3);assert.equal(h.reads(),0);
});
