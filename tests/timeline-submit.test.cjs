const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync('web/timeline.js','utf8');
function setup(flushIntervalTime){
 const error={textContent:''},context={$:()=>error,flushIntervalTime};vm.createContext(context);
 const start=source.indexOf('const safeTL='),end=source.indexOf('\n',start);
 vm.runInContext(source.slice(start,end)+'\nthis.wrap=safeTL;',context);
 return {error,wrap:context.wrap};
}
test('track submit cancels native navigation before awaiting pending interval saves',async()=>{
 let release,prevented=false,saved=0;const pending=new Promise(resolve=>release=resolve);
 const h=setup(()=>pending),event={type:'submit',preventDefault(){prevented=true}};
 const result=h.wrap(async e=>{assert.equal(e,event);saved++})(event);
 assert.equal(prevented,true,'browser default must be cancelled during synchronous dispatch');
 assert.equal(saved,0,'track save still waits for the existing interval transaction');
 release();await result;assert.equal(saved,1);assert.equal(h.error.textContent,'');
});
test('a failed pending save keeps the form and reports the error without submitting a track',async()=>{
 let prevented=false,saved=false;const h=setup(async()=>{throw Error('Pending interval could not be saved')});
 await h.wrap(()=>saved=true)({type:'submit',preventDefault(){prevented=true}});
 assert.equal(prevented,true);assert.equal(saved,false);assert.equal(h.error.textContent,'Pending interval could not be saved');
});
