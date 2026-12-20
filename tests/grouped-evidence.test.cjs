const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const app=fs.readFileSync('web/app.js','utf8'),lex=fs.readFileSync('web/lexicon.js','utf8');
function context(){
 const c=vm.createContext({esc:String,rich:String,richGloss:String,morphEvidence:()=>'',dictionaryLinkNoteHtml:s=>`<p>${s}</p>`,
  corpusEvidenceLabel:l=>l.sense_id,renderEditableExample:b=>JSON.stringify(b),CorporiumI18n:{ui:(zh,en)=>en}});
 vm.runInContext(app.slice(app.indexOf('function renderDictionaryExample('),app.indexOf('function renderBody(')),c);
 vm.runInContext(lex.slice(lex.indexOf('function corpusEvidenceLinks('),lex.indexOf('async function renderLexemeExamples(')),c);
 return c;
}
test('one corpus sentence combines active slots and keeps individual link information',()=>{
 const c=context(),words=[{form:'same'},{form:'same'},{form:'same'}],item={entry:{words},entry_id:'e',title:'T',position:1,links:[
  {id:'a',active:1,word_position:0,kind:'word',form:'same',gloss:'A',sense_id:'sense-a',notes:'first'},
  {id:'b',active:1,word_position:2,kind:'morpheme',form:'same',gloss:'B',sense_id:'sense-b',notes:'second'},
  {id:'c',active:0,word_position:1,kind:'word',form:'old',gloss:'C',needs_review:true,notes:'old note'}]};
 const sentence=c.corpusEvidenceSentence(item),details=c.corpusEvidenceDetails(item,{language_id:'l',body:{}},[],4);
 assert.equal((sentence.match(/lex-example-body/g)||[]).length,1);
 assert.match(sentence,/"dictionary_evidence":1/);assert.match(sentence,/"dictionary_evidence":3/);assert.doesNotMatch(sentence,/"dictionary_evidence":2/);
 assert.match(details,/data-example-select="4"/);assert.match(details,/data-example-unlink="6"/);
 for(const text of ['sense-a','sense-b','first','second','old note','Review:'])assert.ok(details.includes(text));
 assert.ok(words.every(w=>!Object.hasOwn(w,'dictionary_evidence')));
 const morph=c.corpusEvidenceDetails(item,{language_id:'l'},[],0,{selectable:false,classification:false,unlink:'data-morpheme-unlink'});
 assert.doesNotMatch(morph,/data-example-select/);assert.match(morph,/data-morpheme-unlink="2"/);
});
