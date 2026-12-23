const test=require('node:test'),assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs');
const source=fs.readFileSync('web/font-preferences.js','utf8');
function load(value){const styles={},reads=[],c={document:{documentElement:{style:{setProperty:(k,v)=>styles[k]=v},dataset:{}}},localStorage:{getItem(k){reads.push(k);return k==='corporium-typography'?value:null;}}};vm.createContext(c);vm.runInContext(source,c);return {api:c.CorporiumFontPreferences,styles,reads};}
test('absent, cleared and damaged preferences all use system UI without writing preferences',()=>{
 for(const value of [null,'{}','null','bad json','{"ui":"Junicode","uiFonts":[]}'])assert.equal(load(value).styles['--global-font-stack'],'system-ui,sans-serif');
});
test('first paint preserves explicit order, variant and encoded installed font names',()=>{
 const name='Missing "Research"',id='systemfont-'+Buffer.from(name).toString('hex');
 const {api,styles}=load(JSON.stringify({uiFonts:[id,'STIX Two Text','Microsoft JhengHei'],uiVariant:'bolditalic'}));
 assert.equal(styles['--global-font-stack'],JSON.stringify(name)+',"STIX Two Text","Microsoft JhengHei",system-ui,sans-serif');
 assert.equal(styles['--ui-weight'],'700');assert.equal(styles['--ui-style'],'italic');
 assert.deepEqual(Array.from(api.saved({uiFonts:['Noto Sans','Source Han Sans SC']})),['Noto Sans','Source Han Sans SC']);
});
test('all entry pages load the same font preferences before CSS and workspace scripts',()=>{
 for(const file of ['index','desktop-start','licenses']){
  const html=fs.readFileSync('web/'+file+'.html','utf8');
  assert.ok(html.indexOf('src="/font-preferences.js"')<html.indexOf('href="/style.css"'),file);
 }
 const paths=fs.readFileSync('corporium/legal_notices.py','utf8');assert.ok(paths.includes("'/font-preferences.js'"));
});

test('legacy features apply to the first family only and saved features follow IDs',()=>{
 const {api}=load('{}'),uiFonts=['Junicode','STIX Two Text'];
 const map=opts=>JSON.parse(JSON.stringify(api.featureMap(opts)));
 const uiFeatures={ss01:1,liga:0,'bad;':1,cv13:'1;'};
 assert.deepEqual(map({uiFonts,uiFeatures}),{Junicode:{ss01:1,liga:0}});
 const uiFeaturesByFont={Junicode:{ss01:1},'STIX Two Text':{ss01:0}};
 assert.deepEqual(map({uiFonts:[...uiFonts].reverse(),uiFeaturesByFont}),uiFeaturesByFont);
 assert.deepEqual(map({uiFonts:['Junicode'],uiFeaturesByFont}),{Junicode:{ss01:1}});
 assert.deepEqual(map({uiFonts:[],uiFeaturesByFont}),{});
});
