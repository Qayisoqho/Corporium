const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync('web/inline-editor.js','utf8'),messages=JSON.parse(fs.readFileSync('web/i18n-messages.json','utf8')).messages;
function setup({locale='zh',confirm=async()=>true}={}){
 const d={words:['a','b','c','d'].map(id=>({id,protected:id==='c'})),body:{ipa:'whole sentence',translation:'keep translation',words:['a','b','c','d'].map(form=>({form,gloss:form.toUpperCase()}))},cells:['a','b','c','d','@sentence'].map(unit_id=>({unit_id,layer_id:'note',value:unit_id+' note'})),dragEnabled:true,selectedSlot:'c',selectedSlots:new Set(['a','c']),dirty:false};
 const buttons=Object.fromEntries(['insert','merge','delete'].map(action=>[action,{dataset:{slotAction:action},disabled:false}])),transfer={},label={},slots=d.words.map(w=>({dataset:{inlineSlot:w.id},classList:{toggle(){}},querySelectorAll:()=>[]}));
 const card={dataset:{exampleKey:'corpus:test'},isConnected:true,querySelector:s=>s==='[data-slot-transfer]'?transfer:s==='[data-slot-selection]'?label:null,querySelectorAll:s=>s==='[data-inline-slot]'?slots:Object.values(buttons)};
 const prompts=[],painted=[],listeners={},drafts=new Map([[card.dataset.exampleKey,d]]);
 const c=vm.createContext({document:{addEventListener:(event,fn)=>listeners[event]=fn},inlineDrafts:drafts,repaintInline:key=>painted.push(key),corporiumConfirm:message=>{prompts.push(message);return confirm(message);},CorporiumI18n:{ui:(zh,en)=>locale==='en'?en:zh,f:(id,args)=>{const template=messages[id]?.[locale];return template?.replace(/⟦(\d+)⟧/g,(_,i)=>args()[+i]);}}});
 vm.runInContext(source.slice(source.indexOf('function inlineSelectedSlotIds('),source.indexOf("for(const event of ['focusin','click'])")),c);
 vm.runInContext(source.slice(source.indexOf('function inlineSlotEmpty('),source.indexOf('function inlineMerge(')),c);
 vm.runInContext(source.slice(source.indexOf('async function inlineDeleteSelected('),source.indexOf("document.addEventListener('keydown'",source.indexOf('async function inlineDeleteSelected('))),c);
 const click=action=>listeners.click({target:{closest:()=>({dataset:{slotAction:action},closest:()=>card,hasAttribute:()=>false})},preventDefault(){}});
 return {d,c,card,drafts,prompts,painted,buttons,transfer,label,click,select:()=>c.inlineSelection(card,d),remove:()=>c.inlineDeleteSelected(card,d)};
}

test('nonadjacent selected cells and their layers are deleted together, retaining every other identity and sentence field',async()=>{
 const h=setup();assert.equal(await h.remove(),true);assert.deepEqual(h.d.words.map(w=>w.id),['b','d']);assert.deepEqual(h.d.body.words.map(w=>w.form),['b','d']);assert.deepEqual(h.d.cells.map(c=>c.unit_id),['b','d','@sentence']);assert.equal(h.d.body.ipa,'whole sentence');assert.equal(h.d.body.translation,'keep translation');assert.equal(h.d.deleteConfirmed,true);assert.equal(h.d.dirty,true);assert.equal(h.d.selectedSlot,null);assert.equal(h.d.selectedSlots.size,0);assert.equal(h.prompts.length,1);assert.match(h.prompts[0],/2 个词格/);assert.equal(h.painted.length,1);
});
test('Ctrl-deselected anchor is not deleted and zero selected cells disable every selection action',async()=>{
 const h=setup();h.d.selectedSlot='c';h.d.selectedSlots=new Set(['b']);h.select();assert.equal(h.buttons.delete.disabled,false);assert.match(h.label.textContent,/第 2/);await h.remove();assert.deepEqual(h.d.words.map(w=>w.id),['a','c','d']);
 const empty=setup();empty.d.selectedSlots.clear();empty.select();for(const b of Object.values(empty.buttons))assert.equal(b.disabled,true);assert.equal(empty.transfer.disabled,true);assert.match(empty.label.textContent,/请选择/);assert.equal(await empty.remove(),false);assert.equal(empty.prompts.length,0);assert.equal(empty.d.dirty,false);
});
test('toolbar permits multi-delete but insertion and merging still require exactly one real selected cell',async()=>{
 const h=setup();h.select();assert.equal(h.buttons.delete.disabled,false);assert.equal(h.buttons.insert.disabled,true);assert.equal(h.buttons.merge.disabled,true);await h.click('insert');await h.click('merge');assert.equal(h.d.words.length,4);await h.click('delete');assert.equal(h.d.words.length,2);
 const last=setup();last.d.selectedSlot='a';last.d.selectedSlots=new Set(['missing','d']);last.select();assert.equal(last.buttons.delete.disabled,false);assert.equal(last.buttons.insert.disabled,false);assert.equal(last.buttons.merge.disabled,true);
});
test('normal editing deletes only the focused cell and new drafts support multi-delete',async()=>{
 const single=setup();single.d.dragEnabled=false;single.d.selectedSlot='b';await single.remove();assert.deepEqual(single.d.words.map(w=>w.id),['a','c','d']);assert.match(single.prompts[0],/删除这个词格/);
 const fresh=setup();fresh.d.isNew=true;fresh.select();assert.equal(fresh.transfer.disabled,true);assert.equal(fresh.buttons.delete.disabled,false);await fresh.remove();assert.equal(fresh.d.words.length,2);
});
test('cancel leaves content, layers, selection and dirty state untouched',async()=>{
 const h=setup({confirm:async()=>false}),before=JSON.stringify(h.d);assert.equal(await h.remove(),false);delete h.d.deletingSlots;assert.equal(JSON.stringify(h.d),before);assert.equal(h.painted.length,0);
});
test('deleting all cells is supported, and unused blank draft cells need no confirmation',async()=>{
 const all=setup();all.d.selectedSlots=new Set(all.d.words.map(w=>w.id));await all.remove();assert.equal(all.d.words.length,0);assert.equal(all.d.body.words.length,0);assert.deepEqual(all.d.cells.map(c=>c.unit_id),['@sentence']);all.select();assert.equal(all.buttons.delete.disabled,true);
 const blank=setup();blank.d.words.forEach(w=>w.protected=false);blank.d.body.words.forEach(w=>{w.form='';w.gloss='';});blank.d.cells=[];await blank.remove();assert.equal(blank.prompts.length,0);assert.equal(blank.d.words.length,2);
});
test('annotation-only cells still require a single confirmation',async()=>{
 const h=setup();h.d.words.forEach(w=>w.protected=false);h.d.body.words.forEach(w=>{w.form='';w.gloss='';});await h.remove();assert.equal(h.prompts.length,1);assert.equal(h.d.deleteConfirmed,true);
});
test('English multi-delete names the count and single-delete describes current association cleanup',async()=>{
 const h=setup({locale:'en'});await h.remove();assert.match(h.prompts[0],/2 selected word cells/);assert.match(h.prompts[0],/reduplication relations/);
 const one=setup({locale:'en'});one.d.selectedSlots=new Set(['a']);await one.remove();assert.match(one.prompts[0],/removed when saved/);assert.doesNotMatch(one.prompts[0],/retained for review/);
});
test('confirmation tracks stable IDs even if selection and order change while awaiting the response',async()=>{
 let accept;const h=setup({confirm:()=>new Promise(resolve=>accept=resolve)}),pending=h.remove();h.d.words.reverse();h.d.body.words.reverse();h.d.selectedSlots=new Set(['b','d']);accept(true);assert.equal(await pending,true);assert.deepEqual(h.d.words.map(w=>w.id),['d','b']);assert.deepEqual(h.d.body.words.map(w=>w.form),['d','b']);
});
test('closed/replaced drafts, saving or missing selected cells cancel a pending deletion',async()=>{
 for(const change of [h=>h.card.isConnected=false,h=>h.drafts.set(h.card.dataset.exampleKey,{}),h=>h.d.saving=true,h=>{h.d.words.shift();h.d.body.words.shift();}]){
  let accept;const h=setup({confirm:()=>new Promise(resolve=>accept=resolve)}),pending=h.remove();change(h);const before=JSON.stringify(h.d.body);accept(true);assert.equal(await pending,false);assert.equal(JSON.stringify(h.d.body),before);assert.equal(h.painted.length,0);assert.equal(h.d.deleteConfirmed,undefined);
 }
});
test('repeat activation does not queue a second confirmation or delete twice',async()=>{
 let accept;const h=setup({confirm:()=>new Promise(resolve=>accept=resolve)}),pending=h.remove();assert.equal(await h.remove(),false);assert.equal(h.prompts.length,1);accept(true);await pending;assert.equal(h.d.words.length,2);assert.equal(await h.remove(),false);assert.equal(h.painted.length,1);
 const saving=setup();saving.d.saving=true;assert.equal(await saving.remove(),false);assert.equal(saving.prompts.length,0);
});
