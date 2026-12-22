const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
function setup(){
 const handlers=[],editor={open:false};
 const c={Event,window:{dispatchEvent(e){handlers.forEach(fn=>fn(e));return !e.defaultPrevented;}},document:{getElementById:()=>editor},entryEditorDirty:()=>true};
 vm.createContext(c);const source=fs.readFileSync('web/app.js','utf8');
 vm.runInContext(source.slice(source.indexOf('function corporiumHasPendingEdits'),source.indexOf('// Existing action-error outlets')),c);
 return {c,handlers,editor,pending:()=>c.corporiumHasPendingEdits()};
}
test('open viewers and pristine editors do not cause an application exit warning',()=>{
 const h=setup();assert.equal(h.pending(),false);
 h.editor.open=true;h.c.entryEditorDirty=()=>false;assert.equal(h.pending(),false);
 h.c.window.corporiumGlobalSettingsDirty=()=>false;assert.equal(h.pending(),false);
});
test('unload guards, legacy sentence drafts and global settings each protect their actual changes',()=>{
 const h=setup();let dirty=true;h.handlers.push(e=>{if(dirty)e.preventDefault();});
 assert.equal(h.pending(),true);dirty=false;assert.equal(h.pending(),false);
 h.editor.open=true;assert.equal(h.pending(),true);h.editor.open=false;
 h.c.window.corporiumGlobalSettingsDirty=()=>true;assert.equal(h.pending(),true);
 h.c.window.corporiumGlobalSettingsDirty=()=>false;assert.equal(h.pending(),false);
});
test('native close uses the shared decision and the projectless fallback consults unload guards',()=>{
 const source=fs.readFileSync('corporium/desktop.py','utf8'),query=source.match(/dirty=busy or window.evaluate_js\("([^"\n]+)"\)/)[1],h=setup();
 assert.equal(vm.runInContext(query,h.c),false);h.editor.open=true;assert.equal(vm.runInContext(query,h.c),true);
 h.c.corporiumHasPendingEdits=undefined;assert.equal(vm.runInContext(query,h.c),false);
 h.handlers.push(e=>e.preventDefault());assert.equal(vm.runInContext(query,h.c),true);
});
