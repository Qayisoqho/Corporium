const test=require('node:test'),assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs');
function load(){
 const context=vm.createContext({compactWord:w=>!!w.compact});
 for(const [file,start,end] of [['display-tools','function glossEditParts(','function lexemeLabel('],['inline-editor','function inlineWordParts(','function renderEditableExample(']]){
  const s=fs.readFileSync(`web/${file}.js`,'utf8');
  vm.runInContext(s.slice(s.indexOf(start),s.indexOf(end)),context);
 }
 return context;
}
test('empty gloss slots are a display projection and never materialized by opening the card',()=>{
 const c=load();
 for(const form of ['a-b=c+d~e','a--b','-a-','a＝b','-']){
  const w={form,gloss:''},before=JSON.stringify(w);
  const layout=c.inlineWordLayout(w);
  assert.equal(c.inlineWordParts(w,'gloss').join(''),form.replace(/[a-z]/g,''));
  assert.equal(JSON.stringify(layout.form),JSON.stringify(layout.gloss));
  assert.equal(JSON.stringify(w),before);
  assert.equal(c.inlinePairChange(w,'form',1,'=',true),null);
 }
 for(const w of [{form:'a-b-c',gloss:'A-C'},{form:'a-b',gloss:'',compact:true},{form:'a<b>c-d',gloss:''},{form:'a\\~b',gloss:''}]){
  assert.equal(c.inlineWordParts(w,'gloss').join(''),w.gloss);
 }
});
test('replace/delete only the selected separator and pair by boundary ordinal, ignoring dotted labels',()=>{
 const c=load(),w={form:'a-b=c',gloss:'A.SG-B＝C'};
 const action=c.inlinePairChange(w,'form',3,'~',true);
 assert.equal(action.patch.form,'a-b~c');assert.equal(action.patch.gloss,'A.SG-B~C');
 assert.equal(action.caret,4);
 assert.equal(c.inlinePairChange(w,'gloss',1,'-',false),null);
 assert.equal(c.inlinePairChange(w,'form',1,'+',false).patch.gloss,undefined);
 assert.equal(c.inlinePairChange(w,'gloss',3,'',true).patch.form,'ab=c');
 assert.equal(w.form,'a-b=c');assert.equal(w.gloss,'A.SG-B＝C');
 assert.equal(c.inlinePairChange({form:'a-b',gloss:'A=B'},'gloss',1,'-',true),null);
});
test('infix, scripts, escaped tildes and gloss-internal separators are not editable morpheme boundaries',()=>{
 const c=load(),w={form:'a<i-j>b#sup[+]-c',gloss:'A<I-J>B.SG#sup[+]\\~Z-C'};
 for(const field of ['form','gloss']){
  const parts=c.inlineWordParts(w,field);assert.equal(c.inlineMarkers(parts).length,1);assert.equal(parts.join(''),w[field]);
 }
});
test('cancelling composition keeps empty gloss projections out of the draft until text is committed',()=>{
 const c=load(),s=fs.readFileSync('web/inline-editor.js','utf8');
 vm.runInContext(s.slice(s.indexOf('function inlineSetPair('),s.indexOf("document.addEventListener('compositionend'")),c);
 const word={form:'z=t',gloss:''},draft={body:{words:[word]}};
 let suggested=true;
 const marker={textContent:'=',classList:{remove:k=>{if(k==='suggested')suggested=false;}},setAttribute(){}};
 const input={tagName:'INPUT',dataset:{word:'0',field:'gloss',part:'2'},closest:()=>({classList:{contains:()=>false}})};
 input.parentElement={children:[{tagName:'INPUT',value:''},marker,input],querySelectorAll:()=>[marker]};
 const send=(value,isComposing)=>{
  input.value=value;input.selectionStart=value.length;
  c.inlinePieceInput(null,draft,input,{isComposing});
 };
 send('候',true);send('',true);send('',false);
 assert.equal(word.gloss,'');assert.equal(suggested,true);
 send('词',true);send('词',false);
 assert.equal(word.gloss,'=词');assert.equal(suggested,false);
});
