const test=require('node:test'),assert=require('node:assert/strict'),p=require('../web/publishing-format.js');
const example=(key='one')=>({key,label:'(37)',sourceLabel:'虚构材料 · 37',metadata:{glossary:{PST:'past'}},body:{ipa:'ə́ 中文',translation:'A translation. 译文 & 100% # { } _ \\',notes:'私人笔记',words:[{form:'a#sub[1]',gloss:'PST'},{form:'two words',gloss:''},{form:'',gloss:'literal_3'}]}});
test('row OpenType overrides reach copy and corpus exports without affecting extra tiers or document defaults',()=>{
 const x=example(),options={fontMode:'corpus'};
 x.metadata.opentype={morpheme:{ss01:1,liga:0,cv13:2},gloss:{smcp:1},label:{ss10:1}};
 x.layers=[{id:'separate',name:'Separate',values:['a','b','c']}];
 const normalized=p.prepare([x]).examples[0];
 assert.deepEqual(normalized.type.form.features,{ss01:1,liga:0,cv13:2});
 assert.equal(normalized.type.label.features,undefined);
 assert.equal(normalized.layers[0].type.features,undefined);
 assert.match(p.word([x]).html,/font-feature-settings:&quot;cv13&quot; 2,&quot;liga&quot; 0,&quot;ss01&quot; 1/);
 assert.match(p.svgFromLayout(p.layout([x])),/style="font-feature-settings:&quot;smcp&quot; 1"/);
 assert.match(p.latex([x],options).source,/\\fontspec\[RawFeature=\{\+cv13=2;-liga;\+ss01\}\]/);
 assert.match(p.typst([x],options).source,/features: \("cv13": 2, "liga": 0, "ss01": 1,\)/);
 assert.doesNotMatch(p.latex([x]).source,/RawFeature/);
 assert.doesNotMatch(p.typst([x]).source,/features:/);
});
test('unsafe tags and non-numeric values never reach export markup',()=>{
 const x=example();
 x.metadata.opentype={morpheme:{'liga}':1,cv00:1,ss21:1,kern:-1,dlig:100,calt:'0',salt:1.5,swsh:true}};
 assert.equal(p.prepare([x]).examples[0].type.form.features,undefined);
 assert.doesNotMatch(p.word([x]).html,/font-feature-settings/);
 assert.doesNotMatch(p.latex([x],{fontMode:'corpus'}).source,/RawFeature/);
});
test('shared settings preserve empty word cells, explicit scripts and original snapshots',()=>{const x=example(),before=structuredClone(x),r=p.prepare([x],{includeSource:true});assert.equal(r.examples[0].words.length,3);assert.equal(r.examples[0].words[0].form[1].script,'sub');assert.match(r.examples[0].notes,/虚构材料/);assert.doesNotMatch(r.examples[0].notes,/私人/);assert.deepEqual(x,before);});
test('Word filters selected rows without changing aligned cells or plain-text fallbacks',()=>{const r=p.word([example()],{rows:{ipa:false,form:false,translation:false}});assert.doesNotMatch(r.html,/data-copy-row="form"/);assert.match(r.html,/data-copy-row="gloss"/);assert.doesNotMatch(r.plain,/ə́|A translation/);assert.match(r.plain,/PST\t\tliteral_3/);});
test('five native TeX profiles emit their own aligners and document setup',()=>{const match={expex:/\\begingl/,gb4e:/\\gll /,'langsci-gb4e':/\\ea\n/,linguex:/\\ex\. /,covington:/\\digloss/};for(const profile of Object.keys(p.PROFILES)){const r=p.latex([example()],{profile,mode:'document'});assert.match(r.source,match[profile]);assert.match(r.source,new RegExp('\\\\usepackage\\{'+profile+'\\}'));assert.match(r.source,/\\end\{document\}/);assert.doesNotMatch(r.source,/setcounter|excnt=/);assert.match(r.source,/two words/);assert.match(r.source,/\\strut/);}});
test('TeX escaping keeps literal commands inert and smallcaps keep source spelling',()=>{const x=example();x.body.words[2].form='\\input{private}% # $ & _ ^ ~';const s=p.latex([x]).source;assert.match(s,/\\textbackslash\{\}input\\\{private\\\}\\%/);assert.match(s,/\\textsc\{\\MakeLowercase\{PST\}\}/);assert.match(s,/\\textsubscript\{1\}/);assert.doesNotMatch(s,/(?<!textbackslash\{\})\\input\{/);});
test('ExPex uses the sentence preamble and repeats built-in levels in every output mode',()=>{
 const x=example();
 x.layers=[{id:'one',name:'First',values:['abc','','']},{id:'two',name:'Second',values:['def','','']}];
 for(const mode of ['document','fragment','gloss']){
  const s=p.latex([x],{profile:'expex',mode}).source;
  assert.match(s,/\\begingl\n\\glpreamble .*中文.* \/\/\n\\gla .* \/\/\n\\glb .* \/\/\n\\glc .*abc.* \/\/\n\\glc .*def.* \/\/\n\\glft /);
  assert.doesNotMatch(s,/\\defineglwlevels|\\gld /);
 }
 assert.doesNotMatch(p.latex([x],{rows:{ipa:false}}).source,/\\glpreamble|中文/);
 const standalone=p.latex([example()],{rows:{form:false,gloss:false}}).source;
 assert.match(standalone,/中文/);
 assert.doesNotMatch(standalone,/\\begingl|\\glpreamble/);
});
test('native tier limits reject the whole output and never silently drop a layer',()=>{const x=example();x.layers=Array.from({length:3},(_,i)=>({id:'tier'+i,name:'Tier '+i,values:['a','','c']}));for(const profile of ['gb4e','linguex','covington'])assert.throws(()=>p.latex([x],{profile}),/5/);assert.equal(p.latex([x],{profile:'expex'}).source.match(/\\glc /g).length,3);assert.match(p.latex([x],{profile:'langsci-gb4e'}).source,/\\glllll /);assert.doesNotThrow(()=>p.latex([x],{profile:'gb4e',layers:['tier1']}));});
test('partial groups keep a/c labels, role, judgments and context across profiles',()=>{const a=example('a'),c=example('c');a.group=c.group={key:'g',name:'虚构问答',context:'原语境'};a.label='a.';c.label='c.';a.role='Q';c.role='A';c.judgment={symbol:'*'};c.localJudgment='?';for(const profile of Object.keys(p.PROFILES)){const s=p.latex([a,c],{profile}).source;assert.match(s,/a\.?/);assert.match(s,/c\.?/);assert.match(s,/Q:/);assert.match(s,/A:/);assert.match(s,/原语境/);assert.match(s,/本处判断/);assert.match(s,/\*/);}});
test('Typst keeps data literal and formatting in the versioned local template',()=>{
 const x=example();x.body.words[2].form='#read("private") [x]';const before=structuredClone(x),r=p.typst([x],{mode:'document'});
 assert.match(r.source,/#import "corporium-examples-v2.typ"/);assert.equal(r.helperName,p.TYPST_HELPER_NAME);assert.match(r.helper,/helper v2\.0\.0/);
 assert(r.source.includes(JSON.stringify('#read("private") [x]')));assert.match(r.source,/script: "sub"/);assert.match(r.source,/smallCaps: true/);
 assert.doesNotMatch(r.source,/#(?:text|sub|super|smallcaps|emph|strong)\(/);assert.doesNotMatch(r.source,/@preview|counter\(/);assert.doesNotMatch(r.helper,/\.update\(0\)/);assert.deepEqual(x,before);
});
test('images wrap at whole word columns; SVG escapes content and preserves scripts',()=>{const x=example();x.body.words[0].form='<script>&#sub[1]';const r=p.layout([x],{widthCm:8,basePt:12}),svg=p.svgFromLayout(r);assert(r.height>80);assert.match([...svg.matchAll(/<text[^>]*>(.*?)<\/text>/g)].map(m=>m[1]).join(''),/&lt;script&gt;&amp;/);assert.doesNotMatch(svg,/<script>|foreignObject|href=/);assert(r.commands.some(c=>c.text==='1'&&c.type.pt<12));assert.equal(r.options.background,'transparent');});
test('oversized single cells, broken Unicode and duplicate occurrences fail without mutation',()=>{const x=example();x.body.words[0].form='a'.repeat(500);assert.throws(()=>p.layout([x],{widthCm:5}),/词格/);assert.throws(()=>p.prepare([example(),example()]),/重复/);x.body.words[0].form='\ud800';assert.throws(()=>p.latex([x]),/Unicode/);});
module.exports={example};
test('Word publishing respects the chosen width and keeps every long-sentence word',()=>{const x=example();x.body.words=Array.from({length:65},(_,i)=>({form:'word'+i,gloss:'TAG'+i}));const r=p.word([x],{widthCm:10});assert(r.summary.tables.length>1);assert(r.summary.tables.every(t=>t.widthPt<=10*72/2.54+.01));assert.equal(r.summary.tables.reduce((n,t)=>n+t.wordColumns,0),65);assert.equal((r.plain.match(/word\d+/g)||[]).length,65);});
test('full-text publishing accepts more than the current-page copy limit',()=>{const items=Array.from({length:201},(_,i)=>example('sentence'+i));assert.throws(()=>p.latex(items),/200/);assert.equal(p.latex(items,{exportMode:true}).summary.sentences,201);});

test('Typst groups retain partial member letters, roles, source identity and separate judgments',()=>{
 const a=example('a'),c=example('c'),other=example('other');a.kind=c.kind=other.kind='independent';a.group=c.group={key:'contrast',name:'问答',context:'语境'};a.label='a.';c.label='c.';a.role='Q';c.role='A';c.judgment={symbol:'*'};c.localJudgment='?';other.sourceId=c.sourceId='independent:shared';other.group={key:'second',name:'另一组'};other.label='b.';
 const before=structuredClone([a,c,other]),r=p.typst([a,c,other],{references:true});
 assert.equal((r.source.match(/#ex-group\(/g)||[]).length,2);assert.match(r.source,/member: "a"/);assert.match(r.source,/member: "c"/);assert.match(r.source,/role: "Q"/);assert.match(r.source,/judgment: "\*"/);assert.match(r.source,/local: "本处判断：\?"/);assert.match(r.source,/context-text: "语境"/);
 assert.equal(r.references.length,5);assert.equal(new Set(r.references.map(x=>x.label)).size,5);assert.deepEqual([a,c,other],before);
});

test('Typst preserves source numbering and validates reference scope',()=>{
 const x=example();x.kind='corpus';assert.match(p.typst([x],{numbering:'source',references:true}).source,/number: "37"/);
 for(const option of [{numbering:'none'},{mode:'gloss'}])assert.throws(()=>p.typst([x],{...option,references:true}),/引用标签/);
 assert.match(p.typst([x],{numbering:'none'}).source,/number: none/);assert.doesNotMatch(p.typst([x],{mode:'gloss'}).source,/#ex\(|label:|number: auto/);
 x.group={key:'unnumbered',name:'无主号'};x.label='a.';assert.match(p.typst([x],{numbering:'source'}).source,/number: none/);assert.throws(()=>p.typst([x],{numbering:'source',references:true}),/来源主号/);
});

test('Typst corpus snapshots omit legacy judgments while independent snapshots retain them',()=>{
 const x=example();x.kind='corpus';x.judgment={symbol:'*'};x.localJudgment='?';assert.doesNotMatch(p.typst([x]).source,/judgment:|local:/);x.kind='independent';assert.match(p.typst([x]).source,/judgment: "\*"/);assert.match(p.typst([x]).source,/local:/);
});

test('Typst custom fields, extra layers and row filters stay data and keep empty aligned cells',()=>{
 const x=example();x.layers=[{id:'hanzi',name:'汉字',values:['甲','','丙']},{id:'hidden',visible:false,values:[]}];x.sentenceLayers=[{id:'ipa-note',anchor:'ipa',value:'录音注释'},{id:'translation-note',anchor:'translation',value:'Translation note'}];
 const r=p.typst([x],{rows:{form:false},includeNotes:true});assert.match(r.source,/rows: \("gloss",\)/);assert.match(r.source,/style: "layer-1", values: \("甲", "", "丙",\)/);assert.match(r.source,/after: "ipa"/);assert.match(r.source,/after: "translation"/);assert.match(r.source,/after: "end"/);assert.match(r.source,/录音注释|Translation note/);assert.doesNotMatch(r.source,/hidden/);
 const filtered=p.typst([x],{layers:['hanzi']}).source;assert.doesNotMatch(filtered,/Translation note|录音注释/);assert.match(filtered,/values: \("甲", "", "丙",\)/);
});

test('Typst deduplicates corpus typography at the header and collapses ordinary text atoms',()=>{
 const a=example('a'),b=example('b');const r=p.typst([a,b],{fontMode:'corpus'}),body=r.source.slice(r.source.indexOf('#ex('));assert.equal((r.source.match(/#let style-/g)||[]).length,1);assert.match(r.setup,/font: \(/);assert.match(r.setup,/size: [0-9.]+pt/);assert.doesNotMatch(body,/font:|size:|style: "italic"/);assert.match(body,/"two words"/);assert.doesNotMatch(p.typst([a]).setup,/#let style-/);
});

test('Typst local judgment headings follow the interface language',()=>{
 const previous=globalThis.CorporiumI18n;try{globalThis.CorporiumI18n={ui:(zh,en)=>en,f:()=>undefined};const x=example();x.localJudgment='?';assert.match(p.typst([x]).source,/Local judgment: \?/);assert.throws(()=>p.typst([x],{references:true,numbering:'none'}),/Reference labels/);}finally{globalThis.CorporiumI18n=previous;}
});

test('Typst separate copies of the same occurrence receive distinct native labels',()=>{
 const x=example(),a=p.typst([x],{references:true}),b=p.typst([x],{references:true});assert.notEqual(a.references[0].label,b.references[0].label);assert.doesNotMatch(a.source+b.source,/counter\(/);
});
