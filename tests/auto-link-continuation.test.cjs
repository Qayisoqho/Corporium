const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync(require.resolve('../web/lexicon-extra.js'),'utf8');
function harness(mode){
 const nodes={},calls=[],old={token:'old',text_id:'text',ignore_symbols:'-',ignore_position:'edges',matches:[{unit_id:'strict'}],suggestions:[{candidate_id:'picked',unit_id:'relaxed'},{candidate_id:'left',unit_id:'left',default_selected:true}]};
 const remaining={...old,token:'fresh',matches:mode==='strict'?[]:old.matches,suggestions:mode==='strict'?old.suggestions:[old.suggestions[1]]};
 const c={Set,URLSearchParams,autoPlan:old,autoCandidateSelection:{selected:new Set(['picked'])},autoShown:100,autoBusy:false,autoSequence:3,autoLanguage:'ordos',refreshUndo:async()=>calls.push('undo'),refreshExampleViews:async()=>calls.push('views'),$:id=>nodes[id]??=( {scrollTop:10,querySelector:()=>null,querySelectorAll:()=>[],textContent:''}),api:async(path,b)=>{calls.push({path,b});return {count:1,remaining_plan:remaining};},autoPreviewRequest:()=> 'lexeme-auto-preview?scope=original',resetAutoPlan(){c.autoPlan=null;},drawAutoPlan(plan,previous,shown){c.autoPlan=plan;c.autoCandidateSelection=c.createAutoCandidateSelection(plan.suggestions,previous);c.drawn={plan,previous,shown};}};
 vm.createContext(c);vm.runInContext(source.slice(source.indexOf('function autoMatchCount('),source.indexOf('function drawAutoPlan(')),c);vm.runInContext(source.slice(source.indexOf('function createAutoCandidateSelection('),source.indexOf('function renderAutoSuggestions(')),c);
 vm.runInContext(source.slice(source.indexOf('function lockAutoLinks('),source.indexOf("$('auto-link-apply').onclick")),c);return {c,nodes,calls,remaining};
}
for(const mode of ['strict','candidates'])test(mode+' automatically refreshes the plan, retains untouched choices and enables the other action',async()=>{
 const {c,nodes,calls,remaining}=harness(mode);await c.applyAutoLinks(mode);
 assert.equal(c.autoPlan,remaining);assert.equal(c.autoPlan.token,'fresh');assert.equal(c.autoBusy,false);assert.equal(c.drawn.shown,100);
 assert.equal(calls[0].b.mode,mode);assert.deepEqual([...calls[0].b.selected],['picked']);assert.equal(calls.filter(x=>x.path).length,1);
 assert.equal(nodes['auto-link-apply'].disabled,mode==='strict');assert.equal(nodes['auto-candidate-apply'].disabled,mode!=='strict');
 assert.deepEqual([...c.autoCandidateSelection.selected],mode==='strict'?['picked']:[]);
 assert.ok(!c.autoCandidateSelection.selected.has('left'),'an intentionally unselected candidate stays unselected');
 assert.ok(calls.includes('undo'));assert.ok(calls.includes('views'));
});
test('busy actions cannot submit twice and stale candidates cannot be adopted after a failed refresh',async()=>{
 const {c,calls}=harness('strict');c.autoBusy=true;await c.applyAutoLinks('strict');assert.equal(calls.length,0);
 c.autoBusy=false;c.api=async(path,b)=>{if(b)return {count:1};throw Error('refresh failed');};await c.applyAutoLinks('strict');
 assert.equal(c.autoPlan,null);assert.equal(c.autoBusy,false);assert.match(c.$('auto-link-error').textContent,/已关联 1/);
});
test('paged strict plans submit the complete reviewed token and show the remaining total',async()=>{
 const {c,nodes,calls,remaining}=harness('strict');
 c.autoPlan.match_count=900;c.autoPlan.matches_paged=true;
 assert.equal(c.autoMatchCount(c.autoPlan),900);
 await c.applyAutoLinks('strict');
 assert.equal(calls[0].b.token,'old');assert.equal(calls[0].b.reuse_preview,true);
 assert.equal(calls[0].b.matches,undefined,'the server owns the complete reviewed batch');
 assert.equal(c.autoPlan,remaining);assert.equal(nodes['auto-link-apply'].disabled,true);
 assert.match(nodes['auto-link-summary'].textContent,/剩余唯一匹配 0/);
});
test('match totals remain independent of how many review cards are loaded',()=>{
 const {c}=harness('strict');
 assert.equal(c.autoMatchCount(null),0);assert.equal(c.autoMatchCount({matches:[1,2]}),2);
 assert.equal(c.autoMatchCount({matches:[1,2],match_count:766066,matches_paged:true}),766066);
});
