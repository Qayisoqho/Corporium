const test=require('node:test'),assert=require('node:assert/strict');
const {CorporiumViewFlow}=require('../web/view-lifecycle.js');
function deferred(){let resolve;const promise=new Promise(r=>resolve=r);return {promise,resolve};}
test('cancelled draft guard prevents reads, routing and decoration',async()=>{
 const flow=new CorporiumViewFlow(),calls=[];
 flow.on('guard','draft',()=>false);
 flow.on('route','kind',()=>calls.push('route'));
 flow.on('after','media',()=>calls.push('media'));
 assert.equal(await flow.run(['entry'],()=>calls.push('read')),false);assert.deepEqual(calls,[]);
});
test('new selection overtakes an old guard without displaying the old entry',async()=>{
 const flow=new CorporiumViewFlow(),gate=deferred(),shown=[];
 flow.on('guard','draft',async({args:[id]})=>{if(id==='old')await gate.promise;});
 const old=flow.run(['old'],id=>shown.push(id));await flow.run(['new'],id=>shown.push(id));gate.resolve();await old;
 assert.deepEqual(shown,['new']);
});
test('project or language changes invalidate prepared content and decorators',async()=>{
 let owner='one';const flow=new CorporiumViewFlow(()=>owner),gate=deferred(),shown=[];
 flow.on('route','read',async()=>gate.promise);flow.on('after','media',()=>shown.push('media'));
 const old=flow.run(['id'],()=>shown.push('detail'));await Promise.resolve();owner='two';gate.resolve();assert.equal(await old,false);assert.deepEqual(shown,[]);
});

test('switching entry kind cancels an in-flight entry response',async()=>{
 const flow=new CorporiumViewFlow(),gate=deferred(),shown=[];
 flow.on('route','read',()=>gate.promise);
 const pending=flow.run(['entry'],()=>shown.push('old'));
 flow.invalidate();gate.resolve();assert.equal(await pending,false);assert.deepEqual(shown,[]);
});

test('text list and folder catalog start together and render after both finish',async()=>{
 const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
 const source=fs.readFileSync(path.join(__dirname,'../web/metadata.js'),'utf8');
 const part=source.slice(source.indexOf('const originalLoadTexts=loadTexts;'),source.indexOf("window.CorporiumViewFlows.text.on"));
 const text=deferred(),folder=deferred(),calls=[];
 const ctx={activeLanguage:'one',folders:[],rememberFolderState(){},loadTexts:options=>{assert.equal(options.render,false);calls.push('texts');return text.promise;},api:()=>{calls.push('folders');return folder.promise;},renderFolders:()=>calls.push('render'),renderInfo(){}};
 vm.runInNewContext(part,ctx);const run=ctx.loadTexts();assert.deepEqual(calls,['texts','folders']);
 folder.resolve(['folder']);await Promise.resolve();assert.equal(calls.includes('render'),false);
 text.resolve();await run;assert.equal(ctx.folders[0],'folder');assert.deepEqual(calls,['texts','folders','render']);
});
test('stages have explicit order, redirects stop, and failed reads release shared scope',async()=>{
 const flow=new CorporiumViewFlow(),calls=[];let open=0;
 flow.around=async run=>{open++;try{return await run();}finally{open--;}};
 flow.on('guard','second',()=>calls.push(2),20);flow.on('guard','first',()=>calls.push(1),10);
 flow.on('route','redirect',({args:[id]})=>id==='morpheme'?false:undefined);
 flow.on('after','last',()=>calls.push(4));
 await flow.run(['word'],()=>calls.push(3));assert.deepEqual(calls,[1,2,3,4]);
 calls.length=0;await flow.run(['morpheme'],()=>calls.push(3));assert.deepEqual(calls,[1,2]);
 await assert.rejects(flow.run(['word'],()=>{throw Error('failed');}));assert.equal(open,0);
});
