const test=require('node:test'),assert=require('node:assert/strict');
const {createCorporiumContextMenu}=require('../web/context-menu.js');
function harness(){
 const listeners={},observers=[];let selection=false,errors=[];
 const doc={documentElement:{clientWidth:600,clientHeight:400},addEventListener(name,fn){(listeners[name]??=[]).push(fn);},querySelectorAll:()=>[]};
 class Node{
  constructor(tag='div'){this.tag=tag;this.children=[];this.attrs={};this.dataset={};this.style={};this.listeners={};this.isConnected=true;this.classList={add(){},remove(){}};}
  setAttribute(k,v){this.attrs[k]=v;}getAttribute(k){return this.attrs[k];}
  append(...nodes){for(const n of nodes){n.parentElement=this;this.children.push(n);}}
  closest(selector){if(selector.includes('input,')&&this.tag==='input')return this;if(selector==='#corporium-context-menu'&&this.id==='corporium-context-menu')return this;if(selector.startsWith('button,')&&(['button','summary'].includes(this.tag)||['button','menuitem','tab'].includes(this.attrs.role)||this.tag==='input'&&['button','submit','reset'].includes(this.attrs.type)))return this;return this.parentElement?.closest(selector)||null;}
  matches(){return !!this.popover;}showPopover(){this.popover=true;}hidePopover(){this.popover=false;}
  remove(){this.isConnected=false;}
  contains(n){return n===this||this.children.some(c=>c.contains(n));}
  querySelectorAll(){return this.children.filter(n=>n.attrs.role==='menuitem');}
  addEventListener(k,f){this.listeners[k]=f;}focus(){doc.activeElement=this;}
  getBoundingClientRect(){return {left:490,right:570,top:300,bottom:330,width:190,height:250};}
  click(){return this.onclick?.();}
 }
 doc.body=new Node();doc.createElement=tag=>new Node(tag);doc.activeElement=new Node('input');
 const win={getSelection:()=>({isCollapsed:!selection,rangeCount:1,containsNode:()=>true}),getComputedStyle:()=>({fontSize:'16px'}),addEventListener:(k,f)=>listeners['window:'+k]=[f],corporiumContextError:async e=>errors.push(e?.message||'stale')};
 const prior=global.MutationObserver;global.MutationObserver=class{constructor(f){observers.push(f);}observe(){}};
 const menu=createCorporiumContextMenu(doc,win);global.MutationObserver=prior;
 const event=(type,extra={})=>{const e={type,target:new Node(),button:0,clientX:590,clientY:390,preventDefault(){this.defaultPrevented=true;},stopPropagation(){},...extra};for(const f of listeners[type]||[])f(e);return e;};
 const target=new Node(),actions=[{id:'edit',label:'Edit',run(){actions[0].calls=(actions[0].calls||0)+1;}},{id:'disabled',label:'Unavailable',disabled:true,run(){throw Error('must not run');}},{id:'copy',label:'Copy',run(){}}];
 const context={target,title:'Sentence 2',actions};
 return {menu,doc,win,Node,event,context,actions,target,errors,observers,selectText(){selection=true;}};
}
test('opening a menu captures its target without running commands and fits the viewport',()=>{
 const h=harness();h.menu.open(h.context,{x:590,y:390});assert.equal(h.actions[0].calls,undefined);assert.equal(h.menu.active.target,h.target);
 assert.equal(h.menu.active.menu.style.left,'402px');assert.equal(h.menu.active.menu.style.top,'142px');assert.equal(h.menu.active.menu.attrs.role,'menu');
});

test('a delayed page scroll event predating menu opening keeps the menu; subsequent movement closes it',()=>{
 const h=harness();h.win.scrollY=527;h.menu.open(h.context,{x:0,y:0});h.event('scroll',{target:h.doc});assert.ok(h.menu.active);
 h.win.scrollY=528;h.event('scroll',{target:h.doc});assert.equal(h.menu.active,null);
});
test('a delayed ancestor scroll event keeps the menu until the ancestor actually moves',()=>{
 const h=harness(),scroller=new h.Node();scroller.append(h.target);scroller.scrollTop=120;h.menu.open(h.context,{x:0,y:0});
 h.event('scroll',{target:scroller});assert.ok(h.menu.active);scroller.scrollTop=140;h.event('scroll',{target:scroller});assert.equal(h.menu.active,null);
});
test('only the chosen action runs, once, and closes the menu',async()=>{
 const h=harness();h.menu.open(h.context,{x:30,y:30});await h.menu.active.menu.children[1].click();assert.equal(h.actions[0].calls,1);assert.equal(h.menu.active,null);
});
test('changed identities and detached objects reject stale commands',async()=>{
 for(const detach of [false,true]){const h=harness();h.context.valid=()=>false;h.menu.open(h.context,{x:0,y:0});if(detach)h.target.isConnected=false;await h.menu.active.menu.children[1].click();assert.equal(h.actions[0].calls,undefined);assert.deepEqual(h.errors,['stale']);}
});
test('a command becoming unavailable after opening is checked again',async()=>{
 const h=harness();h.actions[0].valid=()=>false;h.menu.open(h.context,{x:0,y:0});await h.menu.active.menu.children[1].click();assert.equal(h.actions[0].calls,undefined);assert.deepEqual(h.errors,['stale']);
});
test('input controls and selected text keep their native menu and selection',()=>{
 const h=harness();h.menu.register(()=>h.context);const input=h.event('contextmenu',{target:new h.Node('input')});assert.equal(input.defaultPrevented,undefined);assert.equal(h.menu.active,null);
 h.selectText();const selected=h.event('contextmenu');assert.equal(selected.defaultPrevented,undefined);assert.equal(h.menu.active,null);
});
test('right pointer-down preserves focus and never invokes an action',()=>{
 const h=harness(),focus=h.doc.activeElement;h.menu.register(()=>h.context);const e=h.event('pointerdown',{button:2});assert.equal(e.defaultPrevented,true);assert.equal(h.doc.activeElement,focus);assert.equal(h.menu.active,null);assert.equal(h.actions[0].calls,undefined);
});

test('command buttons and their nested labels suppress menus without invoking actions or losing focus',()=>{
 for(const tag of ['button','summary','div']){const h=harness(),button=new h.Node(tag),label=new h.Node('span'),focus=h.doc.activeElement;if(tag==='div')button.attrs.role='button';button.append(label);h.target.append(button);h.menu.register(()=>h.context);h.menu.open(h.context,{x:0,y:0});h.doc.activeElement=focus;
  assert.equal(h.event('pointerdown',{target:label,button:2}).defaultPrevented,true);assert.equal(h.doc.activeElement,focus);assert.equal(h.event('contextmenu',{target:label}).defaultPrevented,true);assert.equal(h.menu.active,null);assert.equal(h.actions[0].calls,undefined);
  assert.equal(h.event('keydown',{target:label,key:'F10',shiftKey:true}).defaultPrevented,true);assert.equal(h.menu.active,null);
 }
});

test('record buttons and their labels retain both pointer and keyboard context menus',()=>{
 const h=harness(),record=new h.Node('button'),label=new h.Node('span');record.append(label);h.context.target=record;h.menu.register(()=>h.context);
 h.event('contextmenu',{target:label});assert.equal(h.menu.active.target,record);h.menu.close();h.event('keydown',{target:record,key:'ContextMenu'});assert.equal(h.menu.active.target,record);
 h.menu.close();h.selectText();assert.equal(h.event('contextmenu',{target:label}).defaultPrevented,undefined);assert.equal(h.menu.active,null);
});

test('only declared content buttons inside an object keep its menu, never sibling commands',()=>{
 const h=harness(),word=new h.Node('button'),action=new h.Node('button'),label=new h.Node('span');word.append(label);h.target.append(word,action);h.context.objectControls=[word];h.menu.register(()=>h.context);
 h.event('contextmenu',{target:label});assert.equal(h.menu.active.target,h.target);h.menu.close();h.event('contextmenu',{target:action});assert.equal(h.menu.active,null);
});

test('input command buttons and selected command labels cannot fall through to native menus',()=>{
 const h=harness(),button=new h.Node('input');button.attrs.type='submit';h.menu.register(()=>h.context);h.selectText();assert.equal(h.event('contextmenu',{target:button}).defaultPrevented,true);assert.equal(h.menu.active,null);
});
test('keyboard invocation, disabled rows and Escape preserve keyboard origin',()=>{
 const h=harness(),focus=h.doc.activeElement;h.menu.register(()=>h.context);h.event('keydown',{key:'F10',shiftKey:true});const m=h.menu.active.menu;
 assert.equal(h.doc.activeElement.dataset.contextCommand,'edit');m.listeners.keydown({key:'ArrowDown',preventDefault(){}});assert.equal(h.doc.activeElement.dataset.contextCommand,'copy');m.listeners.keydown({key:'Escape',preventDefault(){},stopPropagation(){}});assert.equal(h.menu.active,null);assert.equal(h.doc.activeElement,focus);
});
test('nested commands return to the parent menu before Escape restores focus',async()=>{
 const h=harness(),focus=h.doc.activeElement;h.context.actions=[{id:'more',label:'More',children:h.actions}];h.menu.open(h.context,{x:0,y:0});await h.menu.active.menu.children[1].click();assert.equal(h.menu.active.title,'More');
 h.menu.active.menu.listeners.keydown({key:'ArrowLeft',preventDefault(){}});assert.equal(h.menu.active.title,'Sentence 2');h.menu.close(true);assert.equal(h.doc.activeElement,focus);
});
test('scrolling inside a menu keeps it open, external scroll and language changes close it',()=>{
 const h=harness();h.menu.open(h.context,{x:0,y:0});h.event('scroll',{target:h.menu.active.menu});assert.ok(h.menu.active);h.event('scroll');assert.equal(h.menu.active,null);h.menu.open(h.context,{x:0,y:0});h.observers[0]();assert.equal(h.menu.active,null);
});
test('action errors are presented without retaining an actionable stale menu',async()=>{
 const h=harness();h.actions[0].run=async()=>{throw Error('Save first');};h.menu.open(h.context,{x:0,y:0});await h.menu.active.menu.children[1].click();assert.deepEqual(h.errors,['Save first']);assert.equal(h.menu.active,null);
});

test('reused evidence rows follow moved cells and stop targeting inactive units',()=>{
 const source=require('node:fs').readFileSync(require.resolve('../web/lexicon.js'),'utf8'),ctx={};
 require('node:vm').runInNewContext(source.slice(source.indexOf('function syncCorpusEvidenceIdentity('),source.indexOf('function corpusEvidenceDetails(')),ctx);
 const rows=[{dataset:{corpusLink:'one',evidenceWord:'0'}},{dataset:{corpusLink:'two',evidenceWord:'1'}}],root={querySelectorAll:()=>rows};
 ctx.syncCorpusEvidenceIdentity(root,[{id:'one',kind:'word',active:true,word_position:3},{id:'two',kind:'morpheme',active:false,word_position:1}]);
 assert.deepEqual(rows.map(r=>r.dataset),[{corpusLink:'one',evidenceWord:'3',evidenceKind:'word'},{corpusLink:'two',evidenceWord:'',evidenceKind:'morpheme'}]);
});
