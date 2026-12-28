/* Semantic classes and collation belong to the selected language. */
(()=>{
 let owner=null,config={classes:[],orders:[]},category='',order='',pageItems=[],selected=new Map(),managerLanguage=null,managerConfig=null,editingClass=null,editingOrder=null;
 const panel=document.createElement('section');panel.className='dictionary-organization';
 panel.innerHTML=(globalThis.CorporiumI18n?.f("6dc4a3b63534ee",()=>[])??'<details id="dictionary-batch-class"><summary>批量语义归类 <span id="semantic-selection-count"></span></summary><button id="semantic-select-page">选择本页</button><button id="semantic-clear-selection">清空选择</button><button id="semantic-assign">归类所选词条</button></details>');
 document.querySelector('.dictionary-list-panel').prepend(panel);
 const pageBar=document.createElement('div');pageBar.id='dictionary-page-bar';pageBar.innerHTML=(globalThis.CorporiumI18n?.f("99572c8dccff3c",()=>[])??'<label class="dictionary-page-pick" title="选择或取消选择本页全部词条"><input id="dictionary-select-page" type="checkbox" aria-label="选择本页全部词条"></label>');$('dictionary-top-pagination').before(pageBar);pageBar.append($('dictionary-top-pagination'));
 $('dictionary-select-page').onchange=()=>{const yes=$('dictionary-select-page').checked;for(const r of pageItems){if(yes)selected.set(r.id,{id:r.id,revision:r.revision,headword:r.headword});else selected.delete(r.id);}renderSelection();};

 const sortButton=document.createElement('button');sortButton.id='dictionary-sort-open';sortButton.type='button';sortButton.classList.add('ui-icon-button');sortButton.innerHTML=uiIcon('settings');sortButton.title=(globalThis.CorporiumI18n?.f("a561ccc0e8296d",()=>[])??'词条排序设置');sortButton.setAttribute('aria-label',(globalThis.CorporiumI18n?.f("3c0eecbd59a9e0",()=>[])??'词条排序设置'));document.querySelector('.dictionary-list-controls label').prepend(sortButton);
 makeDialog('dictionary-order-manager',(globalThis.CorporiumI18n?.f("618fb2687a427a",()=>[])??'<h2>词条排序设置</h2><label>当前词条排序<select id="dictionary-order" aria-label="词条排序方案"><option value="">默认拉丁字母顺序</option></select></label><button id="dictionary-order-reset">恢复默认排序</button><hr><div id="dictionary-order-editor"></div>'));
 function paths(rows){const map=new Map(rows.map(r=>[r.id,r]));return rows.map(r=>{let p=r,parts=[],seen=new Set();while(p&&!seen.has(p.id)){seen.add(p.id);parts.unshift(p.name);p=map.get(p.parent_id);}return {...r,path:parts.join(' / '),depth:parts.length-1};});}
 function ordered(rows){const out=[],children=new Map();for(const r of rows){const p=r.parent_id||'';if(!children.has(p))children.set(p,[]);children.get(p).push(r);}const todo=[...(children.get('')||[])].reverse();while(todo.length){const r=todo.pop();out.push(r);todo.push(...(children.get(r.id)||[]).slice().reverse());}return paths(out);}
 function options(rows,value='',empty=(globalThis.CorporiumI18n?.f("8e4f27a2397d53",()=>[])??'全部词条')){return `<option value="">${empty}</option>`+ordered(rows).map(r=>`<option value="${esc(r.id)}" ${r.id===value?'selected':''}>${esc(r.path)}</option>`).join('');}
 function checkboxes(rows,ids=[]){return ordered(rows).map(r=>`<label><input type="checkbox" value="${esc(r.id)}" ${ids.includes(r.id)?'checked':''}><span class="ui-label">${esc(r.path)}</span></label>`).join('')||`<small>${globalThis.CorporiumI18n?.ui('尚无语义分类，可在「管理 → 语言 → 词典与标注 → 类管理」中新建。','No semantic classes yet. Create one under Manage → Languages → Dictionary and annotation → Class management.')??'尚无语义分类，可在「管理 → 语言 → 词典与标注 → 类管理」中新建。'}</small>`;}
 function chosen(el){return [...el.querySelectorAll('input:checked')].map(i=>i.value);}
 function renderOrderChoices(orders,value){
  $('dictionary-order').innerHTML=(globalThis.CorporiumI18n?.f("df9e19aec05f95",()=>[orders.map(r=>`<option value="${esc(r.id)}">${esc(r.name)}</option>`).join('')])??'<option value="">默认拉丁字母顺序</option><option value="@added-asc">添加时间：旧到新</option><option value="@added-desc">添加时间：新到旧</option><option value="@classes">按分类层级排列</option>'+orders.map(r=>`<option value="${esc(r.id)}">${esc(r.name)}</option>`).join(''));$('dictionary-order').value=value;
 }
 function render(){
  if(!window.CorporiumManagement?.owns('dictionary-order-manager'))renderOrderChoices(config.orders,order);
  for(const id of ['semantic-assign'])$(id).disabled=activeLanguage==='all';
 }
 async function loadConfig(){const lid=activeLanguage,data=await api('dictionary-organization');if(lid!==activeLanguage)return false;if(owner!==lid){owner=lid;category='';order='';try{order=localStorage.getItem(projectStorageKey('dictionary-order:'+lid))||'';}catch{}selected.clear();}config=data;if(category&&category!=='@unclassified'&&!config.classes.some(r=>r.id===category))category='';if(!['','@added-asc','@added-desc','@classes'].includes(order)&&!config.orders.some(r=>r.id===order))order='';if(lid==='all'&&order==='@classes')order='';render();return true;}
 window.dictionaryOrganizationParams=()=>owner===activeLanguage?{semantic_class:category,sort_order:order}:{};
 window.corporiumClearDictionaryCategory=()=>{category='';};
 function rememberOrder(value,lid=activeLanguage){try{localStorage.setItem(projectStorageKey('dictionary-order:'+lid),value);}catch{}if(owner===lid&&activeLanguage===lid){order=value;dictionaryPage=1;}}
 window.dictionaryOrganizationResult=result=>{pageItems=result.items;};
 window.dictionaryUpdateRowRevision=(id,before,after,headword)=>{
  for(const item of [pageItems.find(row=>row.id===id),selected.get(id)]){
   if(item&&item.revision===before){item.revision=after;if(headword!==undefined)item.headword=headword;}
  }
 };
 window.dictionaryBatchSelection={items:()=>[...selected.values()],selectPage:()=>{$('semantic-select-page').click();},clear:()=>{selected.clear();renderSelection();},remove:id=>{selected.delete(id);renderSelection();}};
 function renderSelection(){for(const box of $('dictionary-list').querySelectorAll('[data-semantic-pick]'))box.checked=selected.has(box.dataset.semanticPick);$('semantic-selection-count').textContent=selected.size?'（'+selected.size+'）':'';const box=$('dictionary-select-page'),count=pageItems.filter(r=>selected.has(r.id)).length;box.checked=!!pageItems.length&&count===pageItems.length;box.indeterminate=count>0&&count<pageItems.length;box.setAttribute('aria-checked',box.indeterminate?'mixed':String(box.checked));box.disabled=!pageItems.length;}
 window.dictionarySelectableRow=(x,markup)=>(globalThis.CorporiumI18n?.f("2a3711322ca4de",()=>[esc(x.id),esc(x.headword),selected.has(x.id)?'checked':'',markup])??'<div class="semantic-select-row"><input type="checkbox" data-semantic-pick="'+esc(x.id)+'" aria-label="选择词条 '+esc(x.headword)+'" '+(selected.has(x.id)?'checked':'')+'>'+markup+'</div>');
 window.dictionaryListSelectionChanged=renderSelection;
 $('dictionary-list').addEventListener('change',e=>{const box=e.target.closest('[data-semantic-pick]');if(!box)return;const item=pageItems.find(x=>x.id===box.dataset.semanticPick);if(box.checked&&item)selected.set(item.id,{id:item.id,revision:item.revision,headword:item.headword});else selected.delete(box.dataset.semanticPick);renderSelection();});
 window.corporiumDictionaryOrgReady=()=>owner===activeLanguage;
 let listGeneration=0;const previousLoad=loadDictionary;loadDictionary=async function(...args){const generation=++listGeneration;const preloaded=args[1];if(!(preloaded?.listResult&&owner===activeLanguage)){if(!await loadConfig()||generation!==listGeneration)return;}await previousLoad(...args);if(generation!==listGeneration)return;renderSelection();};
 async function useOrder(value){
  const lid=window.CorporiumManagement?.owns('dictionary-order-manager')?managerLanguage:activeLanguage;
  rememberOrder(value,lid);
  if(lid===activeLanguage)await loadDictionary();
  if(window.CorporiumManagement?.owns('dictionary-order-manager'))renderOrderChoices(managerConfig.orders,value);
 }
 $('dictionary-order').onchange=dictSafe(()=>runSettingsEditorAction('dictionary-order-manager',()=>useOrder($('dictionary-order').value)));
 $('dictionary-order-reset').onclick=dictSafe(()=>runSettingsEditorAction('dictionary-order-manager',()=>useOrder('')));
 $('semantic-select-page').onclick=()=>{for(const r of pageItems)selected.set(r.id,{id:r.id,revision:r.revision,headword:r.headword});renderSelection();};
 $('semantic-clear-selection').onclick=()=>{selected.clear();renderSelection();};
 window.CorporiumViewFlows.lexeme.on('after','semantic-classes',async({args})=>{const id=args[0],x=displayedLexeme,request=exampleRequest;if(dictionarySelection!==id||x?.id!==id||!x.body.semantic_classes?.length)return;const data=await api('dictionary-organization?lexical_language='+encodeURIComponent(x.language_id));if(dictionarySelection!==id||request!==exampleRequest)return;const names=paths(data.classes).filter(r=>x.body.semantic_classes?.includes(r.id)).map(r=>r.path);$('dictionary-detail').querySelector('.semantic-memberships')?.remove();if(!names.length)return;const p=document.createElement('p');p.className='semantic-memberships';p.textContent=(globalThis.CorporiumI18n?.f("f1f990258c95c2",()=>[names.join('；')||(globalThis.CorporiumI18n?.f("0a2c1283cdaa89",()=>[])??'未分类')])??'语义分类：'+(names.join('；')||'未分类'));$('dictionary-detail').querySelector('.lexeme-heading')?.after(p);},40);
 const field=document.createElement('fieldset');field.id='lexeme-semantic-field';field.innerHTML=(globalThis.CorporiumI18n?.f("34fcc1b31c113e",()=>[])??'<legend>语义分类（可多选）</legend><div id="lexeme-semantic-choices" class="semantic-choices"></div>');$('lexeme-notes').closest('label').before(field);
 async function fillEditor(ids=[],classes=null){const lid=$('lexeme-language').value;if(classes===null)classes=(await api('dictionary-organization?lexical_language='+encodeURIComponent(lid))).classes;if(lid!==$('lexeme-language').value)return;$('lexeme-semantic-choices').innerHTML=classes.length?checkboxes(classes,ids):'<p class="ui-help">'+(globalThis.CorporiumI18n?.ui('尚无语义分类。','No semantic classes yet.')??'尚无语义分类。')+'</p>';}
 const oldEditor=openLexemeEditor;openLexemeEditor=async function(x=null,...args){await oldEditor(x,...args);if(!$('lexeme-editor').open||editingLexeme!==x)return;const classes=morphEditorData.language_id===$('lexeme-language').value?morphEditorData.semantic_classes:null;await fillEditor(x?.body?.semantic_classes||[],classes);};
 $('lexeme-language').addEventListener('change',dictSafe(()=>fillEditor()));
 const oldRead=readMorphEntry;readMorphEntry=function(){return {...oldRead(),semantic_classes:chosen($('lexeme-semantic-choices'))};};
 $('dictionary-batch-class').hidden=true;
 makeDialog('semantic-assignment',(globalThis.CorporiumI18n?.f("d1da046b937128",()=>[])??'<h2>批量语义归类</h2><label>操作<select id="semantic-assignment-mode"><option value="add">添加分类</option><option value="remove">移除分类</option><option value="replace">替换全部分类</option></select></label><div id="semantic-assignment-choices" class="semantic-choices"></div><p>替换时未选任何类，将设为未分类。可撤销。</p><button id="semantic-assignment-save">应用到所选词条</button><p id="semantic-assignment-error" role="alert"></p>'));
 $('semantic-assign').onclick=dictSafe(async()=>{if(!selected.size)throw Error((globalThis.CorporiumI18n?.f("1b7f5df703556c",()=>[])??'请先勾选词条'));await loadConfig();$('semantic-assignment-choices').innerHTML=checkboxes(config.classes);$('semantic-assignment-error').textContent='';$('semantic-assignment').showModal();});
 $('semantic-assignment-save').onclick=async()=>{const b=$('semantic-assignment-save');b.disabled=true;try{await api('dict-org-assign',{items:[...selected.values()],classes:chosen($('semantic-assignment-choices')),mode:$('semantic-assignment-mode').value,_language:owner});selected.clear();$('semantic-assignment').close();await loadDictionary();await refreshUndo();}catch(e){$('semantic-assignment-error').textContent=e.message;}finally{b.disabled=false;}};
 makeDialog('semantic-manager',(globalThis.CorporiumI18n?.f("7497b64d7b90fd",()=>[])??'<h2>管理语义分类</h2><p>选择父类可调整层级；拖动行首把手调整同级顺序。</p><label>已有分类<select id="semantic-existing"></select></label><button id="semantic-new">＋ 新建分类</button><form id="semantic-form"><label>名称<input id="semantic-name" required></label><label>父类<select id="semantic-parent"></select></label><label>同级顺序<input id="semantic-position" type="number" step="1" value="0" required></label><button type="submit">保存分类</button></form><label>删除时如何处理子类<select id="semantic-delete-mode"><option value="promote">子类提升到上一层</option><option value="subtree">同时删除全部子类</option></select></label><button id="semantic-delete" class="danger">删除当前分类</button><p id="semantic-error" role="alert"></p>'));
 $('dictionary-order-editor').innerHTML=(globalThis.CorporiumI18n?.f("a12dd6bdc917e4",()=>[])??'<h3>管理排序方案</h3><label>已有方案<select id="order-existing"></select></label><button id="order-new">＋ 新建方案</button><form id="order-form"><label>名称<input id="order-name" required></label><label>字母顺序<textarea id="order-alphabet" rows="7" spellcheck="false" placeholder="b g a&#10;或 a b c ch d"></textarea></label><small>以空格或换行分隔。附标组合（如 p p̄ b ḇ）及 ch 等多字符单位按完整单位、最长优先匹配。未列字符排在已列字符之后；共同前缀中短词在前。保存后立即用于当前词条列表。</small><label><input id="order-case" type="checkbox"> 区分大小写</label><button type="submit">保存并使用</button><button type="button" id="order-preview">预览实际词条顺序</button></form><div class="dictionary-org-actions"><button id="order-copy">复制当前方案</button><button id="order-delete" class="danger">删除当前方案</button></div><p id="order-error" role="alert"></p><p id="order-preview-info"></p><ol id="order-preview-list"></ol>');
 const semanticContent=document.createElement('section');semanticContent.id='semantic-class-editor';
 const semanticDialog=$('semantic-manager');for(const child of [...semanticDialog.children])if(!child.matches('form[method="dialog"],h2'))semanticContent.append(child);semanticDialog.remove();
 const normalClassContent=document.createElement('section');normalClassContent.id='standard-class-editor';const kindLabel=$('class-kind').closest('label');for(const child of [...$('classes-dialog').children])if(child.compareDocumentPosition(kindLabel)&Node.DOCUMENT_POSITION_PRECEDING)normalClassContent.append(child);
 $('classes-dialog').append(normalClassContent,semanticContent);semanticContent.hidden=true;$('class-kind').insertAdjacentHTML('beforeend',(globalThis.CorporiumI18n?.f("74c895fd8c0737",()=>[])??'<option value="semantic">语义类</option>'));
 $('classes-dialog').querySelector('p').textContent=(globalThis.CorporiumI18n?.f("44323db1ba8c8d",()=>[])??'各类按语言保存，可拖动行首把手排序。重命名同步更新引用；删除时解除条目绑定，保留条目内容，可撤销。');
 const oldLoadClasses=loadClasses;loadClasses=async function(...args){const semantic=$('class-kind').value==='semantic';normalClassContent.hidden=semantic;semanticContent.hidden=!semantic;if(!semantic)return oldLoadClasses(...args);classLanguage=$('class-language').value;managerLanguage=classLanguage;await managerRefresh();editClass();};
 $('class-language').onchange=$('class-kind').onchange=safe(loadClasses);
 async function managerRefresh(){managerConfig=await api('dictionary-organization?lexical_language='+encodeURIComponent(managerLanguage));renderSemanticOrder();if(editingClass){editingClass=managerConfig.classes.find(c=>c.id===editingClass.id)||null;if(editingClass)$('semantic-position').value=editingClass.position;}$('semantic-existing').innerHTML=options(managerConfig.classes,'',(globalThis.CorporiumI18n?.f("a98e2c8a3325c3",()=>[])??'新建分类'));$('order-existing').innerHTML=(globalThis.CorporiumI18n?.f("1403b00221702a",()=>[managerConfig.orders.map(r=>`<option value="${esc(r.id)}">${esc(r.name)}</option>`).join('')])??'<option value="">新建方案</option>'+managerConfig.orders.map(r=>`<option value="${esc(r.id)}">${esc(r.name)}</option>`).join(''));}
 function renderSemanticOrder(){let host=$('semantic-class-list');if(!host){host=document.createElement('div');host.id='semantic-class-list';$('semantic-existing').closest('label').before(host);$('semantic-existing').closest('label').hidden=true;$('semantic-position').closest('label').hidden=true;}const rows=ordered(managerConfig.classes);host.innerHTML=rows.map(c=>`<div class="class-row ${c.parent_id?'class-child':''}" data-class-row="${esc(c.id)}"><button type="button" data-semantic-edit="${esc(c.id)}">${esc(c.name)}</button></div>`).join('');host.querySelectorAll('[data-semantic-edit]').forEach(b=>b.onclick=()=>startSemanticEdit(b,b.dataset.semanticEdit));window.CorporiumClassOrder?.mount(host,rows,(items,parent_id)=>runSettingsEditorAction('classes-dialog',async()=>{const r=await api('dict-org-class-order',{parent_id,items:items.map(({id,revision})=>({id,revision})),...classEditorRequest(),_language:managerLanguage});acceptClassChange(r);await changed();}));}
 function editClass(id=''){editingClass=managerConfig.classes.find(r=>r.id===id);$('semantic-existing').value=id;$('semantic-name').value=editingClass?.name||'';$('semantic-parent').innerHTML=options(managerConfig.classes.filter(r=>r.id!==id),editingClass?.parent_id||'',(globalThis.CorporiumI18n?.f("e347fa2f67e0f1",()=>[])??'顶级分类'));$('semantic-position').value=editingClass?.position??managerConfig.classes.length;$('semantic-delete').disabled=!editingClass;$('semantic-error').textContent='';window.CorporiumManagement?.clean('classes-dialog');}
 function editOrder(id=''){editingOrder=managerConfig.orders.find(r=>r.id===id);$('order-existing').value=id;$('order-name').value=editingOrder?.name||'';$('order-alphabet').value=editingOrder?.alphabet||'';$('order-case').checked=!!editingOrder?.case_sensitive;for(const k of ['order-copy','order-delete'])$(k).disabled=!editingOrder;$('order-error').textContent='';$('order-preview-list').replaceChildren();$('order-preview-info').textContent='';window.CorporiumManagement?.clean('dictionary-order-manager');}
 function savedOrder(lid){
  try{return localStorage.getItem(projectStorageKey('dictionary-order:'+lid))||'';}
  catch{return '';}
 }
 async function openOrder(lid=activeLanguage){
  if(lid==='all')throw Error(globalThis.CorporiumI18n?.f("7dbb59c5c19027",()=>[])??'请先选择一种语言');
  managerLanguage=lid;
  await managerRefresh();
  const value=savedOrder(lid);
  renderOrderChoices(managerConfig.orders,value);
  editOrder(managerConfig.orders.some(row=>row.id===value)?value:'');
  showSettingsEditor('dictionary-order-manager');
 }
 window.CorporiumDictionaryOrganization={openOrder};
 $('dictionary-sort-open').onclick=dictSafe(async()=>{await loadConfig();await openOrder();});
 function startSemanticEdit(button,id=''){
  editClass(id);
  settingsEditors.semantic.start(button,editingClass);
 }
 $('semantic-existing').onchange=()=>startSemanticEdit($('semantic-new'),$('semantic-existing').value);
 $('semantic-new').onclick=e=>startSemanticEdit(e.currentTarget);
 $('order-existing').onchange=()=>editOrder($('order-existing').value);$('order-new').onclick=()=>editOrder();
 function managerSafe(kind,fn){
  return event=>{
   event?.preventDefault();
   return runSettingsEditorAction(kind==='class'?'classes-dialog':'dictionary-order-manager',async()=>{
    const root=$(kind==='class'?'semantic-class-editor':'dictionary-order-manager');
    if(root.dataset.busy)return;
    root.dataset.busy='true';
    try{await fn();}
    catch(error){$(kind==='class'?'semantic-error':'order-error').textContent=error.message;}
    finally{delete root.dataset.busy;}
   });
  };
 }
 async function changed(){if(managerLanguage===activeLanguage)selected.clear();await managerRefresh();if(window.CorporiumManagement?.owns('dictionary-order-manager'))renderOrderChoices(managerConfig.orders,savedOrder(managerLanguage));if($('lexeme-editor').open){if($('lexeme-language').value===managerLanguage)await fillEditor(chosen($('lexeme-semantic-choices')).filter(id=>managerConfig.classes.some(c=>c.id===id)));}else if(managerLanguage===activeLanguage&&!window.corporiumNativeClassEditor?.open())await loadDictionary();await refreshUndo();}
 $('semantic-form').onsubmit=managerSafe('class',async()=>{
  if($('semantic-form').hidden)return;
  const r=await api('dict-org-class-save',{...classEditorRequest(),id:editingClass?.id,revision:editingClass?.revision,name:$('semantic-name').value,parent_id:$('semantic-parent').value,position:Number($('semantic-position').value),_language:managerLanguage});acceptClassChange(r);await changed();
  settingsEditors.semantic.finish($('semantic-class-list').querySelector('[data-semantic-edit="'+CSS.escape(r.id)+'"]'));
  corporiumStatus((globalThis.CorporiumI18n?.f("91c1e2c4102892",()=>[])??'语义分类已保存'));});
 $('semantic-delete').onclick=managerSafe('class',async()=>{if(!editingClass||!await corporiumConfirm((globalThis.CorporiumI18n?.f("d4b115dbedd641",()=>[editingClass.name])??'删除语义分类「'+editingClass.name+'」？词条保留，可撤销。')))return;const result=await api('dict-org-class-delete',{...classEditorRequest(),id:editingClass.id,revision:editingClass.revision,children:$('semantic-delete-mode').value,_language:managerLanguage});acceptClassChange(result);await changed();editClass();settingsEditors.semantic.finish($('semantic-new'));});
 $('order-form').onsubmit=managerSafe('order',async()=>{const lid=managerLanguage,r=await api('dict-org-order-save',{id:editingOrder?.id,revision:editingOrder?.revision,name:$('order-name').value,alphabet:$('order-alphabet').value,case_sensitive:$('order-case').checked,_language:lid});rememberOrder(r.id,lid);await changed();editOrder(r.id);corporiumStatus((globalThis.CorporiumI18n?.f("d2d80206e974dd",()=>[])??'排序方案已保存并使用'));});
 $('order-preview').onclick=managerSafe('order',async()=>{const data=await api('dict-org-preview',{alphabet:$('order-alphabet').value,case_sensitive:$('order-case').checked,_language:managerLanguage});$('order-preview-list').innerHTML=data.items.map(r=>`<li>${rich(r.headword)}</li>`).join('');$('order-preview-info').textContent=(globalThis.CorporiumI18n?.f("5db111e76ea5b9",()=>[data.total])??'共 '+data.total+' 个词条，展示前 50 个');});
 $('order-copy').onclick=managerSafe('order',async()=>{if(!editingOrder)return;const name=await corporiumPrompt((globalThis.CorporiumI18n?.f("4460a7baaa91e2",()=>[])??'新方案名称'),(globalThis.CorporiumI18n?.f("74f467f05b1805",()=>[editingOrder.name])??editingOrder.name+'（副本）'));if(!name)return;const r=await api('dict-org-order-copy',{id:editingOrder.id,revision:editingOrder.revision,name,_language:managerLanguage});await changed();editOrder(r.id);});
 $('order-delete').onclick=managerSafe('order',async()=>{if(!editingOrder||!await corporiumConfirm((globalThis.CorporiumI18n?.f("c6a9fd55c8ab42",()=>[editingOrder.name])??'删除排序方案「'+editingOrder.name+'」？可撤销。')))return;await api('dict-org-order-delete',{id:editingOrder.id,revision:editingOrder.revision,_language:managerLanguage});await changed();editOrder();});
})();
