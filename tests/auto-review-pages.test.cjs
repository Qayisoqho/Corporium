const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync(require.resolve('../web/lexicon-extra.js'),'utf8');
const code=source.slice(source.indexOf('async function loadAutoCategory('),source.indexOf('function autoCategoryMore('));
function setup(){
 const plan={token:'reviewed-original',suggestions:[{candidate_id:'old'}],suggestions_cursor:'frozen-cursor'};
 let finish,request;const ctx={URLSearchParams,autoLanguage:'ordos',autoSequence:1,autoPlan:plan,api:async path=>{request=path;return new Promise(resolve=>finish=resolve);}};
 vm.createContext(ctx);vm.runInContext(code,ctx);return {ctx,plan,finish:value=>finish(value),request:()=>request};
}
test('continuing a review sends its frozen cursor and appends exactly the returned category',async()=>{
 const {ctx,plan,finish,request}=setup(),pending=ctx.loadAutoCategory(plan,'suggestions');
 const query=new URLSearchParams(request().split('?')[1]);assert.equal(query.get('after'),'frozen-cursor');assert.equal(query.get('offset'),'1');assert.equal(query.get('category'),'suggestions');
 finish({items:[{candidate_id:'next'}],next_cursor:'following'});await pending;
 assert.deepEqual(plan.suggestions.map(r=>r.candidate_id),['old','next']);assert.equal(plan.suggestions_cursor,'following');
});
test('late pages cannot populate a cleared or replaced review',async()=>{
 const {ctx,plan,finish}=setup(),pending=ctx.loadAutoCategory(plan,'suggestions');
 const fresh={suggestions:[]};ctx.autoPlan=fresh;ctx.autoSequence++;
 finish({items:[{candidate_id:'stale'}],next_cursor:'obsolete'});
 assert.equal(await pending,null);assert.deepEqual(plan.suggestions,[{candidate_id:'old'}]);assert.deepEqual(fresh.suggestions,[]);
 assert.equal(plan.suggestions_cursor,'frozen-cursor');
});
