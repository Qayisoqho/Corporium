const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync('web/studio-shell.js','utf8');
test('refreshing the same text retains audio controls; changed owners and stale responses remain guarded',async()=>{
 const code=fs.readFileSync('web/workbench.js','utf8'),start=code.indexOf(' let textVolumeRequest='),end=code.indexOf(' const loadVolumeTexts=',start);
 const pending=[],volume={hidden:true};let guard;
 const context=vm.createContext({selected:'first',textVolume:volume,refreshTextVolume(){},encodeURIComponent,api:()=>new Promise(resolve=>pending.push(resolve)),window:{CorporiumViewFlows:{text:{on:(phase,key,fn)=>{guard=fn}}}}});
 vm.runInContext(code.slice(start,end),context);
 const first=context.syncTextVolume();pending.shift()({has_audio:true});await first;assert.equal(volume.hidden,false);
 guard();assert.equal(volume.hidden,false);
 const refresh=context.syncTextVolume();assert.equal(volume.hidden,false);
 context.selected='second';guard();assert.equal(volume.hidden,true);
 const changed=context.syncTextVolume();pending.shift()({has_audio:true});await refresh;assert.equal(volume.hidden,true);
 pending.shift()({has_audio:true});await changed;assert.equal(volume.hidden,false);
 const removeAudio=context.syncTextVolume();pending.shift()({has_audio:false});await removeAudio;assert.equal(volume.hidden,true);
 context.selected=null;guard();await context.syncTextVolume();assert.equal(volume.hidden,true);
});
function capsule(){
 let writes=0,offsets=0;
 const node=(initial={})=>new Proxy({hidden:false,disabled:false,textContent:'',...initial},{set(o,k,v){writes++;o[k]=v;return true;}});
 const classes=new Set(),root={dataset:{home:'false',workbench:'corpus'},classList:{contains:k=>classes.has(k)}};
 const makeSplit=()=>{const label=node();return {formatBtn:node(),copyBtn:node({querySelector:()=>label}),label}};
 const elements={'selection-count':node({textContent:'2 selected'}),'example-group-selected':node({textContent:'0 selected'})};
 const copyButton=node({busy:false,getAttribute(name){return name==='aria-busy'?String(this.busy):null}}),arrow=node(),count=node({textContent:'2 selected'});
 const controls={querySelector:s=>s==='button'?copyButton:s==='.publishing-copy-arrow'?arrow:count};
 const context=vm.createContext({root,byId:id=>elements[id],activeCopyControls:()=>controls,
  corpusOrganize:node(),librarySelectionBar:node({hidden:true}),corpusSlot:node(),librarySlot:node(),copySlot:node(),capsule:node(),
  corpusCopySplit:makeSplit(),libraryCopySplit:makeSplit(),genericCopySplit:makeSplit(),genericCount:node(),genericCancel:node(),
  ui:(zh,en)=>en,syncCapsuleOffset:()=>offsets++});
 const begin=source.indexOf(' function parseCountText('),end=source.indexOf('\n let capsuleFrame',begin);
 assert.ok(begin>0&&end>begin);vm.runInContext(source.slice(begin,end),context);
 return {context,root,classes,elements,copyButton,count,sync:()=>context.syncCapsule(),writes:()=>writes,reset:()=>{writes=0;offsets=0;}};
}
test('Studio selection capsule becomes idle after unchanged synchronization, including hidden controls',()=>{
 const c=capsule();c.sync();assert.equal(c.context.capsule.hidden,false);assert.equal(c.context.corpusCopySplit.copyBtn.disabled,false);
 c.reset();for(let i=0;i<5;i++)c.sync();assert.equal(c.writes(),0);
 c.elements['selection-count'].textContent='0 selected';c.sync();assert.equal(c.context.capsule.hidden,true);
 c.reset();c.sync();assert.equal(c.writes(),0);
});
test('Studio capsule follows copy busy/count state and does not modify sentence selection',()=>{
 const c=capsule();c.classes.add('formatted-copy-mode');c.sync();assert.equal(c.context.corpusCopySplit.label.textContent,'Copy selected');
 c.copyButton.busy=true;c.sync();assert.equal(c.context.corpusCopySplit.copyBtn.disabled,true);assert.equal(c.context.corpusCopySplit.label.textContent,'Copying…');
 c.reset();c.sync();assert.equal(c.writes(),0);
 c.copyButton.busy=false;c.count.textContent='0 selected';c.sync();assert.equal(c.context.corpusCopySplit.copyBtn.disabled,true);
 c.copyButton.disabled=true;c.sync();assert.equal(c.context.corpusCopySplit.label.textContent,'Copy selected');assert.equal(c.context.genericCancel.disabled,false);
 assert.equal(c.elements['selection-count'].textContent,'2 selected');
});
test('Studio generic copy capsule hides outside copy mode and on home, without writing to source controls',()=>{
 const c=capsule();c.root.dataset.workbench='dictionary';c.classes.add('formatted-copy-mode');c.sync();
 assert.equal(c.context.copySlot.hidden,false);assert.equal(c.context.genericCount.textContent,'2 selected');
 c.reset();c.sync();assert.equal(c.writes(),0);
 c.root.dataset.home='true';c.sync();assert.equal(c.context.capsule.hidden,true);
 assert.equal(c.count.textContent,'2 selected');assert.equal(c.copyButton.disabled,false);
});
test('Studio geometry updates reposition open popovers; changing workspace closes them',()=>{
 const classes=new Set(),root={dataset:{home:'false',workbench:'timeline',corpusScope:'text'},getAttribute:()=>'',classList:{contains:name=>classes.has(name)}},calls=[];
 const names=['syncIdentityPlacement','syncCorpusHeader','closeTextVolumePopover','closeTimelineVolumePopover','closeStudioHelpPopover','positionTextVolumePopover','positionTimelineVolumePopover','positionStudioHelpPopover','scheduleMeasure'];
 const context=vm.createContext({root,...Object.fromEntries(names.map(n=>[n,()=>calls.push(n)]))});
 const begin=source.indexOf(' let popoverOwner='),end=source.indexOf('\n new MutationObserver(syncStudioChrome)',begin);
 vm.runInContext(source.slice(begin,end),context);context.syncStudioChrome();
 assert.equal(calls.filter(n=>n.startsWith('close')).length,0);assert.equal(calls.filter(n=>n.startsWith('position')).length,3);
 calls.length=0;root.dataset.workbench='analysis';context.syncStudioChrome();assert.equal(calls.filter(n=>n.startsWith('close')).length,3);
 calls.length=0;context.syncStudioChrome();assert.equal(calls.filter(n=>n.startsWith('close')).length,0);
 assert.equal(calls.includes('scheduleMeasure'),false);
 classes.add('workspace-transition');context.syncStudioChrome();assert.equal(calls.includes('scheduleMeasure'),false);
 classes.add('sidebar-collapsed');context.syncStudioChrome();assert.equal(calls.filter(n=>n==='scheduleMeasure').length,1);
});
