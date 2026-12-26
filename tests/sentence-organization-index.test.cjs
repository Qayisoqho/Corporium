const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync('web/organize.js','utf8');
function setup(){
 const c={items:[{id:'one',kind:'corpus'},{id:'external',kind:'independent'}]};vm.createContext(c);
 vm.runInContext(source.slice(source.indexOf('let organizationItems='),source.indexOf('function enhance(){')),c);
 const card=id=>({id:'entry-'+id,matches:()=>true,querySelectorAll:()=>[]});
 return {c,card,lookup:id=>c.organizationCards(card(id))};
}
test('an appended sentence receives selection and organization controls on the existing page array',()=>{
 const h=setup();assert.equal(h.lookup('one')[0][1],h.c.items[0]);
 const same=h.c.items,next={id:'new',kind:'corpus'};same.push(next);
 assert.equal(h.c.items,same);assert.equal(h.lookup('new')[0][1],next);
 assert.equal(h.lookup('external').length,0);
});
test('removed sentences and replacement pages do not retain obsolete organization entries',()=>{
 const h=setup();h.lookup('one');h.c.items.splice(0,1);assert.equal(h.lookup('one').length,0);
 h.c.items=[{id:'two',kind:'corpus'}];assert.equal(h.lookup('two')[0][1],h.c.items[0]);assert.equal(h.lookup('one').length,0);
});
