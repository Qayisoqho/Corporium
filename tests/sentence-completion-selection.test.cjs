const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync('web/sentence-dictionary.js','utf8');
const scope=vm.createContext({});vm.runInContext(source.slice(source.indexOf(' function rowId('),source.indexOf(' function issueText(')),scope);
function entry(){return {plan:{unaligned:[]},choices:new Map(),retained:new Map(),kept:new Set(),edits:new Map(),automatic:[{word:0,key:'0:host',candidate_id:'a'},{word:0,key:'1:host',candidate_id:'b'},{word:1,key:'@word',candidate_id:'c'}]};}
test('automatic matching can target one word and preserves an explicit meaning choice',()=>{
 const e=entry();e.choices.set('0\0'+'0:host','manual');scope.setAutomatic(e,0);
 assert.equal(e.choices.get('0\0'+'0:host'),'manual');assert.equal(e.choices.get('0\0'+'1:host'),'b');assert.equal(e.choices.has('1\0@word'),false);
});
test('keeping a word blocks whole-scope automatic suggestions',()=>{const e=entry();e.kept.add(0);scope.setAutomatic(e);assert.deepEqual([...e.choices],[['1\0@word','c']]);});
test('automatic matching preserves an explicitly selected whole-word analysis',()=>{const e=entry();e.choices.set('0\0@analysis','reviewed');scope.setAutomatic(e);assert.deepEqual([...e.choices],[['0\0@analysis','reviewed'],['1\0@word','c']]);});
test('dense tiles show original and proposed gloss without changing the source plan',()=>{
 const e=entry(),r={word:0,key:'0:host',existing_gloss:'manual',candidates:[{id:'a',gloss:'A'}]};
 assert.deepEqual(JSON.parse(JSON.stringify(scope.values(e,r))),{before:'manual',after:'manual'});
 e.choices.set('0\0'+'0:host','a');assert.deepEqual(JSON.parse(JSON.stringify(scope.values(e,r))),{before:'manual',after:'A'});assert.equal(r.existing_gloss,'manual');
});
test('reviewed retention positions feed only their matching morpheme tile',()=>{
 const e=entry();e.plan.unaligned=[{word:0,retained:[{part:0,gloss:'old'}]}];e.retained.set('0\0'+'0','1:host');
 const row=key=>({word:0,key,existing_gloss:null,candidates:[]});
 assert.equal(scope.values(e,row('1:host')).after,'old');assert.equal(scope.values(e,row('0:host')).after,'');
});
