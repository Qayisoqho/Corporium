let layerRequest=0;
let libraryPage=1,libraryRequest=0,layerLanguage='ordos',editingLayer=null,annotationDraft=null,annotationDirty=false;
const libraryPanel=document.createElement('section');libraryPanel.hidden=true;libraryPanel.id='example-library';main.append(libraryPanel);
libraryPanel.innerHTML=(globalThis.CorporiumI18n?.f("c0587c9bf33af9",()=>[])??'<h1>独立例句库</h1><button id="library-survey-back">返回语法调查</button><p>统一检索文本句子与独立例句。</p><div class="search-row"><input id="library-query" aria-label="例句检索内容" placeholder="输入音标、语素、标注、翻译或附加层内容"><button id="library-search">检索</button><button id="library-add">添加独立例句</button></div><div class="filters"><label>来源 <select id="library-source"><option value="all">全部来源</option><option value="corpus">文本句子</option><option value="independent">独立例句</option></select></label><label>层次 <select id="library-field"><option value="all">全部可检索层</option><option value="ipa">IPA</option><option value="form">词形</option><option value="morpheme">语素</option><option value="gloss">gloss</option><option value="translation">翻译</option><option value="layers">附加标注层</option></select></label><label>匹配 <select id="library-mode"><option value="contains">包含</option><option value="exact">完全匹配</option><option value="prefix">开头匹配</option><option value="suffix">结尾匹配</option></select></label><label><input id="library-case" type="checkbox">区分大小写</label></div><p id="library-count" role="status"></p><nav id="library-top"></nav><div id="library-results"></div><nav id="library-bottom"></nav>');
const libraryButton=document.createElement('button');libraryButton.id='workspace-library';libraryButton.textContent=(globalThis.CorporiumI18n?.f("2329d221c4e11f",()=>[])??'例句库');workspaceTabs.append(libraryButton);
const layersButton=document.createElement('button');layersButton.textContent=(globalThis.CorporiumI18n?.f("3c6dcc6e28d956",()=>[])??'标注层管理');layersButton.id='layers-open';workspaceTabs.append(layersButton);
const librarySetWorkspace=setWorkspace;setWorkspace=async function(name){await librarySetWorkspace(name);libraryPanel.hidden=name!=='library';libraryButton.setAttribute('aria-pressed',String(name==='library'));if(name==='library'&&!window.CorporiumViews?.current('library'))await loadLibrary();};
libraryButton.onclick=safe(()=>setWorkspace('library'));
async function loadLibrary(...args){
  if(globalThis.CorporiumExampleGroups?.loadLibrary)return globalThis.CorporiumExampleGroups.loadLibrary(...args);
  const seq=++libraryRequest;const data=await api('example-library?'+new URLSearchParams({q:$('library-query').value,source:'independent',field:$('library-field').value,mode:$('library-mode').value,case:$('library-case').checked,grammaticality:$('library-grammaticality')?.value||'',page:libraryPage,...(window.CorporiumCodes?.params('library')||{})}));if(seq!==libraryRequest)return;libraryPage=data.page;
  $('library-count').textContent=(globalThis.CorporiumI18n?.f("f481f5673a5a39",()=>[data.total])??data.total+' 条例句 · 每页 20 条');if($('library-code-summary'))$('library-code-summary').textContent=window.CorporiumCodes?.stats(data.code_summary)||'';for(const id of ['library-top','library-bottom'])topPagination($(id),data.page,data.pages,async p=>{libraryPage=p;await loadLibrary();});
  if(await renderSentencePage($('library-results'),data,()=>data.items.map((e,i)=>(globalThis.CorporiumI18n?.f("cb21047382dbd1",()=>[e.kind==='corpus'?(globalThis.CorporiumI18n?.f("938d9d0b35a9f6",()=>[])??'文本句子'):(globalThis.CorporiumI18n?.f("9b58a7f2026be0",()=>[])??'独立例句'),esc(languageList.find(l=>l.id===e.language_id)?.name||''),esc(e.title),e.position?(globalThis.CorporiumI18n?.f("71d27ae53eb328",()=>[e.position])??' · 第 '+e.position+' 句'):'',i,i,e.kind==='independent'?(globalThis.CorporiumI18n?.f("f5032d45600489",()=>[esc(e.id),i,i])??`<button data-library-edit="${i}">编辑信息</button><button data-library-delete="${i}">删除</button>`):'',renderEditableExample({...e.body,language_id:e.language_id},e.kind,e.id)])??`<article class="entry"><div class="entry-head"><span>${e.kind==='corpus'?'文本句子':'独立例句'} · ${esc(languageList.find(l=>l.id===e.language_id)?.name||'')} · ${esc(e.title)}${e.position?' · 第 '+e.position+' 句':''}</span><div><button data-library-open="${i}">查看来源</button><button data-library-layers="${i}">附加标注</button>${e.kind==='independent'?`<button data-library-edit="${i}">编辑信息</button><button data-library-delete="${i}">删除</button>`:''}</div></div>${renderEditableExample({...e.body,language_id:e.language_id},e.kind,e.id)}</article>`)).join('')||(globalThis.CorporiumI18n?.f("3afe7e8ace874b",()=>[])??'<p class="empty">没有符合条件的例句。</p>'),'',()=>seq===libraryRequest)===false)return;
  $('library-results').querySelectorAll('[data-library-open]').forEach(b=>b.onclick=safe(async()=>{const e=data.items[+b.dataset.libraryOpen];if(e.kind==='corpus'){await switchLanguage(e.owner_language);await setWorkspace('corpus');clearFilters();window.CorporiumDialogue?.showOriginal(e.text_id);await selectText(e.text_id);page=Math.ceil(e.position/pageSize());await search();$('entry-'+e.id)?.scrollIntoView({block:'center'});}else{await openStandalone({language_id:e.language_id},await api('independent-example?id='+e.id));}}));
  $('library-results').querySelectorAll('[data-library-layers]').forEach(b=>b.onclick=safe(()=>openAnnotation(data.items[+b.dataset.libraryLayers].kind,data.items[+b.dataset.libraryLayers].id)));
  $('library-results').querySelectorAll('[data-library-edit]').forEach(b=>b.onclick=safe(async()=>{const e=data.items[+b.dataset.libraryEdit];await openStandalone({language_id:e.language_id},await api('independent-example?id='+e.id));}));
  $('library-results').querySelectorAll('[data-library-delete]').forEach(b=>b.onclick=safe(async()=>{const e=data.items[+b.dataset.libraryDelete],record=await api('independent-example?id='+e.id);if(!record)throw Error((globalThis.CorporiumI18n?.f("465fb769c61582",()=>[])??'例句已不存在'));if(!await corporiumConfirm((globalThis.CorporiumI18n?.f("920fbc1cfc7e9e",()=>[])??'删除这条独立例句？词条引用会移除，调查引用将显示原句缺失；可撤销恢复。')))return;await api('example-delete',{id:e.id,revision:record.revision,confirmed:true,_language:e.language_id});await loadLibrary();}));
}
$('library-search').onclick=safe(async()=>{libraryPage=1;await loadLibrary();});$('library-query').onkeydown=e=>{if(e.key==='Enter')$('library-search').click();};for(const id of ['library-source','library-field','library-mode','library-case'])$(id).onchange=$('library-search').onclick;
const librarySwitch=switchLanguage;switchLanguage=async function(lid){await librarySwitch(lid);if(workspace==='library'){libraryPage=1;await loadLibrary();}};
const libraryRefresh=refreshUndo;refreshUndo=async function(){await libraryRefresh();if(workspace==='library')await loadLibrary();};
makeDialog('library-new-dialog',(globalThis.CorporiumI18n?.f("8a6448ff42749c",()=>[])??'<h2>添加独立例句</h2><p>先选择例句说明的词条。也可到词典新建词条后添加例句。</p><input id="library-lexeme-query" aria-label="查找词条"><button id="library-lexeme-search">查找</button><select id="library-lexeme-choice" aria-label="关联词条"></select><button id="library-new-confirm">继续</button><p id="library-new-error"></p>'));
async function findLibraryLexemes(){const result=await api('lexemes?targets=all&q='+encodeURIComponent($('library-lexeme-query').value));$('library-lexeme-choice').innerHTML=result.items.map(x=>`<option value="${esc(x.id)}">${esc(lexemePlainLabel(x)+' · '+x.language_name)}</option>`).join('');$('library-new-confirm').disabled=!result.items.length;}
$('library-add').onclick=safe(async()=>{if(activeLanguage==='all')throw Error((globalThis.CorporiumI18n?.f("11f3800096c1a7",()=>[])??'请先选择一种语言'));await openStandalone({language_id:activeLanguage});});$('library-lexeme-search').onclick=safe(findLibraryLexemes);$('library-new-confirm').onclick=safe(async()=>{const x=await api('lexeme?id='+$('library-lexeme-choice').value);$('library-new-dialog').close();await openStandalone(x);});

makeDialog('layers-dialog',(globalThis.CorporiumI18n?.f("47539c8c696f56",()=>[])??'<h2>附加行与标注层</h2><p>语素—gloss 核心层保持原样。可添加词级标注，也可在 IPA 或自由翻译下面添加整句附行；可留空；隐藏不会删除内容。</p><label>语言<select id="layers-language"></select></label><div id="layers-list"></div><button id="layer-new">＋ 新建层</button><form id="layer-form"><label>层名<input id="layer-name" required></label><label>附着位置<select id="layer-anchor"><option value="word">逐词标注下方（词级对应）</option><option value="ipa">IPA 下方（整句）</option><option value="translation">自由翻译下方（整句）</option></select></label><label>字体<select id="layer-font"></select></label><label>样式<select id="layer-style"><option value="normal">正体</option><option value="italic">斜体</option><option value="bold">粗体</option><option value="bolditalic">粗斜体</option><option value="small-caps">小型大写</option></select></label><label>字号比例（%）<input id="layer-size" type="number" min="50" max="200" value="100" required></label><label>顺序<input id="layer-position" type="number" value="0" step="1" required></label><label><input type="checkbox" id="layer-visible" checked> 显示此层</label><label><input type="checkbox" id="layer-searchable" checked> 参与统一例句检索</label><button type="submit">保存层设置</button></form><p id="layers-error" role="alert"></p>'));
CorporiumLineSpacing.mount('layer',$('layer-form'));
const layerUI=(zh,en)=>globalThis.CorporiumI18n?.ui(zh,en)??zh;
const layerSubmit=$('layer-form').querySelector('button[type=submit]');
const layerCancel=document.createElement('button');
layerCancel.type='button';
layerCancel.id='layer-cancel';
layerCancel.textContent=layerUI('取消','Cancel');
layerSubmit.before(layerCancel);
const layerHeading=document.createElement('h3');
layerHeading.className='ui-label';
$('layer-form').before(layerHeading);
const layerNotice=document.createElement('p');
layerNotice.className='ui-help';
layerNotice.setAttribute('role','status');
$('layers-list').before(layerNotice);
let layerReturnFocus=null;
function layerMode(active){
 $('layers-list').hidden=$('layer-new').hidden=active;
 $('layer-form').hidden=layerHeading.hidden=layerSubmit.hidden=layerCancel.hidden=!active;
 $('layers-dialog').dataset.layerMode=active?'editor':'list';
 $('layers-error').textContent='';
 layerNotice.textContent='';
}
function startLayerEdit(layer,button){
 layerReturnFocus=button;
 layerMode(true);
 fillLayer(layer);
 layerHeading.textContent=layer?layerUI('编辑层「'+layer.name+'」','Edit layer “'+layer.name+'”'):layerUI('新建层','New layer');
 const caption=layer?layerUI('保存修改','Save changes'):layerUI('创建层','Create layer');
 (layerSubmit.querySelector('.ui-optical-label,.ui-button-label')||layerSubmit).textContent=caption;
 $('layer-name').focus();
}
function showLayerList(){
 layerMode(false);
 fillLayer();
}
layerCancel.onclick=async()=>{
 if(window.CorporiumManagement?.owns('layers-dialog')&&!await window.CorporiumManagement.canLeave())return;
 showLayerList();
 (layerReturnFocus?.isConnected?layerReturnFocus:$('layer-new')).focus();
};
layerMode(false);
function fillLayer(l=null){CorporiumLineSpacing.fill('layer',l);editingLayer=l;$('layer-anchor').value=l?.anchor||'word';$('layer-name').value=l?.name||'';$('layer-font').innerHTML=rowFontChoices();selectFont($('layer-font'),l?.font||'Junicode');$('layer-style').value=l?.style||'normal';$('layer-size').value=l?.size||100;$('layer-position').value=l?.position||0;$('layer-visible').checked=l?!!l.visible:true;$('layer-searchable').checked=l?!!l.searchable:true;globalThis.CorporiumManagement?.clean('layers-dialog');}
async function loadLayers(){const seq=++layerRequest;layerLanguage=$('layers-language').value;const rows=await api('layers?lexical_language='+layerLanguage);if(seq!==layerRequest)return;$('layers-list').innerHTML=rows.map((l,i)=>(globalThis.CorporiumI18n?.f("f1fe562773019a",()=>[esc(l.name),esc({word:(globalThis.CorporiumI18n?.f("07c68580d18266",()=>[])??'词级'),ipa:(globalThis.CorporiumI18n?.f("0612be868f16aa",()=>[])??'IPA 附行'),translation:(globalThis.CorporiumI18n?.f("178da10932ccea",()=>[])??'翻译附行')}[l.anchor||'word']),l.visible?(globalThis.CorporiumI18n?.f("2ea2f1cb57ff65",()=>[])??'显示'):(globalThis.CorporiumI18n?.f("4ffd37764b0f5f",()=>[])??'隐藏'),l.searchable?(globalThis.CorporiumI18n?.f("fceb7482aecb5e",()=>[])??'可检索'):(globalThis.CorporiumI18n?.f("802da856eb251b",()=>[])??'不检索'),i,i])??`<p>${esc(l.name)} · ${esc({word:'词级',ipa:'IPA 附行',translation:'翻译附行'}[l.anchor||'word'])} · ${l.visible?'显示':'隐藏'} · ${l.searchable?'可检索':'不检索'} <button data-layer-edit="${i}">编辑</button><button data-layer-delete="${i}">删除层及内容</button></p>`)).join('')||(globalThis.CorporiumI18n?.f("7646efc1156f86",()=>[])??'<p>尚无附加层。</p>');$('layers-list').querySelectorAll('[data-layer-edit]').forEach(b=>b.onclick=()=>startLayerEdit(rows[+b.dataset.layerEdit],b));$('layers-list').querySelectorAll('[data-layer-delete]').forEach(b=>b.onclick=safe(()=>runSettingsEditorAction('layers-dialog',async()=>{const l=rows[+b.dataset.layerDelete];if(!await corporiumConfirm((globalThis.CorporiumI18n?.f("da4cdae4cbc2f6",()=>[l.name])??'删除「'+l.name+'」及其所有例句中的标注内容？可撤销。')))return;await api('layer-delete',{id:l.id,revision:l.revision,confirmed:true,_language:layerLanguage});await loadLayers();showLayerList();await search();})));CorporiumLineSpacing.update('layer',rows);window.CorporiumLayerOrder?.loaded(rows);window.CorporiumDictionaryLayers?.definitions(rows,layerLanguage);await window.CorporiumDictionaryLayers?.loadFields(layerLanguage);await window.CorporiumDictionaryLayers?.refresh();}
async function openLayerManager(lid){
 $('layers-language').innerHTML=languageOptions();
 $('layers-language').value=lid;
 await loadLayers();
 showLayerList();
 showSettingsEditor('layers-dialog');
}
$('layers-language').onchange=safe(async()=>{await loadLayers();showLayerList();});
$('layer-new').onclick=()=>startLayerEdit(null,$('layer-new'));
$('layer-form').onsubmit=async e=>{
 e.preventDefault();
 if($('layer-form').hidden)return;
 let saved;
 const name=$('layer-name').value.trim(),creating=!editingLayer;
 await runSettingsEditorAction('layers-dialog',async()=>{
  $('layers-error').textContent='';
  try{
   saved=await api('layer-save',{...CorporiumLineSpacing.read('layer'),source:$('layer-source').value,dictionary_field:$('layer-dictionary-field').value,id:editingLayer?.id,revision:editingLayer?.revision,name:$('layer-name').value,anchor:$('layer-anchor').value,font:$('layer-font').value,style:$('layer-style').value,size:Number($('layer-size').value),position:Number($('layer-position').value),visible:$('layer-visible').checked,searchable:$('layer-searchable').checked,_language:layerLanguage});
   showLayerList();
   await loadLayers();
   layerNotice.textContent=creating?layerUI('已创建「'+name+'」。','Created “'+name+'”.'):layerUI('已保存「'+name+'」。','Saved “'+name+'”.');
   if(!inlineDrafts.size&&!document.querySelector('#lexeme-editor[open],#lexeme-quick-editor[open],#morpheme-editor[open]'))await refreshExampleViews();
  }catch(error){
   $('layers-error').textContent=(saved?layerUI('已保存，刷新失败。','Saved, but refresh failed. '):'')+error.message;
  }
 });
 if(saved&&$('layers-dialog').open){
  const edit=$('layers-list').querySelector('[data-layer-row="'+CSS.escape(saved.id)+'"] [data-layer-edit]');
  (edit||$('layer-new')).focus();
 }
};

makeDialog('annotations-dialog',(globalThis.CorporiumI18n?.f("0b07a416acecc4",()=>[])??'<h2>编辑附加行与标注</h2><p>IPA 和翻译附行按整句填写；其余标注按词对应。没有适用内容时可留空。</p><div id="annotation-grid" class="annotation-grid"></div><div id="annotation-orphans"></div><p id="annotation-error" role="alert"></p><button id="annotation-save" class="primary">保存附加标注</button>'));
async function openAnnotation(kind,id){annotationDraft=await api('annotations?'+new URLSearchParams({kind,id}));const d=annotationDraft,values=new Map(d.cells.map(c=>[c.unit_id+'|'+c.layer_id,c.value]));const wordLayers=d.layers.filter(l=>(l.anchor||'word')==='word');$('annotation-grid').innerHTML=wordLayers.length?(globalThis.CorporiumI18n?.f("a225ad74d6b837",()=>[wordLayers.map(l=>`<th>${esc(l.name)}</th>`).join(''),d.words.map(w=>`<tr><th>${rich(w.form)}<br><small class="gloss">${richGloss(w.gloss,d.owner_language)}</small></th>${wordLayers.map(l=>`<td>${window.CorporiumDictionaryLayers.annotationCell(d,w,l,values)}</td>`).join('')}</tr>`).join('')])??'<table><thead><tr><th>词形 / gloss</th>'+wordLayers.map(l=>`<th>${esc(l.name)}</th>`).join('')+'</tr></thead><tbody>'+d.words.map(w=>`<tr><th>${rich(w.form)}<br><small class="gloss">${richGloss(w.gloss,d.owner_language)}</small></th>${wordLayers.map(l=>`<td>${window.CorporiumDictionaryLayers.annotationCell(d,w,l,values)}</td>`).join('')}</tr>`).join('')+'</tbody></table>'):d.layers.length?'':(globalThis.CorporiumI18n?.f("e55f279c5e0b2e",()=>[])??'<p>请先在“标注层管理”中添加当前语言的层。</p>');$('annotation-grid').insertAdjacentHTML('afterbegin',d.layers.filter(l=>l.anchor&&l.anchor!=='word').map(l=>`<label>${esc(l.name)} · ${l.anchor==='ipa'?(globalThis.CorporiumI18n?.f("d057c4e38daa5c",()=>[])??'IPA 附行'):(globalThis.CorporiumI18n?.f("cb79154872e78d",()=>[])??'翻译附行')}<textarea data-unit="@sentence" data-layer="${esc(l.id)}" data-line-layer="${esc(l.id)}" style="${layerStyle(l)}">${esc(values.get('@sentence|'+l.id)||'')}</textarea></label>`).join(''));$('annotation-orphans').innerHTML=d.orphaned.length?(globalThis.CorporiumI18n?.f("18a4f06b806370",()=>[d.orphaned.map(c=>(globalThis.CorporiumI18n?.f("eaed31de5a3dd3",()=>[esc(d.layers.find(l=>l.id===c.layer_id)?.name||(globalThis.CorporiumI18n?.f("1b2ec182df011e",()=>[])??'其他语言的层')),rich(c.value),esc(c.id)])??`<p>${esc(d.layers.find(l=>l.id===c.layer_id)?.name||'其他语言的层')}：${rich(c.value)} <label><input type="checkbox" data-discard="${esc(c.id)}"> 保存时清除此旧值</label></p>`)).join('')])??'<h3>待核对的旧标注</h3><p>原词已删除、重新切分或语言已变化。旧值仍保留，可复制到正确位置。</p>'+d.orphaned.map(c=>`<p>${esc(d.layers.find(l=>l.id===c.layer_id)?.name||'其他语言的层')}：${rich(c.value)} <label><input type="checkbox" data-discard="${esc(c.id)}"> 保存时清除此旧值</label></p>`).join('')):'';$('annotation-error').textContent='';annotationDirty=false;$('annotations-dialog').showModal();}
$('annotation-grid').oninput=$('annotation-orphans').onchange=()=>annotationDirty=true;
$('annotations-dialog').addEventListener('cancel',e=>guardDialogDiscard(e,annotationDirty,(globalThis.CorporiumI18n?.f("35bf8b6858c4ca",()=>[])??'放弃未保存的附加标注？')));$('annotations-dialog').querySelector('.close').onclick=e=>{e.preventDefault();if($('annotations-dialog').dispatchEvent(new Event('cancel',{cancelable:true})))$('annotations-dialog').close();};
$('annotation-save').onclick=async()=>{const d=annotationDraft;$('annotation-save').disabled=true;try{const cells=[...$('annotation-grid').querySelectorAll('[data-layer]')].map(i=>({unit_id:i.dataset.unit,layer_id:i.dataset.layer,value:i.value}));await api('annotation-save',{kind:d.kind,id:d.id,revision:d.revision,before:d.cells,layers:d.layers,cells,discard:[...$('annotation-orphans').querySelectorAll('input:checked')].map(i=>i.dataset.discard),_language:d.owner_language});annotationDirty=false;$('annotations-dialog').close();await search();if(workspace==='library')await loadLibrary();if(workspace==='dictionary'&&dictionarySelection)await showLexeme(dictionarySelection);}catch(e){$('annotation-error').textContent=e.message;}finally{$('annotation-save').disabled=false;}};
function enhanceAnnotationCards(scope){for(const [card,e] of organizationCards(scope)){if(card.querySelector('[data-annotation-edit]'))continue;const b=document.createElement('button');b.dataset.annotationEdit=e.id;b.textContent=(globalThis.CorporiumI18n?.f("fa9ea12719508f",()=>[e.annotation_review_count?(globalThis.CorporiumI18n?.f("43f7dbc85d0991",()=>[])??'（待核对）'):''])??'附加标注'+(e.annotation_review_count?'（待核对）':''));b.onclick=safe(()=>openAnnotation('corpus',e.id));card.querySelector('.entry-head>div').append(b);}}
new MutationObserver(()=>enhanceAnnotationCards($('results'))).observe($('results'),{childList:true});
window.CorporiumSentencePages?.register('commands:annotations',scope=>{if(scope.closest?.('#results'))enhanceAnnotationCards(scope);});
const annotationExport=$('export').onclick;$('export').onclick=safe(async()=>{const status=await api('export-layer-status?id='+selected);if(status.count&&!await corporiumConfirm((globalThis.CorporiumI18n?.f("6620193bbf8650",()=>[])??'Typst 两层格式不包含附加标注。请用“导出本语言数据”或完整备份保留全部层。仍仅导出核心两层？')))return;await annotationExport();});

window.addEventListener('beforeunload',e=>{if($('annotations-dialog').open&&annotationDirty){e.preventDefault();e.returnValue='';}});
