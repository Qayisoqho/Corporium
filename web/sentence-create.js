/* New sentences are local instances of the shared annotation editor until saved. */
function sentenceDraftEmpty(d){
 return !['ipa','translation','notes','original','source','language_notes','grammaticality'].some(k=>String(d.body[k]||'').trim())&&!d.body.words.some(w=>w.form.trim()||w.gloss.trim())&&!d.cells.some(c=>c.value.trim());
}
function discardEmptySentenceDrafts(){
 for(const [key,d] of inlineDrafts)if(d.isNew&&!d.saving&&sentenceDraftEmpty(d)){inlineDrafts.delete(key);d.host?.remove();d.onDiscard?.();}
}
async function leaveSentenceDrafts(){
 discardEmptySentenceDrafts();
 if([...inlineDrafts.values()].some(d=>d.isNew))throw Error((globalThis.CorporiumI18n?.f("4ef2d2e24ec9e9",()=>[])??'请先保存或取消正在新建的句子。'));
}
async function leaveSentenceDraftsForLexeme(view){
 const selected=window.dictionaryEntryKind?.()==='morpheme'?window.dictionaryMorphemeSelection?.():dictionarySelection;
 // Re-reading this entry after a save is not navigation away from its draft.
 if(workspace==='dictionary'&&selected===view.args[0])return;
 await leaveSentenceDrafts();
}
async function revealCreatedRecord(node,current=()=>true){
 await nextLayoutFrame();await nextLayoutFrame();
 if(typeof node==='function')node=node();
 if(!current()||!node?.isConnected)return;
 if(!node.hasAttribute('tabindex'))node.tabIndex=-1;
 node.focus({preventScroll:true});node.scrollIntoView({block:'nearest',behavior:'instant'});
}
function sentenceDraftMount(target,position){
 // Embedded editors use semantic anchors; their surrounding evidence panel may
 // itself be replaced. Never locate a replacement by a changing child index.
 const scope=target.closest('[id]'),id=target.id,scopeId=scope?.id;
 const fallback=id?target.parentElement?.closest('[id]'):scope,fallbackId=fallback?.id;
 const selector=target.hasAttribute('data-evidence-list')?'[data-evidence-list="'+CSS.escape(target.dataset.evidenceList)+'"]':
  target.hasAttribute('data-independent-evidence')?'[data-independent-evidence]':
  target.classList.contains('tl-editor-body')?'.tl-editor-body':null;
 const reveal=host=>{const root=host.closest?.('[data-live-morpheme-evidence],#dictionary-detail');if(root)window.CorporiumDictionaryEvidence?.refresh(root);};
 return {workspace,language:activeLanguage,restore(host){
  const anchor=target.isConnected?target:id?$(id):selector&&$(scopeId)?.querySelector(selector);
  if(!anchor?.isConnected){
   // A failed refresh may leave only its error panel. Keep the draft usable
   // there as well; it still owns its original save target and validation.
   const panel=fallback?.isConnected?fallback:$(fallbackId);if(panel?.isConnected){panel.append(host);reveal(host);}return;
  }
  if(position==='before')anchor.before(host);else anchor[position](host);
  reveal(host);
 }};
}
async function preserveSentenceDrafts(work){
 const owner=workspace,language=activeLanguage;
 let focused=document.activeElement;
 const remember=e=>{focused=e.target;};document.addEventListener('focusin',remember,true);
 try{return await work();}finally{
  document.removeEventListener('focusin',remember,true);
  // Read requests can overlap saves, cancellations or draft creation. Inspect
  // the live map after the read; retired/replaced drafts must never reappear.
  if(workspace===owner&&activeLanguage===language){
   for(const d of inlineDrafts.values())if(d.isNew&&d.mount?.workspace===owner&&d.mount.language===language&&!d.host.isConnected)d.mount.restore(d.host);
   if(focused?.isConnected&&document.activeElement===document.body&&
      [...inlineDrafts.values()].some(d=>d.isNew&&d.host.contains(focused)))focused.focus({preventScroll:true});
  }
 }
}
window.corporiumPreserveSentenceDrafts=preserveSentenceDrafts;
async function beginSentenceDraft(options={}){
 // Capture an embedded container's scope before any await: a pending read may
 // replace that container while annotation layers are being fetched.
 const embeddedMount=options.host?sentenceDraftMount(options.host,workspace==='corpus'?'append':'prepend'):null;
 await leaveSentenceDrafts();
 if(inlineDrafts.size)throw Error((globalThis.CorporiumI18n?.f("7b4b55309f371d",()=>[])??'请先保存或取消正在编辑的句子。'));
 const kind=options.kind||'independent',lid=options.language_id||activeLanguage;
 if(lid==='all')throw Error((globalThis.CorporiumI18n?.f("d4f5e1484c024f",()=>[])??'请先选择一种语言。'));
 const originWorkspace=workspace,originLanguage=activeLanguage;
 if(kind==='corpus'&&workspace==='corpus'&&options.text_id){
  clearFilters();window.CorporiumDialogue?.showOriginal(options.text_id);
  await selectText(options.text_id,{readResults:false});
  page=Number.MAX_SAFE_INTEGER;await search();
  if(workspace!==originWorkspace||activeLanguage!==originLanguage||selected!==options.text_id)return;
 }
 const layers=await api('layers?lexical_language='+encodeURIComponent(lid));
 if(workspace!==originWorkspace||activeLanguage!==originLanguage)return;
 if(kind==='corpus'&&workspace==='corpus'&&selected!==options.text_id)return;
 if(inlineDrafts.size)throw Error((globalThis.CorporiumI18n?.f("dcef2e484f007e",()=>[])??'请先保存或取消正在编辑的句子。'));
 const id='draft:'+crypto.randomUUID(),key=inlineKey(kind,id),host=document.createElement('article');host.className='entry new-sentence-draft';
 const d={kind,id,isNew:true,workspace,language_id:lid,owner_language:lid,body:{ipa:'',translation:'',notes:'',original:'',words:[]},words:[],cells:[],before:[],layers,orphaned:[],dirty:false,...options,host};
 d.onSaved??=kind==='corpus'&&workspace==='corpus'?saveNewCorpusInPlace:
  workspace==='library'?r=>window.CorporiumExampleGroups.revealCreated(r.id):
  workspace==='dictionary'&&!options.host?async r=>{
   exampleSource='independent';exampleForm='all';
   const scope=window.dictionarySearchScope?.(),filtered=scope?.query?.trim()||scope?.search?.conditions?.length;
   const sameEntry=displayedLexeme&&dictionarySelection===displayedLexeme.id&&(!d.targets?.length||d.targets.some(t=>t.lexeme_id===displayedLexeme.id));
   if(sameEntry&&!filtered){
    await Promise.all([focusStandaloneExample(r.id),window.corporiumRefreshDictionaryReferenceState?.()]);
    return true;
   }
   await loadDictionary();await focusStandaloneExample(r.id);return true;
  }:undefined;
 const slot='new:'+crypto.randomUUID();d.words.push({id:slot,protected:false});d.body.words.push({form:'',gloss:''});
 inlineDrafts.set(key,d);
 host.innerHTML=(globalThis.CorporiumI18n?.f("d8661b92678a4b",()=>[renderEditableExample(d.body,kind,id)])??'<div class="entry-head"><strong>新建句子</strong><small>保存后建立记录，可保存空句</small></div>'+renderEditableExample(d.body,kind,id));
 const target=options.host||({'corpus':$('results'),'library':$('library-results'),'dictionary':$('standalone-examples'),'survey':$('survey-content'),'timeline':$('tl-editor')}[workspace])||main;
 d.mount=embeddedMount||sentenceDraftMount(target,workspace==='corpus'?'append':workspace==='timeline'?'prepend':'before');
 d.mount.restore(host);host.querySelector('[data-inline-field="ipa"]')?.focus({preventScroll:true});host.scrollIntoView({block:'nearest'});
 return d;
}
async function saveNewCorpusInPlace(r,d){
 const current=()=>workspace===d.workspace&&activeLanguage===d.language_id&&selected===d.text_id;
 if(!current())return true;
 const location=await api('entry-page?'+new URLSearchParams({id:r.id,page_size:pageSize()}));
 if(!current())return true;
 d.host?.remove();clearFilters();page=location.page;
 await loadTexts();if(!current())return true;
 await search();return true;
}
(()=>{
 const oldStandalone=openStandalone;
 openStandalone=async function(x,e=null){if(e)return oldStandalone(x,e);return beginSentenceDraft({kind:'independent',language_id:x.language_id,targets:x.id?[{lexeme_id:x.id}]:[]});};
 $('add').textContent=(globalThis.CorporiumI18n?.f("3631315ff720ca",()=>[])??'＋ 添加句子');
 $('add').onclick=safe(()=>beginSentenceDraft({kind:'corpus',text_id:selected,onSaved:saveNewCorpusInPlace}));
 const previousHome=showHome;showHome=async function(...args){try{await leaveSentenceDrafts();return previousHome(...args);}catch(e){await corporiumAlert(e.message);}};
 const previousWorkspace=setWorkspace;setWorkspace=async function(name){if(name!==workspace)await leaveSentenceDrafts();return previousWorkspace(name);};
 const previousLanguage=switchLanguage;switchLanguage=async function(id){if(id!==activeLanguage)await leaveSentenceDrafts();return previousLanguage(id);};
 window.CorporiumViewFlows.text.on('guard','sentence-drafts',()=>leaveSentenceDrafts(),10);
 window.CorporiumViewFlows.lexeme.on('guard','sentence-drafts',leaveSentenceDraftsForLexeme,20);
 // Add code editing (one Tab-separated line per word) to every shared sentence's More menu, including timeline cards.
 document.addEventListener('click',safe(async e=>{const b=e.target.closest('[data-tab-edit]');if(!b)return;const card=b.closest('.editable-example'),kind=card.dataset.exampleKind,id=card.dataset.exampleId;
  if(inlineDrafts.has(inlineKey(kind,id)))throw Error((globalThis.CorporiumI18n?.f("4b2bd730b0b71d",()=>[])??'请先保存或取消标注编辑。'));
  if(kind==='independent'){const record=await api('independent-example?id='+encodeURIComponent(id));await oldStandalone({language_id:record.language_id},record);}
  else{const d=await api('annotations?'+new URLSearchParams({kind,id}));await edit({...d.body,id,revision:d.revision,text_language_id:d.owner_language,title:(globalThis.CorporiumI18n?.f("944a91dc4066c2",()=>[])??'使用代码进行编辑'),position:''});}
 }));
 const previousRender=renderEditableExample;renderEditableExample=function(e,kind,id){let html=previousRender(e,kind,id);if(!briefMode&&!inlineDrafts.has(inlineKey(kind,id)))html=html.replace('<div class="inline-tools">',(globalThis.CorporiumI18n?.f("cb5ddd4afc34f9",()=>[])??'<div class="inline-tools"><button type="button" data-tab-edit>使用代码进行编辑</button>'));return html;};
 // Use the same compact search structure as the text workspace.
 $('library-source').value='independent';$('library-source').closest('label').hidden=true;
 const searchBox=document.createElement('section');searchBox.className='search';
 const row=libraryPanel.querySelector('.search-row'),filters=libraryPanel.querySelector('.filters');row.before(searchBox);searchBox.append(row);
 row.prepend($('library-field'));$('library-search').classList.add('primary');
 const options=document.createElement('details');options.className='workbench-search-options';options.innerHTML=(globalThis.CorporiumI18n?.f("838c79b3796c67",()=>[])??'<summary>检索选项</summary>');options.append(filters);searchBox.append(options);
 const libraryActions=document.createElement('div');libraryActions.className='actions';libraryActions.append($('library-survey-back'),$('library-add'));libraryPanel.querySelector('.workbench-heading').append(libraryActions);
 const clear=$('library-clear');clear.onclick=()=>{$('library-query').value='';$('library-field').value='all';$('library-mode').value='contains';$('library-case').checked=false;$('library-search').click();};filters.append(clear);
 const batch=document.createElement('details');batch.className='workbench-batch';batch.innerHTML=(globalThis.CorporiumI18n?.f("c6bce64840fac5",()=>[])??'<summary>批量操作</summary><div class="organize-bar"></div>');searchBox.after(batch);
 for(const b of [...row.querySelectorAll('button')])if(b!==$('library-search'))batch.lastElementChild.append(b);
 const resultsBar=document.createElement('div');resultsBar.className='workbench-result-tools';$('library-count').before(resultsBar);resultsBar.append($('library-count'),$('library-top'));
 // Independent examples have a peer workspace tab, immediately after the dictionary.
 libraryButton.hidden=false;libraryButton.textContent=(globalThis.CorporiumI18n?.f("05559e3ccdb58c",()=>[])??'独立例句');$('workspace-dictionary').after(libraryButton);
 $('library-survey-back').hidden=true;
})();
