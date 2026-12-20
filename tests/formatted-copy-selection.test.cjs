const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
function setup(shared=true,{grouped=false}={}){
 const library=shared==='library',libraryChosen=new Set(library?['source']:[]),cards=[],sharedBoxes=[];
 const nodes=[],events=new Map();
 function element(tag='span'){
  const names=new Set(),listeners=new Map(),el={tagName:tag.toUpperCase(),dataset:{},checked:false,disabled:false,isConnected:true,children:[],classList:{add:(...v)=>v.forEach(x=>names.add(x)),remove:(...v)=>v.forEach(x=>names.delete(x)),contains:x=>names.has(x)},setAttribute(){},addEventListener:(n,f)=>listeners.set(n,f),removeEventListener:(n,f)=>{if(listeners.get(n)===f)listeners.delete(n);},remove(){this.isConnected=false;this.children.forEach(c=>c.remove());},prepend(c){this.children.unshift(c);},append(...c){this.children.push(...c);},dispatchEvent(event){this.onchange?.(event);listeners.get(event.type)?.(event);return true;},fire(){this.dispatchEvent({type:'change'});},querySelector(){return null;}};
  Object.defineProperty(el,'className',{get:()=>[...names].join(' '),set:v=>{names.clear();v.split(' ').forEach(x=>names.add(x));}});nodes.push(el);return el;
 }
 const header=element(),box=shared?element('input'):null,entry=element(),card=element('section');card.dataset.formattedSource='one';card.closest=()=>entry;entry.querySelector=selector=>selector.includes('data-pick')?box:header;card.querySelector=()=>header;
 if(box){if(library){box.dataset.groupSelect='source';sharedBoxes.push(box);}else box.dataset.pick='source';box.checked=true;header.append(box);}cards.push(card);
 const c={window:{CorporiumFormattedCopy:{},CorporiumSentenceSelection:{clear(){assert.equal(c.locked,false);c.textClears=(c.textClears||0)+1;if(box&&!library)box.checked=false;},lock(value){c.locked=value;if(box&&!library)box.disabled=value;}}},document:{documentElement:{classList:{add(){},remove(){}}},createElement:element,addEventListener:(n,f)=>events.set(n,f),querySelectorAll:selector=>nodes.filter(n=>n.isConnected&&selector.split(',').some(s=>n.classList.contains(s.trim().slice(1))))},core:{build:()=>({html:'html',plain:'plain',summary:{sentences:1,warnings:[]}}),numberSelection:x=>x},records:new Map(),groupKeys:new WeakMap(),boxes:new WeakMap(),borrowed:new Map(),selected:new Set(),active:false,busy:false,owner:null,pageKeys:'',inlineDrafts:new Map(),cards:()=>cards,scope:()=>null,groupFor:()=>null,labelFor:()=>'(1)',updateControls(){},itemFor:()=>({}),$(){},corporiumStatus(){},navigator:{clipboard:{write:async()=>{throw Error('denied');}}},ClipboardItem:class{},Blob:class{},Event:class{constructor(type){this.type=type;}}};
 const publishLibrary=()=>{for(const b of sharedBoxes)b.checked=libraryChosen.has(b.dataset.groupSelect);c.libraryCount=libraryChosen.size;events.get('corporium-library-selection')?.();};
 const wire=b=>{b.onchange=()=>{b.checked?libraryChosen.add(b.dataset.groupSelect):libraryChosen.delete(b.dataset.groupSelect);publishLibrary();};};
 if(library){let locked=false;c.window.CorporiumLibrarySelection={clear(){assert.equal(locked,false);c.libraryClears=(c.libraryClears||0)+1;libraryChosen.clear();publishLibrary();},lock(value){if(value===locked)return;locked=value;c.libraryLocked=value;sharedBoxes.forEach(b=>b.disabled=value);publishLibrary();}};wire(box);}else if(box)box.onchange=()=>events.get('corporium-sentence-selection')?.();
 const group=grouped?element('article'):null,groupHeading=element('strong');let groupBox;
 if(group){group.querySelector=selector=>selector.includes('formatted-copy-group-pick')?groupBox:{querySelector:()=>groupHeading};groupHeading.prepend=b=>{groupBox=b;};c.groupFor=value=>value.group===group?group:null;card.group=group;}
 const addLibraryCard=(key,id,inGroup=true)=>{const b=element('input'),e=element('article'),n=element('section');b.dataset.groupSelect=id;b.checked=libraryChosen.has(id);n.dataset.formattedSource=key;n.group=inGroup?group:null;n.closest=()=>e;e.querySelector=selector=>selector.includes('data-group-select')?b:header;n.querySelector=()=>header;cards.push(n);sharedBoxes.push(b);wire(b);return {box:b,card:n};};
 vm.createContext(c);const s=fs.readFileSync('web/formatted-copy.js','utf8');vm.runInContext(s.slice(s.indexOf(' function finish('),s.indexOf(' function controlsFor(')),c);
 return {c,box,card,header,nodes,events,libraryChosen,publishLibrary,addLibraryCard,groupBox:()=>groupBox};
}
test('formatted selection reuses the text checkbox and adopts existing choices',async()=>{
 const {c,box,card,nodes,events}=setup();await c.clickCopy(null);assert.equal(c.boxes.get(card),box);assert.equal(c.selected.size,1);assert.equal(nodes.filter(n=>n.tagName==='INPUT').length,1);
 box.checked=false;box.fire();assert.equal(c.selected.size,0);
 box.checked=true;events.get('corporium-sentence-selection')();assert.equal(c.selected.size,1);
 c.finish();assert.equal(box.isConnected,true);assert.equal(box.checked,true);assert.equal(box.classList.contains('formatted-copy-pick'),false);assert.equal(c.locked,false);
 await c.clickCopy(null);assert.equal(c.boxes.get(card),box);assert.equal(c.selected.size,1);
});
test('failed clipboard writes preserve shared selection and unlock text operations',async()=>{
 const {c,box}=setup();await c.clickCopy(null);await assert.rejects(c.clickCopy(null),/denied/);
 assert.equal(c.active,true);assert.equal(c.selected.size,1);assert.equal(box.isConnected,true);assert.equal(box.checked,true);assert.equal(box.disabled,false);assert.equal(c.busy,false);
});
test('successful clipboard writes clear text-operation selection after copy mode ends',async()=>{
 const {c,box}=setup();c.navigator.clipboard.write=async()=>{};await c.clickCopy(null);await c.clickCopy(null);
 assert.equal(c.active,false);assert.equal(box.checked,false);assert.equal(box.isConnected,true);assert.equal(box.disabled,false);
});

test('temporary picks also clear the active corpus selection, but stale completion does not clear another view',async()=>{
 const {c,card}=setup(false);c.document.documentElement.dataset={workbench:'corpus'};c.navigator.clipboard.write=async()=>{};
 await c.clickCopy(null);const pick=c.boxes.get(card);pick.checked=true;pick.fire();await c.clickCopy(null);
 assert.equal(c.textClears,1);assert.equal(pick.isConnected,false);assert.equal(c.active,false);
 c.finish(true);assert.equal(c.textClears,1);
});
test('other sentence views place one temporary checkbox in the header without a number gutter',async()=>{
 const {c,header,nodes}=setup(false);await c.clickCopy(null);
 assert.equal(header.children[0].className,'formatted-copy-choice');assert.equal(nodes.some(n=>n.classList.contains('formatted-copy-gutter')),false);
 c.finish();assert.equal(header.children[0].isConnected,false);
 await c.clickCopy(null);assert.equal(nodes.filter(n=>n.tagName==='INPUT'&&n.isConnected).length,1);
});

test('library copy borrows its ordinary checkbox and automatic teardown retains the choice',async()=>{
 const h=setup('library');h.c.$=()=>({getAttribute:()=> 'true'});
 await h.c.clickCopy(null);assert.equal(h.c.boxes.get(h.card),h.box);assert.equal(h.nodes.filter(n=>n.tagName==='INPUT').length,1);assert.equal(h.c.selected.size,1);
 h.box.checked=false;h.box.fire();assert.equal(h.libraryChosen.size,0);assert.equal(h.c.selected.size,0);
 h.box.checked=true;h.box.fire();h.c.finish();assert.equal(h.libraryChosen.size,1);assert.equal(h.box.checked,true);assert.equal(h.box.isConnected,true);
});
test('a pending or failed library copy locks grouping actions and preserves ordinary choices',async()=>{
 const h=setup('library');let reject;h.c.navigator.clipboard.write=()=>new Promise((_,r)=>reject=r);await h.c.clickCopy(null);
 const copying=h.c.clickCopy(null);assert.equal(h.c.libraryLocked,true);assert.equal(h.box.disabled,true);
 reject(Error('denied'));await assert.rejects(copying,/denied/);assert.equal(h.c.active,true);assert.equal(h.c.libraryLocked,false);assert.equal(h.box.disabled,false);assert.equal(h.libraryChosen.size,1);
});
test('copying a library group updates ordinary choices and includes each visible occurrence in display order',async()=>{
 const h=setup('library',{grouped:true});h.libraryChosen.clear();h.box.checked=false;
 const second=h.addLibraryCard('two','second'),duplicate=h.addLibraryCard('three','source',false);h.libraryChosen.add('off-page');
 let copied;h.c.core.build=items=>{copied=items;return {html:'html',plain:'plain',summary:{sentences:items.length,warnings:[]}};};h.c.itemFor=c=>({key:c.dataset.formattedSource});h.c.navigator.clipboard.write=async()=>{};
 await h.c.clickCopy(null);h.groupBox().checked=true;h.groupBox().fire();
 assert.equal(h.libraryChosen.size,3);assert.equal(h.box.checked,true);assert.equal(second.box.checked,true);assert.equal(duplicate.box.checked,true);assert.equal(h.c.selected.size,3);assert.equal(h.groupBox().indeterminate,false);
 await h.c.clickCopy(null);assert.deepEqual(Array.from(copied,x=>x.key),['one','two','three']);assert.equal(h.libraryChosen.size,0);assert.equal(h.box.isConnected,true);assert.equal(h.c.active,false);
 await h.c.clickCopy(null);h.libraryChosen.clear();h.publishLibrary();assert.equal(h.c.selected.size,0);assert.equal(h.groupBox().checked,false);assert.equal(h.groupBox().indeterminate,false);h.c.finish();
});
test('all-language library selection remains read-only and cannot enable group creation',()=>{
 const nodes=new Map(),node=id=>{if(!nodes.has(id))nodes.set(id,{setAttribute(){},querySelectorAll:()=>[]});return nodes.get(id);};
 const c={selectionBar:{},selectButton:{setAttribute(){}},selecting:true,selectionLocked:false,chosen:new Map([['a',{language_id:'one'}],['b',{language_id:'two'}]]),activeLanguage:'all',$:node,document:{dispatchEvent(){}},Event:class{}};
 vm.createContext(c);const src=fs.readFileSync('web/example-groups.js','utf8');vm.runInContext(src.slice(src.indexOf(' function selectedState(){'),src.indexOf(' window.CorporiumLibrarySelection=')),c);c.selectedState();assert.equal(node('example-group-create').disabled,true);assert.equal(node('example-group-clear').disabled,false);
});


test('publishing copy shares the existing success and failure selection lifecycle',async()=>{
 const {c,box}=setup();let calls=0;
 c.window.CorporiumPublishing={copy:async items=>{calls++;assert.equal(items.length,1);throw Error('unsupported native tier count');}};
 await c.clickCopy(null);await assert.rejects(c.clickCopy(null),/unsupported native tier count/);
 assert.equal(c.active,true);assert.equal(box.checked,true);assert.equal(c.busy,false);
 c.window.CorporiumPublishing.copy=async()=>({message:'Typst copied',warning:[]});
 await c.clickCopy(null);assert.equal(c.active,false);assert.equal(box.checked,false);assert.equal(calls,1);
});
test('publishing generation locks choices and coalesces repeated copy commands',async()=>{
 const {c,box}=setup();let done,calls=0;
 c.window.CorporiumPublishing={copy:()=>{calls++;return new Promise(resolve=>done=resolve);}};
 await c.clickCopy(null);const pending=c.clickCopy(null);assert.equal(c.busy,true);assert.equal(box.disabled,true);
 await c.clickCopy(null);assert.equal(calls,1);done({message:'PNG copied',warning:[]});await pending;
 assert.equal(c.busy,false);assert.equal(c.active,false);assert.equal(box.checked,false);assert.equal(box.disabled,false);
});

test('copy entry toggles off with zero or nonzero choices without writing the clipboard',async()=>{
 for(const selected of [false,true]){
  const {c,box}=setup();let writes=0,clears=0;c.navigator.clipboard.write=async()=>writes++;
  c.window.CorporiumSentenceSelection.clear=()=>{clears++;box.checked=false;};box.checked=selected;
  await c.toggleCopy(null);assert.equal(c.active,true);assert.equal(c.selected.size,Number(selected));
  await c.toggleCopy(null);assert.equal(c.active,false);assert.equal(writes,0);assert.equal(clears,1);assert.equal(box.checked,false);assert.equal(box.isConnected,true);
 }
});

test('bottom copy explicitly executes existing selections and ordinary selections outside copy mode',async()=>{
 const {c,box}=setup();let writes=0;c.navigator.clipboard.write=async()=>writes++;
 await c.window.CorporiumFormattedCopy.copySelected();assert.equal(writes,1);assert.equal(c.active,false);assert.equal(box.checked,false);
 box.checked=true;await c.toggleCopy(null);await c.window.CorporiumFormattedCopy.copySelected();assert.equal(writes,2);assert.equal(c.active,false);
});

test('toggling during an outstanding clipboard write cannot cancel or start a second operation',async()=>{
 const {c,box}=setup();let done;c.navigator.clipboard.write=()=>new Promise(r=>done=r);
 await c.toggleCopy(null);const pending=c.window.CorporiumFormattedCopy.copySelected();
 await c.toggleCopy(null);assert.equal(c.active,true);assert.equal(c.busy,true);assert.equal(box.disabled,true);
 done();await pending;assert.equal(c.active,false);assert.equal(c.busy,false);
});

test('entry still protects editing drafts before starting selection',async()=>{
 const {c}=setup();c.inlineDrafts.set('corpus:source',{});
 await assert.rejects(c.toggleCopy(null),/保存或取消/);assert.equal(c.active,false);
});

test('zero choices keep the entry cancellable; clipboard activity alone supplies the busy state',()=>{
 const {c}=setup(),attrs=new Map();
 const copy={querySelector:()=>null,classList:{toggle(){}},getAttribute:k=>attrs.get(k),setAttribute:(k,v)=>attrs.set(k,v)};
 c.controls=[{root:null,copy,cancel:{},count:{}}];
 const src=fs.readFileSync('web/formatted-copy.js','utf8');vm.runInContext(src.slice(src.indexOf(' function updateControls(){'),src.indexOf(' function finish(')),c);
 c.active=true;c.updateControls();assert.equal(copy.disabled,false);assert.equal(attrs.get('aria-busy'),'false');assert.equal(attrs.get('aria-pressed'),'true');
 c.busy=true;c.updateControls();assert.equal(copy.disabled,true);assert.equal(attrs.get('aria-busy'),'true');
});

test('keyboard entry waits for the brief checkbox header to become visible and ignores stale focus',async()=>{
 const {c,box}=setup(),frames=[];let focused=0;c.requestAnimationFrame=f=>frames.push(f);box.focus=()=>focused++;
 await c.toggleCopy(null,true);assert.equal(focused,0);frames.shift()();assert.equal(focused,1);
 c.finish();await c.toggleCopy(null,true);c.finish();frames.shift()();assert.equal(focused,1);
});

test('explicit cancellation ends library selection while ordinary teardown keeps shared choices',async()=>{
 const h=setup('library');let clears=0;h.c.window.CorporiumLibrarySelection.clear=()=>{clears++;h.libraryChosen.clear();h.publishLibrary();};
 await h.c.toggleCopy(null);await h.c.toggleCopy(null);assert.equal(clears,1);assert.equal(h.libraryChosen.size,0);assert.equal(h.box.isConnected,true);
});
