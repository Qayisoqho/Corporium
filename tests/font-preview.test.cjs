const test=require('node:test'),assert=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm');

function samples(english){
 const script=fs.readFileSync('web/typography.js','utf8');
 const display=fs.readFileSync('web/display-tools.js','utf8');
 const context=vm.createContext({
  fontUI:(zh,en)=>english?en:zh,
  languageList:[{id:'test',metadata:JSON.stringify({glossary:{DAT:'dative',IN:'inessive',BIRD:'field label'}})}]
 });
 vm.runInContext(display.slice(display.indexOf('const grammarDisplayCache'),display.indexOf('function richGloss(')),context);
 vm.runInContext(script.slice(script.indexOf('const previewSamples='),script.indexOf('const previewFields=')),context);
 return {rows:vm.runInContext('previewSamples',context),parts:s=>Array.from(context.fontGlossParts(s,'test'))};
}

test('one interlinear sample in both locales, with only the translation localized',()=>{
 const zh=samples(false).rows,en=samples(true).rows;
 assert.equal(zh.translation,'两只鸟正在树荫下歌唱。');
 assert.equal(en.translation,'Two birds are singing in the shade.');
 for(const row of ['ipa','morpheme','gloss'])assert.equal(zh[row],en[row]);
 assert.equal(zh.morpheme.replaceAll('-',''),en.translation);
 assert.equal(zh.ipa,'[tʰuː bɜːdz ə ˈsɪŋɪŋ ɪn ðə ʃeɪd]');
 assert.equal(zh.gloss.split(' ').length,zh.morpheme.split(' ').length);
});
test('only example tags use small caps, even when a project registers homographs',()=>{
 const {rows,parts}=samples(true);
 const tokens=parts(rows.gloss);
 assert.equal(tokens.map(p=>p.text).join(''),rows.gloss);
 assert.deepEqual(tokens.filter(p=>p.tag).map(p=>p.text),['PL','PRS','PL','PROG','DEF']);
});
test('a custom gloss can preview project tags without changing spelling, punctuation or line breaks',()=>{
 const {parts}=samples(false),source='tree-DAT.PL\n<试写> & branch';
 const tokens=parts(source);
 assert.equal(tokens.map(p=>p.text).join(''),source);
 assert.deepEqual(tokens.filter(p=>p.tag).map(p=>p.text),['DAT','PL']);
});
