const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync('web/inline-editor.js','utf8'),c=vm.createContext({document:{addEventListener(){}}});
vm.runInContext(source.slice(source.indexOf('function inlineBoundaryDeletion('),source.indexOf('// Arrow keys:')),c);

test('Backspace and Delete remove every morpheme boundary while retaining both adjoining pieces',()=>{
 for(const mark of ['-','=','＝','+','~'])for(const [part,back] of [[0,false],[2,true]]){
  const change=c.inlineBoundaryDeletion(['zub',mark,'zuzaan'],part,back);
  assert.equal(change.value,'zubzuzaan');assert.equal(change.caret,3);
 }
});

test('lone, leading, trailing and repeated boundaries can be removed from empty inputs',()=>{
 for(const mark of ['-','=','＝','+','~'])for(const [parts,part,back,value,caret] of [
  [['',mark,''],0,false,'',0],[['',mark,''],2,true,'',0],
  [['word',mark,''],2,true,'word',4],[['',mark,'word'],0,false,'word',0],
  [['a',mark,'',mark,'b'],2,true,'a'+mark+'b',1]
 ]){const change=c.inlineBoundaryDeletion(parts,part,back);assert.equal(change.value,value);assert.equal(change.caret,caret);}
});

test('only the actual displayed neighbour is removed when typed text contains new separators',()=>{
 const change=c.inlineBoundaryDeletion(['a~new','~','b'],0,false);
 assert.equal(change.value,'a~newb');assert.equal(change.caret,5);
 const decorated=c.inlineBoundaryDeletion(['[A~B]#sub[2]','~','<C~D>'],2,true);
 assert.equal(decorated.value,'[A~B]#sub[2]<C~D>');
});

test('word edges and annotation-internal symbols are left to normal editing',()=>{
 for(const mark of ['.',':','/','>',';','\\','_','~~'])assert.equal(c.inlineBoundaryDeletion(['a',mark,'b'],2,true),null);
 assert.equal(c.inlineBoundaryDeletion(['word'],0,true),null);
 assert.equal(c.inlineBoundaryDeletion(['word'],0,false),null);
 assert.equal(c.inlineBoundaryDeletion(['a','~','b'],1,true),null);
});
