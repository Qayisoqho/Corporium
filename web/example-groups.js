/* Independent sentences stay shared; groups own ordering, labels and roles. */
(()=>{
 // Writes keep their existing explicit refresh/history flow. Reading pages
 // share the same revision checks, occurrence ownership and draft bypass as
 // every other sentence workspace.
 const request=(path,body)=>body?originalApi(path,body):api(path);
 const ui=(zh,en)=>globalThis.CorporiumI18n?.ui(zh,en)??zh;
 // Keep inline metadata drafts independently of sentence/page DOM. A reading
 // mode change may recreate cards; it must not discard context or notes.
 const contextDrafts=new Map();let contextVersion=0;
 const contextDirty=d=>d.saving||d.context!==d.saved.context||d.notes!==d.saved.notes;
 const anyContextDirty=()=>[...contextDrafts.values()].some(contextDirty);
 window.corporiumExampleGroupsDirty=anyContextDirty;
 function requireContextSaved(){if(anyContextDirty())throw Error(ui('请先保存或取消例句组的语境与备注。','Save or cancel the group context and notes first.'));}
 function contextState(g){return {id:g.id,language_id:g.language_id,revision:g.revision,context:g.body.context||'',notes:g.notes||''};}
 function paintContext(d){for(const [card,paint]of d.views){if(card.isConnected)paint();else d.views.delete(card);}}
 function pruneContextViews(){for(const d of contextDrafts.values())for(const card of d.views.keys())if(!card.isConnected)d.views.delete(card);}
 function mountContext(card,g,readVersion,occurrence){
  if(!card)return;
  const head=card.querySelector(':scope>.entry-head'),actions=head.lastElementChild;
  actions.classList.add('example-group-header-actions','ui-controls','ui-controls--compact');
  let toggle=actions.querySelector('[data-group-context-toggle]');
  if(!toggle){toggle=document.createElement('button');toggle.type='button';toggle.dataset.groupContextToggle=g.id;actions.append(toggle);}
  toggle.textContent=ui('语境与备注','Context & notes');toggle.setAttribute('aria-controls','group-context-'+occurrence);
  let d=contextDrafts.get(g.id);
  if(!d){const saved=contextState(g);d={saved,...saved,opens:new Set(),views:new Map(),saving:false,error:''};contextDrafts.set(g.id,d);}
  else if(!contextDirty(d)&&readVersion===contextVersion){const saved=contextState(g);Object.assign(d,saved,{saved});}
  let panel=card.querySelector(':scope>.example-group-context-editor');
  if(!panel){
   panel=document.createElement('section');panel.className='example-group-context-editor ui-controls';panel.id='group-context-'+occurrence;
   panel.innerHTML=`<label class="ui-label">${esc(ui('共同语境','Shared context'))}<textarea data-group-context rows="2" maxlength="20000"></textarea></label><label class="ui-label">${esc(ui('组备注','Group notes'))}<textarea data-group-notes rows="2" maxlength="20000"></textarea></label><div class="ui-action-row"><span class="ui-help" role="status"></span><button type="button" class="primary" data-group-context-save>${esc(ui('保存','Save'))}</button><button type="button" data-group-context-cancel>${esc(ui('取消编辑','Cancel'))}</button></div>`;
   head.after(panel);
  }
  const context=panel.querySelector('[data-group-context]'),notes=panel.querySelector('[data-group-notes]'),save=panel.querySelector('[data-group-context-save]'),cancel=panel.querySelector('[data-group-context-cancel]'),status=panel.querySelector('[role=status]');
  const paint=()=>{
   const open=d.opens.has(occurrence);toggle.setAttribute('aria-expanded',String(open));panel.hidden=!open;
   if(context.value!==d.context)context.value=d.context;if(notes.value!==d.notes)notes.value=d.notes;
   context.disabled=notes.disabled=cancel.disabled=!!d.saving;save.disabled=d.saving||!contextDirty(d);
   const message=d.error||(d.saving?ui('保存中…','Saving…'):contextDirty(d)?ui('尚未保存','Unsaved changes'):ui('保存到源例句组，所有引用处共用。','Saved with the source group and shared by all citations.'));
   if(status.textContent!==message)status.textContent=message;
   status.classList.toggle('warning',!!d.error);
   const body=card.querySelector(':scope>.example-group-body');let preview=body.querySelector(':scope>.example-group-context');
   if(!preview&&d.saved.context){preview=document.createElement('div');preview.className='example-group-context preserve-lines';body.prepend(preview);}
   if(preview){if(preview.textContent!==d.saved.context)preview.textContent=d.saved.context;preview.hidden=open;}
  };
  // The active DOM can change while a save is in flight (full/brief mode).
  d.views.set(card,paint);
  toggle.onclick=safe(async()=>{if(d.opens.has(occurrence))d.opens.delete(occurrence);else{await window.corporiumFlushSurvey?.();window.corporiumLeaveSurvey?.();d.opens.add(occurrence);}paintContext(d);if(d.opens.has(occurrence))context.focus({preventScroll:true});});
  context.oninput=notes.oninput=()=>{d.context=context.value;d.notes=notes.value;d.error='';paintContext(d);};
  save.onclick=async()=>{
   if(d.saving||!contextDirty(d))return;d.saving=true;d.error='';paintContext(d);
   try{
    const saved=await request('example-group-context',{id:d.id,revision:d.revision,context:d.context,notes:d.notes,_language:d.language_id});
    contextVersion++;Object.assign(d,saved,{saved});g.body.context=saved.context;g.notes=saved.notes;g.revision=saved.revision;
    window.corporiumInvalidateViews?.();
    try{await window.corporiumRefreshUndoState?.({reloadLanguages:false});}catch{d.error=ui('已保存，但操作记录未刷新，请稍后重新读取。','Saved, but history could not refresh. Reload later.');}
   }catch(error){d.error=error.message;}finally{d.saving=false;paintContext(d);}
  };
  cancel.onclick=async()=>{
   if(d.saving)return;d.saving=true;paintContext(d);
   try{
    // Also recovers cleanly after a revision conflict with another window.
    const saved=await originalApi('example-group-context?'+new URLSearchParams({id:d.id,language:d.language_id}));
    contextVersion++;Object.assign(d,saved,{saved,error:''});d.opens.delete(occurrence);g.body.context=saved.context;g.notes=saved.notes;g.revision=saved.revision;
    document.getElementById('group-context-'+occurrence)?.previousElementSibling?.querySelector('[data-group-context-toggle]')?.focus({preventScroll:true});
   }catch(error){d.error=error.message;}finally{d.saving=false;paintContext(d);}
  };
  const fold=card.querySelector(':scope>.entry-head .example-group-fold');
  fold.ontoggle=()=>card.querySelector(':scope>.example-group-body').hidden=!fold.open;
  card.querySelector(':scope>.example-group-body').hidden=!fold.open;
  paintContext(d);
 }
 const chosen=new Map();let selecting=false,selectionLocked=false,sequence=0,editor=null,busy=false,dirty=false,pickSequence=0;
 const filter=document.createElement('label');filter.className='example-group-filter';filter.innerHTML=(globalThis.CorporiumI18n?.f("1479e653399037",()=>[])??'显示 <select id="example-group-filter"><option value="all">全部</option><option value="ungrouped">未分组</option><option value="groups">例句组</option></select>');
 const sortLabel=document.createElement('label');sortLabel.className='example-group-filter';sortLabel.innerHTML=(globalThis.CorporiumI18n?.f("f7fcc2792bf9c8",()=>[])??'排序 <select id="library-sort" aria-label="独立例句排序"><option value="added-asc">添加顺序：旧到新</option><option value="added-desc">添加顺序：新到旧</option></select>');
 const fields=document.createElement('section');fields.className='context-sidebar-fields ui-controls ui-controls--compact';
 const libraryHeading=document.createElement('h3');libraryHeading.className='ui-heading';libraryHeading.textContent=ui('独立例句库','Independent examples');
 const groupHeading=document.createElement('h3');groupHeading.className='ui-heading';groupHeading.textContent=ui('本页例句组','Groups on this page');
 const groupList=document.createElement('div');groupList.className='ui-list';groupList.id='library-group-navigation';
 const emptyGroups=document.createElement('p');emptyGroups.className='ui-help';emptyGroups.textContent=ui('本页没有例句组。','No groups on this page.');
 fields.append(libraryHeading,filter,sortLabel);$('library-navigation').append(fields,groupHeading,groupList,emptyGroups);
 groupList.onclick=e=>{
  const button=e.target.closest('[data-library-group]');if(!button)return;
  const fold=$('library-results').querySelector('[data-example-group="'+CSS.escape(button.dataset.libraryGroup)+'"] .example-group-fold');
  if(fold){fold.open=true;const summary=fold.querySelector('summary');summary.focus({preventScroll:true});summary.scrollIntoView({block:'start'});}
 };
 function showPageGroups(items){
  const rows=items.filter(item=>item.kind==='group').map(({group})=>{
   const button=document.createElement('button');button.type='button';button.className='ui-list-item';button.dataset.libraryGroup=group.id;
   button.textContent=groupName(group);return button;
  });
  renderSidebarRows(groupList,rows,'data-library-group');emptyGroups.hidden=rows.length>0;
 }
 const sortSelect=$('library-sort'),sortKey=()=>projectStorageKey('corporium-independent-sort:'+activeLanguage);
 function librarySort(){try{return localStorage.getItem(sortKey())==='added-desc'?'added-desc':'added-asc';}catch{return 'added-asc';}}
 const selectButton=document.createElement('button');selectButton.id='example-group-select';selectButton.type='button';selectButton.textContent=(globalThis.CorporiumI18n?.f("5e332a2824ed6f",()=>[])??'选择成组');$('library-add').before(selectButton);
 const selectionBar=document.createElement('div');selectionBar.className='example-group-selection';selectionBar.hidden=true;selectionBar.innerHTML=(globalThis.CorporiumI18n?.f("c66e8d68bc29f3",()=>[])??'<span id="example-group-selected" role="status"></span><button type="button" id="example-group-clear">清空选择</button><button type="button" id="example-group-create" class="primary">将所选句子成组</button>');$('library-results').before(selectionBar);
 function requireSaved(){requireContextSaved();if(inlineDrafts.size)throw Error((globalThis.CorporiumI18n?.f("26f5f7a18ad316",()=>[])??'请先保存或取消正在编辑的例句。'));}
 function selectedState(){
  selectionBar.hidden=!selecting;selectButton.textContent=selecting?(globalThis.CorporiumI18n?.f("8bfd08a22a6553",()=>[])??'结束选择'):(globalThis.CorporiumI18n?.f("b0e6dcb0ebdbd3",()=>[])??'选择成组');selectButton.setAttribute('aria-pressed',String(selecting));
  $('example-group-selected').textContent=(globalThis.CorporiumI18n?.f("22c34e2aff56ea",()=>[chosen.size])??'已选 '+chosen.size+' 句');
  $('example-group-create').disabled=selectionLocked||chosen.size<2||activeLanguage==='all';
  $('example-group-clear').disabled=selectButton.disabled=selectionLocked;
  $('library-results').querySelectorAll('[data-group-select]').forEach(box=>{box.checked=chosen.has(box.dataset.groupSelect);box.disabled=selectionLocked;});
  document.dispatchEvent(new Event('corporium-library-selection'));
 }
 window.CorporiumLibrarySelection={clear(){if(selectionLocked)return;chosen.clear();selecting=false;selectedState();},lock(value){if(selectionLocked===value)return;selectionLocked=value;selectedState();}};
 selectButton.onclick=safe(()=>{requireSaved();if(activeLanguage==='all'&&!selecting)throw Error((globalThis.CorporiumI18n?.f("487c99ffe3e553",()=>[])??'请先选择一种语言再成组。'));selecting=!selecting;selectedState();});
 $('example-group-clear').onclick=safe(()=>{chosen.clear();selectedState();});
 $('example-group-filter').onchange=safe(async()=>{
  try{requireSaved();}catch(error){$('example-group-filter').value=new URLSearchParams(libraryView?.key||'').get('group_filter')||'all';throw error;}
  libraryPage=1;await loadLibrary();
 });
 function setLibrarySort(value){
  sortSelect.value=value;
  try{localStorage.setItem(sortKey(),value);}catch{}
 }
 sortSelect.onchange=safe(async()=>{try{requireSaved();}catch(error){sortSelect.value=librarySort();throw error;}setLibrarySort(sortSelect.value);libraryPage=1;await loadLibrary();});
 const groupName=g=>g.body.name||(globalThis.CorporiumI18n?.f("eddd6312d08ae5",()=>[])??'例句组');
 function number(mode,i){if(mode==='none')return '';if(mode==='numbers')return (i+1)+'.';let n=i+1,s='';while(n){n--;s=String.fromCharCode(97+n%26)+s;n=Math.floor(n/26);}return s+'.';}
 const memberActions=(id,number)=>briefMode?'':(globalThis.CorporiumI18n?.f("ffc0d93cf04ae1",()=>[number?(globalThis.CorporiumI18n?.f("6dc8c0f1d20af6",()=>[esc(number)])??`<span class="example-source-number">例 ${esc(number)}</span>`):'',esc(id),esc(id),esc(id),esc(id)])??`<div class="entry-head example-group-member-actions"><span>${number?`<span class="example-source-number">例 ${esc(number)}</span>`:''}</span><div><button type="button" data-group-sentence-info="${esc(id)}">编辑信息</button><button type="button" data-group-layers="${esc(id)}">附加标注</button><button type="button" data-group-sentence-delete="${esc(id)}">删除</button></div></div>`);
 const memberMark=(g,m,i)=>[number(g.body.numbering,i),m.role?m.role+':':''].filter(Boolean).join(' ');
 function readonlySentence(m,language){if(!m.record)return (globalThis.CorporiumI18n?.f("e2d256f4cb8487",()=>[])??'<p class="warning">原句缺失</p>');const holder=document.createElement('div');holder.innerHTML=renderBody({...m.record.body,language_id:language},'independent');for(const b of holder.querySelectorAll('button')){const span=document.createElement('span');span.className=b.className;span.innerHTML=b.innerHTML;b.replaceWith(span);}return holder.innerHTML;}
 function sentenceHTML(m,language){return m.record?renderEditableExample({...m.record.body,language_id:language},'independent',m.example_id):(globalThis.CorporiumI18n?.f("3bce0a7df4d2b9",()=>[])??'<p class="warning">原句已删除或不属于本语言；组内位置保留，撤销原句删除可恢复。</p>');}
 function pickBox(id){
  const html=globalThis.CorporiumI18n?.f("2cf9eefff2b0c4",()=>[esc(id),chosen.has(id)?'checked':''])??`<label class="example-group-pick"><input type="checkbox" data-group-select="${esc(id)}" ${chosen.has(id)?'checked':''}><span>选择本句</span></label>`;
  return selectionLocked?html.replace('<input ','<input disabled '):html;
 }
 // One group card for the library and survey citations. Survey-only content
 // is supplied as member/footer extensions; source identities remain unchanged.
 function groupHTML(g,hits=null,evidence=null,markup=null){
  const survey=!!evidence,tag=survey?'div':'article';
  const actions=!briefMode?`<button type="button" data-group-manage="${esc(g.id)}" data-language="${esc(g.language_id)}">${esc(survey?ui('管理源组','Manage source group'):ui('管理组','Manage group'))}</button>`:'';
  const members=g.members.map((m,i)=>{
   const local=survey?`<div class="example-group-local" data-group-note-view="${esc(m.id)}">${noteHTML(evidence.body.member_notes?.[m.id],markup)}</div>${memberNoteButton(m.id,evidence.id)}`:'';
   return `<section class="example-group-member" data-member="${esc(m.id)}">${survey?'':pickBox(m.example_id)+memberActions(m.example_id,m.record?.library_number)}<div class="example-group-example"><span class="example-group-mark" data-copy-label="${esc(number(g.body.numbering,i))}" data-copy-role="${esc(m.role||'')}" title="${m.record?.library_number?esc(ui('独立例句 ','Independent example ')+m.record.library_number):''}">${esc(memberMark(g,m,i))}</span><div>${hits?.includes(m.example_id)?`<small class="example-group-hit">${esc(ui('检索命中','Search match'))}</small>`:''}${sentenceHTML(m,g.language_id)}${local}</div></div></section>`;
  }).join('')||`<p class="empty">${esc(ui('本组暂无成员，可从“管理组”添加已有例句。','This group has no members. Use Manage group to add existing examples.'))}</p>`;
  const current=new Set(g.members.map(m=>m.id)),retired=survey?Object.entries(evidence.body.member_notes||{}).filter(([id])=>!current.has(id)):[];
  const retiredHTML=retired.length?`<details class="example-group-retired"><summary>${esc(ui('已移出成员记录','Removed member records'))} (${retired.length})</summary>${retired.map(([id,n])=>`<div class="example-group-member"><div>${esc(n.source_label||ui('原成员','Former member'))}</div>${noteHTML(n,markup)}${memberNoteButton(id,evidence.id,true)}</div>`).join('')}</details>`:'';
  return `<${tag} class="${survey?'survey-example-group':'entry'} example-group example-group-card" data-example-group="${esc(g.id)}"${survey?'':` data-navigation-anchor="example-group:${esc(g.id)}"`}><div class="entry-head"><details class="example-group-fold" open><summary class="ui-focus-target">${esc(groupName(g))} <small>${g.members.length} ${esc(ui('句','sentences'))}</small></summary></details><div class="example-group-header-actions ui-controls ui-controls--compact">${actions}</div></div><div class="example-group-body">${g.body.context?`<div class="example-group-context preserve-lines">${esc(g.body.context)}</div>`:''}${members}${retiredHTML}</div></${tag}>`;
 }
 function memberNoteButton(id,eid,retired=false){return briefMode?'':`<div class="example-group-local-actions ui-controls ui-controls--compact"><button type="button" data-group-member-note="${esc(id)}" data-evidence="${esc(eid)}">${esc(retired?ui('编辑本处笔记','Edit local notes'):ui('本句本处判断与笔记','Local judgment & notes'))}</button></div>`;}

 let libraryView=null;
 function libraryParams(){
  return new URLSearchParams({language:activeLanguage,q:$('library-query').value,field:$('library-field').value,mode:$('library-mode').value,case:$('library-case').checked,grammaticality:$('library-grammaticality')?.value||'',group_filter:$('example-group-filter').value,sort_order:sortSelect.value,page:libraryPage,...(window.CorporiumCodes?.params('library')||{})});
 }
 async function revealCreated(id){
  const lid=activeLanguage,current=()=>workspace==='library'&&activeLanguage===lid;
  const locate=()=>{const q=libraryParams();q.set('focus',id);return request('example-groups-library?'+q);};
  let data=await locate();if(!current())return true;
  if(!data.focus_found){
   $('library-query').value='';$('library-field').value='all';$('library-mode').value='contains';$('library-case').checked=false;
   $('library-grammaticality').value='';$('example-group-filter').value='all';
   for(const suffix of ['-code-mode','-code-id'])$('library'+suffix).value='';
   data=await locate();if(!current())return true;
  }
  libraryPage=data.page;await loadLibrary(data);return true;
 }
 function captureTextUpdate(draft,{replacement=false}={}){
  const page=libraryView,base=window.corporiumWorkspaceRevision;
  if(!page||draft.kind!=='independent'||draft.isNew||draft.onSaved||draft.host||
     !window.CorporiumViews?.current('library')||(!replacement&&!page.sources.has(draft.id)))return null;
  const current=()=>workspace==='library'&&page===libraryView&&page.sequence===sequence&&page.brief===briefMode&&page.key===libraryParams().toString();
  if(!current())return null;
  return {base,async apply(update){
   if(!update||update.kind!=='independent'||update.id!==draft.id||update.base!==base||
      (!replacement&&update.before_revision!==draft.revision)||!current())return false;
   const source=page.sources.get(draft.id);
   if(!source&&(page.filtered||(update.record&&!update.code_unchanged)))return false;
   if(!await window.corporiumRefreshSavedHistory(update)||!current())return false;
   if(!source){
    const selected=chosen.get(draft.id);
    if(selected)selected.body=update.record||{...selected.body,...update.values};
    window.corporiumMarkSavedView('library');
    return true;
   }
   const refresh=page.filtered||changedExampleCodeSummary(source.body,update.record);
   source.body=update.record||{...source.body,...update.values};
   if(chosen.has(draft.id))chosen.get(draft.id).body=source.body;
   if(refresh){await loadLibrary();return true;}
   const cards=$('library-results').querySelectorAll('.editable-example[data-example-kind="independent"][data-example-id="'+CSS.escape(draft.id)+'"]');
   if(!cards.length)return false;
   const template=document.createElement('template');
   for(const card of cards){
    // Each occurrence gets its own formatted-copy identity. Keep the physical
    // card so scrolling and focus return to the occurrence the user edited.
    template.innerHTML=renderEditableExample({...source.body,language_id:source.language_id},'independent',source.id);
    if(template.content.childElementCount!==1||!replaceSavedExample(card,template.content.firstElementChild))return false;
   }
   window.corporiumMarkSavedView('library');
   return true;
  }};
 }
 window.corporiumCaptureLibraryTextUpdate=captureTextUpdate;
 async function loadGroupedLibrary(preloaded=null){
  const contextReadVersion=contextVersion;
  const seq=++sequence,lid=activeLanguage;if(lid!=='all'&&[...chosen.values()].some(x=>x.language_id!==lid)){chosen.clear();selecting=false;}selectedState();sortSelect.value=librarySort();
  const q=libraryParams();
  const data=preloaded||await request('example-groups-library?'+q);if(seq!==sequence||lid!==activeLanguage)return;libraryPage=data.page;
  $('library-count').textContent=(globalThis.CorporiumI18n?.f("6b7772792a023c",()=>[data.sentence_total+(data.filtered?(globalThis.CorporiumI18n?.f("e31b14ffd94c3f",()=>[])??' 条匹配独立例句 · '):(globalThis.CorporiumI18n?.f("1a151bf0057caf",()=>[])??' 条独立例句 · '))+data.group_total,data.ungrouped_total])??data.sentence_total+(data.filtered?' 条匹配独立例句 · ':' 条独立例句 · ')+data.group_total+' 组 · '+data.ungrouped_total+' 条未分组');
  if($('library-code-summary'))$('library-code-summary').textContent=window.CorporiumCodes?.stats(data.code_summary)||'';
  for(const id of ['library-top','library-bottom'])topPagination($(id),data.page,data.pages,async p=>{requireSaved();libraryPage=p;await loadLibrary();});
  const sources=new Map();for(const e of data.items)if(e.kind==='group'){for(const m of e.group.members)if(m.record)sources.set(m.example_id,{id:m.example_id,language_id:e.group.language_id,body:m.record.body,ordering:m.record.ordering});}else sources.set(e.id,e);
  await window.corporiumPrepareSentences?.([...sources.values()].map(e=>({kind:'independent',id:e.id,language_id:e.language_id})));
  if(seq!==sequence||lid!==activeLanguage)return;
  q.set('page',data.page);
  libraryView={sequence:seq,key:q.toString(),pages:data.pages,filtered:data.filtered,sources,brief:briefMode};
  showPageGroups(data.items);
  if(await renderSentencePage($('library-results'),data,()=>data.items.map(e=>e.kind==='group'?groupHTML(e.group,e.matched_ids):(globalThis.CorporiumI18n?.f("891a0a6956a77f",()=>[String(e.body.library_number||'').length+2,esc(e.id),esc(e.body.library_number||'' ),esc(languageList.find(l=>l.id===e.language_id)?.name||''),esc(e.body.source||(globalThis.CorporiumI18n?.f("9ab37587706645",()=>[])??'未分组')),pickBox(e.id),memberActions(e.id),renderEditableExample({...e.body,language_id:e.language_id},'independent',e.id)])??`<article class="entry independent-library-entry" style="--example-number-width:${String(e.body.library_number||'').length+2}ch" data-navigation-anchor="independent:${esc(e.id)}"><div class="sentence-number" title="独立例句固定编号">(${esc(e.body.library_number||'' )})</div><div class="entry-head"><span>独立例句 · ${esc(languageList.find(l=>l.id===e.language_id)?.name||'')} · ${esc(e.body.source||'未分组')}</span><div></div></div>${pickBox(e.id)}${memberActions(e.id)}${renderEditableExample({...e.body,language_id:e.language_id},'independent',e.id)}</article>`)).join('')||(globalThis.CorporiumI18n?.f("f6afa494563c06",()=>[])??'<p class="empty">没有符合条件的例句。</p>'),'',()=>seq===sequence&&lid===activeLanguage)===false)return;
  for(const item of data.items)if(item.kind==='group')mountContext($('library-results').querySelector('[data-example-group="'+CSS.escape(item.group.id)+'"]'),item.group,contextReadVersion,'library-'+item.group.id);
  pruneContextViews();
  for(const [id,d]of contextDrafts)if(!d.opens.size&&!contextDirty(d)&&!data.items.some(item=>item.kind==='group'&&item.group.id===id))contextDrafts.delete(id);
  $('library-results').querySelectorAll('[data-group-select]').forEach(c=>{c.checked=chosen.has(c.dataset.groupSelect);c.onchange=safe(()=>{
   try{requireSaved();}
   catch(error){c.checked=chosen.has(c.dataset.groupSelect);throw error;}
   const e=sources.get(c.dataset.groupSelect);if(!e)return;selecting=true;
   if(c.checked)chosen.set(e.id,e);else chosen.delete(e.id);
   selectedState();
  });});
  $('library-results').querySelectorAll('.example-group-fold').forEach(d=>d.ontoggle=()=>d.closest('.example-group').querySelector('.example-group-body').hidden=!d.open);
  $('library-results').querySelectorAll('[data-group-sentence-info]').forEach(b=>b.onclick=safe(async()=>{requireSaved();const e=sources.get(b.dataset.groupSentenceInfo);await openStandalone({language_id:e.language_id},await request('independent-example?'+new URLSearchParams({id:e.id,language:e.language_id})));}));
  $('library-results').querySelectorAll('[data-group-sentence-delete]').forEach(b=>b.onclick=safe(async()=>{requireSaved();const e=sources.get(b.dataset.groupSentenceDelete),record=await request('independent-example?'+new URLSearchParams({id:e.id,language:e.language_id}));if(!await corporiumConfirm((globalThis.CorporiumI18n?.f("f8ab5ac4c026d3",()=>[])??'删除这条独立例句？词典引用会移除，例句组和调查中的原句位置会显示缺失；可撤销恢复。')))return;await request('example-delete',{id:e.id,revision:record.revision,confirmed:true,_language:e.language_id});await refreshed();}));
  $('library-results').querySelectorAll('[data-group-layers]').forEach(b=>b.onclick=safe(()=>openAnnotation('independent',b.dataset.groupLayers)));
  if(window.CorporiumCodes?.refresh)window.CorporiumCodes.refresh();
 };
 async function refreshed(){window.corporiumInvalidateViews?.();await window.corporiumRefreshUndoState?.();if(workspace==='library')await loadLibrary();else if(workspace==='survey')await window.CorporiumSurvey.reload();}
 const dialog=makeDialog('example-group-dialog',(globalThis.CorporiumI18n?.f("560b3ae1a6e901",()=>[])??'<h2 id="example-group-title">例句组</h2><form id="example-group-form"><div class="example-group-fields"><label>组名称（可留空）<input id="example-group-name" maxlength="200"></label><label>组内标号<select id="example-group-numbering"><option value="letters">a、b、c…</option><option value="numbers">1、2、3…</option><option value="none">不显示</option></select></label></div><details id="example-group-context-box"><summary>共同语境</summary><textarea id="example-group-context" rows="2" maxlength="20000"></textarea></details><div class="example-group-tools"><span>成员顺序与角色</span><button type="button" id="example-group-qa">填为 Q／A 交替</button></div><datalist id="example-group-roles"><option value="Q"></option><option value="A"></option></datalist><div id="example-group-members"></div><details id="example-group-add-box"><summary>添加已有例句</summary><div class="search-row"><input id="example-group-add-query" placeholder="检索独立例句"><button type="button" id="example-group-add-search">检索</button></div><div id="example-group-add-results"></div><nav id="example-group-add-pages"></nav></details><div class="example-group-tools"><button type="button" id="example-group-new-sentence">新建句子并加入</button><button type="button" id="example-group-dissolve">解散组</button></div><p id="example-group-impact" class="example-group-help"></p><p id="example-group-error" role="alert"></p><button type="submit" id="example-group-save" class="primary">保存组设置</button></form>'));
 const groupDialog=$('example-group-dialog');let addRequest=0,editorRequest=0;
 function collect(){if(!editor)return;editor.body={name:$('example-group-name').value,context:$('example-group-context').value,numbering:$('example-group-numbering').value};$('example-group-members').querySelectorAll('[data-member-role]').forEach(el=>editor.members[Number(el.dataset.memberRole)].role=el.value);}
 function memberPreview(m,lid){if(!m.record)return (globalThis.CorporiumI18n?.f("34b60b7d3d06a1",()=>[])??'<span class="warning">原句缺失</span>');const body=m.record.body,style=languageTypography(JSON.parse(languageList.find(l=>l.id===lid)?.metadata||'{}'));return body.ipa?`<span class="language-body" style="${style}"><span class="ipa">${rich(body.ipa)}</span></span>`:(globalThis.CorporiumI18n?.f("37f70b2ff28be6",()=>[esc(body.words?.map(w=>w.form).filter(Boolean).join(' ')||body.translation||(globalThis.CorporiumI18n?.f("5283fc5ca68ee4",()=>[])??'空句'))])??`<span class="example-group-member-fallback">未填写 IPA · ${esc(body.words?.map(w=>w.form).filter(Boolean).join(' ')||body.translation||'空句')}</span>`);}
 function drawMembers(){const g=editor;$('example-group-members').innerHTML=g.members.map((m,i)=>(globalThis.CorporiumI18n?.f("56101ce854bc86",()=>[i,i+1,esc(memberMark(g,m,i)),memberPreview(m,g.language_id),i+1,i,esc(m.role||''),i,i===0?'disabled':'',i+1,i,i===g.members.length-1?'disabled':'',i+1,i])??`<div class="example-group-edit-row" data-group-order="${i}"><button type="button" class="example-group-drag" draggable="true" aria-label="拖动第${i+1}句排序">⋮⋮</button><div class="example-group-member-title"><span class="example-group-mark">${esc(memberMark(g,m,i))}</span>${memberPreview(m,g.language_id)}</div><input aria-label="第${i+1}句的角色" list="example-group-roles" maxlength="40" data-member-role="${i}" value="${esc(m.role||'')}" placeholder="角色（可留空）"><div class="example-group-row-actions"><button type="button" data-group-up="${i}" ${i===0?'disabled':''} aria-label="上移第${i+1}句">↑</button><button type="button" data-group-down="${i}" ${i===g.members.length-1?'disabled':''} aria-label="下移第${i+1}句">↓</button><button type="button" data-group-remove="${i}">移出</button></div></div>`)).join('')||(globalThis.CorporiumI18n?.f("d202f30e519544",()=>[])??'<p class="empty">暂无成员</p>');
  $('example-group-save').disabled=busy||(!g.id&&g.members.length<2);let dragged=null;
  const move=(a,b)=>{if(b<0||b>=g.members.length||a===b)return;collect();const m=g.members.splice(a,1)[0];g.members.splice(b,0,m);dirty=true;drawMembers();};
  $('example-group-members').querySelectorAll('[data-group-order]').forEach(row=>{row.ondragstart=e=>{if(!e.target.closest('.example-group-drag')){e.preventDefault();return;}dragged=Number(row.dataset.groupOrder);e.dataTransfer.effectAllowed='move';e.dataTransfer.setData('text/plain',String(dragged));};row.ondragover=e=>{if(dragged!==null){e.preventDefault();e.dataTransfer.dropEffect='move';}};row.ondrop=e=>{e.preventDefault();if(dragged!==null)move(dragged,Number(row.dataset.groupOrder));dragged=null;};row.ondragend=()=>dragged=null;});
  $('example-group-members').querySelectorAll('[data-group-up]').forEach(b=>b.onclick=()=>move(Number(b.dataset.groupUp),Number(b.dataset.groupUp)-1));$('example-group-members').querySelectorAll('[data-group-down]').forEach(b=>b.onclick=()=>move(Number(b.dataset.groupDown),Number(b.dataset.groupDown)+1));
  $('example-group-members').querySelectorAll('[data-group-remove]').forEach(b=>b.onclick=()=>{collect();g.members.splice(Number(b.dataset.groupRemove),1);dirty=true;drawMembers();});
 }
 function showEditor(g){editor=g;dirty=false;busy=false;$('example-group-title').textContent=g.id?(globalThis.CorporiumI18n?.f("77ba92446dd8b7",()=>[])??'管理例句组'):(globalThis.CorporiumI18n?.f("10e87d7240f76b",()=>[])??'将已有例句成组');$('example-group-save').textContent=g.id?(globalThis.CorporiumI18n?.f("d3afc8bf51bd2e",()=>[])??'保存组设置'):(globalThis.CorporiumI18n?.f("bfb30268436ca2",()=>[])??'创建组');$('example-group-name').value=g.body.name;$('example-group-context').value=g.body.context;$('example-group-context-box').open=!!g.body.context;$('example-group-numbering').value=g.body.numbering;$('example-group-impact').textContent=g.references?(globalThis.CorporiumI18n?.f("394105504dac0d",()=>[g.references])??'保存后同步更新 '+g.references+' 处调查整组引用。'):(globalThis.CorporiumI18n?.f("0495765bf77be2",()=>[])??'移出和解散只解除组关系，原句保留。');$('example-group-error').textContent='';$('example-group-dissolve').hidden=!g.id;$('example-group-dissolve').disabled=!!g.references;$('example-group-dissolve').title=g.references?(globalThis.CorporiumI18n?.f("9882d19cc9470d",()=>[])??'仍有调查整组引用，请先处理引用'):'';$('example-group-new-sentence').hidden=!g.id;$('example-group-add-results').replaceChildren();$('example-group-add-pages').replaceChildren();drawMembers();if(!groupDialog.open)groupDialog.showModal();}
 async function open(gid,lid){requireSaved();await window.corporiumFlushSurvey?.();const seq=++editorRequest,owner=activeLanguage,origin=workspace;const g=await request('example-group?'+new URLSearchParams({id:gid,language:lid}));if(seq===editorRequest&&owner===activeLanguage&&origin===workspace)showEditor(g);}
 $('example-group-create').onclick=safe(()=>{requireSaved();const values=[...chosen.values()].sort((a,b)=>(a.ordering||0)-(b.ordering||0));if(values.length<2||values.some(e=>e.language_id!==activeLanguage))throw Error((globalThis.CorporiumI18n?.f("3f676cf637d61f",()=>[])??'请选择本语言至少两句。'));showEditor({id:null,language_id:activeLanguage,body:{name:'',context:'',numbering:'letters'},members:values.map(e=>({example_id:e.id,role:'',record:{body:e.body}})),references:0});});
 groupDialog.addEventListener('keydown',e=>{if(e.key==='Enter'&&e.isComposing)e.preventDefault();});
 groupDialog.addEventListener('input',()=>{dirty=true;});$('example-group-numbering').onchange=()=>{collect();dirty=true;drawMembers();};$('example-group-qa').onclick=()=>{collect();editor.members.forEach((m,i)=>m.role=i%2?'A':'Q');dirty=true;drawMembers();};
 async function saveEditor(){if(busy)return null;collect();const creating=!editor.id;let committed=null;busy=true;groupDialog.querySelector('#example-group-form').inert=true;$('example-group-save').disabled=true;try{const saved=await request('example-group-save',{id:editor.id,token:editor.token,body:editor.body,members:editor.members.map(m=>({id:m.id,example_id:m.example_id,role:m.role})),_language:editor.language_id});committed=saved;dirty=false;if(creating){chosen.clear();selecting=false;selectedState();}editor=null;groupDialog.close();await refreshed();return saved;}catch(error){if(committed){corporiumStatus((globalThis.CorporiumI18n?.f("990b2dbc127619",()=>[error.message])??'例句组已保存，但界面刷新失败：'+error.message+'。请重新读取。'));return committed;}$('example-group-error').textContent=error.message;return null;}finally{busy=false;$('example-group-form').inert=false;$('example-group-save').disabled=false;}}
 $('example-group-form').onsubmit=e=>{e.preventDefault();void saveEditor();};
 groupDialog.addEventListener('cancel',e=>{if(busy){e.preventDefault();return;}guardDialogDiscard(e,dirty,(globalThis.CorporiumI18n?.f("bb62e897591e1b",()=>[])??'放弃尚未保存的例句组设置？'));});
 groupDialog.querySelector('.close').onclick=e=>{e.preventDefault();if(busy)return;if(groupDialog.dispatchEvent(new Event('cancel',{cancelable:true})))groupDialog.close();};
 groupDialog.addEventListener('close',()=>{dirty=false;editor=null;editorRequest++;addRequest++;});
 $('example-group-dissolve').onclick=safe(async()=>{if(!editor||editor.references)return;const current=editor;if(!await corporiumConfirm((globalThis.CorporiumI18n?.f("9db7b404ab494e",()=>[])??'解散这个例句组？所有独立例句及原有关联保留，可撤销。')))return;busy=true;try{await request('example-group-delete',{id:current.id,token:current.token,confirmed:true,_language:current.language_id});dirty=false;groupDialog.close();await refreshed();}finally{busy=false;}});
 async function findMembers(page=1){const owner=editor,seq=++addRequest;const data=await request('example-library?'+new URLSearchParams({language:owner.language_id,source:'independent',q:$('example-group-add-query').value,page}));if(editor!==owner||seq!==addRequest)return;$('example-group-add-results').innerHTML=data.items.map(e=>`<div class="example-group-candidate"><span class="preserve-lines">${memberPreview({record:{body:e.body}},owner.language_id)}</span><button type="button" data-group-add="${esc(e.id)}" ${owner.members.some(m=>m.example_id===e.id)?'disabled':''}>${owner.members.some(m=>m.example_id===e.id)?(globalThis.CorporiumI18n?.f("5b7c639e792c55",()=>[])??'已在组内'):(globalThis.CorporiumI18n?.f("ded6a94e4e9ea3",()=>[])??'加入')}</button></div>`).join('')||(globalThis.CorporiumI18n?.f("d898d01a06a49c",()=>[])??'<p class="empty">没有符合条件的独立例句。</p>');topPagination($('example-group-add-pages'),data.page,data.pages,findMembers);$('example-group-add-results').querySelectorAll('[data-group-add]').forEach(b=>b.onclick=()=>{collect();const e=data.items.find(x=>x.id===b.dataset.groupAdd);owner.members.push({example_id:e.id,role:'',record:{body:e.body}});dirty=true;b.disabled=true;b.textContent=(globalThis.CorporiumI18n?.f("056122a94de2a9",()=>[])??'已在组内');drawMembers();});}
 $('example-group-add-search').onclick=safe(()=>findMembers());$('example-group-add-query').onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing){e.preventDefault();$('example-group-add-search').click();}};
 $('example-group-new-sentence').onclick=safe(async()=>{const g=dirty?await saveEditor():editor;if(!g)return;const lid=g.language_id,token=g.token,id=g.id;dirty=false;groupDialog.close();await beginSentenceDraft({kind:'independent',language_id:lid,example_group:id,example_group_token:token,onSaved:()=>open(id,lid)});});
 document.addEventListener('click',e=>{const button=e.target.closest('[data-group-manage]');if(button)void safe(()=>open(button.dataset.groupManage,button.dataset.language))();});
 let groupPicking=false,pickedGroups=new Map();const tabs=document.createElement('div');tabs.className='example-group-picker-tabs';tabs.innerHTML=(globalThis.CorporiumI18n?.f("6103c192f41b3f",()=>[])??'<button type="button" id="survey-pick-single" aria-pressed="true">单句</button><button type="button" id="survey-pick-groups" aria-pressed="false">例句组</button>');$('survey-picker').querySelector('h2').after(tabs);
 const pickFooter=document.createElement('div');pickFooter.className='example-group-selection';pickFooter.hidden=true;pickFooter.innerHTML=(globalThis.CorporiumI18n?.f("2b215aaa201001",()=>[])??'<span id="survey-group-picked" role="status"></span><button type="button" id="survey-group-confirm" class="primary">引用所选整组</button>');$('survey-picker').append(pickFooter);let confirmGroups=null;
 function pickerMode(value){groupPicking=value;pickSequence++;pickedGroups.clear();pickFooter.hidden=!value;for(const id of ['survey-picker-text-query','survey-picker-text','survey-picker-source'])$(id).hidden=value;$('survey-pick-single').setAttribute('aria-pressed',String(!value));$('survey-pick-groups').setAttribute('aria-pressed',String(value));$('survey-picker-search').click();}
 $('survey-pick-single').onclick=()=>pickerMode(false);$('survey-pick-groups').onclick=()=>pickerMode(true);$('survey-picker').addEventListener('close',()=>{pickSequence++;pickedGroups.clear();});
 function pickCount(){const list=[...pickedGroups.values()];$('survey-group-picked').textContent=(globalThis.CorporiumI18n?.f("4d56ba02bd2d7f",()=>[list.length,new Set(list.flatMap(g=>g.members.map(m=>m.example_id))).size])??'已选 '+list.length+' 组 · '+new Set(list.flatMap(g=>g.members.map(m=>m.example_id))).size+' 句（去重）');$('survey-group-confirm').disabled=!list.length;}
 async function pick(nid,state,confirm,page=1){confirmGroups=confirm;const seq=++pickSequence,lid=activeLanguage;$('survey-picker-results').textContent=(globalThis.CorporiumI18n?.f("0abbe023cf20ea",()=>[])??'正在检索例句组…');$('survey-group-confirm').disabled=true;try{const data=await request('example-groups-library?'+new URLSearchParams({language:lid,group_filter:'groups',q:$('survey-picker-query').value,survey_node:nid,page}));if(seq!==pickSequence||!groupPicking||!$('survey-picker').open||lid!==activeLanguage)return;const cited=new Set(data.cited_ids||[]);$('survey-picker-results').innerHTML=data.items.map(e=>{const g=e.group;return (globalThis.CorporiumI18n?.f("80597ec2dc914c",()=>[esc(g.id),pickedGroups.has(g.id)?'checked':'',cited.has(g.id)||!g.members.length?'disabled':'',esc(groupName(g)),g.members.length,cited.has(g.id)?(globalThis.CorporiumI18n?.f("73119d595b3333",()=>[])??' · 本题已引用'):'',g.body.context?`<p class="preserve-lines">${esc(g.body.context)}</p>`:'',g.members.map((m,i)=>`<div class="example-group-example"><span class="example-group-mark" data-copy-label="${esc(number(g.body.numbering,i))}" data-copy-role="${esc(m.role||'')}" title="${m.record?.library_number?(globalThis.CorporiumI18n?.f("b3d57a02ca9c53",()=>[esc(m.record.library_number)])??'独立例句 '+esc(m.record.library_number)):''}">${esc(memberMark(g,m,i))}</span><div>${readonlySentence(m,g.language_id)}</div></div>`).join('')])??`<section class="example-group-candidate-group"><label class="example-group-pick"><input type="checkbox" data-pick-example-group="${esc(g.id)}" ${pickedGroups.has(g.id)?'checked':''} ${cited.has(g.id)||!g.members.length?'disabled':''}><strong>${esc(groupName(g))}</strong><small>${g.members.length} 句${cited.has(g.id)?' · 本题已引用':''}</small></label><details><summary>查看成员与语境</summary>${g.body.context?`<p class="preserve-lines">${esc(g.body.context)}</p>`:''}${g.members.map((m,i)=>`<div class="example-group-example"><span class="example-group-mark" data-copy-label="${esc(number(g.body.numbering,i))}" data-copy-role="${esc(m.role||'')}" title="${m.record?.library_number?'独立例句 '+esc(m.record.library_number):''}">${esc(memberMark(g,m,i))}</span><div>${readonlySentence(m,g.language_id)}</div></div>`).join('')}</details></section>`);}).join('')||(globalThis.CorporiumI18n?.f("37021cdcd1a560",()=>[])??'<p class="empty">没有符合条件的独立例句组。</p>');$('survey-picker-results').querySelectorAll('[data-pick-example-group]').forEach(c=>c.onchange=()=>{const g=data.items.find(e=>e.id===c.dataset.pickExampleGroup).group;if(c.checked)pickedGroups.set(g.id,g);else pickedGroups.delete(g.id);pickCount();});topPagination($('survey-picker-pages'),data.page,data.pages,p=>pick(nid,state,confirm,p));pickCount();}catch(error){if(seq===pickSequence){$('survey-picker-results').textContent=(globalThis.CorporiumI18n?.f("ef2a37b00ecb80",()=>[])??'检索未完成，请重试。');$('survey-picker-pages').replaceChildren();}throw error;}}
 $('survey-group-confirm').onclick=safe(async()=>{requireSaved();const groups=[...pickedGroups.values()].map(g=>({id:g.id,token:g.token}));if(!groups.length)return;$('survey-group-confirm').disabled=true;try{await confirmGroups(groups);pickedGroups.clear();}finally{$('survey-group-confirm').disabled=false;}});
 function noteHTML(note,markup){if(!note)return '';return `${note.judgment?(globalThis.CorporiumI18n?.f("30b32fdfb58cd1",()=>[esc(note.judgment)])??`<div>本处判断：${esc(note.judgment)}</div>`):''}${note.judges?.length?(globalThis.CorporiumI18n?.f("d518ca45464ace",()=>[note.judges.map(id=>esc(window.CorporiumExampleGroups.people?.find(p=>p.id===id)?.name||(globalThis.CorporiumI18n?.f("7be9a3ca1e4ef0",()=>[])??'已删除'))).join('、')])??`<div>判断者：${note.judges.map(id=>esc(window.CorporiumExampleGroups.people?.find(p=>p.id===id)?.name||'已删除')).join('、')}</div>`):''}${note.context?.length?`<div class="survey-rich">${markup(note.context)}</div>`:''}${note.notes?.length?`<div class="survey-rich">${markup(note.notes)}</div>`:''}`;}
 function survey(g,e,markup,people=[]){window.CorporiumExampleGroups.people=people;return groupHTML(g,null,e,markup);}
 function mountSurvey(holder,items,readVersion){
  for(const e of items){if(e.kind!=='independent-group'||!e.record)continue;
   const evidence=holder.querySelector('[data-survey-evidence="'+CSS.escape(e.id)+'"]');if(!evidence)continue;
   evidence.classList.add('survey-group-evidence');
   evidence.querySelector(':scope>.entry-head>div')?.classList.add('ui-controls','ui-controls--compact','example-group-header-actions');
   mountContext(evidence.querySelector(':scope>.example-group'),e.record.body,readVersion,'survey-'+e.id);
  }
  pruneContextViews();
 }

 window.CorporiumExampleGroups={open,number,survey,pick,mountSurvey,requireContextSaved,contextVersion:()=>contextVersion,revealCreated,loadLibrary:loadGroupedLibrary,
  displayedSearch:()=>libraryView?.key,pages:()=>libraryView?.pages||1,
  selectedRecords:()=>[...chosen.values()].filter(e=>activeLanguage==='all'||e.language_id===activeLanguage).sort((a,b)=>(a.ordering||0)-(b.ordering||0)).map(e=>({kind:'independent',id:e.id})),
  restoreSort(value){if(value&&sortSelect.value!==value)setLibrarySort(value);},
  pickerActive:()=>groupPicking,paintNotes(e,markup){const card=document.querySelector('[data-survey-evidence="'+CSS.escape(e.id)+'"]');if(card)for(const el of card.querySelectorAll('[data-group-note-view]'))el.innerHTML=noteHTML(e.body.member_notes?.[el.dataset.groupNoteView],markup);}};
 // Align the group label with the actual IPA/first content line after the
 // shared tools, media and loaded fonts have taken their final positions.
 let alignFrame=0;function alignLabels(){alignFrame=0;const writes=[];for(const row of document.querySelectorAll('.example-group-example')){
  const card=row.closest('.example-group-member')||row;
  if(card.closest('[hidden], [inert]')||card.checkVisibility&&!card.checkVisibility({contentVisibilityAuto:true}))continue;
  const box=card.getBoundingClientRect();if(box.top>innerHeight*2||box.bottom < -innerHeight)continue;
  const mark=row.querySelector(':scope>.example-group-mark'),anchor=row.querySelector('.judgment-anchor,.ipa,.words,.translation');if(!mark||!anchor||!row.getClientRects().length)continue;const top=Math.max(0,anchor.getBoundingClientRect().top-row.getBoundingClientRect().top);if(Math.abs((parseFloat(mark.style.paddingTop)||0)-top)>.5)writes.push([mark,top]);}for(const [mark,top]of writes)mark.style.paddingTop=top+'px';}
 const scheduleAlign=()=>{if(!alignFrame)alignFrame=requestAnimationFrame(alignLabels);};new MutationObserver(scheduleAlign).observe(main,{childList:true,subtree:true});new ResizeObserver(scheduleAlign).observe(main);new MutationObserver(scheduleAlign).observe($('survey-picker-results'),{childList:true,subtree:true});new ResizeObserver(scheduleAlign).observe($('survey-picker-results'));window.addEventListener('resize',scheduleAlign);window.addEventListener('scroll',scheduleAlign,true);document.fonts?.ready.then(scheduleAlign);document.fonts?.addEventListener('loadingdone',scheduleAlign);
 const previousUndo=undoCommand;undoCommand=async function(...args){requireContextSaved();if(groupDialog.open){await corporiumAlert((globalThis.CorporiumI18n?.f("6e13da27fb2f6e",()=>[])??'请先保存或取消例句组设置，再撤销或重做。'));return;}return previousUndo(...args);};
 const previousLanguage=switchLanguage;switchLanguage=async function(lid){requireContextSaved();await previousLanguage(lid);chosen.clear();selecting=false;selectedState();};
 const previousWorkspace=setWorkspace;setWorkspace=async function(name){if(name!==workspace)requireContextSaved();return previousWorkspace(name);};
 const previousHome=showHome;showHome=async function(...args){requireContextSaved();return previousHome(...args);};
 const previousFlushNotes=window.corporiumFlushNotes;window.corporiumFlushNotes=async function(...args){requireContextSaved();return previousFlushNotes?.(...args);};
 window.addEventListener('beforeunload',e=>{if(anyContextDirty()||groupDialog.open&&(dirty||busy)){e.preventDefault();e.returnValue='';}});
})();
