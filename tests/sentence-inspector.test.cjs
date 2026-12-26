const {test}=require('node:test'),assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs');
test('language-name actions inside a word bypass the dictionary capture handler',()=>{
 const {listeners,calls}=setup();let intercepted=false;
 const word={matches:()=>false};
 listeners.click({target:{closest:selector=>selector.startsWith('.editable-example')?word:selector.includes('[data-code-info]')?{}:null},preventDefault(){intercepted=true;},stopImmediatePropagation(){intercepted=true;}});
 assert.equal(intercepted,false);assert.equal(calls.length,0);
});
function setup(){
 const calls=[],questions=[],answers=[],elements={},listeners={},observers=[],metrics={scans:0,shows:0,closes:0};
 function dialog(){const handlers={},tabs=['dictionary','morphology'].map(tab=>({dataset:{inspectorTab:tab},setAttribute(){}}));return {open:false,hidden:false,handlers,classList:{add(){}},setAttribute(){},show(){metrics.shows++;this.open=true;},close(){metrics.closes++;this.open=false;},querySelector(s){if(s==='.sentence-inspector-tabs')return {};if(s==='form[method="dialog"]')return {addEventListener(){},removeEventListener(){}};return null;},querySelectorAll(){return tabs;},addEventListener(type,fn){handlers[type]=fn;},removeEventListener(){}};}
 elements['word-link-dialog']=dialog();elements['segmentation-dialog']=dialog();elements['segment-word']={value:'0',onchange:async()=>{}};elements['link-unit']={value:'unit'};
 const words=[{form:'a-b',unit_id:'word-0'},{form:'c-d',unit_id:'word-1'}],entry={id:'sentence',title:'source',position:4,words,text_language_id:'one'};
 const c={console,window:{addEventListener:(name,fn)=>listeners[name]=fn},items:[entry],activeLanguage:'one',segmentBusy:false,segmentDirty:false,segmentClose(){},linkUnit:{id:'unit'},MutationObserver:class{constructor(fn){observers.push(fn);}observe(){}},queueMicrotask,URLSearchParams,
  $:id=>elements[id],dockDialog(){},safe:fn=>fn,linkSafe:fn=>fn,
  document:{activeElement:{isConnected:true,focus(){}},documentElement:{classList:{add(){},remove(){}}},addEventListener:(name,fn)=>listeners[name]=fn,querySelector(){return null;}},
  api:async path=>{await new Promise(r=>setImmediate(r));return {body:{words},language_id:'one'};},
  corporiumConfirm:async message=>{questions.push(message);return answers.shift()??false;},loadLinkUnit:async()=>{},refreshSegmentation:async()=>{},
  readWordLinkDraft:()=>({notes:c.draftNotes||'pending note'}),restoreWordLinkDraft:async draft=>{c.restoredDraft=draft;return true;},
  openWordLink:async(e,w,options)=>{c.dictionaryOptions=options;c.dictionaryWord=w;calls.push(['dictionary',e.id,w.unit_id,e.independentLink?.word]);elements['word-link-dialog'].showModal();await c.loadLinkUnit();},
  openSegmentation:async(kind,id,word)=>{c.segmentDraft={kind,id,body:{words}};calls.push(['morphology',kind,id,word]);elements['segment-word'].value=String(word);c.segmentDirty=false;elements['segmentation-dialog'].showModal();}
 };
 vm.createContext(c);vm.runInContext(fs.readFileSync('web/sentence-inspector.js','utf8'),c);const inspector=c.createSentenceInspector({querySelectorAll:()=>{metrics.scans++;return [];}});
 return {c,elements,calls,questions,answers,entry,inspector,observers,metrics,listeners};
}
test('single click preserves linked defaults, double click only selects the clicked part',()=>{
 const {c}=setup(),selected=[];
 let timer;
 c.clearTimeout=()=>{timer=null;};
 c.setTimeout=(fn,ms)=>{assert.ok(ms<=200);timer=fn;};
 const part={dataset:{linkPart:'1:host'},isConnected:true};
 const click=detail=>c.selectWordByClick({detail,target:{closest:()=>part}},key=>selected.push(key));
 click(1);timer();
 click(1);click(2);
 assert.equal(timer,null);
 click(0);
 assert.deepEqual(selected,[undefined,'1:host',undefined]);
});
test('a repeat single selects the whole word and a draft allows a slower second click',()=>{
 const {c,listeners}=setup(),seen=[];
 const part={dataset:{linkPart:'1:host'},isConnected:true,closest:s=>s==='.word.inspection-origin'?{}:null};
 let timer,delay,prevented=0;
 c.clearTimeout=()=>{timer=null;};
 c.setTimeout=(fn,ms)=>{timer=fn;delay=ms;};
 const click=n=>c.selectWordByClick({detail:n,target:{closest:()=>part}},key=>seen.push(key),true);
 click(1);assert.ok(delay>=300);timer();
 click(1);listeners.pointerdown();click(2);assert.equal(timer,null);
 assert.deepEqual(seen,['@word','1:host']);
 for(const detail of [1,2])listeners.mousedown({button:0,detail,target:{closest:()=>part},preventDefault(){prevented++;}});
 assert.equal(prevented,1);
});
test('direct selection, separators and keyboard bypass the delay and stale clicks never open a dock',()=>{
 const {c,listeners}=setup(),seen=[],part={dataset:{linkPart:'1:host'},isConnected:true};
 let timer;
 c.clearTimeout=()=>{timer=null;};
 c.setTimeout=fn=>{timer=fn;};
 const click=(node,extra={})=>c.selectWordByClick({detail:1,target:node,...extra},key=>seen.push(key));
 const hit={closest:()=>part};
 click(hit,{altKey:true});click(hit,{detail:0});
 click({closest:s=>s==='[data-link-part]'?null:{querySelector:()=>part}});
 click({closest:()=>null});
 assert.equal(timer,undefined);
 assert.deepEqual(seen,['1:host',undefined,'@word',undefined]);
 click(hit);const late=timer;listeners.pointerdown();late();
 click(hit);listeners.blur();assert.equal(timer,null);
 click(hit);part.isConnected=false;timer();
 click(hit);part.isConnected=true;part.dataset.linkPart='0:host';timer();
 assert.equal(seen.length,4);
});
test('clicking a second part of the same word uses the existing unit switch',async()=>{
 const {c,entry,elements,calls}=setup();
 const w=entry.words[0];
 w.morphemes=[{key:'0:host',unit_id:'m0'},{key:'1:host',unit_id:'m1'}];
 await c.openWordLink(entry,w,{unitKey:'1:host'});
 assert.equal(c.dictionaryOptions.unitKey,'1:host');
 c.linkColorWord=w;c.syncLinkUnitPicker=()=>{};
 const picker=elements['link-unit'];picker.value='m1';
 let changes=0;picker.onchange=async()=>{changes++;};
 await c.openWordLink(entry,w,{unitKey:'1:host'});
 assert.equal(changes,0);
 await c.openWordLink(entry,w,{unitKey:'0:host'});
 assert.equal(picker.value,'m0');assert.equal(changes,1);assert.equal(calls.length,1);
 await c.openWordLink(entry,w,{unitKey:'@word'});
 assert.equal(picker.value,w.unit_id);assert.equal(changes,2);
});
test('closing while a linked part is loading cannot reopen the inspector or access the closed context',async()=>{
 const {c,entry,elements,calls,inspector}=setup(),w=entry.words[0];
 w.morphemes=[{key:'0:host',unit_id:'m0'}];
 await c.openWordLink(entry,w);
 c.linkColorWord=w;c.syncLinkUnitPicker=()=>{};
 let start,finish;
 const started=new Promise(r=>{start=r;}),delay=new Promise(r=>{finish=r;});
 elements['link-unit'].onchange=async()=>{start();await delay;};
 const opening=c.openWordLink(entry,w,{unitKey:'0:host'});
 await started;await elements['word-link-dialog'].close();
 finish();await opening;
 assert.equal(inspector.current(),null);
 assert.equal(elements['word-link-dialog'].open,false);
 assert.equal(calls.length,1);
});
test('declining a same-word part switch keeps the unsaved unit and picker in sync',async()=>{
 const {c,entry,elements,calls,questions,inspector}=setup(),w=entry.words[0];
 w.morphemes=[{key:'0:host',unit_id:'m0'},{key:'1:host',unit_id:'m1'}];
 await c.openWordLink(entry,w,{unitKey:'1:host'});
 c.linkColorWord=w;c.linkUnit={id:'m1'};
 const picker=elements['link-unit'];picker.value='m1';
 let synced;c.syncLinkUnitPicker=()=>{synced=picker.value;};
 elements['word-link-dialog'].handlers.input({target:{matches:()=>false}});
 await c.openWordLink(entry,w,{unitKey:'0:host'});
 assert.equal(picker.value,'m1');assert.equal(synced,'m1');assert.equal(questions.length,1);
 assert.equal(inspector.dirty(),true);assert.equal(calls.length,1);
 await c.openWordLink(entry,w,{unitKey:'1:host'});
 assert.equal(questions.length,1);
});
test('dictionary and morphology tabs retain the selected word and reuse unsaved forms',async()=>{
 const {c,calls,entry,elements}=setup();await c.openWordLink(entry,entry.words[1]);await c.openSegmentation('corpus','sentence');
 assert.deepEqual(calls,[['dictionary','sentence','word-1',undefined],['morphology','corpus','sentence',1]]);
 c.segmentDirty=true;await c.openWordLink(entry,entry.words[1]);assert.equal(calls.length,2);assert.equal(c.segmentDirty,true);assert.equal(elements['segmentation-dialog'].hidden,true);
 await c.openSegmentation('corpus','sentence');assert.equal(calls.length,2);assert.equal(elements['segmentation-dialog'].hidden,false);assert.equal(c.segmentDirty,true);
});
test('viewing, searching and navigating units stay clean; actual link and morphology edits guard exit',async()=>{
 const {c,entry,elements,inspector,listeners}=setup();
 const pending=()=>{let blocked=false;listeners.beforeunload({preventDefault(){blocked=true;}});return blocked;};
 await c.openWordLink(entry,entry.words[0]);assert.equal(pending(),false);
 for(const id of ['link-query','link-unit']){
  const event={target:{matches:selector=>selector.split(',').includes('#'+id)}};
  elements['word-link-dialog'].handlers.input(event);elements['word-link-dialog'].handlers.change(event);
  assert.equal(pending(),false);assert.equal(inspector.dirty(),false);
 }
 elements['word-link-dialog'].handlers.input({target:{matches:()=>false}});assert.equal(pending(),true);
 await c.loadLinkUnit();assert.equal(pending(),false);
 await c.openSegmentation('corpus','sentence');assert.equal(pending(),false);
 c.segmentDirty=true;assert.equal(pending(),true);c.segmentDirty=false;
 c.segmentBusy=true;assert.equal(pending(),true);c.segmentBusy=false;
 await inspector.leave();assert.equal(pending(),false);
});
test('cancelled word/workspace switches preserve both dirty tabs; confirmation discards together',async()=>{
 const {c,calls,entry,elements,inspector,answers}=setup();await c.openWordLink(entry,entry.words[1]);elements['word-link-dialog'].handlers.input();
 await c.openSegmentation('corpus','sentence');c.segmentDirty=true;
 await c.openWordLink(entry,entry.words[0]);assert.equal(calls.length,2);assert.equal(c.segmentDirty,true);
 await assert.rejects(inspector.leave(),/已保留/);assert.equal(elements['segmentation-dialog'].open,true);
 answers.push(true);await c.openWordLink(entry,entry.words[0]);assert.deepEqual(calls.at(-1).slice(0,3),['dictionary','sentence','word-0']);assert.equal(c.segmentDirty,false);
 await inspector.leave();assert.equal(elements['word-link-dialog'].open,false);assert.equal(elements['segmentation-dialog'].open,false);
});
test('pending morphology writes block navigation; independent examples retain their own word index',async()=>{
 const {c,calls,entry,inspector}=setup();await c.openWordLink(entry,entry.words[0]);c.segmentBusy=true;
 await assert.rejects(c.openWordLink(entry,entry.words[1]),/正在保存/);await assert.rejects(inspector.leave(),/正在保存/);assert.equal(calls.length,1);
 await assert.rejects(c.openSegmentation('corpus','sentence'),/正在保存/);
 c.segmentBusy=false;const independent={...entry,independentLink:{id:'independent-id',word:1}};await c.openWordLink(independent,entry.words[1]);await c.openSegmentation('independent','independent-id');
 assert.deepEqual(calls.at(-2),['dictionary','independent-id','word-1',1]);assert.deepEqual(calls.at(-1),['morphology','independent','independent-id',1]);
});
test('rapid word requests finish in click order without a late response replacing the active context',async()=>{
 const {c,calls,entry}=setup();await Promise.all([c.openWordLink(entry,entry.words[0]),c.openWordLink(entry,entry.words[1])]);await c.openSegmentation('corpus','sentence');
 assert.deepEqual(calls.map(x=>x[0]),['dictionary','dictionary','morphology']);assert.equal(calls.at(-1)[3],1);
});
test('changing words keeps the dock open and preserves each operated word through loading and refresh',async()=>{
 const {c,entry,metrics,inspector}=setup(),anchors=[];
 c.window.corporiumPreserveExampleLocation=async(source,work)=>{anchors.push([source.kind,source.id,source.word]);return work();};
 await c.openWordLink(entry,entry.words[0]);await c.openWordLink(entry,entry.words[1]);await inspector.refresh();
 assert.equal(metrics.shows,1);assert.equal(metrics.closes,0);
 assert.deepEqual(anchors,[['corpus','sentence',0],['corpus','sentence',1],['corpus','sentence',1]]);
 await inspector.leave();assert.equal(metrics.closes,1);
});
test('playback time text updates do not trigger sentence-wide inspector scans',async()=>{
 const {observers,metrics}=setup();metrics.scans=0;observers[0]([{addedNodes:[{nodeType:3}]}]);await new Promise(r=>setImmediate(r));assert.equal(metrics.scans,0);
 observers[0]([{addedNodes:[{nodeType:1,matches:()=>true}]}]);await new Promise(r=>setImmediate(r));assert.ok(metrics.scans>0);
});

test('a judgment mark on a no-IPA word remains available to its own editor',()=>{
 const {listeners,calls}=setup(),word={matches:()=>false};
 const target={closest:s=>s.startsWith('.editable-example')?word:s.includes('[data-judgment-edit]')?{}:null};
 listeners.click({target,preventDefault(){assert.fail('judgment click was intercepted');},stopImmediatePropagation(){assert.fail('judgment editor was blocked');}});
 assert.equal(calls.length,0);
});

test('dictionary assistance waits for selection loading and refreshes both tabs after a save',async()=>{
 const {c,calls,entry,inspector}=setup();
 const pending=c.openWordLink(entry,entry.words[1]);
 assert.equal(await inspector.prepare(),true);await pending;
 assert.equal(inspector.current().word,1);
 await c.openSegmentation('corpus','sentence');
 const count=calls.length;await inspector.refresh();
 assert.equal(calls.length,count+1);assert.equal(inspector.current().word,1);
});

test('post-intake refresh keeps the selected part and loads its saved association directly',async()=>{
 const {c,entry,inspector}=setup();await c.openWordLink(entry,entry.words[1]);
 await inspector.refresh({kind:'corpus',id:'sentence',word:1,key:'1:host'});
 assert.equal(c.dictionaryOptions.unitKey,'1:host');assert.equal(c.dictionaryOptions.linkedOnly,true);
 await inspector.refresh({kind:'corpus',id:'different-sentence',word:1,key:'@word'});
 assert.equal(c.dictionaryOptions,undefined);
});
test('inline saves refresh a clean panel for the same example and retain unrelated or unsaved panel drafts',async()=>{
 const {c,entry,inspector,calls,elements}=setup();await c.openWordLink(entry,entry.words[1]);const count=calls.length;
 await inspector.afterExampleSave({kind:'corpus',id:'other'});assert.equal(calls.length,count);
 await inspector.afterExampleSave({kind:'corpus',id:'sentence'});assert.equal(calls.length,count+1);assert.equal(inspector.current().word,1);
 elements['word-link-dialog'].handlers.input();await inspector.afterExampleSave({kind:'corpus',id:'sentence'});assert.equal(calls.length,count+2);assert.equal(c.restoredDraft.notes,'pending note');
 assert.equal(await inspector.prepare(),false);
});
test('search text does not block source refresh, and draft notes survive a changed source gloss',async()=>{
 const {c,entry,inspector,elements}=setup();await c.openWordLink(entry,entry.words[1]);
 elements['word-link-dialog'].handlers.input({target:{matches:()=>true}});assert.equal(await inspector.prepare(),true);
 c.draftNotes='Keep unsaved notes';elements['word-link-dialog'].handlers.input();c.api=async()=>({body:{words:[entry.words[0],{...entry.words[1],form:'updated-form',gloss:'new-gloss'}]},language_id:'one'});
 await inspector.afterExampleSave({kind:'corpus',id:'sentence'});assert.equal(c.dictionaryWord.form,'updated-form');assert.equal(c.dictionaryWord.gloss,'new-gloss');assert.equal(c.restoredDraft.notes,'Keep unsaved notes');assert.equal(await inspector.prepare(),false);
});
test('morphology-only refresh tracks its own word identity instead of a previous dictionary word',async()=>{
 const {c,entry,inspector}=setup();c.linkColorWord=entry.words[0];await c.openSegmentation('corpus','sentence',1);
 await inspector.afterExampleSave({kind:'corpus',id:'sentence'});assert.equal(inspector.current().word,1);assert.equal(inspector.current().wordId,'word-1');
});
test('a changed selected morpheme closes the old panel instead of reusing the same part index',async()=>{
 const {c,entry,inspector,elements}=setup();entry.words[1].morphemes=[{key:'part',unit_id:'old-part',form:'d'}];await c.openWordLink(entry,entry.words[1]);c.linkColorWord=entry.words[1];c.linkUnit={id:'old-part'};c.linkedSentenceSource=()=>({kind:'corpus',id:'sentence',word:1,key:'part'});
 c.api=async()=>({body:{words:[entry.words[0],{...entry.words[1],morphemes:[{key:'part',unit_id:'new-part',form:'e'}]}]},language_id:'one'});
 await inspector.afterExampleSave({kind:'corpus',id:'sentence'});assert.equal(inspector.current(),null);assert.equal(elements['word-link-dialog'].open,false);
});
test('a late sentence refresh cannot replace a newer word selection',async()=>{
 const {c,entry,inspector}=setup();await c.openWordLink(entry,entry.words[0]);let resolve;const pending=new Promise(r=>resolve=r);c.api=()=>pending;
 const saving=inspector.afterExampleSave({kind:'corpus',id:'sentence'});await c.openWordLink(entry,entry.words[1]);resolve({body:{words:entry.words},language_id:'one'});await saving;assert.equal(inspector.current().word,1);assert.equal(c.dictionaryWord.unit_id,'word-1');
});
test('inline reordering follows the selected stable word and deleting that word closes its stale panel',async()=>{
 const {c,entry,inspector,elements,calls}=setup();await c.openWordLink(entry,entry.words[1]);c.linkColorWord=entry.words[1];
 c.api=async()=>({body:{words:[entry.words[1]]},language_id:'one'});
 await inspector.afterExampleSave({kind:'corpus',id:'sentence'});assert.equal(inspector.current().word,0);assert.equal(calls.at(-1)[2],'word-1');
 c.api=async()=>({body:{words:[]},language_id:'one'});await inspector.afterExampleSave({kind:'corpus',id:'sentence'});
 assert.equal(elements['word-link-dialog'].open,false);assert.equal(inspector.current(),null);
});
