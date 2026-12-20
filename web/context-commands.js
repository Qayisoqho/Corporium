/* Adapters reuse existing buttons and their confirmation/undo handlers. */
(()=>{
 const menus=window.CorporiumContextMenus,ui=(zh,en)=>globalThis.CorporiumI18n?.ui(zh,en)??zh;
 const stale=()=>ui('内容已改变，请重新打开右键菜单。','The content changed. Open the context menu again.');
 window.corporiumContextError=error=>corporiumAlert(error?.message||stale());
 const separator={separator:true};
 const buttonLabel=b=>(b.getAttribute('aria-label')||b.textContent||b.title||'').trim();
 const exposed=(b,closedMenu)=>{if(!b||b.hidden)return false;for(let n=b;n&&n!==document.body;n=n.parentElement){if(n===closedMenu||n.classList.contains('workbench-menu-items'))continue;if(n.hidden||getComputedStyle(n).display==='none')return false;}return true;};
 const buttonAction=(b,label=null,closedMenu=null)=>exposed(b,closedMenu)?{
  id:b.id||Object.keys(b.dataset).find(k=>k!=='uiLabel')||'button',label:label||buttonLabel(b),disabled:b.disabled,danger:b.classList.contains('danger'),reason:b.title,
  valid:()=>b.isConnected&&!b.disabled,
  run:()=>{if(b.ondblclick)b.dispatchEvent(new MouseEvent('dblclick',{bubbles:true}));else b.click();}
 }:null;
 function context(target,title,actions,valid=()=>true){
  const language=activeLanguage,owner=workspace;
  return {target,title,actions:actions.filter(Boolean),valid:()=>language===activeLanguage&&owner===workspace&&valid()};
 }
 function saved(){
  if(inlineDrafts.size||infoDirty||document.querySelector('#lexeme-editor[open],#morpheme-editor[open]')||window.corporiumMorphemeDirty?.()||window.corporiumTimelineContextDirty?.()||window.corporiumSentenceInspector?.dirty?.())
   throw Error(ui('请先保存或取消正在编辑的内容。','Save or cancel the current edits first.'));
 }
 function trigger(id){const b=$(id);if(!b||b.hidden||b.disabled)throw Error(ui('当前状态下无法执行此操作。','This command is unavailable in the current state.'));return buttonAction(b).run();}
 function originalButtons(root,selector){return [...root.querySelectorAll(selector)].map(b=>buttonAction(b)).filter(Boolean);}
 function guarded(action){if(!action)return null;const run=action.run;return {...action,run:()=>{saved();return run();}};}
 function wordContext(target,card,word){
  const buttons=[...word.querySelectorAll('button')].map(b=>buttonAction(b,b.title||buttonLabel(b))),index=[...word.parentElement.children].indexOf(word),id=card.dataset.exampleId,kind=card.dataset.exampleKind;
  buttons.push({id:'word-morphology',label:ui('形态分析…','Morphological analysis…'),run:()=>openSegmentation(kind,id,index)});
  const entry=card.closest('.lex-example'),links=entry?[...entry.querySelectorAll('.corpus-evidence-link')].filter(row=>row.dataset.evidenceWord!==''&&Number(row.dataset.evidenceWord)===index):[];
  for(const row of links){const b=row.querySelector('[data-example-unlink],[data-morpheme-unlink]');if(b)buttons.push(guarded(buttonAction(b,ui('解除本处关联：','Unlink this occurrence: ')+(row.querySelector('.dictionary-wordform')?.textContent||'')+' · '+(row.dataset.evidenceKind==='word'?ui('整词','Word'):ui('语素','Morpheme')))));}
  return {...context(word,ui('词格 ','Cell ')+(index+1),buttons,()=>card.isConnected&&card.dataset.exampleId===id&&card.dataset.exampleKind===kind),objectControls:[...word.querySelectorAll('.word-dictionary')]};
 }
 menus.register((target,event)=>{
  const expression=window.CorporiumExpressions?.context(target,event);if(expression)return expression;
  const synonym=window.CorporiumSynonyms?.context(target,event);if(synonym)return synonym;
  const slot=target.closest('[data-inline-slot]');
  if(slot){
   const card=slot.closest('.editable-example'),key=card?.dataset.exampleKey,d=inlineDrafts.get(key),id=slot.dataset.inlineSlot;
   if(!d)return null;
   const actions=['insert','merge','delete'].map(action=>({id:'slot-'+action,label:ui({insert:'插入词格',merge:'向后合并词格',delete:'删除词格'}[action],{insert:'Insert word cell',merge:'Merge with next cell',delete:'Delete cell'}[action]),disabled:d.saving||action==='merge'&&d.words.at(-1)?.id===id,danger:action==='delete',run:()=>{
    if(inlineDrafts.get(key)!==d||d.saving||!d.words.some(w=>w.id===id))throw Error(stale());
    d.selectedSlot=id;d.selectedSlots=new Set([id]);inlineSelection(card,d);card.querySelector('[data-slot-action="'+action+'"]').click();
   }}));
   actions.unshift({id:'slot-transfer',label:ui('跨句转移…','Transfer to another sentence…'),disabled:d.isNew||d.saving,run:()=>{d.selectedSlot=id;d.selectedSlots=new Set([id]);inlineSelection(card,d);card.querySelector('[data-slot-transfer]')?.click();}});
   return context(slot,ui('词格 ','Cell ')+(d.words.findIndex(w=>w.id===id)+1),actions,()=>inlineDrafts.get(key)===d&&!d.saving&&d.words.some(w=>w.id===id));
  }
  const enclosing=target.closest('.example-group-member,.lex-example,.entry');
  const card=target.closest('.editable-example')||enclosing?.querySelector('.editable-example');
  if(card){
   const word=target.closest('.words>.word');if(word&&card.contains(word))return wordContext(target,card,word);
   const relation=target.closest('.corpus-evidence-link');
   if(relation)return context(relation,ui('本处词典关联','This dictionary occurrence'),originalButtons(relation,'button').map(guarded));
   // Only commands owned by this sentence, never sibling group members or
   // evidence rows. The existing More menu already gathers its source actions.
   const all=originalButtons(card,'.inline-tools button,.sentence-audio button');
   const primaryIds=new Set(['inlineStart','sentenceGloss','copySentence','exampleContext','morphemeOriginal','libraryOpen']);
   const actions=all.filter(a=>primaryIds.has(a.id)),secondary=all.filter(a=>!primaryIds.has(a.id));
   if(secondary.length)actions.push({id:'sentence-more',label:ui('更多句子操作','More sentence commands'),children:secondary});
   const origin=enclosing?.querySelector('[data-example-open],[data-example-context],[data-morpheme-context],[data-morpheme-original]');if(origin&&!origin.closest('.inline-tools,.sentence-audio'))actions.push(buttonAction(origin));
   const id=card.dataset.exampleId,kind=card.dataset.exampleKind;
   return context(card,ui('句子操作','Sentence commands'),actions,()=>card.dataset.exampleId===id&&card.dataset.exampleKind===kind);
  }
  const text=target.closest('#texts [data-text]');
  if(text){
   const id=text.dataset.text,title=text.querySelector('.text-title')?.textContent||text.textContent;
   const run=async command=>{saved();await selectText(id);if(selected!==id)return;if(command)await trigger(command==='info'?'text-reading-open':command);};
   return context(text,title,[
    {id:'text-open',label:ui('打开文本','Open text'),run:()=>run()},
    {id:'text-info',label:ui('编辑文本信息…','Edit text information…'),run:()=>run('info')},
    {id:'text-copy',label:ui('复制为新文本…','Duplicate text…'),run:()=>run('copy-text')},
    {id:'text-export',label:ui('导出文本…','Export text…'),run:()=>run('export')},separator,
    {id:'text-delete',label:ui('删除文本…','Delete text…'),danger:true,run:()=>run('delete-text')}
   ],()=>text.dataset.text===id&&texts.some(t=>t.id===id));
  }
  const folder=target.closest('#texts .folder-group>summary');
  if(folder){const tools=folder.querySelector('.folder-tools');return context(folder,folder.querySelector('.folder-name')?.textContent||ui('文件夹','Folder'),[...folder.querySelectorAll('.folder-tools button')].map(b=>buttonAction(b,null,tools)));}
  const row=target.closest('#dictionary-list [data-lexeme],#morpheme-list [data-morpheme]');
  if(row){
   const morph=row.hasAttribute('data-morpheme'),id=morph?row.dataset.morpheme:row.dataset.lexeme;
   const run=async command=>{saved();await(morph?openMorphemeRecord(id):openDictionaryLexeme(id));const detail=$(morph?'morpheme-detail':'dictionary-detail');if(detail?.dataset.referenceId!==id) return;if(command)await trigger(command);};
   return context(row,row.querySelector('.lexeme-title')?.textContent||row.textContent,[
    {id:'dictionary-open',label:ui('打开','Open'),run:()=>run()},
    {id:'dictionary-edit',label:ui('编辑…','Edit…'),run:()=>run(morph?'morpheme-edit':'edit-lexeme')},
    {id:'dictionary-copy',label:ui('复制为新条目…','Duplicate entry…'),run:()=>run(morph?'morpheme-copy':'copy-lexeme')},separator,
    {id:'dictionary-delete',label:ui('删除条目…','Delete entry…'),danger:true,run:()=>run(morph?'morpheme-delete':'delete-lexeme')}
   ],()=>row.getAttribute(morph?'data-morpheme':'data-lexeme')===id);
  }
  const detail=target.closest('#dictionary-detail,#morpheme-detail');
  if(detail){
   const component=target.closest('.morpheme-component-evidence');
   if(component)return {...context(component,ui('本处组分关联','This component link'),originalButtons(component,'.morpheme-actions button').map(guarded)),objectControls:[...component.querySelectorAll('[data-morpheme-lexeme]')]};
   const id=detail.dataset.referenceId,actions=originalButtons(detail,'.lexeme-actions button,.morpheme-detail-head button');
   for(const action of actions){const run=action.run;action.run=()=>{saved();return run();};}
   return context(detail,ui('词典条目','Dictionary entry'),actions,()=>detail.dataset.referenceId===id);
  }
  return window.corporiumTimelineContext?.(target,event)||null;
 });
 window.CorporiumContextCommands={buttonAction,context,saved};
})();
