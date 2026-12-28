const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');

function extension(file,start,end,context){
 const source=fs.readFileSync(file,'utf8');
 vm.createContext(context);
 vm.runInContext(source.slice(source.indexOf(start),source.indexOf(end,source.indexOf(start))),context);
}

function layers(){
 const form={name:'',anchor:'word',font:'Junicode',field:''},source={value:'manual'};
 let baseline='';
 const read=()=>JSON.stringify([form,source.value]);
 const c={source,CorporiumManagement:{clean(id){assert.equal(id,'layers-dialog');baseline=read();}},
  fillLayer(def){form.name=def?.name||'';form.anchor=def?.anchor||'word';form.font=def?.font||'Junicode';c.CorporiumManagement?.clean('layers-dialog');},
  options(field){form.field=field;if(source.value==='dictionary'){form.anchor='word';if(field.startsWith('writing:'))form.font='Writing font';}}
 };
 extension('web/dictionary-layers.js',' const fill=fillLayer;',' function annotationCell',c);
 return {c,form,source,dirty:()=>read()!==baseline};
}

test('saved derived layer and its new-form reset include source, field and writing font in the baseline',()=>{
 const h=layers();
 h.c.fillLayer({name:'Writing tier',source:'dictionary',dictionary_field:'writing:test'});
 assert.equal(h.form.font,'Writing font');assert.equal(h.dirty(),false);
 h.c.fillLayer();assert.equal(h.source.value,'manual');assert.equal(h.form.field,'');assert.equal(h.dirty(),false);
});

test('layer edits after filling remain dirty and standalone filling does not require management',()=>{
 const h=layers();h.c.fillLayer({name:'Saved'});h.source.value='dictionary';h.c.options('short_gloss');assert.equal(h.dirty(),true);
 h.c.CorporiumManagement=undefined;assert.doesNotThrow(()=>h.c.fillLayer());
});

function classes(){
 const fields={'class-kind':{value:'morph'},'class-name':{value:''},'ws-class-template':{},'ws-template-title':{value:''},'ws-template-slots':{rows:[],replaceChildren(){this.rows=[];}}};
 let baseline='';
 const read=()=>JSON.stringify([fields['class-name'].value,fields['ws-template-title'].value,fields['ws-template-slots'].rows]);
 const c={$:id=>fields[id],CorporiumManagement:{clean(id){assert.equal(id,'classes-dialog');baseline=read();}},
  fillClass(def){fields['class-name'].value=def?.name||'';c.CorporiumManagement?.clean('classes-dialog');},
  wsSlot(slot){fields['ws-template-slots'].rows.push({...slot});}
 };
 extension('web/word-structure.js','const wsFillClass=fillClass;','$(\'ws-slot-add\').onclick',c);
 return {c,fields,dirty:()=>read()!==baseline};
}

test('saved morphology template and reset are clean after dynamic rows and title finish filling',()=>{
 const h=classes();h.c.fillClass({name:'Morphology',template:{title:'Principal parts',slots:[{label:'Stem',notes:'Saved'}]}});
 assert.equal(h.fields['ws-template-slots'].rows.length,1);assert.equal(h.dirty(),false);
 h.c.fillClass();assert.equal(h.fields['ws-template-slots'].rows.length,0);assert.equal(h.dirty(),false);
});

test('template edits and drafts restored after filling still need saving',()=>{
 const h=classes();h.c.fillClass({name:'Saved',template:{slots:[{label:'Stem'}]}});
 h.fields['ws-template-slots'].rows[0].label='Unsaved';assert.equal(h.dirty(),true);
 h.c.fillClass({name:'Saved'});h.fields['class-name'].value='Restored draft';assert.equal(h.dirty(),true);
 h.c.CorporiumManagement=undefined;assert.doesNotThrow(()=>h.c.fillClass());
});

test('settings list editor distinguishes creation and editing and protects a dirty form',async()=>{
 const handlers={},fields={},dialog={id:'classes-dialog',open:true,dataset:{},
  addEventListener:(k,fn)=>handlers[k]=fn,querySelector:()=>({addEventListener(){}})};
 let focus,confirmed=false;
 const button=()=>({querySelector:()=>null,before(){},focus(){focus=this;},isConnected:true});
 const submit=button(),cancel=button(),name=fields['class-name']={...button(),value:'',matches:()=>true};
 fields['class-form']={id:'class-form',closest:()=>dialog,querySelector:()=>submit,elements:[name]};
 fields['class-title']={id:'class-title',classList:{add(){}}};
 fields['class-error']={};fields['class-kind']={};
 const c={window:{},document:{createElement:()=>cancel},$:id=>fields[id],corporiumConfirm:async()=>confirmed};
 extension('web/management-language.js','function fieldsSnapshot(','const settingsEditors=',c);
 const editor=c.settingsListEditor('class',{title:'New',create:'Create',edit:n=>'Edit '+n});
 const origin=button(),row={};
 c.CSS={escape:id=>id};
 dialog.querySelector=selector=>{assert.equal(selector,'[data-class-row="one"]');return {
  setAttribute:(key,value)=>row[key]=value,removeAttribute:key=>delete row[key]
 };};
 assert.equal(submit.hidden,true);
 editor.start(origin);
 assert.equal(fields['class-kind'].disabled,true);
 assert.equal(focus,name);assert.equal(submit.textContent,'Create');
 name.value='draft';
 await cancel.onclick();assert.equal(submit.hidden,false);assert.equal(name.value,'draft');
 confirmed=true;
 await cancel.onclick();assert.equal(focus,origin);assert.equal(submit.hidden,true);
 editor.start(origin,{id:'one',name:'noun'});
 assert.equal(fields['class-title'].textContent,'Edit noun');
 assert.equal(dialog.dataset.listMode,'edit');assert.equal(row['aria-current'],'true');
 editor.finish(origin);assert.equal(dialog.dataset.listMode,'list');
 assert.equal(fields['class-kind'].disabled,false);assert.equal(row['aria-current'],undefined);
});
