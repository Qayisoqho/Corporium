const test=require('node:test'),assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs');
const c={};vm.runInNewContext(fs.readFileSync('web/ui-font-metrics.js','utf8'),c);
test('automatic CJK calibration follows measured font geometry without family-name rules',()=>{
 const choose=errors=>c.CorporiumUIFontMetrics.choose(edge=>errors[edge]);
 assert.equal(choose({'text alphabetic':3.5,text:.5,'cap alphabetic':.5}),'text');
 assert.equal(choose({'text alphabetic':-1,text:-3.5,'cap alphabetic':-2.1}),'text alphabetic');
 assert.equal(choose({'text alphabetic':-4,text:-6,'cap alphabetic':.25}),'cap alphabetic');
 assert.equal(choose({'text alphabetic':NaN,text:NaN,'cap alphabetic':NaN}),'text alphabetic');
});
test('font edges scale continuously and preserve one common baseline for equal configurations',()=>{
 for(const scale of [.9,1,1.5,2])assert.equal(c.CorporiumUIFontMetrics.choose(edge=>({'text alphabetic':3.5,text:.5,'cap alphabetic':.8}[edge])*scale),'text');
});
test('startup, licenses and workspaces share font calibration and the same Latin baseline default',()=>{
 for(const name of ['index','desktop-start','licenses'])assert.ok(fs.readFileSync('web/'+name+'.html','utf8').includes('<script defer src="/ui-font-metrics.js"></script>'));
 const css=fs.readFileSync('web/ui-standards.css','utf8');assert.match(css,/var\(--ui-button-edges,cap alphabetic\)/);assert.match(css,/var\(--ui-cjk-edges,text alphabetic\)/);
 assert.doesNotMatch(css,/data-ui-font-mode=system/);
});

test('calibration ignores ordinary layout updates, caches font configurations and refreshes when faces load',async()=>{
 const props={'--global-font-stack':'system-ui,sans-serif'},events={};let observer,probes=0,styleReads=0;
 const root={style:{getPropertyValue:k=>props[k]||'',setProperty:(k,v)=>props[k]=v}};
 const ctx={CSS:{supports:()=>true},queueMicrotask,MutationObserver:class{constructor(fn){observer=fn;}observe(){}},
  getComputedStyle(){styleReads++;return {fontSize:'22.5px',fontFamily:props['--global-font-stack'],fontStyle:'normal',fontWeight:'400',getPropertyValue:k=>props[k]||''};},
  document:{documentElement:root,readyState:'complete',body:{append(){probes++;}},fonts:{ready:Promise.resolve(),addEventListener:(k,f)=>events[k]=f},
   createElement(tag){if(tag==='canvas')return {getContext:()=>({measureText:()=>({fontBoundingBoxAscent:20,fontBoundingBoxDescent:4,actualBoundingBoxAscent:16,actualBoundingBoxDescent:0})})};return {style:{},setAttribute(){},remove(){},getBoundingClientRect(){return {top:0,height:{'text alphabetic':17,text:23,'cap alphabetic':20}[this.style.textBoxEdge]};}};},
   createRange:()=>({selectNodeContents(){},getBoundingClientRect:()=>({top:0,height:24})})}};
 vm.runInNewContext(fs.readFileSync('web/ui-font-metrics.js','utf8'),ctx);
 const flush=async()=>{await Promise.resolve();await Promise.resolve();};await flush();
 assert.equal(props['--ui-cjk-edges'],'text');let count=probes,reads=styleReads;
 props['--toolbar-height']='100px';observer();await flush();assert.equal(probes,count);assert.equal(styleReads,reads);
 props['--global-font-stack']='Junicode,system-ui';observer();await flush();assert.equal(probes,++count);
 props['--global-font-stack']='system-ui,sans-serif';observer();await flush();assert.equal(probes,count);
 events.loadingdone();await flush();assert.equal(probes,++count);
});
