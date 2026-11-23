const test=require('node:test'),assert=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync('web/sentence-search.js','utf8');
const start=source.indexOf(' function render(){'),end=source.indexOf(' function setOpen(',start);
assert.ok(start>=0&&end>start);

for(const [language,labels] of [
 ['en',['Search the text corpus','Hide text search','Search independent examples','Hide independent example search']],
 ['zh-CN',['检索文本语料','收起文本检索','检索独立例句','收起独立例句检索']]
]){
 test('the Find icon names the action and scope while preserving its state in '+language,()=>{
  const attributes=new Map(),opened={},grip={setAttribute:(k,v)=>attributes.set(k,v)};
  const panels={corpus:{id:'corpus-search-panel'},library:{id:'library-search-panel'}};
  const context=vm.createContext({window:{},opened,grip,panels,dock:{classList:{toggle(){}}},
   corpusWorkspace:{classList:{contains:()=>false}},ui:(zh,en)=>language==='en'?en:zh});
  vm.runInContext(source.slice(start,end),context);
  for(const [i,workspace] of ['corpus','library'].entries()){
   context.workspace=workspace;
   for(const [j,open] of [false,true].entries()){
    opened[workspace]=open;context.render();
    assert.equal(attributes.get('aria-label'),labels[i*2+j]);
    assert.equal(attributes.get('aria-controls'),panels[workspace].id);
    assert.equal(attributes.get('aria-expanded'),String(open));
    assert.equal(panels[workspace].hidden,!open);
   }
  }
 });
}
