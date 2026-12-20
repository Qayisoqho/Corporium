const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync('web/analysis-workspace.js','utf8');
const code=source.slice(source.indexOf('async function loadRecords()'),source.indexOf("makeDialog('analysis-save-dialog'"));

function harness(){
 const calls=[],buttons={},elements={};
 let data={recent:[{id:'run',query:{},summary:{hits:2},created:'2026-12-02'}],saved:[{id:'saved',name:'Keep',kind:'snapshot'}],groups:[{id:'group',name:'Study',count:1,notes:''}]};
 for(const kind of ['recent','saved','group'])buttons[kind]={getAttribute:()=>0};
 for(const id of ['analysis-recent-list','analysis-saved-list','analysis-group-list','analysis-result-area','analysis-group-view','analysis-status'])elements[id]={hidden:false,querySelectorAll:()=>[],innerHTML:''};
 elements['analysis-records']={querySelectorAll(selector){const kind=selector.match(/data-delete-(recent|saved|group)/)[1];return [buttons[kind]];}};
 const context=vm.createContext({activeLanguage:'ordos',recordsFingerprint:null,records:null,runId:'run',current:{},frozen:false,openGroup:'group',
  $:id=>elements[id],panel:{querySelectorAll(){throw Error('Records were moved out of this panel');}},
  scheduleMaintenance(){},queryTitle:()=> 'Query',esc:x=>x,safeAnalysis:f=>f,corporiumConfirm:async()=>true,
  api:async(path,body)=>{if(path==='analysis-records')return structuredClone(data);calls.push({path,...body});const key={recent:'recent',saved:'saved',group:'groups'}[body.kind];data[key]=data[key].filter(r=>r.id!==body.id);return {ok:true};}});
 vm.runInContext(code,context);
 return {context,calls,buttons,elements,get data(){return data;}};
}

test('delete actions bind to the moved records sidebar and retain other saved data',async()=>{
 const h=harness();await h.context.loadRecords();
 await h.buttons.recent.onclick();
 assert.deepEqual(h.calls,[{path:'analysis-delete',kind:'recent',id:'run',confirmed:true}]);
 assert.equal(h.data.recent.length,0);assert.equal(h.data.saved.length,1);assert.equal(h.data.groups.length,1);
 assert.equal(h.context.runId,null);assert.equal(h.elements['analysis-result-area'].hidden,true);
 await h.buttons.saved.onclick();assert.equal(h.data.saved.length,0);assert.equal(h.data.groups.length,1);
 await h.buttons.group.onclick();assert.equal(h.data.groups.length,0);assert.equal(h.elements['analysis-group-view'].hidden,true);
});

test('cancelling a sidebar deletion keeps the current result and makes no delete request',async()=>{
 const h=harness();h.context.corporiumConfirm=async()=>false;await h.context.loadRecords();
 await h.buttons.recent.onclick();assert.equal(h.calls.length,0);assert.equal(h.context.runId,'run');assert.equal(h.data.recent.length,1);
});
