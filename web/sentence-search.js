/* A toolbar Find button toggles each sentence workspace's original search form. */
(()=>{
 const ui=(zh,en)=>globalThis.CorporiumI18n?.ui(zh,en)??zh;
 const dock=document.createElement('section');dock.id='sentence-search-dock';
 const grip=document.createElement('button');grip.id='sentence-search-grip';grip.type='button';grip.className='toolbar-icon-command';grip.innerHTML='<svg class="chrome-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 5 5"/></svg><span class="chrome-caption"></span>';
 grip.querySelector('.chrome-caption').textContent=ui('查找','Find');
 const panels={corpus:corpusWorkspace.querySelector(':scope>.search'),library:libraryPanel.querySelector(':scope>.search')},opened={};
 for(const [scope,panel] of Object.entries(panels)){if(scope==='library')for(const label of panel.querySelectorAll('.filters label'))if(!label.querySelector('input,select')&&label.textContent.trim()===(globalThis.CorporiumI18n?.f("01580cb198ead2",()=>[])??'层次'))label.remove();panel.id=scope+'-search-panel';dock.append(panel);try{opened[scope]=localStorage.getItem(projectStorageKey('corporium-sentence-search-open:'+scope))==='true';}catch{opened[scope]=false;}}
 toolbarRow.prepend(grip);toolbarRow.after(dock);
 function render(){
  window.CorporiumSearchReturn?.workspaceChanged();
  const scope=workspace==='library'?'library':'corpus',valid=['corpus','library'].includes(workspace);
  const available=valid&&!(scope==='corpus'&&corpusWorkspace.classList.contains('dialogue-active'));
  grip.hidden=!available;dock.hidden=!available||!opened[scope];
  for(const [name,panel] of Object.entries(panels))panel.hidden=!valid||name!==scope||!opened[scope];
  const label=scope==='library'
   ?(opened[scope]?ui('收起独立例句检索','Hide independent example search'):ui('检索独立例句','Search independent examples'))
   :(opened[scope]?ui('收起文本检索','Hide text search'):ui('检索文本语料','Search the text corpus'));
  grip.setAttribute('aria-label',label);grip.setAttribute('aria-expanded',String(opened[scope]));grip.setAttribute('aria-pressed',String(opened[scope]));grip.setAttribute('aria-controls',panels[scope].id);dock.classList.toggle('search-open',opened[scope]);
 }
 function setOpen(scope,value){opened[scope]=value;render();}
 grip.onclick=()=>{const scope=workspace==='library'?'library':'corpus';setOpen(scope,!opened[scope]);try{localStorage.setItem(projectStorageKey('corporium-sentence-search-open:'+scope),String(opened[scope]));}catch{}};
 window.CorporiumSentenceSearchPanel={isOpen:scope=>opened[scope],setOpen};
 new MutationObserver(render).observe(document.documentElement,{attributes:true,attributeFilter:['data-workbench']});
 new MutationObserver(render).observe(corpusWorkspace,{attributes:true,attributeFilter:['class']});
 render();
})();

/* A dictionary visit remembers one applied sentence search for this window. */
(()=>{
 const ui=(zh,en)=>globalThis.CorporiumI18n?.ui(zh,en)??zh;
 const actions=document.createElement('div');
 actions.className='search-return-actions ui-controls ui-controls--compact';
 actions.hidden=true;
 function command(id,label,advance){
  const button=document.createElement('button');
  button.id=id;button.type='button';button.textContent=label;
  button.onclick=safe(()=>resume(advance));actions.append(button);
 }
 command('search-return',ui('回到检索结果','Back to search results'),false);
 command('search-return-next',ui('下一条命中','Next match'),true);
 toolbarRow.prepend(actions);
 let origin=null,busy=false,visit=0;
 const root=scope=>$(scope==='corpus'?'results':'library-results');
 const displayed=scope=>scope==='corpus'?corpusDisplayedQuery:window.CorporiumExampleGroups.displayedSearch();
 const paging=scope=>scope==='corpus'?page:libraryPage;
 const pages=scope=>scope==='corpus'?Math.ceil(total/pageSize()):window.CorporiumExampleGroups.pages();
 function clear(){visit++;origin=null;actions.hidden=true;}
 function capture(source){
  const scope=workspace;
  if(!source||!['corpus','library'].includes(scope))return null;
  const query=new URLSearchParams(displayed(scope));
  const filtered=['q','code_id','code_mode','grammaticality','sentence_language'].some(key=>query.get(key))||
   query.get('warnings')==='true'||query.get('field')==='reduplication'||(query.has('group_filter')&&query.get('group_filter')!=='all');
  if(!filtered)return null;
  const selector='.editable-example[data-example-kind="'+CSS.escape(source.kind)+'"][data-example-id="'+CSS.escape(source.id)+'"]';
  const card=source.card?.matches(selector)&&root(scope).contains(source.card)?source.card:root(scope).querySelector(selector);
  if(!card)return null;
  const word=card.querySelectorAll('.words:not(.inline-words)>.word')[source.word];
  query.set('page',paging(scope));
  return {scope,language:activeLanguage,query,selector,member:card.closest('[data-member]')?.dataset.member,
   open:window.CorporiumSentenceSearchPanel.isOpen(scope),advanced:$(scope+'-search-panel').querySelector('details')?.open,
   unit:word?.dataset.codeUnit,index:source.word,top:(word||card).getBoundingClientRect().top,scroll:window.scrollY};
 }
 async function follow(source,open){
  const saved=capture(source),from=workspace,ticket=++visit;
  await open();
  if(ticket!==visit||workspace!=='dictionary'||from==='dictionary')return;
  origin=saved;actions.hidden=!saved;
 }
 function restoreControls(scope,q){
  const prefix=scope==='corpus'?'':'library-';
  $(prefix+'query').value=q.get('q')||'';
  $(prefix+'field').value=q.get('field');$(prefix+'mode').value=q.get('mode');
  $(prefix+'case').checked=q.get('case')==='true';
  window.CorporiumCodes.restoreFilters(scope,q);
  if(scope==='corpus'){
   $('page-size').value=q.get('page_size');$('warnings').checked=q.get('warnings')==='true';
   $('sentence-language').value=q.get('sentence_language')||'';
  }else{
   $('library-grammaticality').value=q.get('grammaticality')||'';
   $('example-group-filter').value=q.get('group_filter')||'all';
   window.CorporiumExampleGroups.restoreSort(q.get('sort_order'));
  }
 }
 function focusResult(node,top){
  const control=node.matches('button')?node:node.querySelector('.word-dictionary')||node;
  if(!control.matches('button'))control.tabIndex=-1;
  control.focus({preventScroll:true});
  const edge=$('workspace-toolbar').getBoundingClientRect().bottom;
  const bottom=$('app-status').getBoundingClientRect().top;
  const target=Math.max(edge,Math.min(top,bottom-control.getBoundingClientRect().height));
  window.scrollBy({top:control.getBoundingClientRect().top-target,behavior:'instant'});
 }
 function nextHit(container,after,card){
  const matchedGroups=new Set([...container.querySelectorAll('.example-group-hit')].map(hit=>hit.closest('.example-group')));
  for(const row of container.querySelectorAll('.editable-example')){
   const member=row.closest('.example-group-member');
   if(member&&matchedGroups.has(member.closest('.example-group'))&&!member.querySelector('.example-group-hit'))continue;
   const hits=row.querySelectorAll('.words:not(.inline-words)>.word.hit');
   for(const node of hits.length?hits:[row]){
    if(!after||node!==after&&node!==card&&(after.compareDocumentPosition(node)&Node.DOCUMENT_POSITION_FOLLOWING))return node;
   }
  }
  return null;
 }
 async function resume(advance){
  if(!origin||busy)return;
  const saved=origin,{scope,language,query}=saved;
  busy=true;actions.inert=true;
  try{
   await leaveSentenceDrafts();await window.corporiumSentenceInspector?.leave();
   if(inlineDrafts.size)throw Error(ui('请先保存或取消正在编辑的句子。','Save or cancel the sentence edit first.'));
   if(language!=='all'&&!languageList.some(l=>l.id===language)){
    clear();throw Error(ui('原检索语言已删除。','The original search language was deleted.'));
   }
   if(activeLanguage!==language)await switchLanguage(language);
   if(activeLanguage!==language||origin!==saved)return;
   if(workspace!==scope)await setWorkspace(scope);
   if(workspace!==scope||origin!==saved)return;
   if(scope==='corpus'&&selected!==query.get('text')){
    const text=query.get('text')||'';
    if(text&&!texts.some(t=>t.id===text)){clear();await selectText('');throw Error(ui('原检索文本已删除。','The original text was deleted.'));}
    await selectText(text,{readResults:false});if(selected!==text)return;
   }
   restoreControls(scope,query);
   window.CorporiumSentenceSearchPanel.setOpen(scope,saved.open);
   const advanced=$(scope+'-search-panel').querySelector('details');if(advanced)advanced.open=!!saved.advanced;
   const wanted=Number(query.get('page'));
   async function load(number){
    if(scope==='corpus'){page=number;await search();}
    else{libraryPage=number;await loadLibrary();}
   }
   if(displayed(scope)!==query.toString()||paging(scope)!==wanted||!window.CorporiumViews.current(scope))await load(wanted);
   if(origin!==saved||workspace!==scope||activeLanguage!==language)return;
   const container=root(scope),member=saved.member&&container.querySelector('[data-member="'+CSS.escape(saved.member)+'"]');
   const card=(member||container).querySelector(saved.selector);
   const word=card&&(saved.unit?card.querySelector('.word[data-code-unit="'+CSS.escape(saved.unit)+'"]'):card.querySelectorAll('.words:not(.inline-words)>.word')[saved.index]);
   let target=word||card;
   if(advance){
    let next=nextHit(container,target,card);
    if(!next&&paging(scope)<pages(scope)){await load(paging(scope)+1);next=nextHit(container,null,null);}
    if(origin!==saved||workspace!==scope||activeLanguage!==language)return;
    if(next)target=next;
    else corporiumStatus(ui('已到最后一条命中。','You have reached the last match.'));
   }
   clear();
   if(target?.isConnected){
    const fold=target.closest('.example-group')?.querySelector('.example-group-fold');if(fold)fold.open=true;
    focusResult(target,saved.top);
   }else{
    container.tabIndex=-1;container.focus({preventScroll:true});window.scrollTo({top:saved.scroll,behavior:'instant'});
    corporiumStatus(ui('检索结果已更新，原词格已不在本页。','Results updated. The original word is no longer on this page.'));
   }
  }finally{busy=false;actions.inert=false;}
 }
 workspaceTabs.addEventListener('click',e=>{if(e.target.closest('[id^="workspace-"]'))clear();});
 $('language-select').addEventListener('change',clear);
 $('brand-language-menu').addEventListener('click',e=>{if(e.target.closest('[data-language]'))clear();});
 for(const id of ['search','clear','library-search','library-clear'])$(id).addEventListener('click',clear);
 window.CorporiumSearchReturn={follow,
  willReadCorpus:language=>busy&&origin?.scope==='corpus'&&origin.language===language,
  workspaceChanged(){if(origin&&!['corpus','library','dictionary'].includes(workspace))clear();}
 };
})();

/* Shared custom-field choices; names remain user data in either UI language. */
(()=>{
 let sequence=0,owner=null,signature='';
 const selectors=()=>[$('field'),$('library-field'),$('survey-search-scope')].filter(Boolean);
 async function refresh(){
  if(typeof initialLanguageReady!=='undefined')await initialLanguageReady;
  const lid=activeLanguage,ticket=++sequence,data=await api('sentence-search-fields?language='+encodeURIComponent(lid));
  if(ticket!==sequence||lid!==activeLanguage)return;
  const next=JSON.stringify(data);if(owner===lid&&signature===next)return;
  for(const select of selectors()){
   const previous=owner===lid?select.value:'all';
   select.querySelectorAll('[data-custom-search-fields]').forEach(node=>node.remove());
   for(const [id,zh,en] of [['layers','附加标注层','Extra tiers'],['writings','自定义书写形式','Written forms']])if(![...select.options].some(o=>o.value===id))select.add(new Option(globalThis.CorporiumI18n?.ui(zh,en)??zh,id));
   for(const [kind,zh,en] of [['layer','附加标注层','Extra tiers'],['writing','自定义书写形式','Written forms']]){
    const group=document.createElement('optgroup');group.dataset.customSearchFields='';group.label=globalThis.CorporiumI18n?.ui(zh,en)??zh;
    for(const f of data.fields.filter(f=>f.group===kind))group.append(new Option(f.name,f.id));
    if(group.children.length)select.append(group);
   }
   if(![...select.options].some(o=>o.value===previous)){const missing=new Option(globalThis.CorporiumI18n?.ui('原字段已删除，请重新选择','Field removed; choose another field')??'原字段已删除，请重新选择',previous);missing.dataset.customSearchFields='';select.add(missing);}
   select.value=previous;
  }
  owner=lid;signature=next;
 }
 window.corporiumRefreshSentenceSearchFields=refresh;
 const previous=loadTexts;loadTexts=async function(...args){const result=await previous(...args);await refresh();return result;};
 for(const select of selectors())select.addEventListener('focus',()=>refresh().catch(e=>corporiumAlert(e.message)));
 refresh().catch(e=>corporiumAlert(e.message));
})();
