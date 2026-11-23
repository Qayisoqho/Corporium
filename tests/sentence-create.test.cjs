const test=require('node:test'),assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs');
const source=fs.readFileSync(require.resolve('../web/sentence-create.js'),'utf8');
const scope={inlineDrafts:new Map(),Error,window:{}};vm.runInNewContext(source.slice(0,source.indexOf('async function beginSentenceDraft')),scope);
const empty=()=>({isNew:true,body:{ipa:'',translation:'',words:[{form:'',gloss:''}]},cells:[]});
test('only unsaved empty new sentences are discarded; saved blanks and saving drafts survive',()=>{
 scope.inlineDrafts.clear();let removed=0;
 scope.inlineDrafts.set('empty',{...empty(),dirty:true,host:{remove(){removed++;}}});
 scope.inlineDrafts.set('saved',{...empty(),isNew:false});scope.inlineDrafts.set('saving',{...empty(),saving:true});
 scope.discardEmptySentenceDrafts();assert.equal(removed,1);assert.deepEqual([...scope.inlineDrafts.keys()],['saved','saving']);
});
test('notes, unfinished glosses and extra layer values protect a new sentence',async()=>{
 for(const field of ['notes','gloss','layer']){
  scope.inlineDrafts.clear();const d=empty();if(field==='notes')d.body.notes='研究';if(field==='gloss')d.body.words[0].gloss='N';if(field==='layer')d.cells=[{value:'内容'}];
  scope.inlineDrafts.set('draft',d);await assert.rejects(scope.leaveSentenceDrafts(),/保存/);assert.equal(scope.inlineDrafts.size,1);
 }
});
test('refreshing the current dictionary entry retains drafts while a different entry or workspace still requires saving',async()=>{
 const c={inlineDrafts:new Map(),Error,window:{},workspace:'dictionary',dictionarySelection:'word'};
 vm.createContext(c);vm.runInContext(source.slice(0,source.indexOf('async function beginSentenceDraft')),c);
 const d=empty();d.body.ipa='not saved';c.inlineDrafts.set('draft',d);
 await c.leaveSentenceDraftsForLexeme({args:['word']});assert.equal(c.inlineDrafts.get('draft'),d);
 await assert.rejects(c.leaveSentenceDraftsForLexeme({args:['other']}),/保存/);
 c.window.dictionaryEntryKind=()=> 'morpheme';c.window.dictionaryMorphemeSelection=()=> 'morph';
 await c.leaveSentenceDraftsForLexeme({args:['morph']});await assert.rejects(c.leaveSentenceDraftsForLexeme({args:['word']}),/保存/);
 c.workspace='corpus';await assert.rejects(c.leaveSentenceDraftsForLexeme({args:['morph']}),/保存/);
});

function preservation(){
 const listeners=new Map(),targets=new Map();
 const c={inlineDrafts:new Map(),workspace:'corpus',activeLanguage:'one',window:{},CSS:{escape:s=>s},
  document:{body:{},activeElement:null,addEventListener:(type,fn)=>{if(!listeners.has(type))listeners.set(type,new Set());listeners.get(type).add(fn);},removeEventListener:(type,fn)=>listeners.get(type)?.delete(fn)},$:id=>targets.get(id)};
 vm.createContext(c);vm.runInContext(source.slice(0,source.indexOf('async function beginSentenceDraft')),c);
 function target(id,selector){const node={id,isConnected:true,hosts:[],classList:{contains:s=>s===selector},closest:()=>node,
  hasAttribute:()=>false,append(host){host.isConnected=true;node.hosts.push(host);},prepend(host){host.isConnected=true;node.hosts.unshift(host);},before(host){host.isConnected=true;node.beforeHost=host;}};targets.set(id,node);return node;}
 function draft(key,parent=target('results')){const host={isConnected:true,contains:node=>node===host.input};host.input={isConnected:true,focus(){c.document.activeElement=this;}};const d={isNew:true,host,mount:c.sentenceDraftMount(parent,'append'),body:{ipa:'ə́ŋ',words:[{form:'a~b',gloss:'INT~base'}]},words:[{id:'new:stable'}],cells:[{value:'pending layer'}],dirty:true};c.inlineDrafts.set(key,d);return d;}
 return {c,target,draft,listeners,targets};
}
test('a results replacement keeps the same draft host, words, layers and dirty state without another request',async()=>{
 const {c,draft,targets,listeners}=preservation(),d=draft('new'),body=d.body,words=d.words,cells=d.cells;
 const result=await c.preserveSentenceDrafts(async()=>{d.host.isConnected=false;return 'fresh results';});
 assert.equal(result,'fresh results');assert.equal(targets.get('results').hosts[0],d.host);
 assert.equal(d.body,body);assert.equal(d.words,words);assert.equal(d.cells,cells);assert.equal(d.dirty,true);
 assert.equal(c.inlineDrafts.size,1);assert.equal(listeners.get('focusin').size,0);
});
test('failed and overlapping refreshes restore live drafts once; cancelled and saved drafts stay retired',async()=>{
 const {c,draft,targets}=preservation(),d=draft('new');let release;
 const pending=c.preserveSentenceDrafts(()=>new Promise(r=>release=r));
 await assert.rejects(c.preserveSentenceDrafts(async()=>{d.host.isConnected=false;throw Error('read failed');}),/read failed/);
 release();await pending;assert.equal(targets.get('results').hosts.length,1);
 for(const saving of [false,true]){d.saving=saving;c.inlineDrafts.set('new',d);
  await c.preserveSentenceDrafts(async()=>{d.host.isConnected=false;c.inlineDrafts.delete('new');});
  assert.equal(d.host.isConnected,false);
 }
});
test('drafts created during an in-flight read are recovered; navigation never mounts into another workspace or language',async()=>{
 for(const change of ['created','workspace','language']){
  const {c,draft}=preservation();let d;
  await c.preserveSentenceDrafts(async()=>{d=draft('new');d.host.isConnected=false;if(change==='workspace')c.workspace='dictionary';if(change==='language')c.activeLanguage='two';});
  assert.equal(d.host.isConnected,change==='created');
 }
});
test('embedded evidence mounts use their semantic target after the enclosing panel is rebuilt',()=>{
 for(const kind of ['survey','morpheme','timeline','library']){
  const {c,target,targets}=preservation();c.workspace=kind;
  const root=target('panel'),selector=kind==='survey'?'[data-evidence-list="question"]':kind==='morpheme'?'[data-independent-evidence]':'.tl-editor-body';
  const original=kind==='library'?target('library-results'):{id:'',isConnected:true,closest:()=>root,dataset:{evidenceList:'question'},hasAttribute:name=>kind==='survey'?name==='data-evidence-list':kind==='morpheme'&&name==='data-independent-evidence',classList:{contains:name=>kind==='timeline'&&name==='tl-editor-body'}};
  const mount=c.sentenceDraftMount(original,kind==='library'?'before':'prepend');original.isConnected=false;root.isConnected=false;
  const next=target('new-target');targets.set('panel',{querySelector:s=>s===selector?next:null});if(kind==='library')targets.set('library-results',next);
  const host={};mount.restore(host);assert.equal(host.isConnected,true);assert.equal(kind==='library'?next.beforeHost:next.hosts[0],host);
 }
});
test('restored input focus returns only when it still belongs to a live draft and the user has not chosen another control',async()=>{
 for(const moved of [false,true]){
  const {c,draft}=preservation(),d=draft('new'),input=d.host.input;
  c.document.activeElement=input;
  await c.preserveSentenceDrafts(async()=>{d.host.isConnected=false;c.document.activeElement=moved?{}:c.document.body;});
  assert.equal(c.document.activeElement===input,!moved);
 }
});
test('a refresh error that removes the evidence anchor keeps the draft in its own error panel',()=>{
 const {c,target,targets}=preservation();c.workspace='dictionary';
 const panel=target('dictionary-detail'),anchor=target('standalone-examples');anchor.parentElement={closest:()=>panel};
 const mount=c.sentenceDraftMount(anchor,'before');anchor.isConnected=false;targets.delete('standalone-examples');
 const host={};mount.restore(host);assert.equal(panel.hosts[0],host);assert.equal(host.isConnected,true);
});
test('mounting a new dictionary example updates empty-source visibility after the draft exists',()=>{
 const {c,target}=preservation(),holder=target('holder'),panel={};let refreshed=0;
 const host={closest:()=>panel};c.window.CorporiumDictionaryEvidence={refresh(root){assert.equal(root,panel);assert.equal(holder.hosts[0],host);refreshed++;}};
 c.sentenceDraftMount(holder,'prepend').restore(host);assert.equal(refreshed,1);
});
test('the corpus read guard restores a new draft focus only after results stop being inert, including failed reads',async()=>{
 for(const fail of [false,true]){
  const {c,draft,targets}=preservation(),d=draft('new'),results=targets.get('results'),attributes=new Map();
  results.inert=false;results.getAttribute=name=>attributes.get(name)??null;results.setAttribute=(name,value)=>attributes.set(name,value);results.removeAttribute=name=>attributes.delete(name);
  c.document.activeElement=d.host.input;let interactive;
  d.host.input.focus=function(){interactive=!results.inert;if(interactive)c.document.activeElement=this;};
  c.search=async()=>{assert.equal(results.inert,true);d.host.isConnected=false;c.document.activeElement=c.document.body;if(fail)throw Error('request failed');};
  const views=fs.readFileSync(require.resolve('../web/workspace-loading.js'),'utf8');
  vm.runInContext(views.slice(0,views.indexOf('(()=>{'))+'\nthis.views=new CorporiumWorkspaceViews(()=>["one","revision"]);',c);
  vm.runInContext(views.slice(views.indexOf(' let corpusReaders='),views.indexOf(' window.CorporiumViewFlows.text.around=')),c);
  if(fail)await assert.rejects(c.search(),/request failed/);else await c.search();
  assert.equal(d.host.isConnected,true);assert.equal(c.document.activeElement,d.host.input);assert.equal(interactive,true);assert.equal(attributes.has('aria-busy'),false);
 }
});
test('starting a timeline sentence captures its host before the layer read can replace that host',async()=>{
 const {c,target,targets}=preservation();c.workspace='timeline';
 const root=target('tl-editor'),original={id:'',isConnected:true,closest:()=>original.isConnected?root:null,hasAttribute:()=>false,classList:{contains:name=>name==='tl-editor-body'}};
 let replacement,sequence=0;
 c.api=async()=>{original.isConnected=false;root.isConnected=false;replacement=target('new-body');const next=target('tl-editor');next.querySelector=()=>replacement;return [];};
 c.crypto={randomUUID:()=>String(++sequence)};c.inlineKey=(kind,id)=>kind+':'+id;c.renderEditableExample=()=>'<section></section>';
 const host={isConnected:false,querySelector:()=>null,scrollIntoView(){}};c.document.createElement=()=>host;
 vm.runInContext(source.slice(source.indexOf('async function beginSentenceDraft'),source.indexOf('async function saveNewCorpusInPlace')),c);
 const d=await c.beginSentenceDraft({kind:'independent',host:original});
 assert.equal(d.host,host);assert.equal(host.isConnected,true);assert.equal(replacement.hosts[0],host);assert.equal(c.inlineDrafts.size,1);
});
