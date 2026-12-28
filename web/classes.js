let classRows=[],classEditing=null,classLanguage='',classBusy=false;
const classButton=document.createElement('button');classButton.textContent=(globalThis.CorporiumI18n?.f("f5ec0a5bb33260",()=>[])??'类管理');classButton.id='classes-open';workspaceTabs.append(classButton);
makeDialog('classes-dialog',(globalThis.CorporiumI18n?.f("8f2e7b4f762035",()=>[])??'<h2>类管理</h2><p>各类按语言保存，可拖动行首把手排序。重命名同步更新引用；删除时解除条目绑定，保留条目内容，可撤销。</p><label>语言<select id="class-language"></select></label><label>类别<select id="class-kind"><option value="pos">词类与子类</option><option value="grammar">语法标签分类</option><option value="form">形式类型</option><option value="morph">形态类</option><option value="usage_tag">使用标签类型</option></select></label><div id="class-list"></div><button id="class-new">＋ 新建类</button><form id="class-form"><h3 id="class-title">新建类</h3><label>名称<input id="class-name" required></label><label>父类<select id="class-parent"></select></label><label>备注<textarea id="class-notes" rows="2"></textarea></label><p id="class-error" role="alert"></p><button class="primary" type="submit">保存类</button></form><h3>语法标签定义</h3><p>如 2poss 等标签仍在标签库中统一定义，并在词条及用例的语法特征选择区复用。</p><button id="class-tags-open">打开语法标签库</button>'));
function classEditorRequest(){return $('lexeme-editor').open&&editingLexeme?{editor_target_id:editingLexeme.id,editor_target_revision:editingLexeme.revision}:(window.corporiumNativeClassEditor?.request()||{});}
function acceptClassChange(result){
 window.corporiumNativeClassEditor?.accept(result);
 if(result.editor_target&&editingLexeme?.id===result.editor_target.id&&editingLexeme.revision===result.editor_before_revision)editingLexeme={...editingLexeme,...result.editor_target};
 const removed=new Set((result.deleted_classes||[]).map(c=>c.id));
 for(const row of $('lexeme-form').querySelectorAll('.tag-row'))if(removed.has(row.querySelector('select')?.selectedOptions[0]?.dataset.classId))row.remove();
 for(const row of $('lexeme-form').querySelectorAll('.ws-membership'))if(removed.has(row.querySelector('.ws-class')?.value))row.querySelector('.ws-class').value='';
}
function classOptions(rows,value='',empty=(globalThis.CorporiumI18n?.f("377bf415213fa7",()=>[])??'尚未指定')){return `<option value="">${esc(empty)}</option>`+rows.map(c=>`<option data-class-id="${esc(c.id)}" value="${esc(c.name)}" ${c.name===value?'selected':''}>${esc(c.name)}</option>`).join('')+(value&&!rows.some(c=>c.name===value)?(globalThis.CorporiumI18n?.f("acb4182782e953",()=>[esc(value),esc(value)])??`<option selected value="${esc(value)}">${esc(value)}（原有值）</option>`):'');}
function fillClass(c=null){classEditing=c;$('class-name').value=c?.name||'';$('class-notes').value=c?.notes||'';$('class-parent').innerHTML=(globalThis.CorporiumI18n?.f("d98f2d15c970d2",()=>[classRows.filter(r=>r.kind===$('class-kind').value&&!r.parent_id&&r.id!==c?.id).map(r=>`<option value="${esc(r.id)}">${esc(r.name)}</option>`).join('')])??'<option value="">顶层类</option>'+classRows.filter(r=>r.kind===$('class-kind').value&&!r.parent_id&&r.id!==c?.id).map(r=>`<option value="${esc(r.id)}">${esc(r.name)}</option>`).join(''));$('class-parent').value=c?.parent_id||'';$('class-parent').disabled=!!c;$('class-error').textContent='';globalThis.CorporiumManagement?.clean('classes-dialog');}
async function loadClasses(preserve=false){const draft=preserve===true?{id:classEditing?.id,name:$('class-name').value,notes:$('class-notes').value,parent:$('class-parent').value}:null;classLanguage=$('class-language').value;classRows=await api('classes?language='+encodeURIComponent(classLanguage));const kind=$('class-kind').value,rows=classRows.filter(c=>c.kind===kind);$('class-list').innerHTML=rows.filter(c=>!c.parent_id).map(c=>classRow(c,false)+rows.filter(s=>s.parent_id===c.id).map(s=>classRow(s,true)).join('')).join('')||(globalThis.CorporiumI18n?.f("ec560ac9fd6f29",()=>[])??'<p>尚无此类，可在下方新建。</p>');fillClass(draft?.id?classRows.find(c=>c.id===draft.id):null);if(draft){$('class-name').value=draft.name;$('class-notes').value=draft.notes;$('class-parent').value=draft.parent;}window.CorporiumClassOrder?.mount($('class-list'),rows,(items,parent_id)=>runSettingsEditorAction('classes-dialog',async()=>{const r=await api('class-order',{kind,parent_id,items:items.map(({id,revision})=>({id,revision})),...classEditorRequest(),_language:classLanguage});acceptClassChange(r);await loadClasses(true);await refreshClassConsumers();}));}
function classRow(c,child){const markup=(globalThis.CorporiumI18n?.f("cfb5ea84bbd527",()=>[child?'class-child':'',esc(c.name),esc(c.notes),esc(c.id),esc(c.id)])??`<div class="class-row ${child?'class-child':''}"><strong>${esc(c.name)}</strong><small>${esc(c.notes)}</small><button data-class-edit="${esc(c.id)}">编辑</button><button data-class-delete="${esc(c.id)}">删除</button></div>`);return markup.replace('<div class=',`<div data-class-row="${esc(c.id)}" class=`);}
function startClassEdit(button,row=null){
 fillClass(row);
 settingsEditors.classes.start(button,row);
}
async function openClasses(lid=activeLanguage,kind='pos'){
 settingsEditors.classes.list();
 settingsEditors.semantic.list();
 $('class-language').innerHTML=languageOptions();$('class-language').value=lid==='all'?languageList[0]?.id:lid;$('class-kind').value=kind;await loadClasses();showSettingsEditor('classes-dialog');}
classButton.onclick=safe(()=>openClasses());$('class-language').onchange=$('class-kind').onchange=safe(loadClasses);$('class-new').onclick=e=>startClassEdit(e.currentTarget);
$('class-list').onclick=safe(e=>{
 const b=e.target.closest('button');
 if(!b)return;
 const c=classRows.find(c=>c.id===(b.dataset.classEdit||b.dataset.classDelete));
 if(b.dataset.classEdit)return startClassEdit(b,c);
 return runSettingsEditorAction('classes-dialog',async()=>{
 if(c&&await corporiumConfirm((globalThis.CorporiumI18n?.f("ff2020009c2980",()=>[c.name])??'删除类「'+c.name+'」及其子类，并解除条目绑定？条目内容保留，可撤销。'))){const result=await api('class-delete',{id:c.id,revision:c.revision,...classEditorRequest(),_language:classLanguage});acceptClassChange(result);await loadClasses();await refreshClassConsumers();}
 });
});
$('class-form').onsubmit=e=>{
 e.preventDefault();
 if(e.currentTarget.hidden||classBusy)return;
 return runSettingsEditorAction('classes-dialog',async()=>{
  classBusy=true;
  try{
   const result=await api('class-save',{...classEditorRequest(),id:classEditing?.id,revision:classEditing?.revision,kind:$('class-kind').value,name:$('class-name').value,parent_id:$('class-parent').value,notes:$('class-notes').value,...($('class-kind').value==='morph'?{template:readClassTemplate()}:{}),_language:classLanguage});
   acceptClassChange(result);
   await loadClasses();
   settingsEditors.classes.finish($('class-list').querySelector('[data-class-edit="'+CSS.escape(result.id)+'"]'));
   await refreshClassConsumers();
  }catch(error){$('class-error').textContent=error.message;}
  finally{classBusy=false;}
 });
};
$('class-form').after($('class-error'));
$('class-tags-open').onclick=safe(async()=>{
 const language=classLanguage;
 if(window.CorporiumManagement?.owns('classes-dialog')){
  if(!await window.CorporiumSettingsCenter.closeForWorkspace())return;
 }
 $('classes-dialog').close();
 if(language!==activeLanguage)await switchLanguage(language);
 if(language===activeLanguage)await setWorkspace('grammar');
});
let lexemeClasses=[];
function fillUsageClasses(row,u={}){
 const oldPos=row.querySelector('.usage-pos'),oldSub=row.querySelector('.usage-subclass');const currentName=el=>lexemeClasses.find(c=>c.id===el.selectedOptions?.[0]?.dataset.classId)?.name??(el.selectedOptions?.[0]?.dataset.classId?'':el.value);const pos=u.pos??currentName(oldPos),sub=u.subclass??currentName(oldSub);
 const p=document.createElement('select'),s=document.createElement('select');p.className='usage-pos';s.className='usage-subclass';oldPos.replaceWith(p);oldSub.replaceWith(s);
 const roots=lexemeClasses.filter(c=>c.kind==='pos'&&!c.parent_id);p.innerHTML=classOptions(roots,pos,(globalThis.CorporiumI18n?.f("a5b774c6608450",()=>[])??'词类尚未指定'));
 function children(value=''){const root=roots.find(c=>c.name===p.value);s.innerHTML=classOptions(lexemeClasses.filter(c=>c.kind==='pos'&&c.parent_id===root?.id),value,(globalThis.CorporiumI18n?.f("71d79ec238b1bc",()=>[])??'子类尚未指定'));s.disabled=!p.value;}
 children(sub);p.onchange=()=>{children();lexemeDirty=true;};
}
const classesAddUsage=addUsage;addUsage=function(u={}){classesAddUsage(u);fillUsageClasses($('lexeme-usages').lastElementChild,u);};
$('lexeme-language').addEventListener('change',async()=>{const lid=$('lexeme-language').value;lexemeClasses=await api('classes?language='+encodeURIComponent(lid));if($('lexeme-language').value!==lid)return;for(const row of $('lexeme-usages').children)fillUsageClasses(row);for(const row of $('lexeme-variants').children)fillFormClasses(row);refreshUsageTagOptions();});
const manageUsage=document.createElement('button');manageUsage.type='button';manageUsage.textContent=(globalThis.CorporiumI18n?.f("65447e6724a743",()=>[])??'管理词类与子类');manageUsage.onclick=safe(()=>openClasses($('lexeme-language').value));$('add-usage').after(manageUsage);
const categoryInput=$('grammar-category'),categorySelect=document.createElement('select');categorySelect.id='grammar-category';categoryInput.replaceWith(categorySelect);
async function fillGrammarClasses(value=''){const selectedId=categorySelect.selectedOptions?.[0]?.dataset.classId,lid=$('grammar-language').value,rows=await api('classes?language='+encodeURIComponent(lid));if(lid!==$('grammar-language').value)return;categorySelect.innerHTML=classOptions(rows.filter(c=>c.kind==='grammar'),rows.find(c=>c.id===selectedId)?.name??(selectedId?'':value),(globalThis.CorporiumI18n?.f("ef8ff81e6a3da1",()=>[])??'分类尚未指定'));}
const classesOpenGrammar=openGrammar;openGrammar=async function(t={}){try{const lid=t.language_id||(activeLanguage==='all'?languageList[0].id:activeLanguage),rows=await api('classes?language='+encodeURIComponent(lid));categorySelect.innerHTML=classOptions(rows.filter(c=>c.kind==='grammar'),t.category||'',(globalThis.CorporiumI18n?.f("097d6ab1d2e039",()=>[])??'分类尚未指定'));classesOpenGrammar(t);}catch(e){$('notice').textContent=e.message;}};
$('grammar-language').addEventListener('change',()=>fillGrammarClasses());
const manageGrammar=document.createElement('button');manageGrammar.type='button';manageGrammar.textContent=(globalThis.CorporiumI18n?.f("bf1ec22808ac24",()=>[])??'管理标签分类');manageGrammar.onclick=safe(()=>openClasses($('grammar-language').value,'grammar'));categorySelect.parentElement.after(manageGrammar);
async function refreshClassConsumers(){
 if($('lexeme-editor').open&&$('lexeme-language').value===classLanguage){lexemeClasses=classRows;for(const row of $('lexeme-usages').children)fillUsageClasses(row);for(const row of $('lexeme-variants').children)fillFormClasses(row);}
 if($('grammar-editor').open&&$('grammar-language').value===classLanguage)await fillGrammarClasses(categorySelect.value);
 await window.corporiumNativeClassEditor?.refresh(classLanguage,classRows);
 await refreshUndo();if(workspace==='dictionary'&&!$('lexeme-editor').open&&!window.corporiumNativeClassEditor?.open())await loadDictionary();
}

function fillFormClasses(row){const select=row.querySelector('.morph-kind'),id=select.selectedOptions[0]?.dataset.classId,value=lexemeClasses.find(c=>c.id===id)?.name??(id?'':select.value);select.innerHTML=classOptions(lexemeClasses.filter(c=>c.kind==='form'),value,(globalThis.CorporiumI18n?.f("5a7c5dbdd5bed8",()=>[])??'请选择形式类型'));}
const classAddVariant=addVariant;addVariant=function(v={}){classAddVariant(v);fillFormClasses($('lexeme-variants').lastElementChild);};
const manageForms=document.createElement('button');manageForms.type='button';manageForms.textContent=(globalThis.CorporiumI18n?.f("3c2790a8635fff",()=>[])??'管理形式类型');manageForms.onclick=safe(()=>openClasses($('lexeme-language').value,'form'));$('add-variant').after(manageForms);

function usageTagOptions(value='',catalogue=lexemeClasses){
 const rows=catalogue.filter(c=>c.kind==='usage_tag');
 const name=tagNames[value]||value||(globalThis.CorporiumI18n?.f("2a2a2a0257e4d5",()=>[])??'语域'),chosen=rows.find(c=>c.name===name);
 return rows.map(c=>`<option data-class-id="${esc(c.id)}" value="${esc(c.name)}" ${c.id===chosen?.id?'selected':''}>${esc(c.name)}</option>`).join('')+(value&&!chosen?(globalThis.CorporiumI18n?.f("9c90244c30780b",()=>[esc(value),esc(name)])??`<option selected value="${esc(value)}">${esc(name)}（原有值）</option>`):'');
}
function refreshUsageTagOptions(){for(const select of $('lexeme-editor').querySelectorAll('.tag-row select')){const id=select.selectedOptions[0]?.dataset.classId,value=lexemeClasses.find(c=>c.id===id)?.name??(id?'':select.value);select.innerHTML=usageTagOptions(value);}}
const usageTagRefresh=refreshClassConsumers;refreshClassConsumers=async function(){await usageTagRefresh();if($('lexeme-editor').open&&$('lexeme-language').value===classLanguage)refreshUsageTagOptions();};
const manageTagTypes=document.createElement('button');manageTagTypes.type='button';manageTagTypes.textContent=(globalThis.CorporiumI18n?.f("c66bc7bd878eb0",()=>[])??'管理使用标签类型');manageTagTypes.onclick=safe(()=>openClasses($('lexeme-language').value,'usage_tag'));$('lexeme-tags').after(manageTagTypes);
