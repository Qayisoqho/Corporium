const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const deferred=()=>{let resolve;const promise=new Promise(r=>resolve=r);return {promise,resolve};};
test('deferred text rendering leaves mounted navigation intact and rejects an older read',async()=>{
 const source=fs.readFileSync('web/app.js','utf8'),reads=[],paint=[];
 const ctx={activeLanguage:'one',selected:'new',texts:[],api:()=>{const d=deferred();reads.push(d);return d.promise;},
  renderSidebarRows:()=>paint.push('render'),$:()=>({classList:{toggle(){}},querySelectorAll:()=>[]})};
 vm.runInNewContext(source.slice(source.indexOf('let textListRequest='),source.indexOf('async function selectText(')),ctx);
 const old=ctx.loadTexts({render:false}),fresh=ctx.loadTexts({render:false});reads[1].resolve([{id:'new'}]);assert.equal(await fresh,true);
 reads[0].resolve([{id:'old'}]);assert.equal(await old,false);assert.equal(ctx.texts[0].id,'new');assert.deepEqual(paint,[]);
 const foreign=ctx.loadTexts({render:false});ctx.activeLanguage='two';reads[2].resolve([{id:'wrong-language'}]);assert.equal(await foreign,false);assert.equal(ctx.texts[0].id,'new');
});
test('late folder results cannot rebuild a newer navigation tree',async()=>{
 const source=fs.readFileSync('web/metadata.js','utf8'),text=[],folder=[],paint=[];
 const ctx={activeLanguage:'one',folders:[],rememberFolderState(){},loadTexts:options=>{assert.equal(options.render,false);const d=deferred();text.push(d);return d.promise;},
  api:()=>{const d=deferred();folder.push(d);return d.promise;},renderFolders:()=>paint.push(ctx.folders[0]),renderInfo(){}};
 vm.runInNewContext(source.slice(source.indexOf('const originalLoadTexts=loadTexts;'),source.indexOf('window.CorporiumViewFlows.text.on')),ctx);
 const old=ctx.loadTexts(),fresh=ctx.loadTexts();text[1].resolve(true);folder[1].resolve(['new']);await fresh;
 text[0].resolve(true);folder[0].resolve(['old']);assert.equal(await old,false);assert.deepEqual(paint,['new']);assert.equal(ctx.folders[0],'new');
});
