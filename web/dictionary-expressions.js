/* Sense-owned expression chips and independent local drafts. No research writes on navigation. */
(()=>{
 'use strict';
 const ui=(zh,en)=>globalThis.CorporiumI18n?.ui(zh,en)??zh;
 const title=()=>ui('搭配与表达','Collocations & expressions');
 const categories={unspecified:()=>ui('未分类','Unclassified'),collocation:()=>ui('搭配','Collocation'),fixed:()=>ui('固定表达','Fixed expression'),idiom:()=>ui('习语','Idiom'),pattern:()=>ui('表达格式','Pattern'),other:()=>ui('其他','Other')};
 const ICONS={
  grip:'<svg class="expression-svg" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true" focusable="false"><circle cx="5.5" cy="3.5" r="1.25"/><circle cx="10.5" cy="3.5" r="1.25"/><circle cx="5.5" cy="8" r="1.25"/><circle cx="10.5" cy="8" r="1.25"/><circle cx="5.5" cy="12.5" r="1.25"/><circle cx="10.5" cy="12.5" r="1.25"/></svg>',
  close:'<svg class="expression-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>',
  stats:'<svg class="expression-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><line x1="18" y1="20" x2="18" y2="10"/><line x1="12" y1="20" x2="12" y2="4"/><line x1="6" y1="20" x2="6" y2="14"/></svg>',
  chevron:'<svg class="expression-svg expression-chevron" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="M4.25 6.25 8 10l3.75-3.75"/></svg>'
 };
 const mounts=new Map(),cards=new WeakMap(),sessions=new Set();let saving=false,sessionSequence=0,pickTicket=0;
 const node=(tag,cls='',text)=>{const n=document.createElement(tag);n.className=cls;if(text!==undefined)n.textContent=text;return n;};
 const button=(label,run,cls='')=>{const b=node('button',cls,label);b.type='button';b.onclick=run?dictSafe(run):null;return b;};
 const row=()=>node('div','expression-actions ui-controls ui-controls--compact');
 const query=(path,lid,data={})=>originalApi(path+'?'+new URLSearchParams({language:lid,...data}));
 const help=text=>node('p','ui-help',text);
 const plainPreview=e=>[e.preview||e.title||'',e.translation||''].filter(Boolean).join(' — ')||e.record_id;
 const formText=(value,lid)=>{const n=node('span','dictionary-wordform expression-form');n.innerHTML=rich(value||'');applyLanguageTypography(n,JSON.parse(languageList.find(l=>l.id===lid)?.metadata||'{}'));return n;};
 const scopes=x=>(x.body?.usages||[]).flatMap((u,i)=>(u.senses||[]).map((s,j)=>{
  const code=`${i+1}.${j+1}`,gloss=s.short_gloss||s.definition||ui('义项','Sense');
  return {usage_id:u.id,sense_id:s.id,code,gloss,label:`${code} ${gloss}`};
 }));
 const key=o=>(o.usage_id||'')+'|'+(o.sense_id||'');
 const same=(a,b)=>a.target_id===b.target_id&&key(a)===key(b);
 const pending=()=>saving||[...sessions].some(s=>s.loading||s.busy);
 const changed=()=>[...sessions].some(s=>s.needsDiscard());
 const inHost=host=>[...sessions].filter(s=>s.state?.host===host);
 function requireSaved(){if(pending()||changed())throw Error(ui('请先保存或取消搭配与表达的修改。','Save or cancel the expression changes first.'));}
 function guard(){requireSaved();for(const s of [...sessions])s.close(false);}
 async function commit(path,value){requireSaved();saving=true;let committed=false;try{await originalApi(path,value);committed=true;window.corporiumInvalidateViews?.();await window.corporiumRefreshUndoState?.();await refresh();}catch(e){if(committed)throw Error(ui('数据已保存，但刷新失败：','Data saved, but refresh failed: ')+e.message);throw e;}finally{saving=false;}}
 function menuAt(target,label,actions){const r=target.getBoundingClientRect();CorporiumContextMenus.open({target,title:label,actions,focus:target,valid:()=>target.isConnected},{x:r.left,y:r.bottom});}
 async function open(value,state,anchor=null,addedOwner=null){
  if(saving)throw Error(ui('正在保存，请稍候。','Saving. Please wait.'));
  const existing=value?.id&&[...sessions].find(s=>s.id===value.id);
  if(existing){await existing.ready;if(addedOwner)await existing.addOwner(addedOwner);existing.focus();return;}
  const session=createSession(state,value?.id);sessions.add(session);
  session.ready=session.load(value,state,anchor,addedOwner);
  try{await session.ready;}catch(e){session.close(false);throw e;}
 }
 function createSession(initialState,initialId){
 let editing=null,current=null,dirty=false,busy=false,loading=true,closed=false,openSequence=0,dragging=null,suppressMoveClick=false;
 const uid='expression-'+(++sessionSequence),events=new AbortController();
 const session={get id(){return editing?.id||initialId;},get state(){return current?.state||initialState;},get origin(){return current?.origin;},get anchor(){return current?.anchor;},get loading(){return loading;},get busy(){return busy;},get editor(){return editor;},needsDiscard,close:closeEditor,load,focus:()=>revealField(),read:()=>dirty||editing&&!editing.id?readDraft():null,
  lock(value){busy=value;editor.inert=value;save.disabled=cancel.disabled=value;},fail(message){error.textContent=message;},get changed(){return dirty;},addOwner:owner=>current?.addOwner?.(owner)};
 const pickLocal=(kind,lid,choose)=>pick(kind,lid,async value=>{if(closed)return;await choose(value);},()=>{if(!closed)revealField();});
 function closeEditor(focus=true){
  clearDrag();events.abort();closed=true;loading=false;sessions.delete(session);draftForm.remove();
  ++openSequence;const previous=current;current=null;editing=null;dirty=false;editor.remove();
  if(previous){
   previous.state.editorSlot.hidden=!previous.state.editorSlot.childElementCount;
   if(previous.anchor){
    if(previous.state!==previous.origin)previous.origin.items.insertBefore(previous.anchor,previous.next?.parentElement===previous.origin.items?previous.next:null);
    previous.anchor.classList.remove('is-editing-source');
    previous.anchor.removeAttribute('aria-current');
    previous.anchor.removeAttribute('aria-controls');
    previous.anchor.setAttribute('aria-expanded',String(previous.anchorWasExpanded));
    const info=previous.anchor.querySelector('.expression-card-info');
    if(info)info.hidden=previous.anchor.getAttribute('aria-expanded')!=='true';
   }
   if(focus)(previous.anchor?.isConnected?previous.anchor:previous.state.root.querySelector('[data-expression-add],button'))?.focus({preventScroll:true});
  }
 }
 const editor=node('section','expression-inline-editor ui-controls'),headBar=node('header','expression-edit-head'),body=node('div','expression-editor-body'),footer=node('div','expression-footer ui-action-row ui-controls'),error=node('p','ui-help expression-alert'),ownerHint=node('p','ui-help expression-status');
 // Associate fields with a separate form: DOM nesting must not make expression
 // constraints or input values part of the dictionary entry's native form.
 const draftForm=node('form');draftForm.id=uid+'-form';draftForm.hidden=true;draftForm.onsubmit=e=>{e.preventDefault();void submit();};document.body.append(draftForm);
 editor.id=uid+'-editor';editor.setAttribute('aria-label',ui('编辑搭配与表达','Edit collocations and expressions'));editor.dataset.inlineMessage='true';error.setAttribute('role','alert');
 ownerHint.hidden=true;ownerHint.setAttribute('role','status');
 const save=button(ui('保存表达','Save expression'),submit,'primary'),cancel=button(ui('取消修改','Cancel changes'),async()=>{if(busy||saving)return;if(needsDiscard()&&!await corporiumConfirm(ui('放弃尚未保存的表达修改？','Discard unsaved expression changes?')))return;closeEditor();});footer.append(save,cancel);editor.append(headBar,body,ownerHint,error,footer);
 function updateOwnerHint(){
  const seen=new Set();let duplicate=false;
  for(const o of editing?.owners||[]){if(!o.usage_id||!o.sense_id)continue;const id=JSON.stringify([o.target_id,o.usage_id,o.sense_id]);if(seen.has(id))duplicate=true;seen.add(id);}
  ownerHint.hidden=!duplicate;ownerHint.textContent=duplicate?ui('重复选择了同一义项；保存时将合并为一处，保留所有不同的本处说明。','This sense is selected more than once. Saving will combine the links and keep all distinct local notes.'):'';
 }
 for(const event of ['input','change'])editor.addEventListener(event,e=>{dirty=true;error.textContent='';e.target.removeAttribute('aria-invalid');updateOwnerHint();current?.syncTabBadges?.();e.stopPropagation();});
 editor.addEventListener('keydown',e=>{if(e.key==='Escape'){e.preventDefault();e.stopPropagation();cancel.click();}else if(e.key==='Enter'&&(e.ctrlKey||e.metaKey)){e.preventDefault();e.stopPropagation();save.click();}else if(e.key==='Enter'&&e.target.matches('input'))e.preventDefault();});
 function field(parent,label,value,keyName,{area=false,options=null,research=false}={}){
  const l=node('label','ui-label expression-field'),caption=node('span','ui-label expression-field-caption',label),input=node(area?'textarea':options?'select':'input');
  if(area)input.rows=1;if(options)for(const [id,name]of options)input.add(new Option(name,id));input.value=value||'';
  input.dataset.expressionField=keyName;input.setAttribute('aria-label',label);l.append(caption,input);parent.append(l);
  input.setAttribute('form',draftForm.id);
  if(research){applyLanguageTypography(input,JSON.parse(languageList.find(l=>l.id===editing.language_id)?.metadata||'{}'));if(keyName==='form')input.classList.add('dictionary-wordform');}
  return input;
 }
 function ownerScope(parent,o,record){
  const sel=field(parent,ui('归属义项','Sense'),o.sense_id?key(o):'','owner-scope',{options:[['',ui('请选择义项','Choose a sense')],...scopes(record).map(s=>[key(s),s.label])]});sel.required=true;
  sel.onchange=()=>{[o.usage_id,o.sense_id]=sel.value?sel.value.split('|'):['',''];};return sel;
 }
 function clearDrag(){const old=dragging;dragging=null;if(old){cancelAnimationFrame(old.frame);if(old.handle.hasPointerCapture(old.pointer))old.handle.releasePointerCapture(old.pointer);}document.querySelectorAll('.expression-drop-target').forEach(n=>n.classList.remove('expression-drop-target'));editor.classList.remove('expression-dragging');}
 function dragTarget(d){
  const hit=document.elementFromPoint(d.x,d.y),root=hit?.closest('[data-expression-section]')||hit?.closest('.lex-sense-view,[data-morpheme-sense]')?.querySelector('[data-expression-section]');
  d.target=(mounts.get(current?.state.host)?.states||[]).find(s=>s.root===root&&s.scope.sense_id);
  document.querySelectorAll('.expression-drop-target').forEach(n=>{if(n!==d.target?.root)n.classList.remove('expression-drop-target');});d.target?.root.classList.add('expression-drop-target');
 }
 function dragFrame(){const d=dragging;if(!d?.moved)return;if(current!==d.edit||!d.handle.isConnected){clearDrag();return;}
  const area=d.scroll,r=area===document.scrollingElement?{top:0,bottom:innerHeight}:area.getBoundingClientRect();
  const headers=[$('app-bar'),$('workspace-toolbar'),editor.closest('form')?.querySelector(':scope>.lx-formhead'),current.state.host.querySelector(':scope>.reading-index')];
  const top=Math.max(r.top,...headers.filter(n=>n&&['sticky','fixed'].includes(getComputedStyle(n).position)).map(n=>n.getBoundingClientRect().bottom));const bottom=Math.min(r.bottom,innerHeight-($('app-status')?.offsetHeight||0));
  if(d.y<top+36)area.scrollTop-=14;else if(d.y>bottom-36)area.scrollTop+=14;dragTarget(d);d.frame=requestAnimationFrame(dragFrame);
 }
 function startDrag(e,handle){if(e.button!==0||busy||saving||!editing.owners.includes(current.primary))return;e.preventDefault();clearDrag();suppressMoveClick=false;
  let scroll=handle.parentElement;while(scroll&&(!/(auto|scroll)/.test(getComputedStyle(scroll).overflowY)||scroll.scrollHeight<=scroll.clientHeight))scroll=scroll.parentElement;
  dragging={edit:current,handle,pointer:e.pointerId,startX:e.clientX,startY:e.clientY,x:e.clientX,y:e.clientY,scroll:scroll||document.scrollingElement};handle.setPointerCapture(e.pointerId);handle.focus({preventScroll:true});
 }
 document.addEventListener('pointermove',e=>{const d=dragging;if(!d||d.pointer!==e.pointerId)return;d.x=e.clientX;d.y=e.clientY;if(!d.moved&&Math.hypot(d.x-d.startX,d.y-d.startY)<5)return;e.preventDefault();if(!d.moved){d.moved=true;editor.classList.add('expression-dragging');d.frame=requestAnimationFrame(dragFrame);}dragTarget(d);},{signal:events.signal});
 document.addEventListener('pointerup',e=>{const d=dragging;if(!d){if(suppressMoveClick)setTimeout(()=>suppressMoveClick=false,0);return;}if(d.pointer!==e.pointerId)return;const target=d.target,moved=d.moved;clearDrag();if(moved){suppressMoveClick=true;setTimeout(()=>suppressMoveClick=false,0);if(target)moveDraft(target);}},{signal:events.signal});
 document.addEventListener('pointercancel',clearDrag,{signal:events.signal});document.addEventListener('keydown',e=>{if(dragging&&e.key==='Escape'){e.preventDefault();e.stopImmediatePropagation();suppressMoveClick=true;clearDrag();}},{capture:true,signal:events.signal});
 function moveDraft(state){
  if(!current||busy||saving||state.host!==current.state.host||!state.scope.sense_id||!editing.owners.includes(current.primary))return;
  const owner=current.primary;if(same(owner,{target_id:state.target.id,...state.scope}))return;
  owner.usage_id=state.scope.usage_id;owner.sense_id=state.scope.sense_id;
  const oldSlot=current.state.editorSlot;
  current.state=state;
  if(current.anchor)state.items.append(current.anchor);
  state.editorSlot.hidden=false;state.editorSlot.append(editor);
  oldSlot.hidden=!oldSlot.childElementCount;dirty=true;error.textContent='';updateOwnerHint();describeGrip(state.scope);current.grip.focus({preventScroll:true});revealField(current.grip);
 }
 function describeGrip(scope){
  const senseText=scope.label||ui('待归属义项','Awaiting a sense');
  const label=ui('拖到另一义项；点击选择归属','Drag to another sense; click to choose a sense')+' · '+senseText;
  current.grip.title=label;current.grip.setAttribute('aria-label',label);
  if(current.senseChipText)current.senseChipText.textContent=senseText;
  if(current.senseChip){
   const chipLabel=ui('归属义项：','Assigned sense: ')+senseText+ui('（点击切换）',' (click to change)');
   current.senseChip.title=chipLabel;current.senseChip.setAttribute('aria-label',chipLabel);
  }
 }
 async function chooseSource(kind,state){
  await pickLocal(kind,state.target.language_id,async value=>{
   if(dirty&&!await corporiumConfirm(ui('替换当前尚未保存的表达草稿？','Replace the current unsaved expression draft?')))return;
   closeEditor(false);
   if(kind==='expression')await open(value,state,null,{target_id:state.target.id,usage_id:state.scope.usage_id,sense_id:state.scope.sense_id});
   else await open({language_id:state.target.language_id,reference_id:value.id,display_form:value.headword,display_meaning:'',category:'fixed',owners:[{target_id:state.target.id,usage_id:state.scope.usage_id,sense_id:state.scope.sense_id}],evidence:[],writings:[],tags:[]},state);
  });
 }
 function revealField(input=body.querySelector('textarea,select')){
  if(!input)return;
  if(!editor.getClientRects().length)editor.closest('#lexeme-editor,#morpheme-editor')?.querySelector('[data-lx-index="expressions"]')?.click();
  const target=input.closest('.expression-field')||input;
  const headers=[$('app-bar'),$('workspace-toolbar'),editor.closest('form')?.querySelector(':scope>.lx-formhead'),current?.state.host.querySelector(':scope>.reading-index')];
  const inset=Math.max(0,...headers.filter(Boolean).map(n=>{const s=getComputedStyle(n),r=n.getBoundingClientRect();return ['sticky','fixed'].includes(s.position)&&r.height?(parseFloat(s.top)||0)+r.height:0;}));
  target.style.scrollMarginBlockStart=(inset+(parseFloat(getComputedStyle(body).rowGap)||0))+'px';
  input.focus({preventScroll:true});target.scrollIntoView({block:'nearest',behavior:'instant'});
 }
 async function load(value,state,anchor=null,addedOwner=null){
  const inParent=Boolean(state.host.closest('#lexeme-form,#morpheme-form'));
  if(!inParent&&($('lexeme-editor').open&&lexemeDirty||window.corporiumMorphemeDirty?.()))throw Error(ui('请先保存或取消当前词典条目的修改。','Save or cancel the current dictionary entry changes first.'));
  const ticket=++openSequence,targetRecord=state.target;
  if(value?.id)value=await query('dictionary-expression',targetRecord.language_id,{id:value.id});
  if(addedOwner&&!value.owners.some(o=>same(o,addedOwner)))value.owners.push(addedOwner);
  const draft=value?structuredClone(value):{language_id:targetRecord.language_id,form:'',meaning:'',category:'unspecified',owners:[{target_id:targetRecord.id,headword:targetRecord.headword||targetRecord.form,usage_id:state.scope.usage_id,sense_id:state.scope.sense_id,notes:''}],evidence:[],writings:[],tags:[]};
  const records=new Map(await Promise.all([...new Set(draft.owners.map(o=>o.target_id))].map(async id=>[id,await query('lexeme',draft.language_id,{id})])));
  const types=(await query('writing-types',draft.language_id,{lexical_language:draft.language_id})).items||[];
  if(closed||ticket!==openSequence||!state.root.isConnected){closeEditor(false);return;}
  const isNew=!anchor;
  current={state,anchor,isNew,origin:state,next:anchor?.nextSibling||null,anchorWasExpanded:anchor?.getAttribute('aria-expanded')==='true',initial:structuredClone(draft),addedOwner:!!addedOwner};
  editing=draft;dirty=!!addedOwner;error.textContent='';headBar.replaceChildren();body.replaceChildren();
  editor.classList.toggle('is-in-parent',inParent);
  save.className=inParent?'expression-save-secondary':'primary';
  if(anchor){
   anchor.classList.add('is-editing-source');
   anchor.setAttribute('aria-current','true');
   const info=anchor.querySelector('.expression-card-info');if(info)info.hidden=true;
   anchor.setAttribute('aria-expanded','true');anchor.setAttribute('aria-controls',editor.id);
  }
  state.editorSlot.hidden=false;state.editorSlot.append(editor);
  const primary=draft.owners.find(o=>same(o,{target_id:targetRecord.id,...state.scope}))||draft.owners.find(o=>o.target_id===targetRecord.id)||draft.owners[0];
  current.primary=primary;

  // 1. Header Bar: Drag grip + mode title + clickable sense pill | Link source menu (new only)
  const openMoveMenu=trigger=>menuAt(trigger,ui('移动到义项','Move to sense'),(mounts.get(current.state.host)?.states||[]).filter(s=>s.scope.sense_id).map(s=>({id:'expression-move-'+s.scope.sense_id,label:s.scope.label,disabled:same(primary,{target_id:s.target.id,...s.scope}),run:()=>moveDraft(s)})));
  const identity=node('div','expression-edit-identity ui-controls ui-controls--compact'),headActions=row();
  headBar.append(identity,headActions);
  const grip=button('',()=>{if(suppressMoveClick)return;openMoveMenu(grip);},'expression-grip ui-icon-button');
  grip.innerHTML=ICONS.grip;grip.setAttribute('aria-haspopup','menu');
  grip.onpointerdown=e=>startDrag(e,grip);grip.onlostpointercapture=()=>{if(dragging?.handle===grip)clearDrag();};
  const modeLabel=node('span','ui-label expression-edit-mode',draft.id?ui('编辑表达','Edit expression'):ui('新建表达','New expression'));
  const senseChip=button('',()=>openMoveMenu(senseChip),'expression-sense-chip'),senseChipText=node('span','expression-sense-chip-text');
  senseChip.setAttribute('aria-haspopup','menu');senseChip.append(senseChipText);senseChip.insertAdjacentHTML('beforeend',ICONS.chevron);
  current.grip=grip;current.senseChip=senseChip;current.senseChipText=senseChipText;
  identity.append(grip,modeLabel,senseChip);
  describeGrip(state.scope);
  if(!draft.id){
   const source=button(ui('引用 ▾','Link ▾'),()=>menuAt(source,ui('引用表达','Link an expression'),[
    {id:'expression-source-existing',label:ui('引用已有','Link existing'),run:()=>chooseSource('expression',current.state)},
    {id:'expression-source-entry',label:ui('引用固定表达词条','Link expression entry'),run:()=>chooseSource('reference',current.state)}
   ]),'expression-source');
   headActions.append(source);
  }

  // 2. Primary Core Pair (Expression Form & Meaning side-by-side) + Subordinate Writings
  const core=node('div','expression-core-section');body.append(core);
  if(draft.reference_id){
   const reference=node('div','expression-reference');
   reference.append(formText(draft.display_form,draft.language_id),help(draft.display_meaning),help(ui('形式与释义跟随引用的固定表达词条。','Form and meaning follow the referenced expression entry.')));
   core.append(reference);
  }else{
   const pair=node('div','expression-core-pair');core.append(pair);
   field(pair,ui('表达形式','Expression form'),draft.form,'form',{area:true,research:true});
   field(pair,ui('释义','Meaning'),draft.meaning,'meaning',{area:true});
  }
  const writingsWrap=node('div','expression-writings-block'),writings=node('div','expression-writings'),writingAddRow=row();
  writingsWrap.append(writings,writingAddRow);core.append(writingsWrap);
  function paintWritings(){
   writings.replaceChildren();
   for(const w of draft.writings){
    const r=node('div','expression-writing-row ui-controls');
    const type=field(r,ui('书写类型','Writing type'),w.type_id,'writing-type',{options:types.map(t=>[t.id,t.name])});
    const value=field(r,ui('书写内容','Writing'),w.text,'writing-text',{research:true});
    const font=()=>value.style.fontFamily=rowFontCSS(types.find(t=>t.id===type.value)?.font||'@global');
    type.onchange=()=>{w.type_id=type.value;font();};font();value.oninput=()=>w.text=value.value;
    const remove=button('',()=>{draft.writings.splice(draft.writings.indexOf(w),1);dirty=true;paintWritings();},'ui-icon-button expression-remove-btn');
    remove.innerHTML=ICONS.close;const rmLabel=ui('移除书写形式','Remove writing');remove.setAttribute('aria-label',rmLabel);remove.title=rmLabel;
    r.append(remove);writings.append(r);
   }
  }
  writingAddRow.append(button(ui('＋ 书写形式','＋ Writing'),()=>{
   if(!types.length)throw Error(ui('请先在管理中建立书写类型。','Create a writing type in Management first.'));
   draft.writings.push({type_id:types[0].id,text:''});dirty=true;paintWritings();
   writings.lastElementChild?.querySelector('[data-expression-field="writing-text"]')?.focus({preventScroll:true});
  },'sense-add expression-writing-add'));
  paintWritings();

  // 3. Metadata Row: Compact Category + Flexible Usage Tags & Anchored Tag Sub-Panel
  const meta=node('div','expression-meta-row');body.append(meta);
  field(meta,ui('类别','Category'),draft.category,'category',{options:Object.entries(categories).map(([id,f])=>[id,f()])});
  const more=node('div','expression-tags'),tagTools=node('div','expression-actions expression-tag-bar ui-controls'),tagEditor=node('div','expression-tag-editor');
  meta.append(more);more.append(node('span','ui-label expression-field-caption',ui('使用标签','Usage tags')),tagTools);
  body.append(tagEditor);
  let activeTag=null;const tagButtons=new Map();
  const tagText=t=>[t.type,t.value||ui('待填写','Not filled')].filter(Boolean).join(' · ');
  function paintTagChip(chip,t){
   chip.replaceChildren();
   if(t.type){chip.append(node('span','expression-tag-type',t.type),node('span','expression-tag-sep','·'));}
   chip.append(node('span','expression-tag-val',t.value||ui('待填写','Not filled')));
   chip.title=[tagText(t),t.note].filter(Boolean).join(' — ');
  }
  function paintTags(focus=false){
   tagTools.replaceChildren();tagEditor.replaceChildren();tagButtons.clear();tagEditor.hidden=!activeTag;
   for(const t of draft.tags){
    const chip=button('',()=>{activeTag=activeTag===t?null:t;paintTags();tagButtons.get(t)?.focus({preventScroll:true});},'expression-tag-chip');
    paintTagChip(chip,t);
    chip.setAttribute('aria-expanded',String(activeTag===t));chip.setAttribute('aria-controls',uid+'-tag-fields');
    tagButtons.set(t,chip);tagTools.append(chip);
   }
   const add=button(ui('＋ 使用标签','＋ Usage tag'),()=>{activeTag={type:'register',value:'',note:''};draft.tags.push(activeTag);dirty=true;paintTags(true);},'sense-add expression-tag-add');
   tagTools.append(add);
   tagEditor.id=uid+'-tag-fields';if(!activeTag)return;
   const t=activeTag,r=node('div','expression-tag-fields'),actions=node('div','expression-actions ui-controls');tagEditor.append(r);
   for(const [k,zh,en]of [['type','标签类型','Tag type'],['value','标签内容','Tag value'],['note','标签说明','Tag note']]){
    const f=field(r,ui(zh,en),t[k],k);
    f.oninput=()=>{t[k]=f.value;paintTagChip(tagButtons.get(t),t);};
   }
   actions.append(
    button(ui('移除','Remove'),()=>{draft.tags.splice(draft.tags.indexOf(t),1);activeTag=null;dirty=true;paintTags();tagTools.lastElementChild.focus({preventScroll:true});},'expression-remove-btn'),
    button(ui('收起','Collapse'),()=>{activeTag=null;paintTags();tagButtons.get(t)?.focus({preventScroll:true});})
   );
   r.append(actions);
   if(focus)tagEditor.querySelector('[data-expression-field=value]').focus({preventScroll:true});
  }
  paintTags();

  // 4. Section tabs stay above the shared panel; content keeps its natural height.
  const sections=node('div','expression-more'),tabList=node('div','expression-section-tabs ui-controls ui-controls--compact'),panel=node('div','expression-section-panel');
  tabList.setAttribute('role','tablist');tabList.setAttribute('aria-label',ui('表达附加信息','Additional expression details'));
  panel.hidden=true;sections.append(tabList,panel);body.append(sections);
  let activePane=null,focusPane='notes';const tabs={},panes={},tabCounts={};
  function setTabStop(id){focusPane=id;for(const [key,tab]of Object.entries(tabs))tab.tabIndex=key===id?0:-1;}
  function setActivePane(id,toggle=true){
   activePane=toggle&&activePane===id?null:id;
   setTabStop(id);
   panel.hidden=!activePane;
   for(const [k,tab]of Object.entries(tabs)){
    const on=activePane===k;
    tab.setAttribute('aria-selected',String(on));
    tab.setAttribute('aria-expanded',String(on));
    panes[k].hidden=!on;
   }
  }
  current.openPane=id=>setActivePane(id,false);
  function addSection(id,label){
   const tab=button('',()=>setActivePane(id,true),'expression-tab-btn');
   tab.id=uid+'-tab-'+id;tab.dataset.expressionTab=id;tab.setAttribute('role','tab');tab.tabIndex=id===focusPane?0:-1;tab.setAttribute('aria-selected','false');tab.setAttribute('aria-expanded','false');tab.setAttribute('aria-controls',uid+'-pane-'+id);
   const text=node('span','expression-tab-label',label),badge=node('span','expression-tab-count ui-help');badge.hidden=true;
   tab.append(text,badge);tabList.append(tab);
   const pane=node('div','expression-section-pane');pane.id=uid+'-pane-'+id;pane.dataset.expressionPane=id;pane.setAttribute('role','tabpanel');pane.setAttribute('aria-labelledby',tab.id);pane.hidden=true;
   panel.append(pane);tabs[id]=tab;panes[id]=pane;tabCounts[id]=badge;return pane;
  }
  tabList.addEventListener('keydown',e=>{
   if(!['ArrowLeft','ArrowRight','Home','End'].includes(e.key))return;
   const list=Object.values(tabs),idx=list.indexOf(document.activeElement);if(idx<0)return;
   e.preventDefault();
   const next=e.key==='Home'?0:e.key==='End'?list.length-1:(idx+(e.key==='ArrowRight'?1:-1)+list.length)%list.length;
   setTabStop(Object.keys(tabs)[next]);list[next].focus();
  });

  // Register all 3 fixed tabs up front before populating panes so live badge counts never touch uninitialized tabs.
  const notesPane=addSection('notes',ui('来源与备注','Source & notes'));
  const ownersPane=addSection('owners',ui('共享到其他义项','Shared senses'));
  const evidencePane=addSection('evidence',ui('例证','Examples'));

  const notesGrid=node('div','expression-notes-grid');notesPane.append(notesGrid);
  const sourceInput=field(notesGrid,ui('来源','Source'),draft.source,'source');
  const local=field(notesGrid,ui('本处说明','Local note'),primary.notes,'owner-note');
  local.oninput=()=>primary.notes=local.value;
  const sharedNotesInput=field(notesGrid,ui('共享备注','Shared notes'),draft.notes,'notes',{area:true});

  const ownerRows=node('div','expression-owners-list'),ownerActions=row();
  ownersPane.append(help(ui('共享正文会同步到所有归属义项；本处说明各自保留。','Shared content updates all linked senses; each local note stays separate.')),ownerRows,ownerActions);
  function syncTabBadges(){
   const notesFilled=[sourceInput.value,local.value,sharedNotesInput.value].filter(v=>(v||'').trim()).length;
   const extraOwners=draft.owners.filter(o=>o!==primary).length;
   const evCount=draft.evidence.length;
   for(const [id,count]of [['notes',notesFilled],['owners',extraOwners],['evidence',evCount]]){
    if(!tabCounts[id]||!tabs[id])continue;
    tabCounts[id].textContent=String(count);tabCounts[id].hidden=!count;
    tabs[id].classList.toggle('has-content',count>0);
   }
  }
  current.syncTabBadges=syncTabBadges;

  async function paintOwners(){
   ownerRows.replaceChildren();
   for(const o of draft.owners.filter(o=>o!==primary)){
    let record=records.get(o.target_id);if(!record){record=await query('lexeme',draft.language_id,{id:o.target_id});records.set(o.target_id,record);}if(editing!==draft)return;
    const r=node('div','expression-owner'),h=row(),remove=button(ui('移除归属','Remove link'),()=>{draft.owners.splice(draft.owners.indexOf(o),1);dirty=true;void paintOwners();},'expression-remove-btn');
    remove.disabled=draft.owners.length<=1;h.append(formText(record.headword,draft.language_id),remove);r.append(h);
    const grid=node('div','expression-owner-fields');r.append(grid);ownerScope(grid,o,record);
    const n=field(grid,ui('本处说明','Local note'),o.notes,'owner-note');n.oninput=()=>o.notes=n.value;
    ownerRows.append(r);
   }
   updateOwnerHint();syncTabBadges();
  }
  current.addOwner=async owner=>{if(draft.owners.some(o=>same(o,owner)))return;draft.owners.push({...owner});dirty=true;await paintOwners();current?.openPane('owners');};
  const unlink=button(ui('移除当前归属','Remove current link'),()=>{
   const index=draft.owners.indexOf(primary);
   if(index>=0){if(draft.owners.length<=1)throw Error(ui('至少保留一个归属义项。','Keep at least one linked sense.'));draft.owners.splice(index,1);}
   else draft.owners.unshift(primary);
   grip.disabled=senseChip.disabled=local.disabled=index>=0;
   unlink.textContent=index>=0?ui('恢复当前归属','Restore current link'):ui('移除当前归属','Remove current link');
   dirty=true;void paintOwners();
  });
  ownerActions.append(button(ui('＋ 关联义项','＋ Link sense'),()=>pickLocal('entry',draft.language_id,async x=>{draft.owners.push({target_id:x.id,headword:x.headword||x.form,usage_id:'',sense_id:'',notes:''});dirty=true;await paintOwners();}),'sense-add'),unlink);
  await paintOwners();
  if(editing!==draft)return;

  const evidenceRows=node('div','expression-evidence-list'),evidenceActions=row();
  evidencePane.append(evidenceRows,evidenceActions);
  function paintEvidence(){
   evidenceRows.replaceChildren();
   for(const e of draft.evidence){
    const r=node('div','expression-evidence-row'),head=row();
    head.append(help(plainPreview(e)),button(ui('解除引用','Unlink'),()=>{draft.evidence.splice(draft.evidence.indexOf(e),1);dirty=true;paintEvidence();},'expression-remove-btn'));
    r.append(head);
    const note=field(r,ui('引用说明','Reference note'),e.notes,'evidence-note');note.oninput=()=>e.notes=note.value;
    evidenceRows.append(r);
   }
   syncTabBadges();
  }
  evidenceActions.append(button(ui('＋ 引用已有例句','＋ Link existing example'),()=>pickLocal('evidence',draft.language_id,e=>{if(draft.evidence.some(r=>r.kind===e.kind&&r.record_id===e.id))return;draft.evidence.push({kind:e.kind,record_id:e.id,preview:e.body?.ipa||e.body?.original||e.title,translation:e.body?.translation,notes:''});dirty=true;paintEvidence();}),'sense-add'));
  paintEvidence();
  syncTabBadges();
  loading=false;revealField();
 }
 function collectDraft(){
  for(const el of body.querySelectorAll('[data-expression-field]'))if(['form','meaning','category','source','notes'].includes(el.dataset.expressionField))editing[el.dataset.expressionField]=el.value;
  return structuredClone(editing);
 }
 function emptyNewDraft(draft){
  const filled=v=>typeof v==='string'&&v.trim();
  return !draft.id&&!['form','meaning','source','notes','reference_id'].some(k=>filled(draft[k]))&&
   !(draft.evidence||[]).length&&!(draft.owners||[]).some(o=>filled(o.notes))&&
   !(draft.writings||[]).some(w=>filled(w.text))&&!(draft.tags||[]).some(t=>filled(t.value)||filled(t.note));
 }
 function draftValues(draft){
  const values=['form','meaning','category','source','notes','reference_id','reference_usage_id','reference_sense_id'].map(k=>draft[k]||'');
  for(const [key,fields]of [['owners',['id','target_id','usage_id','sense_id','notes']],['evidence',['id','kind','record_id','notes']],['writings',['id','type_id','text']],['tags',['id','type','value','note']]]){
   const rows=(draft[key]||[]).filter(r=>key==='tags'?(r.value||'').trim()||(r.note||'').trim():key==='writings'?(r.text||'').trim():true);
   values.push(rows.map(r=>fields.map(k=>r[k]||'')));
  }return values;
 }
 const equalValues=(a,b)=>Array.isArray(a)?Array.isArray(b)&&a.length===b.length&&a.every((v,i)=>equalValues(v,b[i])):a===b;
 function needsDiscard(){
  if(!current||!dirty&&editing.id)return false;const draft=collectDraft();if(emptyNewDraft(draft))return false;
  return !draft.id||current.addedOwner||!equalValues(draftValues(draft),draftValues(current.initial));
 }
 function readDraft(){
  const draft=collectDraft();if(emptyNewDraft(draft))return null;
  if(editing.owners.includes(current.primary)&&(!current.primary.usage_id||!current.primary.sense_id)){error.textContent=ui('请用左上角把手或归属胶囊将表达移到具体义项。','Use the top-left handle or sense selector to move this expression to a specific sense.');revealField(current.senseChip||current.grip);throw Error(error.textContent);}
  const missing=body.querySelector('[data-expression-field="owner-scope"]:invalid');if(missing){current.openPane?.('owners');missing.setAttribute('aria-invalid','true');error.textContent=ui('请为每处表达归属选择具体义项。','Choose a specific sense for every expression link.');revealField(missing);throw Error(error.textContent);}
  return draft;
 }
 async function submit(){
  if(busy||saving||loading||!current)return;let draft;try{draft=readDraft();}catch{return;}
  if(!draft){closeEditor();return;}
  saving=true;busy=true;save.disabled=cancel.disabled=true;error.textContent='';let saved=false;const origin=current.state;
  editor.inert=true;
  try{const fresh=await originalApi('expression-save',{...draft,_language:editing.language_id});dirty=false;saved=true;closeEditor(false);window.corporiumInvalidateViews?.();await window.corporiumRefreshUndoState?.();await refresh();origin.host.querySelector('[data-expression-id="'+CSS.escape(fresh.id)+'"]')?.focus({preventScroll:true});}
  catch(e){if(saved)await corporiumAlert(ui('表达已保存，但刷新失败：','Expression saved, but refresh failed: ')+e.message);else{error.textContent=e.message;dirty=true;revealField();}}
  finally{saving=false;busy=false;editor.inert=false;save.disabled=cancel.disabled=false;if(current&&dirty)revealField();}
 }
 return session;
 }
 async function saveParent(form,path,request){
  if(pending())throw Error(ui('正在加载或保存表达，请稍候。','Expressions are loading or saving. Please wait.'));
  const local=[...sessions].filter(s=>form.contains(s.editor));
  if([...sessions].some(s=>!local.includes(s)&&s.needsDiscard()))requireSaved();
  const drafts=[];
  for(const s of local){const draft=s.read();if(draft)drafts.push(draft);}
  if(!local.length)return api(path,request);
  if(drafts.length)request={...request,_expressions:drafts};
  const priorInert=form.inert;saving=true;form.inert=true;local.forEach(s=>{s.lock(true);s.fail('');});
  try{
   const result=await api(path,request),ids=result._expressions_saved;
   if(drafts.length&&(!Array.isArray(ids)||ids.length!==drafts.length||drafts.some((d,i)=>d.id&&ids[i]!==d.id)))throw Error(ui('词典条目已保存，但服务未确认全部表达保存。草稿已保留，请重启源码版后核对。','The dictionary entry was saved, but not all expressions were confirmed. Drafts are retained. Restart the source version and check.'));
   local.forEach(s=>s.close(false));if(drafts.length)window.corporiumInvalidateViews?.();return result;
  }catch(e){local.filter(s=>s.changed).forEach(s=>s.fail(e.message));throw e;}
  finally{saving=false;form.inert=priorInert;local.forEach(s=>s.lock(false));local.find(s=>sessions.has(s)&&s.changed)?.focus();}
 }
 function card(e,state){
  const c=node('article','expression-card'),face=node('div','expression-card-face'),info=node('div','expression-card-info');c.dataset.expressionId=e.id;c.tabIndex=0;c.setAttribute('role','button');c.setAttribute('aria-haspopup','menu');c.setAttribute('aria-expanded','false');c.setAttribute('aria-label',e.display_form+' · '+e.display_meaning);c.title=state.editorMode?ui('点击编辑；右键或 Shift+F10 打开操作。','Click to edit; right-click or Shift+F10 for commands.'):ui('点击查看说明；右键或 Shift+F10 打开操作。','Click for details; right-click or Shift+F10 for commands.');
  face.append(formText(e.display_form,e.language_id));if(e.display_meaning)face.append(node('span','ui-text expression-meaning',e.display_meaning));c.append(face,info);info.hidden=true;
  info.append(help(categories[e.category]?.()||e.category));for(const o of e.owners.filter(o=>same(o,{target_id:state.target.id,...state.scope})))if(o.notes)info.append(help(o.notes));
  for(const v of [e.source,e.notes,...e.tags.map(t=>[t.type,t.value,t.note].filter(Boolean).join(' · ')),...e.writings.map(w=>w.text)])if(v)info.append(node('p','ui-text expression-note',v));
  for(const item of e.evidence)info.append(help(plainPreview(item)));
  if(e.reference_id)info.append(button(ui('查看固定表达词条','View expression entry'),()=>showLexeme(e.reference_id)));
  function toggle(){if(state.editorMode){void dictSafe(()=>open(e,state,c))();return;}if([...sessions].some(s=>s.anchor===c))return;info.hidden=!info.hidden;c.setAttribute('aria-expanded',String(!info.hidden));}
  c.addEventListener('click',event=>{if(event.target.closest('button,input,textarea,select,summary,.expression-inline-editor')||!getSelection().isCollapsed)return;toggle();});
  c.addEventListener('keydown',event=>{if(event.target===c&&['Enter',' '].includes(event.key)){event.preventDefault();toggle();}});
  cards.set(c,{e,state});return c;
 }
 function context(target){
  const c=target.closest('.expression-card');if(!c)return null;if(c.classList.contains('is-editing-source'))return {target:c,actions:[]};const data=cards.get(c);if(!data)return null;const {e,state}=data;
  return {target:c,title:e.display_form,focus:c,valid:()=>c.isConnected&&cards.get(c)===data,actions:[
   {id:'expression-edit',label:ui('编辑','Edit'),run:()=>open(e,state,c)},
   {id:'expression-copy',label:ui('复制','Copy'),children:[['html','Word / PowerPoint'],['typ','Typst'],['tex','LaTeX'],['txt',ui('纯文本','Plain text')]].map(([type,label])=>({id:'expression-copy-'+type,label,run:()=>output([e],{type})}))},
   {id:'expression-delete',label:ui('删除','Delete'),danger:true,run:async()=>{requireSaved();if(!await corporiumConfirm(ui('删除这条表达及其在所有义项中的引用？可以撤销。','Delete this expression and its links in all senses? This can be undone.')))return;await commit('expression-delete',{id:e.id,revision:e.revision,confirmed:true,_language:e.language_id});}}
  ]};
 }
 function paint(state,data){
  state.data=data;
  const local=inHost(state.host),list=data.items.filter(e=>!local.some(s=>s.id===e.id&&s.origin===state&&s.state!==state)).map(e=>{
   const active=local.find(s=>s.id===e.id&&s.state===state);
   return active?.anchor||card(e,state);
  });
  for(const s of local)if(s.state===state&&s.anchor&&!list.includes(s.anchor))list.push(s.anchor);
  state.items.replaceChildren(...list);
  state.count.textContent=data.total?String(data.total):'';state.count.hidden=!data.total;
  topPagination(state.pager,data.page,data.pages,p=>dictSafe(async()=>{if(saving)throw Error(ui('正在保存，请稍候。','Saving. Please wait.'));const request={};state.pageRequest=request;const fresh=await query('dictionary-expressions',state.target.language_id,{target:state.target.id,usage_id:state.scope.usage_id,sense_id:state.scope.sense_id,page:p});if(state.root.isConnected&&state.pageRequest===request)paint(state,fresh);})());
  state.pager.hidden=data.pages<=1;
 }
 function group(host,targetRecord,scope,data,parent,editorMode){
  const root=node('section','dictionary-expressions'),count=node('span','ui-help expression-sense-count');
  root.dataset.expressionSection='true';root.dataset.expressionSense=scope.sense_id;root.dataset.expressionUsage=scope.usage_id;
  const heading=node('div','expression-group-head ui-controls ui-controls--compact');
  if(editorMode||!scope.sense_id){
   root.classList.add('expression-editor-group');
   const titleWrap=node('div','expression-group-title');
   if(scope.sense_id){
    titleWrap.append(node('span','expression-sense-badge ui-help',scope.code),node('strong','ui-label expression-sense-gloss',scope.gloss));
   }else{
    titleWrap.append(node('strong','ui-label expression-sense-gloss',ui('待归属义项的表达','Expressions awaiting a sense')));
   }
   titleWrap.append(count);heading.append(titleWrap);root.append(heading);
  }else root.classList.add('expression-reading');
  const synonyms=parent.querySelector(':scope>.sense-synonyms');if(synonyms)synonyms.before(root);else parent.append(root);
  const items=node('div','expression-items'),editorSlot=node('div','expression-editor-slot'),pager=node('nav','ui-controls ui-controls--compact');
  editorSlot.hidden=true;
  const state={host,root,target:targetRecord,scope,items,editorSlot,pager,count,editorMode};
  if(scope.sense_id){
   const add=button(editorMode?ui('＋ 添加表达','＋ Add expression'):ui('＋ 搭配与表达','＋ Collocations & expressions'),()=>open(null,state),'sense-add ui-controls ui-controls--compact');
   add.dataset.expressionAdd='true';
   if(editorMode)heading.append(add);else root.append(add);
  }else root.append(help(ui('这些旧表达尚未指定义项；右键编辑后选择归属。','These earlier expressions have no sense assigned. Right-click to edit and choose a sense.')));
  root.append(items,editorSlot,pager);paint(state,data||{items:[],total:0,page:1,pages:1});
  root.addEventListener('input',e=>e.stopPropagation());root.addEventListener('change',e=>e.stopPropagation());return state;
 }
 function updateHostSummary(host,total,senseCount){
  const cardHead=host.closest('.lx-card')?.querySelector(':scope>.lx-card-head');if(!cardHead)return;
  let summary=cardHead.querySelector(':scope>.expression-host-summary');
  if(!summary){summary=node('span','ui-help expression-host-summary');cardHead.append(summary);}
  if(!senseCount&&!total){summary.textContent='';return;}
  // An older local server may not return the aggregate; do not label a partial
  // first page as the total (or claim that there are no expressions).
  if(!Number.isInteger(total)){summary.textContent=ui(`${senseCount} 个义项`,`${senseCount} sense${senseCount===1?'':'s'}`);return;}
  summary.textContent=total
   ?ui(`共 ${total} 条 · ${senseCount} 个义项`,`${total} expression${total===1?'':'s'} · ${senseCount} sense${senseCount===1?'':'s'}`)
   :ui(`${senseCount} 个义项 · 尚无表达`,`${senseCount} sense${senseCount===1?'':'s'} · none yet`);
 }
 async function mount(host,targetRecord,{editor:editorMode=false}={}){
  if(!host||inHost(host).length)return;
  const request={};mounts.set(host,{request,target:targetRecord,editorMode});
  if(!targetRecord?.id){host.querySelectorAll('.dictionary-expressions').forEach(n=>n.remove());const root=node('section','dictionary-expressions');root.append(help(ui('先保存条目及义项，再添加搭配与表达。','Save the entry and its senses before adding expressions.')));host.append(root);if(editorMode)updateHostSummary(host,0,0);return;}
  // Morphemes use the same stable usage/sense projection as dictionary links.
  if(!targetRecord.body?.usages)targetRecord=await query('lexeme',targetRecord.language_id,{id:targetRecord.id});
  const data=await query('dictionary-expressions',targetRecord.language_id,{target:targetRecord.id,grouped:'1'});
  if(mounts.get(host)?.request!==request||!host.isConnected)return;
  if(inHost(host).length)return;
  host.querySelectorAll('.dictionary-expressions').forEach(n=>n.remove());
  const rows=new Map(data.items.map(e=>[e.id,e])),groups=new Map(data.groups.map(g=>[key(g),{...g,items:g.ids.map(id=>rows.get(id))}]));
  const states=[],all=scopes(targetRecord),lexAnchors=[...host.querySelectorAll('.lex-usage-view')].flatMap(u=>[...u.querySelectorAll(':scope>.lex-sense-view')]);
  for(const [i,scope]of all.entries()){
   const morph=[...host.querySelectorAll('[data-morpheme-sense]')].find(n=>n.dataset.morphemeSense===scope.sense_id);
   const parent=editorMode?host:lexAnchors[i]||morph||host;
   states.push(group(host,targetRecord,scope,groups.get(key(scope)),parent,editorMode||parent===host));
  }
  if(groups.has('|')){const pending=group(host,targetRecord,{usage_id:'',sense_id:''},groups.get('|'),host,editorMode);states.push(pending);if(!editorMode)host.querySelector(':scope>.dictionary-core-columns')?.after(pending.root);}
  if(!all.length&&!groups.has('|')){const root=node('section','dictionary-expressions');root.append(help(ui('请先建立并保存义项，再添加搭配与表达。','Create and save a sense before adding expressions.')));host.append(root);}
  if(editorMode)updateHostSummary(host,data.total,all.length);
  mounts.set(host,{request,target:targetRecord,editorMode,states});
 }
 async function refresh(){
  for(const [host,entry]of [...mounts]){
   if(!host.isConnected){for(const s of inHost(host))s.close(false);mounts.delete(host);continue;}
   if(!inHost(host).length){await mount(host,entry.target,{editor:entry.editorMode});continue;}
   // Refresh saved chips without rebuilding any other editor or its input DOM.
   for(const state of entry.states||[]){
    const request={};state.pageRequest=request;
    const data=await query('dictionary-expressions',state.target.language_id,{target:state.target.id,usage_id:state.scope.usage_id,sense_id:state.scope.sense_id,page:state.data?.page||1});
    if(state.root.isConnected&&state.pageRequest===request)paint(state,data);
   }
   if(entry.editorMode){const data=await query('dictionary-expressions',entry.target.language_id,{target:entry.target.id,grouped:'1'});if(host.isConnected)updateHostSummary(host,data.total,scopes(entry.target).length);}
  }
 }
 makeDialog('expression-picker','<h2>'+ui('选择引用','Choose a reference')+'</h2><div class="expression-picker-search ui-controls"><input type="search"><button type="button"></button></div><div class="expression-picker-results"></div><nav class="ui-controls ui-controls--compact"></nav>');
 function frame(d){const h=node('div','dialog-top dialog-title-row'),c=node('div','dialog-content');h.append(d.querySelector('h2'),d.querySelector('form[method="dialog"]'));h.querySelector('h2').classList.add('ui-heading');c.append(...d.childNodes);d.replaceChildren(h,c);d.dataset.docked='true';d.classList.add('expression-modal');}
 const picker=$('expression-picker');frame(picker);let pickerRun=null;
 async function pick(kind,lid,choose,restoreFocus=()=>{}){
  const input=picker.querySelector('input'),search=picker.querySelector('.expression-picker-search button'),results=picker.querySelector('.expression-picker-results'),pager=picker.querySelector('nav');
  input.value='';input.setAttribute('aria-label',ui('查找形式、释义或例句','Find a form, meaning or example'));search.textContent=ui('查找','Search');
  const ticket=++pickTicket;
  pickerRun=async(page=1)=>{let data;if(kind==='expression')data=await query('dictionary-expressions',lid,{q:input.value,page});else if(kind==='evidence')data=await query('example-library',lid,{q:input.value,page,source:'all',field:'all',mode:'contains'});else data=await query('lexemes',lid,{q:input.value,page,page_size:20,targets:'all',counts:0,search:JSON.stringify({scope:'entry',...(kind==='reference'?{conditions:[{field:'entry_type',op:'exact',value:'多词表达'}]}:{})})});
   if(ticket!==pickTicket||!picker.open)return;results.replaceChildren();
   for(const x of data.items){if(kind==='reference'&&x.body?.entry_type!=='expression')continue;const b=button('',async()=>{await choose(x);picker.close();restoreFocus();});b.className='expression-pick ui-controls';
    b.append(formText(kind==='expression'?x.display_form:kind==='evidence'?(x.body?.ipa||x.body?.original||x.title):x.headword||x.form,lid));
    b.append(node('span','ui-help',kind==='expression'?x.display_meaning:kind==='evidence'?[x.title,x.body?.translation].filter(Boolean).join(' · '):(x.body?.usages||[]).flatMap(u=>u.senses||[]).map(s=>s.short_gloss||s.definition).join('；')));results.append(b);
   }
   if(!results.children.length)results.append(help(ui('本页没有符合条件的项目。','No matching items on this page.')));topPagination(pager,data.page,data.pages,p=>dictSafe(()=>pickerRun(p))());
  };search.onclick=dictSafe(()=>pickerRun());input.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();search.click();}};picker.showModal();await pickerRun();input.focus();
 }
 async function output(items,options){
  if(!items?.length)throw Error(ui('没有可输出的表达。','No expressions to output.'));
  const plain=items.map(e=>[e.display_form,e.display_meaning,...(options.notes?[e.source,e.notes]:[])].filter(Boolean).join(' — ')).join('\n');
  let content=plain;
  const html='<html><meta charset="utf-8"><body>'+items.map(e=>'<p><strong>'+esc(e.display_form)+'</strong>　'+esc(e.display_meaning)+(options.notes?'<br>'+[e.source,e.notes].filter(Boolean).map(esc).join('<br>'):'')+'</p>').join('')+'</body></html>';
  if(options.type==='typ'){const quote=s=>JSON.stringify(String(s));content=items.map(e=>'#strong('+quote(e.display_form)+') '+ '#text('+quote(e.display_meaning)+')'+(options.notes?'\n#text('+quote([e.source,e.notes].filter(Boolean).join('\n'))+')':'')).join('\n\n');}
  if(options.type==='tex'){const escape=s=>String(s||'').replace(/[\\{}$&#%_^~]/g,c=>({'\\':'\\textbackslash{}','{':'\\{','}':'\\}','$':'\\$','&':'\\&','#':'\\#','%':'\\%','_':'\\_','^':'\\textasciicircum{}','~':'\\textasciitilde{}'}[c]));content='% Unicode text: use XeLaTeX or LuaLaTeX with appropriate fonts.\n'+items.map(e=>'\\noindent\\textbf{'+escape(e.display_form)+'} '+escape(e.display_meaning)+(options.notes?'\\par '+escape([e.source,e.notes].filter(Boolean).join(' — ')):'')+'\\par').join('\n');}
  if(options.type==='html'){if(!navigator.clipboard?.write||!globalThis.ClipboardItem)throw Error(ui('当前窗口不支持带格式剪贴板，请选择纯文本复制。','Formatted clipboard is unavailable in this window. Choose plain text.'));await navigator.clipboard.write([new ClipboardItem({'text/html':new Blob([html],{type:'text/html'}),'text/plain':new Blob([plain],{type:'text/plain'})})]);}
  else{if(!navigator.clipboard?.writeText)throw Error(ui('当前窗口不支持剪贴板。','Clipboard is unavailable in this window.'));await navigator.clipboard.writeText(content);}
  corporiumStatus(ui('表达已复制。','Expressions copied.'),'expressions');
 }
 for(const [id,kind]of [['lexeme-form','lexeme'],['morpheme-form','morpheme']]){const host=node('div','expression-editor-host');host.id=kind+'-expressions-edit';$(id)?.append(host);}
 $('lexeme-editor').addEventListener('corporium-lexeme-opened',e=>{void dictSafe(()=>mount($('lexeme-expressions-edit'),e.detail.entry,{editor:true}))();});
 makeDialog('expression-statistics-dialog','<h2>'+title()+' · '+ui('统计','Statistics')+'</h2><div class="expression-statistics-body ui-text"></div>');
 const statisticsDialog=$('expression-statistics-dialog');frame(statisticsDialog);
 async function showStatistics(){const s=await query('expression-statistics',activeLanguage),host=statisticsDialog.querySelector('.expression-statistics-body');host.replaceChildren();
  host.append(help(ui('统计当前语言中收录的表达；共享表达只计一次。','Counts expressions in the current language; shared expressions count once.')));
  const table=node('table','expression-statistics-table');const rows=[[ui('收录表达','Expressions'),s.total],[ui('所属条目','Linked entries'),s.entries],[ui('有例证','With examples'),s.evidenced],[ui('引用固定表达词条','Expression entry references'),s.references],...Object.entries(categories).map(([k,f])=>[f(),s.categories[k]||0])];
  for(const [label,value]of rows){const tr=node('tr'),th=node('th','ui-label',label),td=node('td','ui-text',String(value));th.scope='row';tr.append(th,td);table.append(tr);}host.append(table,help(ui('这些数量不计入语料句数、词次和语素统计。','These counts do not contribute to corpus sentence, word or morpheme statistics.')));statisticsDialog.showModal();}
 const statistics=button('',showStatistics,'expression-stats-trigger ui-controls ui-controls--compact');
 statistics.id='expression-statistics';
 statistics.innerHTML=ICONS.stats+'<span class="ui-button-label">'+esc(ui('表达统计','Expression stats'))+'</span>';
 const statsLabel=title()+' · '+ui('统计','Statistics');
 statistics.setAttribute('aria-label',statsLabel);statistics.title=statsLabel;
 // Mount in the Lexicon workspace heading so it docks cleanly in the Studio top toolbar
 // alongside "+ New entry" / "+ New morpheme" and disappears on non-lexicon workspaces.
 const statsHost=$('new-lexeme')?.parentElement||$('dictionary-workspace')?.querySelector('.dictionary-heading');
 if(statsHost)statsHost.append(statistics);
 else ($('dictionary-list-panel')||document.querySelector('.dictionary-list-panel'))?.append(statistics);

 window.CorporiumViewFlows.lexeme.on('guard','expression-draft',()=>{guard();},-1000);
 const previousUndo=undoCommand;undoCommand=async function(...args){guard();const result=await previousUndo(...args);await refresh();return result;};
 const previousWorkspace=setWorkspace;setWorkspace=async function(...args){guard();return previousWorkspace(...args);};
 const previousLanguage=switchLanguage;switchLanguage=async function(...args){guard();return previousLanguage(...args);};
 const previousHome=showHome;showHome=async function(...args){guard();return previousHome(...args);};
 window.addEventListener('beforeunload',e=>{if(pending()||changed()){e.preventDefault();e.returnValue='';}});
 function protectParent(event){
  if(!sessions.size)return;
  const relevant=event.target.closest('[data-lx-index],#edit-lexeme,#morpheme-edit,#new-lexeme,#morpheme-new');
  if(!relevant||relevant.matches('[data-lx-index]'))return;
  if(pending()||changed()){event.preventDefault();event.stopImmediatePropagation();const s=[...sessions].find(s=>s.needsDiscard())||[...sessions][0];s.fail(ui('请先保存或取消搭配与表达的修改。','Save or cancel the expression changes first.'));s.focus();}
  else for(const s of [...sessions])s.close(false);
 }
 document.addEventListener('click',protectParent,true);
 // One parent discard prompt covers all child drafts; cancellation never validates.
 document.addEventListener('cancel',event=>{
  const parent=event.target;if(!parent.matches?.('#lexeme-editor,#morpheme-editor'))return;
  const local=[...sessions].filter(s=>parent.contains(s.editor));if(!local.length)return;
  if(pending()){event.preventDefault();event.stopImmediatePropagation();return;}
  if(!local.some(s=>s.needsDiscard())){local.forEach(s=>s.close(false));return;}
  event.stopImmediatePropagation();guardDialogDiscard(event,true,ui('放弃尚未保存的词典条目及表达修改？','Discard unsaved dictionary entry and expression changes?'));
 },true);
 document.addEventListener('close',event=>{if(event.target.matches?.('#lexeme-editor,#morpheme-editor')&&!event.target.open)for(const s of [...sessions])if(event.target.contains(s.editor)||event.target.contains(s.state?.host))s.close(false);},true);
 window.CorporiumExpressions={mount,open,refresh,guard,context,output,saveParent,dirty:()=>pending()||changed(),editor:(kind,record)=>dictSafe(()=>mount($(kind+'-expressions-edit'),record,{editor:true}))()};
})();
