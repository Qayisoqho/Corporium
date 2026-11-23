const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync('web/lexicon.js','utf8');
const state=vm.createContext({});
vm.runInContext(source.slice(source.indexOf('function initialWordLinkKey'),source.indexOf('async function openWordLink')),state);
const pick=state.initialWordLinkKey;
const parts=[{key:'a'},{key:'b',linked_lexeme:'part-lexeme'},{key:'c',linked_lexeme:'another'}];

test('corpus lookup opens the linked word, then the first linked component in reading order',()=>{
 assert.equal(pick({morphemes:parts,linked_lexeme:'whole'},null),'@word');
 assert.equal(pick({morphemes:parts},null),'b');
 assert.equal(pick({morphemes:[parts[0]]},null),'@word');
 assert.equal(pick({morphemes:parts},null,null,'@word'),'@word');
 assert.equal(pick({morphemes:parts},null,null,'c'),'c');
});

test('independent lookup respects the word, live references, and explicit component selections',()=>{
 const link=(word,key,detached=false)=>({lexeme_id:'target',segmentation_ref:{word,key,detached}});
 const source={word:0},word={morphemes:parts};
 const targets=[link(1,'@word'),link(0,'@word',true),link(0,'c'),link(0,'b'),{lexeme_id:'sentence-level'}];
 assert.equal(pick(word,source,targets),'b');
 assert.equal(pick(word,source,[...targets,link(0,'@word')]),'@word');
 assert.equal(pick(word,source,targets,'a'),'a');
 assert.equal(pick(word,source,[{lexeme_id:'unattached'}]),'@word');
});
