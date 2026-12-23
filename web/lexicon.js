// Linking preserves the current gloss; later meaning edits sync by stable sense IDs.
let exampleKind='all',exampleRequest=0;
let workspace='corpus',dictionaryPage=1,dictionarySelection=null,dictionaryRequest=0,dictionaryMissingNotice='';
let editingLexeme=null,lexemeDirty=false,linkUnit=null,linkLexeme=null,linkRequest=0;
let displayedLexeme=null;
let displayedLexemeContext=null;
const tagNames={register:(globalThis.CorporiumI18n?.f("f3164bee1aa1b6",()=>[])??'语域'),region:(globalThis.CorporiumI18n?.f("5bcb932ebe3aae",()=>[])??'地域'),period:(globalThis.CorporiumI18n?.f("77e999749b763f",()=>[])??'使用年代与状态'),generation:(globalThis.CorporiumI18n?.f("679ff23a7801c2",()=>[])??'使用人群与代际'),domain:(globalThis.CorporiumI18n?.f("a411919c660946",()=>[])??'领域'),other:(globalThis.CorporiumI18n?.f("32265f77c65fb8",()=>[])??'其他')};
const main=document.querySelector('main'),corpusWorkspace=document.createElement('div');
corpusWorkspace.id='corpus-workspace';
for(const child of [...main.children])if(child!==undoPanel)corpusWorkspace.append(child);
main.append(corpusWorkspace);
const workspaceTabs=document.createElement('nav');workspaceTabs.className='workspace-tabs';workspaceTabs.setAttribute('aria-label',(globalThis.CorporiumI18n?.f("536df6e221459f",()=>[])??'工作区'));
workspaceTabs.innerHTML=(globalThis.CorporiumI18n?.f("88fc806fcd5864",()=>[])??'<button id="workspace-corpus" aria-pressed="true">文本语料</button><button id="workspace-dictionary" aria-pressed="false">词典</button>');
main.prepend(workspaceTabs);
const dictionaryPanel=document.createElement('section');dictionaryPanel.id='dictionary-workspace';dictionaryPanel.hidden=true;
dictionaryPanel.innerHTML=(globalThis.CorporiumI18n?.f("a702d9cdfee309",()=>[])??'<div class="dictionary-heading"><div><div class="eyebrow">LEXICON · 词典与语料例证</div><h1 id="dictionary-title">词典</h1><p>词条 → 词类用法 → 义项。语料中的简短标注独立保留。</p></div><button id="new-lexeme" class="primary">＋ 新建词条</button></div><div class="search-row"><input id="dictionary-query" aria-label="检索词典" placeholder="检索词形、释义、变体、使用标签或备注"><button id="dictionary-search">检索词典</button></div><p id="dictionary-notice" role="status"></p><div class="dictionary-columns"><div class="dictionary-list-panel"><div class="dictionary-list-controls"><div id="dictionary-count"></div><label>每页 <select id="dictionary-page-size" aria-label="每页条目数"><option>10</option><option>20</option><option selected>30</option><option>50</option><option>100</option><option>200</option><option>500</option><option>1000</option><option value="all">全部</option></select></label></div><nav id="dictionary-top-pagination" aria-label="词典上方分页"></nav><div id="dictionary-list"></div><div class="pagination"><button id="dictionary-prev">上一页</button><span id="dictionary-page"></span><button id="dictionary-next">下一页</button></div></div><section id="dictionary-detail"><div class="empty">选择一个词条查看详细释义与语料例证。</div></section></div>');
main.append(dictionaryPanel);
setupSidebarTitlePan($('dictionary-list'),{row:'[data-lexeme]',mask:'.lexeme-title-mask',text:'.lexeme-title'});
try{const saved=localStorage.getItem('corporium-dictionary-page-size');if(['10','20','30','50','100','200','500','1000','all'].includes(saved))$('dictionary-page-size').value=saved;}catch{}
$('dictionary-page-size').onchange=dictSafe(async()=>{dictionaryPage=1;window.resetMorphemePage?.();try{localStorage.setItem('corporium-dictionary-page-size',$('dictionary-page-size').value);}catch{}await loadDictionary();});
function dictSafe(fn){return async(...args)=>{try{await fn(...args)}catch(e){if(e.name==='AbortError')return;$('dictionary-notice').textContent=e.message;$('notice').textContent=e.message;}};}
async function setWorkspace(name){
 workspace=name;
 // Draft guards in the outer wrappers finish before this activation. Commit
 // all panel visibility and navigation geometry before any asynchronous read.
 const roots={corpus:'corpus-workspace',dictionary:'dictionary-workspace',library:'example-library',grammar:'grammar-workspace',survey:'survey-workspace',timeline:'timeline-workspace',analysis:'analysis-workspace'};
 for(const [kind,id] of Object.entries(roots)){
  const panel=$(id);if(panel)panel.hidden=kind!==name;
  $('workspace-'+kind)?.setAttribute('aria-pressed',String(kind===name));
 }
 window.corporiumActivateWorkspace?.();
 window.corporiumSyncInlineDrafts?.();
 if(name==='dictionary'&&!window.corporiumReuseDictionary?.())await loadDictionary();
}
$('workspace-corpus').onclick=dictSafe(()=>setWorkspace('corpus'));
$('workspace-dictionary').onclick=dictSafe(()=>setWorkspace('dictionary'));
document.querySelector('aside').addEventListener('click',e=>{if(workspace!=='corpus'&&e.target.closest('[data-text],#all,#new,#import'))dictSafe(()=>setWorkspace('corpus'))();},true);
new MutationObserver(()=>{if(workspace==='dictionary')$('dictionary-notice').textContent=$('notice').textContent;}).observe($('notice'),{childList:true,subtree:true,characterData:true});
function showTags(tags=[]){return tags.map(t=>`<span class="lex-tag" title="${esc(t.note||'')}">${esc(tagNames[t.type]||t.type)}：${esc(t.value)}${t.note?' · '+esc(t.note):''}</span>`).join('');}
function clearDictionaryMissingNotice(message){if(message)for(const id of ['notice','dictionary-notice'])if($(id)?.textContent===message)$(id).textContent='';}
function dictionaryListKey(){
  return JSON.stringify([activeLanguage,dictionaryPage,$('dictionary-query').value,$('dictionary-page-size').value,window.dictionaryOrganizationParams?.(),window.dictionarySearchParams?.()]);
}
async function loadDictionary(withDetail=true,preloaded=null){
  const seq=++dictionaryRequest,lid=activeLanguage,fontPreparation=window.corporiumPrepareFonts?.();
  const list=$('dictionary-list'),listKey=dictionaryListKey(),listScroll=list.dataset.pageKey===listKey?list.scrollTop:0;
  const result=preloaded?.listResult||await api('lexemes?'+new URLSearchParams({q:$('dictionary-query').value,page:dictionaryPage,page_size:$('dictionary-page-size').value,summary:'1',...(window.dictionaryOrganizationParams?.()||{}),...(window.dictionarySearchParams?.()||{})}));
  await fontPreparation;if(seq!==dictionaryRequest||lid!==activeLanguage)return;
  window.dictionaryOrganizationResult?.(result);
  dictionaryPage=result.page;
  topPagination($('dictionary-top-pagination'),result.page,result.pages,async target=>{dictionaryPage=target;await loadDictionary();});$('dictionary-top-pagination').hidden=result.pages<=1;$('dictionary-list').nextElementSibling.hidden=result.pages<=1;
  $('dictionary-title').textContent=(globalThis.CorporiumI18n?.f("caa7b38aeca15b",()=>[languageList.find(l=>l.id===activeLanguage)?.name||(globalThis.CorporiumI18n?.f("ec0257354beb5e",()=>[])??'全部语言')])??(languageList.find(l=>l.id===activeLanguage)?.name||'全部语言')+' · 词典');
  $('dictionary-count').textContent=(globalThis.CorporiumI18n?.f("bc0ed6be8fb8d7",()=>[result.total])??result.total+' 个词条');$('dictionary-page').textContent=result.page+' / '+result.pages;
  $('dictionary-prev').disabled=result.page===1;$('dictionary-next').disabled=result.page===result.pages;
  renderDictionaryList($('dictionary-list'),result.items,{attribute:'data-lexeme',selectedId:()=>dictionarySelection,select:id=>dictSafe(()=>showLexeme(id))(),empty:(globalThis.CorporiumI18n?.f("9093ee7248cf42",()=>[])??'<p class="empty">暂无词条。可以新建，也可以从语料中的词形开始。</p>'),transform:window.dictionaryClassList,html:x=>{if(x.dictionaryClass)return window.dictionaryClassHeading(x.dictionaryClass);const markup=(x=>{const pos=x.body.usages.map(u=>usageLabel(u)).join(' / ');return `<button class="lexeme-list-item" data-lexeme="${esc(x.id)}" aria-label="${esc(lexemePlainLabel(x)+(pos?'，'+pos:''))}" aria-pressed="false"><span class="lexeme-list-heading"><span class="lexeme-title-mask" title="${esc(lexemePlainLabel(x))}"><strong class="lexeme-title ui-optical-label" style="${languageTypography(JSON.parse(languageList.find(l=>l.id===(x.language_id||activeLanguage))?.metadata||'{}'))}">${lexemeLabel(x)}</strong></span><span class="lexeme-list-pos ui-optical-label" title="${esc(pos)}">${esc(pos)}</span></span>${x.expression_match?.length?'<small>'+esc((globalThis.CorporiumI18n?.ui('表达：','Expression: ')??'表达：')+x.expression_match.map(e=>e.form).join(' · '))+'</small>':''}${x.body.homonym_note?'<small>'+esc(x.body.homonym_note)+'</small>':''}</button>`;})(x);return window.dictionarySelectableRow?.(x,markup)||markup;}});
  list.dataset.pageKey=listKey;list.scrollTop=listScroll;
  if(withDetail&&dictionarySelection){try{await showLexeme(dictionarySelection,1,preloaded?.record?.id===dictionarySelection?preloaded:null);}catch(error){dictionaryMissingNotice=error.message;$('dictionary-detail').innerHTML=(globalThis.CorporiumI18n?.f("7de22aa8f2da29",()=>[])??'<p>该词条已不存在，或已撤销。</p>');}}
}
const loadLexemeListOnly=loadDictionary;
async function refreshDictionaryListOnly(withDetail=true){
 if(window.dictionaryEntryKind?.()==='morpheme'&&window.corporiumRefreshMorphemeListOnly)return window.corporiumRefreshMorphemeListOnly();
 return loadLexemeListOnly(withDetail);
}
let dictionaryReferenceRequest=0;
window.corporiumRefreshDictionaryReferenceState=async(prepared=null)=>{
 if(workspace!=='dictionary')return;
 const kind=window.dictionaryEntryKind?.()||'lexeme',id=kind==='morpheme'?window.dictionaryMorphemeSelection?.():dictionarySelection,owner=activeLanguage,root=$(kind==='morpheme'?'morpheme-detail':'dictionary-detail'),button=$(kind==='morpheme'?'morpheme-delete':'delete-lexeme');
 if(!id||!button||!root||root.dataset.referenceId!==id)return;
 const request=++dictionaryReferenceRequest,state=prepared?.id===id?prepared.state:await originalApi('dictionary-reference-state?'+new URLSearchParams({id}));
 if(request!==dictionaryReferenceRequest||workspace!=='dictionary'||owner!==activeLanguage||kind!==(window.dictionaryEntryKind?.()||'lexeme')||(kind==='morpheme'?window.dictionaryMorphemeSelection?.():dictionarySelection)!==id||!button.isConnected||root.dataset.referenceId!==id)return;
 if(state.revision!==Number(root.dataset.referenceRevision)){button.disabled=true;button.title=globalThis.CorporiumI18n?.ui('条目已修改，请重新打开后删除','Entry changed; reopen it before deleting')??'条目已修改，请重新打开后删除';return;}
 button.disabled=!state.can_delete;button.title=state.can_delete?'':state.expressions?(globalThis.CorporiumI18n?.ui('仍被搭配与表达引用，请先调整表达归属','Used by expressions; adjust their links first')??'仍被搭配与表达引用，请先调整表达归属'):state.components?(globalThis.CorporiumI18n?.ui('仍有关联组分，请先解除关联','Linked components remain; unlink them first')??'仍有关联组分，请先解除关联'):(globalThis.CorporiumI18n?.ui('仍有关联例句，请先解除关联','Linked examples remain; unlink them first')??'仍有关联例句，请先解除关联');
};
function mountDictionaryUnlinkAll(add,x,refresh,count=null){
 if(!add)return;
 let actions=add.closest('.dictionary-evidence-actions');if(!actions){actions=document.createElement('span');actions.className='dictionary-evidence-actions';add.before(actions);actions.append(add);}
 actions.querySelector('[data-unlink-all]')?.remove();
 const button=document.createElement('button');button.type='button';button.dataset.unlinkAll='';button.textContent=globalThis.CorporiumI18n?.ui('解除全部关联','Unlink all')??'解除全部关联';button.disabled=count===0;actions.append(button);
 button.onclick=dictSafe(async()=>{if(button.disabled)return;button.disabled=true;try{
  await leaveSentenceDrafts();
  const message=globalThis.CorporiumI18n?.ui('解除此条目与全部文本句子和独立例句的关联？例句内容保留，可一步撤销。','Unlink this entry from all text sentences and independent examples? Sentence content is kept. This can be undone in one step.')??'解除此条目与全部文本句子和独立例句的关联？例句内容保留，可一步撤销。';
  if(!await corporiumConfirm(message))return;
  await api('lexeme-unlink',{all:true,lexeme_id:x.id,revision:x.revision,confirmed:true,_language:x.language_id});
  await refreshUnlinkedExamples(refresh);await window.corporiumSentenceInspector?.refresh?.();
 }finally{if(button.isConnected)button.disabled=count===0;}});
}
async function refreshUnlinkedExamples(refresh){
 const scope=window.dictionarySearchScope?.(),filtered=scope?.query?.trim()||scope?.search?.conditions?.length;
 // Evidence text participates in dictionary searches. Keep filtered results
 // current without recreating the open detail and its unrelated sections.
 await Promise.all([refresh(),filtered?refreshDictionaryListOnly(false):Promise.resolve(),window.corporiumRefreshDictionaryReferenceState?.()]);
}
$('dictionary-search').onclick=dictSafe(async()=>{dictionaryPage=1;await loadDictionary();});
$('dictionary-query').onkeydown=e=>{if(e.key==='Enter')$('dictionary-search').click();};
$('dictionary-prev').onclick=dictSafe(async()=>{dictionaryPage--;await loadDictionary();});
$('dictionary-next').onclick=dictSafe(async()=>{dictionaryPage++;await loadDictionary();});
// Selection belongs to this visible page, never to hidden pages or filters.
function wireExampleSelection(section,items,unlink){
 const selected=new Set(),boxes=[...section.querySelectorAll('[data-example-select]')];let busy=false;
 const bars=[...section.querySelectorAll('[data-example-page-actions]')];
 for(const bar of bars){globalThis.CorporiumDictionaryEvidence?.preparePage(bar);bar.insertAdjacentHTML('beforeend',(globalThis.CorporiumI18n?.f("08bb345c0052b5",()=>[])??'<label class="example-select-all"><input type="checkbox" data-example-all>勾选本页全部</label><button type="button" data-example-unlink-selected disabled>解除选中关联</button>'));}
 function sync(){
  for(const box of boxes)box.checked=selected.has(+box.dataset.exampleSelect);
  for(const bar of bars)globalThis.CorporiumDictionaryEvidence?.pageState(bar,selected.size,busy);
  for(const bar of bars){const all=bar.querySelector('[data-example-all]'),button=bar.querySelector('[data-example-unlink-selected]');all.checked=items.length>0&&selected.size===items.length;all.indeterminate=selected.size>0&&selected.size<items.length;all.disabled=busy||!items.length;button.disabled=busy||!selected.size;button.textContent=busy?(globalThis.CorporiumI18n?.f("b2cdd57689c39e",()=>[])??'正在解除…'):(globalThis.CorporiumI18n?.f("e4877760fb5f34",()=>[selected.size?'（'+selected.size+'）':''])??'解除选中关联'+(selected.size?'（'+selected.size+'）':''));}
 }
 const run=dictSafe(async rows=>{
  if(busy||!rows.length)return;
  busy=true;const controls=[...section.querySelectorAll('button,input,select')].map(el=>[el,el.disabled]);for(const [el] of controls)el.disabled=true;sync();
  try{await leaveSentenceDrafts();if(section.isConnected)await unlink(rows);}finally{busy=false;for(const [el,disabled] of controls)el.disabled=disabled;sync();}
 });
 for(const box of boxes)box.onchange=()=>{const i=+box.dataset.exampleSelect;if(box.checked)selected.add(i);else selected.delete(i);sync();};
 for(const bar of bars){bar.querySelector('[data-example-all]').onchange=e=>{selected.clear();if(e.target.checked)items.forEach((_,i)=>selected.add(i));sync();};bar.querySelector('[data-example-unlink-selected]').onclick=()=>run([...selected].map(i=>items[i]));}
 section.querySelectorAll('[data-example-unlink]').forEach(button=>button.onclick=()=>run([items[+button.dataset.exampleUnlink]]));sync();
}
function corpusEvidenceLinks(item){return item.links||[item];}
function syncCorpusEvidenceIdentity(root,links){
 root.querySelectorAll('[data-corpus-link]').forEach((row,index)=>{
  const link=links[index];if(!link)return;
  row.dataset.corpusLink=link.id;row.dataset.evidenceKind=link.kind;
  row.dataset.evidenceWord=link.active&&Number.isInteger(link.word_position)?String(link.word_position):'';
 });
}
function corpusEvidenceDetails(item,x,tags,offset=0,{selectable=true,classification=true,unlink='data-example-unlink'}={}){
 const ui=(zh,en)=>globalThis.CorporiumI18n?.ui(zh,en)??zh;
 return corpusEvidenceLinks(item).map((link,index)=>{
  const i=offset+index;
  const review=link.review_reason|| (link.component_review?ui('关联的形态分析组分已改变或删除','Linked analysis component changed or was deleted'):ui('原单位已失效或语言已改变','Original unit is inactive or its language changed'));
  const slot=link.active&&Number.isInteger(link.word_position)?ui('第 '+(link.word_position+1)+' 格','Cell '+(link.word_position+1))+' · ':'';
  return `<section class="corpus-evidence-link ${link.needs_review?'needs-review':''}" data-corpus-link="${esc(link.id)}" data-evidence-word="${link.active&&Number.isInteger(link.word_position)?link.word_position:''}"><div class="lex-example-source">${selectable?`<input type="checkbox" data-example-select="${i}" aria-label="${esc(ui('选择关联 '+(i+1),'Select link '+(i+1)))}">`:''}<strong class="dictionary-wordform">${rich(link.display_form??link.form)}</strong> <span class="gloss">${richGloss(link.display_gloss??link.gloss,x.language_id)}</span><small>${esc(slot)}${link.kind==='word'?ui('整词','Word'):ui('语素','Morpheme')}${link.needs_review?' · '+esc(ui('待核对：','Review: ')+review):''}</small><button ${unlink}="${i}">${ui('解除关联','Unlink')}</button></div>${classification?`<div class="lex-example-classification"><span>${corpusEvidenceLabel(link,x.body)}</span>${morphEvidence(link,x.body,tags)}</div>`:''}${dictionaryLinkNoteHtml(link.notes)}</section>`;
 }).join('');
}
function corpusEvidenceSentence(item){
 return item.entry?`<p>${esc(item.title)} · ${globalThis.CorporiumI18n?.ui('第 '+item.position+' 句','Sentence '+item.position)??'第 '+item.position+' 句'}</p><div class="lex-example-body">${renderDictionaryExample({...item.entry,text_language_id:item.text_language,position:item.position},'corpus',item.entry_id,corpusEvidenceLinks(item))}</div>`:(globalThis.CorporiumI18n?.ui('原句已删除；撤销删除可恢复。','The original sentence was deleted; undo the deletion to restore it.')??'原句已删除；撤销删除可恢复。');
}
async function renderLexemeExamples(x,morphData,examples,request){
 const id=x.id,section=$('corpus-examples-section');if(!section||dictionarySelection!==id||request!==exampleRequest)return;
 const linkItems=examples.items.flatMap(corpusEvidenceLinks);
 globalThis.CorporiumDictionaryEvidence?.releaseFilter(section.closest('#dictionary-detail'),'example-kind');
 section.dataset.corpusCount=String(examples.occurrences??examples.total);
 section.classList.toggle('brief-empty',!(examples.reference_total??examples.total));
 const priorHolder=section.querySelector('#lexeme-examples');if(priorHolder)window.CorporiumSentencePages?.suspend(priorHolder);
 section.innerHTML=(globalThis.CorporiumI18n?.f("96fd1fc8f6c0c5",()=>[examples.occurrences??examples.total,'',(examples.reference_total??examples.total)?'':'hidden','',examples.total?'':'hidden',examples.total?'':'hidden'])??`<h3>语料引用 · ${examples.occurrences??examples.total} 次出现</h3><label ${(examples.reference_total??examples.total)?'':'hidden'}>例证类型 <select id="example-kind"><option value="all">全部</option><option value="word">整词</option><option value="morpheme">语素</option></select></label><nav id="examples-top-pagination" ${examples.total?'':'hidden'} aria-label="语料例证上方分页"></nav><div id="lexeme-examples"></div><nav id="examples-bottom-pagination" ${examples.total?'':'hidden'} aria-label="语料例证下方分页"></nav>`);
 if(priorHolder)section.querySelector('#lexeme-examples').replaceWith(priorHolder);
 section.exampleRequest=(section.exampleRequest||0)+1;
 const path=target=>'lexeme-examples?'+new URLSearchParams({id,page:target,kind:exampleKind,form_id:exampleForm,sentences:'1'});
 const refresh=async target=>{
  await leaveSentenceDrafts();const seq=++section.exampleRequest,current=()=>seq===section.exampleRequest&&section.isConnected&&request===exampleRequest;
  try{const next=await api(path(target));await window.corporiumPrepareEvidence?.(next);if(current())await renderLexemeExamples(x,morphData,next,request);}
  catch(error){if(current())await renderLexemeExamples(x,morphData,examples,request);throw error;}
 };
 const sameLinks=(a,b)=>a.length===b.length&&a.every((e,i)=>e.entry_id===b[i].entry_id&&corpusEvidenceLinks(e).map(l=>l.id).join(',')===corpusEvidenceLinks(b[i]).map(l=>l.id).join(','));
 function updateLinks(){linkItems.splice(0,linkItems.length,...examples.items.flatMap(corpusEvidenceLinks));syncCorpusEvidenceIdentity(section,linkItems);}
 section.refreshCurrentExamples=async source=>{
  const seq=section.exampleRequest,next=await api(path(examples.page));
  if(!section.isConnected||seq!==section.exampleRequest||request!==exampleRequest||dictionarySelection!==id)return;
  if(source?.redraw||source?.kind==='lexeme'&&source.id===id||!sameLinks(next.items,examples.items)){await renderLexemeExamples(x,morphData,next,request);return;}
  next.items.forEach((e,i)=>{Object.assign(examples.items[i],e);if(source?.kind!=='corpus'||e.entry_id!==source.id||!e.entry)return;const host=$('lexeme-examples').children[i]?.querySelector('.lex-example-body');if(host)host.innerHTML=renderDictionaryExample({...e.entry,text_language_id:e.text_language,position:e.position},'corpus',e.entry_id,corpusEvidenceLinks(e));});
  updateLinks();
 };
 section.refreshMorphEvidence=structure=>{
  const rows=section.querySelectorAll('[data-corpus-link]');
  linkItems.forEach((e,i)=>{if((structure.variants&&e.form_id)||(structure.morphology&&e.component_ref))updateMorphEvidence(rows[i]?.querySelector('.lex-example-classification'),e,x,morphData.tags);});
 };
 section.savedEvidenceIds=()=>examples.items.map(item=>item.id);
 section.applySavedEvidence=rows=>{
  if(rows&&!sameLinks(rows,examples.items))throw Error('The evidence view changed');
  const cards=$('lexeme-examples').children;
  examples.items.forEach((item,i)=>{
   const article=cards[i],fresh=rows?.[i];
   if(fresh){
    const previousWords=item.entry?.words;Object.assign(item,fresh);
    if(item.entry)replaceDictionaryEvidenceWords(article,
     renderDictionaryExample({...item.entry,text_language_id:item.text_language,position:item.position},'corpus',item.entry_id,corpusEvidenceLinks(item)),previousWords,item.entry.words);
   }
   const details=article.querySelectorAll('[data-corpus-link]');
   corpusEvidenceLinks(item).forEach((link,j)=>{
    const gloss=details[j]?.querySelector('.lex-example-source>.gloss'),text=richGloss(link.display_gloss??link.gloss,x.language_id);
    if(gloss&&gloss.innerHTML!==text)gloss.innerHTML=text;
    const label=details[j]?.querySelector('.lex-example-classification>span');if(label)label.innerHTML=corpusEvidenceLabel(link,x.body);
   });
  });
  updateLinks();
 };
 for(const nav of [section.querySelector('#examples-top-pagination'),section.querySelector('#examples-bottom-pagination')]){nav.dataset.examplePageActions='';nav.dataset.examplePages=String(examples.pages);if(examples.total)topPagination(nav,examples.page,examples.pages,refresh);}
 $('example-kind').value=exampleKind;$('example-kind').onchange=dictSafe(async()=>{exampleKind=$('example-kind').value;await refresh(1);});
 let offset=0;
 if(await renderSentencePage($('lexeme-examples'),examples,()=>examples.items.map((e,i)=>{
  const details=corpusEvidenceDetails(e,x,morphData.tags,offset);offset+=corpusEvidenceLinks(e).length;
  return `<article class="lex-example ${corpusEvidenceLinks(e).some(l=>l.needs_review)?'needs-review':''}">${details}${corpusEvidenceSentence(e)}<div class="lex-example-footer">${e.entry?`<button data-example-open="${i}">${globalThis.CorporiumI18n?.ui('返回原句','Go to original')??'返回原句'}</button>`:''}</div></article>`;
 }).join(''),'corpus',()=>request===exampleRequest&&dictionarySelection===id&&section.isConnected)===false)return;
 syncCorpusEvidenceIdentity(section,linkItems);
 $('lexeme-examples').querySelectorAll('[data-example-open]').forEach(button=>button.onclick=dictSafe(async()=>{
  const e=examples.items[Number(button.dataset.exampleOpen)];
  await setWorkspace('corpus');if(activeLanguage!==e.text_language)await switchLanguage(e.text_language);
  clearFilters();await loadTexts();window.CorporiumDialogue?.showOriginal(e.text_id);await selectText(e.text_id);page=Math.ceil(e.position/pageSize());await search();$('entry-'+e.entry_id)?.scrollIntoView({block:'center'});
  if(corpusEvidenceLinks(e).some(l=>l.needs_review))$('notice').textContent=(globalThis.CorporiumI18n?.f("52e0d23b9d0486",()=>[])??'请点击当前词形重新建立关联，再解除词典中的旧关联。旧关联不会被自动转移。');
 }));
 wireExampleSelection(section,linkItems,async rows=>{await api('lexeme-unlink',{items:rows.map(e=>({id:e.id,revision:e.revision})),sentences:true,lexeme_id:id,_language:x.language_id});await refreshUnlinkedExamples(()=>refresh(examples.page));});
 $('dictionary-example-controls')?.classList.toggle('brief-empty',section.classList.contains('brief-empty')&&$('standalone-examples')?.classList.contains('brief-empty'));
 globalThis.CorporiumDictionaryEvidence?.refresh();
}
function corpusEvidenceLabel(item,body){
 const usage=paradigmUsages(body).find(u=>u.id===item.usage_id),sense=usage?.senses.find(s=>s.id===item.sense_id);
 return esc(usage?.pos||(globalThis.CorporiumI18n?.f("f97d356fb0c389",()=>[])??'词类未定'))+
  ' / '+rich(sense?.short_gloss||(globalThis.CorporiumI18n?.f("1c37ee94d76484",()=>[])??'义项未定'));
}
function replaceDictionaryEvidenceWords(article,html,previous,current){
 const template=document.createElement('template');template.innerHTML=html;
 const card=article.querySelector('.editable-example'),fresh=template.content.querySelector('.editable-example');
 const words=card?.querySelector('.words'),next=fresh?.querySelector('.words');
 if(!words||!next||card.querySelector('[data-inline-save]'))throw Error('The evidence view changed');
 window.CorporiumFormattedCopy?.refreshSource(card,fresh);
 const freshWords=[...next.children];
 if(previous?.length!==current.length||words.children.length!==current.length||freshWords.length!==current.length){
  words.replaceWith(next);return;
 }
 current.forEach((word,index)=>{
  if(JSON.stringify(previous[index])!==JSON.stringify(word))words.children[index].replaceWith(freshWords[index]);
 });
}

function lexemeDetailHTML(x,morphData){
  const b=x.body;
  return (globalThis.CorporiumI18n?.f("e99fb765e9f326",()=>[lexemeLabel(x),!b.entry_type||b.entry_type==='unspecified'?'brief-empty':'',esc(morphEntryTypes[b.entry_type]||(globalThis.CorporiumI18n?.f("405e5b64625079",()=>[])??'尚未分类')),(b.orthographies||[]).map(o=>`<div><small>${esc(o.label)}</small><span ${writingDisplayAttrs(o)}>${rich(o.text)}</span></div>`).join(''),wsMembershipsView(x,morphData),b.homonym_note?`<small>${esc(b.homonym_note)}</small>`:'',showTags(b.tags),lexemeNoteHTML(b.notes),b.usages.map((u,i)=>`<section class="lex-usage-view"><div class="usage-heading"><h3 class="${u.pos?'':'brief-empty'}">${i+1}. ${esc(u.pos||(globalThis.CorporiumI18n?.f("8d848b2ec2e9d5",()=>[])??'词类待定'))}</h3><span class="usage-grammar-features">${featuresView(u.features,morphData.tags)}</span><span class="usage-tags">${showTags(u.tags)}</span></div>${u.subclass?(globalThis.CorporiumI18n?.f("90880a46c91d58",()=>[esc(u.subclass)])??`<p class="usage-subclass-view">子类：${esc(u.subclass)}</p>`):''}${u.notes?`<p class="preserve-lines">${rich(u.notes)}</p>`:''}${u.senses.map((s,j)=>(globalThis.CorporiumI18n?.f("f671b7004fd9f6",()=>[s.short_gloss||s.definition||s.notes||s.tags?.length||s.features?.length?'':'brief-empty',i+1,j+1,featuresView(s.features,morphData.tags),showTags(s.tags),s.short_gloss?'':'brief-empty',richGloss(senseGloss(s)||(globalThis.CorporiumI18n?.f("086ac665ff85e3",()=>[])??'未填写'),x.language_id),s.definition?`<p class="preserve-lines">${rich(s.definition)}</p>`:'',s.notes?`<p class="preserve-lines">${rich(s.notes)}</p>`:''])??`<div class="lex-sense-view"><div class="sense-heading"><div class="sense-identity"><strong class="${s.short_gloss||s.definition||s.notes||s.tags?.length||s.features?.length?'':'brief-empty'}">义项 ${i+1}.${j+1}</strong><span class="sense-grammar-features">${featuresView(s.features,morphData.tags)}</span><span class="sense-tags">${showTags(s.tags)}</span></div><span class="sense-short-gloss ${s.short_gloss?'':'brief-empty'}"><span class="sense-gloss-caption">简短标注释义：</span><b>${richGloss(senseGloss(s)||'未填写',x.language_id)}</b></span></div>${s.definition?`<p class="preserve-lines">${rich(s.definition)}</p>`:''}${s.notes?`<p class="preserve-lines">${rich(s.notes)}</p>`:''}</div>`)).join('')}</section>`).join('')||(globalThis.CorporiumI18n?.f("d8998af9d87256",()=>[])??'<p class="brief-empty">词类和义项尚待分析。</p>'),paradigmView(x),morphologyView(x,morphData)])??`<div class="dictionary-heading lexeme-heading"><div class="lexeme-summary"><div class="lexeme-identity"><h2 class="dictionary-wordform">${lexemeLabel(x)}</h2><span class="lexeme-entry-type ${!b.entry_type||b.entry_type==='unspecified'?'brief-empty':''}">${esc(morphEntryTypes[b.entry_type]||'尚未分类')}</span></div><div class="lexeme-writing-classes"><div class="orthography-display">${(b.orthographies||[]).map(o=>`<div><small>${esc(o.label)}</small><span ${writingDisplayAttrs(o)}>${rich(o.text)}</span></div>`).join('')}</div>${wsMembershipsView(x,morphData)}</div>${b.homonym_note?`<small>${esc(b.homonym_note)}</small>`:''}</div><div class="lexeme-actions"><button id="edit-lexeme">编辑词条</button><button id="delete-lexeme" class="danger">删除</button></div></div><div class="lexeme-tags">${showTags(b.tags)}</div>${lexemeNoteHTML(b.notes)}${b.usages.map((u,i)=>`<section class="lex-usage-view"><div class="usage-heading"><h3 class="${u.pos?'':'brief-empty'}">${i+1}. ${esc(u.pos||'词类待定')}</h3><span class="usage-grammar-features">${featuresView(u.features,morphData.tags)}</span><span class="usage-tags">${showTags(u.tags)}</span></div>${u.subclass?`<p class="usage-subclass-view">子类：${esc(u.subclass)}</p>`:''}${u.notes?`<p class="preserve-lines">${rich(u.notes)}</p>`:''}${u.senses.map((s,j)=>`<div class="lex-sense-view"><div class="sense-heading"><div class="sense-identity"><strong class="${s.short_gloss||s.definition||s.notes||s.tags?.length||s.features?.length?'':'brief-empty'}">义项 ${i+1}.${j+1}</strong><span class="sense-grammar-features">${featuresView(s.features,morphData.tags)}</span><span class="sense-tags">${showTags(s.tags)}</span></div><span class="sense-short-gloss ${s.short_gloss?'':'brief-empty'}"><span class="sense-gloss-caption">简短标注释义：</span><b>${richGloss(senseGloss(s)||'未填写',x.language_id)}</b></span></div>${s.definition?`<p class="preserve-lines">${rich(s.definition)}</p>`:''}${s.notes?`<p class="preserve-lines">${rich(s.notes)}</p>`:''}</div>`).join('')}</section>`).join('')||'<p class="brief-empty">词类和义项尚待分析。</p>'}${paradigmView(x)}<details class="dictionary-morphology-block"><summary>形态分析、语素构成与条目关系</summary>${morphologyView(x,morphData)}</details><div id="dictionary-example-controls"></div><section id="corpus-examples-section"></section>`);
}

function lexemeNoteHTML(notes){
  return '<p class="preserve-lines" data-lexeme-note'+(notes?'':' hidden')+'>'+rich(notes||'')+'</p>';
}
function captureLexemeView(candidate=editingLexeme){
  const record=displayedLexeme,pageKey=dictionaryListKey();
  if(!record||!candidate||candidate.id!==record.id||candidate.revision!==record.revision||
     !window.corporiumReuseDictionary?.()||$('dictionary-list').dataset.pageKey!==pageKey)return null;
  const owner=activeLanguage,detailRequest=exampleRequest,listRequest=dictionaryRequest;
  const sameDetail=()=>workspace==='dictionary'&&activeLanguage===owner&&!$('word-link-dialog').open&&
    window.dictionaryEntryKind?.()!=='morpheme'&&dictionarySelection===record.id&&displayedLexeme===record&&
    exampleRequest===detailRequest;
  const current=()=>sameDetail()&&dictionaryRequest===listRequest&&dictionaryListKey()===pageKey&&
    $('dictionary-detail').dataset.referenceRevision===String(record.revision);
  if(!current())return null;
  const spec=JSON.parse(window.dictionarySearchParams?.().search||'{}');
  const classOrder=window.dictionaryOrganizationParams?.().sort_order==='@classes';
  return {record,current,sameDetail,classOrder,base:window.corporiumWorkspaceRevision,
    requery:!!($('dictionary-query').value.trim()||spec.conditions?.length||spec.class_id)};
}
async function updateSavedLexeme(view,saved){
  const update=saved._view_update;
  const {_view_update,...record}=update?.record||saved;
  if(!view||!update||update.kind!=='lexeme'||update.id!==view.record.id||update.base!==view.base||
     update.before_revision!==view.record.revision||update.revision!==record.revision||!view.current())return false;
  const detail=$('dictionary-detail'),note=detail.querySelector('[data-lexeme-note]'),structure=update.structure;
  const context=displayedLexemeContext;
  if(!note)return false;
  if((update.sense_text||structure)&&(!context||context.record!==view.record||context.request!==exampleRequest))return false;
  const evidence=update.evidence||structure?.evidence;
  const sections=[['corpus',$('corpus-examples-section')],['independent',$('standalone-examples')]];
  let evidenceRows;
  if(update.evidence_rows){
    if(sections.some(([,section])=>!section?.applySavedEvidence))return false;
    const keys=Object.fromEntries(sections.map(([kind,section])=>[kind,evidence.includes(kind)?section.savedEvidenceIds():[]]));
    if(Object.values(keys).some(ids=>ids.length)){
      evidenceRows=await api('lexeme-evidence-rows?'+new URLSearchParams({id:record.id,view_revision:update.current,
        corpus:JSON.stringify(keys.corpus),independent:JSON.stringify(keys.independent),sentences:'1',kind:exampleKind,form_id:exampleForm}));
      if(evidenceRows.stale||!view.current())return false;
    }
  }
  if(!await window.corporiumRefreshSavedHistory(update,evidenceRows?.history)||!view.current())return false;
  const morphData=update.morphology_options?await api('morphology-options?'+new URLSearchParams({
    language:record.language_id,entry_id:record.id
  })):context?.morphData;
  if(!view.current())return false;
  const fields=update.presentation||[];
  const renderStructure=structure&&prepareSavedLexemeStructure(detail,record,morphData,structure,update.components,fields);
  const renderPresentation=fields.some(field=>['summary','tags','definitions','paradigms'].includes(field))&&
    prepareSavedLexemePresentation(detail,record,morphData,fields);
  if((structure&&!renderStructure)||renderPresentation===null)return false;
  // The current edit, copy, delete and evidence handlers share this record.
  const previousBody=view.record.body;
  Object.assign(view.record,record);
  if(update.morphology_options)context.morphData=morphData;
  window.dictionaryUpdateRowRevision?.(record.id,update.before_revision,record.revision,structure?.heading?record.headword:undefined);
  detail.dataset.referenceRevision=String(record.revision);
  if(record.body.notes!==previousBody.notes){note.innerHTML=rich(record.body.notes||'');note.hidden=!record.body.notes;}
  renderStructure?.(view.record);
  if(renderPresentation)renderPresentation(view.record);
  if(update.sense_text&&view.sameDetail()){
    const template=document.createElement('template');
    template.innerHTML=lexemeDetailHTML(view.record,context.morphData);
    const current=[...detail.querySelectorAll('.lex-usage-view .lex-sense-view')],next=[...template.content.querySelectorAll('.lex-usage-view .lex-sense-view')];
    const before=previousBody.usages.flatMap(u=>u.senses),after=record.body.usages.flatMap(u=>u.senses);
    if(current.length!==next.length||current.length!==after.length)return false;
    for(let index=0;index<current.length;index++){
      if(['short_gloss','definition','notes'].some(field=>before[index][field]!==after[index][field]))current[index].replaceChildren(...next[index].childNodes);
    }
  }
  const source={kind:'lexeme',id:record.id};
  const reads=sections.map(([kind,section])=>{
    if(update.evidence_rows){
      const rows=evidenceRows?.[kind];
      section.applySavedEvidence(rows?.length?rows:null);
    }else if(evidence?evidence.includes(kind):update.sense_text)return section?.refreshCurrentExamples?.(source);
    if(structure?.morphology||structure?.variants)section?.refreshMorphEvidence?.(structure);
  });
  const requery=view.requery||structure?.heading||fields.includes('list')||
    view.classOrder&&(structure?.morphology||structure?.variants||fields.length);
  const expectedRequest=requery?dictionaryRequest+1:null;
  if(requery)reads.push(refreshDictionaryListOnly(false));
  await Promise.all(reads);
  if(view.sameDetail()&&(!requery||dictionaryRequest===expectedRequest&&$('dictionary-list').dataset.pageKey===dictionaryListKey())&&
     window.corporiumWorkspaceRevision===update.current)window.corporiumMarkSavedView('dictionary');
  return true;
}
function prepareSavedLexemePresentation(detail,record,morphData,fields){
  const template=document.createElement('template');
  template.innerHTML=lexemeDetailHTML(record,morphData);
  const replacements=[];
  for(const [field,selector] of [['summary','.lexeme-summary'],['tags','.lexeme-tags']]){
    if(!fields.includes(field))continue;
    const current=detail.querySelector(selector),next=template.content.querySelector(selector);
    if(!current||!next)return null;
    replacements.push(x=>{
      const opened=[...current.querySelectorAll('details')].map(node=>node.open);
      next.querySelectorAll('details').forEach((node,index)=>{node.open=opened[index]??node.open;});
      current.replaceChildren(...next.childNodes);
      wireMorphViewLinks(current,x);
    });
  }
  if(fields.includes('definitions')){
    const host=detail.querySelector('.dictionary-core-definitions');
    if(!host)return null;
    const usages=[...template.content.querySelectorAll('.lex-usage-view')];
    replacements.push(()=>host.replaceChildren(...(usages.length?usages:[
      globalThis.CorporiumI18n?.f("e36694c91498e0",()=>[])??'词类和义项尚待分析。'
    ])));
  }
  if(fields.includes('paradigms')){
    const block=detail.querySelector('.dictionary-morphology-block');
    if(!block)return null;
    const previous=[...detail.querySelectorAll('.paradigm-view')];
    const next=[...template.content.querySelectorAll('.paradigm-view')];
    replacements.push(x=>{
      for(const section of previous)section.remove();
      block.before(...next);
      for(const section of next)wireMorphViewLinks(section,x);
    });
  }
  return x=>{for(const replace of replacements)replace(x);};
}
function prepareSavedLexemeStructure(detail,record,morphData,structure,components,fields=[]){
  const heading=structure.heading&&detail.querySelector('.lexeme-identity .dictionary-wordform');
  const block=detail.querySelector('.dictionary-morphology-block');
  const wordStructure=structure.morphology&&block?.querySelector(':scope>.word-structure-view');
  if((structure.heading&&!heading)||(structure.morphology&&!wordStructure)||
     (structure.registry&&(!block?.querySelector('[data-organize-morphemes]')||!Array.isArray(components)||!window.corporiumApplyLexemeRegistry)))return null;
  const template=document.createElement('template');
  const morphDetails=fields.includes('morphology_details'),formList=fields.includes('form_list');
  if(structure.morphology||structure.variants||morphDetails)template.innerHTML=morphologyView(record,morphData);
  const forms=structure.variants&&!morphDetails?[...block?.querySelectorAll('.morph-form-view')||[]]:[];
  const nextForms=structure.variants&&!morphDetails?[...template.content.querySelectorAll('.morph-form-view')]:[];
  const formView=morphDetails&&block?.querySelector(':scope>.morphology-view');
  const nextView=morphDetails&&template.content.querySelector('.morphology-view');
  const filter=formList&&$('example-form');
  if(morphDetails&&(!formView||!nextView))return null;
  if(formList&&(!filter||!['all','unassigned'].includes(exampleForm)&&!record.body.variants.some(v=>v.id===exampleForm)))return null;
  if(forms.length!==nextForms.length)return null;
  return x=>{
    if(heading)heading.innerHTML=lexemeLabel(x);
    if(wordStructure){
      const next=template.content.querySelector('.word-structure-view');
      const opened=new Map([...wordStructure.querySelectorAll('details[data-ws-analysis-id]')].map(n=>[n.dataset.wsAnalysisId,n.open]));
      for(const n of next.querySelectorAll('details[data-ws-analysis-id]'))if(opened.has(n.dataset.wsAnalysisId))n.open=opened.get(n.dataset.wsAnalysisId);
      const organize=wordStructure.querySelector('[data-organize-morphemes]');
      if(organize)wordStructure.before(organize);
      wordStructure.replaceWith(next);
      wireMorphViewLinks(next,x);
    }
    if(formView){
      block.querySelector(':scope>.reading-morphology-relations')?.remove();
      formView.replaceWith(nextView);
      wireMorphViewLinks(nextView,x);
    }
    if(filter){
      const options=[...filter.options].slice(0,2);
      filter.replaceChildren(...options,...x.body.variants.map(v=>new Option(morphFormLabel(v),v.id)));
      filter.value=exampleForm;
    }
    if(structure.variants){
      forms.forEach((form,i)=>{form.replaceWith(nextForms[i]);wireMorphViewLinks(nextForms[i],x);});
      const variants=new Map(x.body.variants.map(v=>[v.id,v]));
      for(const button of detail.querySelectorAll('.paradigm-view [data-morph-form]')){
        const variant=variants.get(button.dataset.morphForm);
        if(variant)button.innerHTML=rich(variant.form||(globalThis.CorporiumI18n?.f("e29e0e938316cc",()=>[])??'形式已不存在'));
      }
      for(const option of $('example-form')?.options||[]){const variant=variants.get(option.value);if(variant)option.textContent=morphFormLabel(variant);}
      const memberships=detail.querySelector('.ws-memberships-inline');
      if(memberships){
        template.innerHTML=wsMembershipsView(x,morphData);
        const next=template.content.firstElementChild;
        const opened=[...memberships.querySelectorAll('details')].map(n=>n.open);
        next.querySelectorAll('details').forEach((n,i)=>n.open=opened[i]??n.open);
        memberships.replaceWith(next);
        wireMorphViewLinks(next,x);
      }
    }
    if(structure.registry)window.corporiumApplyLexemeRegistry(x,components);
  };
}
async function showLexeme(id,examplePage=1,preloaded=null){return window.CorporiumViewFlows.lexeme.run([id,examplePage,preloaded],renderLexemeDetail);}
async function renderLexemeDetail(id,examplePage,preloaded,view){
  if(exampleFormOwner!==id){exampleForm='all';exampleFormOwner=id;}
  dictionarySelection=id;const request=++exampleRequest;
  displayedLexeme=null;
  displayedLexemeContext=null;
  // Reflect the click immediately, independently of detail/network latency.
  const buttons=$('dictionary-list').querySelectorAll('[data-lexeme].active');
  for(const button of buttons){button.classList.remove('active');button.setAttribute('aria-pressed','false');}
  const current=$('dictionary-list').querySelector('[data-lexeme="'+CSS.escape(id)+'"]');
  if(current){current.classList.add('active');current.setAttribute('aria-pressed','true');}
  const x=view.record||preloaded?.record||await api('lexeme?id='+encodeURIComponent(id));
  if(!view.current()||dictionarySelection!==id||request!==exampleRequest)return false;
  if(!['all','unassigned'].includes(exampleForm)&&!x.body.variants.some(v=>v.id===exampleForm))exampleForm='all';
  const freshNew=Boolean(preloaded?.isNew&&x.id===id);
  const [morphData,examples,standalone,referenceState]=await Promise.all([
   api('morphology-options?'+new URLSearchParams({language:x.language_id,entry_id:id})),
   freshNew?Promise.resolve({items:[],total:0,reference_total:0,occurrences:0,page:1,pages:1}):api('lexeme-examples?'+new URLSearchParams({id,page:examplePage,kind:exampleKind,form_id:exampleForm,sentences:'1'})),
   freshNew?Promise.resolve({items:[],total:0,page:1,pages:1}):loadStandalonePage(x,1),
   freshNew?Promise.resolve({id,language_id:x.language_id,target_kind:'lexeme',revision:x.revision,references:{corpus:0,independent:0},components:0,can_delete:true}):originalApi('dictionary-reference-state?'+new URLSearchParams({id})),
   window.corporiumPrepareLexeme?.(x,{isNew:freshNew}),window.corporiumPrepareFonts?.([x.language_id])
  ]);
  if(!view.current()||dictionarySelection!==id||request!==exampleRequest)return false;
  await window.corporiumPrepareEvidence?.(examples,standalone);
  if(!view.current()||dictionarySelection!==id||request!==exampleRequest)return false;
  clearDictionaryMissingNotice(dictionaryMissingNotice);dictionaryMissingNotice='';
  $('dictionary-detail').dataset.examplePage=String(examplePage);$('dictionary-detail').dataset.referenceId=id;$('dictionary-detail').dataset.referenceRevision=String(x.revision);
  $('dictionary-detail').style.cssText=languageTypographyCSS(JSON.parse(languageList.find(l=>l.id===x.language_id)?.metadata||'{}'));
  if(!['all','unassigned'].includes(exampleForm)&&!x.body.variants.some(v=>v.id===exampleForm))exampleForm='all';
  $('dictionary-detail').innerHTML=lexemeDetailHTML(x,morphData);
  $('edit-lexeme').onclick=()=>openLexemeEditor(x);
  const copyButton=document.createElement('button');copyButton.id='copy-lexeme';copyButton.textContent=globalThis.CorporiumI18n?.ui('复制','Duplicate')??'复制';$('delete-lexeme').before(copyButton);
  copyButton.onclick=dictSafe(async()=>{
   copyButton.disabled=true;const owner=activeLanguage;let copied=null;
   try{await leaveSentenceDrafts();copied=await originalApi('dictionary-copy',{id:x.id,revision:x.revision,kind:'lexeme',confirmed:true,_language:x.language_id});window.corporiumInvalidateViews?.();await window.corporiumRefreshUndoState();if(workspace==='dictionary'&&activeLanguage===owner&&dictionarySelection===x.id&&window.dictionaryEntryKind?.()!=='morpheme'){dictionarySelection=copied.id;await loadDictionary();}}
   catch(e){if(copied)throw Error((globalThis.CorporiumI18n?.ui('副本已保存；页面刷新失败，请重新打开词典：','Duplicate saved; page refresh failed. Reopen the dictionary: ')??'副本已保存；页面刷新失败，请重新打开词典：')+e.message);throw e;}
   finally{copyButton.disabled=false;}
  });
  $('delete-lexeme').onclick=dictSafe(async()=>{if(!await corporiumConfirm((globalThis.CorporiumI18n?.f("da5cfb6fba97d0",()=>[x.headword])??'确认删除词条「'+x.headword+'」？有关联例证时不能删除。')))return;await api('lexeme-delete',{id:x.id,revision:x.revision,confirmed:true,_language:x.language_id});dictionarySelection=null;$('dictionary-detail').textContent=(globalThis.CorporiumI18n?.f("e43551d7354a09",()=>[])??'词条已删除，可以撤销。');await loadDictionary();});
  $('delete-lexeme').disabled=true;
  await Promise.all([
   window.corporiumRefreshDictionaryReferenceState?.({id,state:referenceState}),
   renderLexemeExamples(x,morphData,examples,request),
   renderStandalone(x,request,1,standalone,morphData.tags)
  ]);
  if(dictionarySelection===id&&request===exampleRequest){wireMorphView(x);await window.CorporiumExpressions?.mount($('dictionary-detail'),x);}
  if(dictionarySelection===id&&request===exampleRequest){displayedLexeme=x;displayedLexemeContext={record:x,morphData,request};}
}

makeDialog('lexeme-editor',(globalThis.CorporiumI18n?.f("a4c39b67aae890",()=>[])??'<h2 id="lexeme-editor-title">词条</h2><form id="lexeme-form"><div class="metadata-grid"><label>词条所属语言<select id="lexeme-language"></select></label><label>词形<input id="lexeme-headword" required></label></div><h3>书写形式</h3><p><small>选择书写类型后统一使用该类型的名称和字体。可先在顶部“管理 → 书写类型管理”中建立类型；未归类的旧内容仍保留单独设置。</small></p><div id="lexeme-orthographies"></div><button type="button" id="add-orthography">＋ 添加书写形式</button><label>同形词下标（可选，正整数）<input id="lexeme-number" type="number" min="1" step="1" placeholder="同形时自动分配"></label><label>同形词区分说明<input id="lexeme-homonym" placeholder="可选，例如：同形词 Ⅰ；动词来源未定"></label><label>词条备注<textarea id="lexeme-notes" rows="2"></textarea></label><details><summary>整个词条的使用标签</summary><div id="lexeme-tags"></div></details><h3>词类用法与义项</h3><p><small>可有多个词类和义项；没有把握时可留空。关联例句默认跟随所选义项的简单释义；本句单独标注保留不变，可撤销。</small></p><div id="lexeme-usages"></div><button type="button" id="add-usage">＋ 添加词类用法</button><details><summary>形式变体</summary><div id="lexeme-variants"></div><button type="button" id="add-variant">＋ 添加变体</button></details><p id="lexeme-error" role="alert"></p><button class="primary" id="save-lexeme" type="submit">保存词条</button></form>'));
$('lexeme-orthographies').previousElementSibling.querySelector('small').textContent=globalThis.CorporiumI18n?.ui('书写类型决定名称和字体，可在「管理 → 语言 → 词典与标注」中添加。未归类的旧书写保留原设置。','Writing types set the name and font. Add them in Manage → Languages → Lexicon and annotation. Existing unclassified forms retain their settings.')??'书写类型可在「管理 → 语言 → 词典与标注」中添加。';
function tagEditor(container,values=[],changed=()=>{lexemeDirty=true;},catalogue=undefined){
  container.innerHTML=(globalThis.CorporiumI18n?.f("5a689f3de6c2ab",()=>[])??'<div class="tag-rows"></div><button type="button" class="add-tag">＋ 添加使用标签</button>');
  function add(t={}){const r=document.createElement('div');r.className='tag-row';r.innerHTML=(globalThis.CorporiumI18n?.f("e24432533827b9",()=>[usageTagOptions(t.type,catalogue),esc(t.value||''),esc(t.note||'')])??`<select aria-label="标签类型">${usageTagOptions(t.type,catalogue)}</select><input aria-label="标签内容" placeholder="如：文语、西部、新用法" value="${esc(t.value||'')}"><input aria-label="标签说明" placeholder="补充说明（可选）" value="${esc(t.note||'')}"><button type="button" aria-label="移除此标签">×</button>`);r.querySelector('button').onclick=()=>{r.remove();changed();};container.querySelector('.tag-rows').append(r);}
  container.addEmptyTag=()=>add();values.forEach(add);container.querySelector('.add-tag').onclick=()=>{add();changed();};
}
function readTags(container){return [...container.querySelector('.tag-rows').children].map(r=>({type:r.querySelector('select').value,value:r.querySelectorAll('input')[0].value,note:r.querySelectorAll('input')[1].value}));}
function collapseDictionaryNotes(root,reset=false){
 for(const input of root.querySelectorAll('#lexeme-notes,.usage-notes,.sense-notes,#morpheme-notes')){
  let details=input.closest('.dictionary-note');
  if(!details){
   const label=input.closest('label');if(!label)continue;
   const caption=[...label.childNodes].filter(n=>n.nodeType===3);
   input.setAttribute('aria-label',caption.map(n=>n.textContent).join('').trim());
   if(label.parentElement.tagName==='DETAILS'&&label.parentElement.querySelector(':scope>summary')){
    details=label.parentElement;details.classList.add('dictionary-note');for(const node of caption)node.remove();
   }else{
    details=document.createElement('details');details.className='dictionary-note';
    const summary=document.createElement('summary');summary.append(...caption);
    label.before(details);details.append(summary,label);
   }
  }
  if(reset)details.open=false;
 }
}
function addSense(container,s={}){
  const row=document.createElement('section');row.className='sense-editor';row.dataset.id=s.id||crypto.randomUUID();
  row.innerHTML=(globalThis.CorporiumI18n?.f("179969cd1fb9b6",()=>[esc(s.short_gloss||''),esc(s.definition||''),esc(s.notes||''),featurePicker(s.features||[])])??`<div class="lex-row-heading"><strong>义项</strong><button type="button" class="remove-sense">移除义项</button></div><label>简短标注释义<input class="sense-short" value="${esc(s.short_gloss||'')}" placeholder="如：家"></label><label>词典详细释义<textarea class="sense-definition" rows="3" placeholder="完整解释这个意义">${esc(s.definition||'')}</textarea></label><label>用法说明<textarea class="sense-notes" rows="2">${esc(s.notes||'')}</textarea></label><details><summary>仅此义项的使用标签</summary><div class="sense-tags"></div></details><details><summary>此义项的语法特征</summary><div class="sense-features morph-feature-editor">${featurePicker(s.features||[])}</div></details>`);
  mountGlossAddition(row.querySelector('.sense-short'),s,morphEditorData.tags,()=>{lexemeDirty=true;});
  tagEditor(row.querySelector('.sense-tags'),s.tags||[]);row.querySelector('.remove-sense').onclick=()=>{if(!row.dispatchEvent(new CustomEvent('corporium-before-sense-remove',{bubbles:true,cancelable:true,detail:{row}})))return;row.remove();lexemeDirty=true;$('lexeme-usages').dispatchEvent(new Event('input',{bubbles:true}));};collapseDictionaryNotes(row);container.append(row);
}
function addUsage(u={}){
  const row=document.createElement('section');row.className='usage-editor';row.dataset.id=u.id||'';
  row.innerHTML=(globalThis.CorporiumI18n?.f("3e77a4482c7421",()=>[esc(u.pos||''),esc(u.subclass||''),esc(u.notes||'')])??`<div class="lex-row-heading"><strong>词类用法</strong><button type="button" class="remove-usage">移除此用法</button></div><label>词类<input class="usage-pos" value="${esc(u.pos||'')}" placeholder="如：名词；尚未确定时可留空"></label><label>子类<input class="usage-subclass" value="${esc(u.subclass||'')}" placeholder="如：分布数词、II 类"></label><label>用法备注<textarea class="usage-notes" rows="2">${esc(u.notes||'')}</textarea></label><details><summary>此词类用法的使用标签</summary><div class="usage-tags"></div></details><div class="sense-editors"></div><button type="button" class="add-sense">＋ 添加义项</button>`);
  tagEditor(row.querySelector('.usage-tags'),u.tags||[]);for(const s of u.senses||[])addSense(row.querySelector('.sense-editors'),s);
  row.querySelector('.add-sense').onclick=()=>{addSense(row.querySelector('.sense-editors'));lexemeDirty=true;$('lexeme-usages').dispatchEvent(new Event('input',{bubbles:true}));};row.querySelector('.remove-usage').onclick=()=>{if(!row.dispatchEvent(new CustomEvent('corporium-before-usage-remove',{bubbles:true,cancelable:true,detail:{row}})))return;row.remove();lexemeDirty=true;$('lexeme-usages').dispatchEvent(new Event('input',{bubbles:true}));};collapseDictionaryNotes(row);$('lexeme-usages').append(row);
}
function addVariant(v={}){
  const row=document.createElement('section');row.className='variant-editor';row.dataset.id=v.id||'';
  row.innerHTML=(globalThis.CorporiumI18n?.f("4b8c500681fcd2",()=>[esc(v.form||''),esc(v.notes||'')])??`<label>变体<input class="variant-form" value="${esc(v.form||'')}"></label><label>变体说明<input class="variant-notes" value="${esc(v.notes||'')}"></label><div class="variant-tags"></div><button type="button" class="remove-variant">移除变体</button>`);
  tagEditor(row.querySelector('.variant-tags'),v.tags||[]);row.querySelector('.remove-variant').onclick=()=>{row.remove();lexemeDirty=true;};$('lexeme-variants').append(row);
}
function openLexemeEditor(x=null,form='',lid=activeLanguage){
  editingLexeme=x;const b=x?.body||{};
  $('lexeme-editor-title').textContent=x?(globalThis.CorporiumI18n?.f("e49969cef3c205",()=>[])??'编辑词条'):(globalThis.CorporiumI18n?.f("981fef50a12ef4",()=>[])??'新建词条');$('lexeme-language').innerHTML=languageOptions();$('lexeme-language').value=x?.language_id||(lid==='all'?'ordos':lid);$('lexeme-language').disabled=!!x||$('word-link-dialog').open;
  $('lexeme-number').value=b.homonym_number||'';$('lexeme-headword').value=x?.headword||form;$('lexeme-homonym').value=b.homonym_note||'';$('lexeme-notes').value=b.notes||'';
  tagEditor($('lexeme-tags'),b.tags||[]);$('lexeme-usages').replaceChildren();$('lexeme-variants').replaceChildren();
  $('lexeme-orthographies').replaceChildren();for(const o of b.orthographies||[])addOrthography(o);
  for(const u of b.usages||[])addUsage(u);for(const v of b.variants||[])addVariant(v);
  if(!x)addUsage({senses:[{short_gloss:linkUnit?.display_gloss??linkUnit?.gloss??''}]});
  collapseDictionaryNotes($('lexeme-form'),true);$('lexeme-error').textContent='';lexemeDirty=false;$('lexeme-editor').showModal();
  $('lexeme-editor').dispatchEvent(new CustomEvent('corporium-lexeme-opened',{detail:{entry:x}}));
}
$('add-orthography').onclick=()=>{addOrthography();lexemeDirty=true;};
$('new-lexeme').onclick=()=>{linkUnit=null;openLexemeEditor();};
$('add-usage').onclick=()=>{addUsage();lexemeDirty=true;$('lexeme-usages').dispatchEvent(new Event('input',{bubbles:true}));};$('add-variant').onclick=()=>{addVariant();lexemeDirty=true;};
$('lexeme-form').oninput=$('lexeme-form').onchange=e=>{if(!e.target.matches('[data-lexeme-choice-query]'))lexemeDirty=true;};
$('lexeme-editor').addEventListener('cancel',e=>guardDialogDiscard(e,lexemeDirty,(globalThis.CorporiumI18n?.f("e57646d63b5cff",()=>[])??'放弃尚未保存的词条修改？')));
function clearLexemeEditState(){lexemeDirty=false;editingLexeme=null;clearCorporiumStatus('lexeme-edit');}
$('lexeme-editor').addEventListener('close',()=>{if(!$('lexeme-editor').open)clearLexemeEditState();});
$('lexeme-editor').querySelector('.close').onclick=e=>{e.preventDefault();if($('lexeme-editor').dispatchEvent(new Event('cancel',{cancelable:true})))$('lexeme-editor').close();};
window.addEventListener('beforeunload',e=>{if($('lexeme-editor').open&&lexemeDirty){e.preventDefault();e.returnValue='';}});
function pruneNewLexemeRows(body,previous={}){
  // The morphology editor allocates UUIDs before saving. Compare with saved IDs
  // instead of assuming every row with an ID has already been saved.
  const known=field=>new Set((previous?.[field]||[]).map(r=>r.id));
  const blank=(row,fields)=>fields.every(k=>!String(row[k]||'').trim());
  const noTags=row=>(row.tags||[]).every(t=>!String(t.value||'').trim()&&!String(t.note||'').trim());
  const memberships=body.word_structure?.memberships||[],usedUsages=new Set(memberships.map(m=>m.usage_id)),usedVariants=new Set(memberships.flatMap(m=>(m.parts||[]).map(p=>p.variant_id)));
  const usages=known('usages'),senses=new Set((previous?.usages||[]).flatMap(u=>(u.senses||[]).map(s=>s.id)));
  body.usages=(body.usages||[]).map(u=>({...u,senses:(u.senses||[]).filter(s=>senses.has(s.id)||!blank(s,['short_gloss','definition','notes','gloss_addition'])||!noTags(s)||s.features?.length)})).filter(u=>usages.has(u.id)||usedUsages.has(u.id)||!blank(u,['pos','subclass','notes'])||!noTags(u)||u.features?.length||u.senses.length);
  const variants=known('variants');body.variants=(body.variants||[]).filter(v=>variants.has(v.id)||usedVariants.has(v.id)||!blank(v,['form','notes','pronunciation','conditions','source'])||!noTags(v)||v.features?.length||v.condition_types?.length);
  const writings=known('orthographies');body.orthographies=(body.orthographies||[]).filter(o=>writings.has(o.id)||!blank(o,['text'])||!o.type_id&&!blank(o,['label']));
  return body;
}
async function prepareDictionaryLinkChanges(request,kind='lexeme',previous){
 if(!request.id)return request;
 if(kind==='lexeme'&&previous){
  const keys=body=>JSON.stringify([
   (body.usages||[]).map(u=>[u.id,(u.senses||[]).map(s=>s.id)]),
   (body.variants||[]).map(v=>v.id),
   (body.paradigms||[]).flatMap(t=>t.rows.flatMap(r=>r.realizations.flatMap(f=>
    f.meanings.map(m=>[t.usage_id,f.form_id,m.id]))))
  ]);
  // A write still validates the final, normalized selections transactionally.
  if(keys(previous)===keys(request.body))return request;
 }
 const plan=await originalApi('dictionary-save-impact',{...request,kind}),tr=v=>globalThis.CorporiumI18n?.phrase(v)??v;
 if(plan.items.length){
  const details=plan.items.map(row=>[row.context,row.form,row.label].filter(Boolean).join(' · '));
  const count=tr('将解除的关联')+'：'+plan.corpus+' '+tr('语料关联')+'，'+plan.independent+' '+tr('独立例句关联')+'；'+tr('涉及句子')+'：'+plan.sentences;
  if(!await corporiumConfirm(tr('删除或调整这些义项、用法或形式后，部分例句关联将失效。仍要保存吗？')+'\n\n'+details.join('\n')+'\n\n'+count+'\n\n'+tr('确认后仅解除失效关联，保留例句当前词形和标注；其他关联不变，整次修改可一步撤销。')))return null;
 }
 return {...request,link_change_token:plan.token,confirm_link_changes:plan.items.length>0};
}
async function createdDictionaryPage(kind,id,current){
 const locate=()=>api((kind==='morpheme'?'morphemes':'lexemes')+'?'+new URLSearchParams({
  q:$('dictionary-query').value,page_size:$('dictionary-page-size').value,summary:'1',counts:'0',focus:id,
  ...(kind==='morpheme'?{sort_order:window.corporiumMorphemeOrder?.()||''}:window.dictionaryOrganizationParams?.()),...window.dictionarySearchParams?.()
 }));
 let result=await locate();if(!current())return null;
 if(!result.focus_found){window.corporiumClearDictionarySearch();result=await locate();}
 if(!current()||!result.focus_found)return null;
 if(kind==='lexeme')window.corporiumExpandDictionaryPath?.(result.items?.find(row=>row.id===id)?.sort_path);
 return result;
}
async function revealCreatedDictionaryItem(host,id,attribute,current){
 await nextLayoutFrame();if(!current())return;
 host.dictionaryViewport?.reveal(id);
 const item=host.querySelector('['+attribute+'="'+CSS.escape(id)+'"]');
 if(item?.isConnected)item.scrollIntoView({block:'nearest',behavior:'instant'});
}
$('lexeme-form').onsubmit=async event=>{
  event.preventDefault();$('save-lexeme').disabled=true;
  try{
    await waitForMorphChoices();
    await globalThis.CorporiumChineseMode?.prepare();
    const creating=!editingLexeme,originWorkspace=workspace,originLanguage=activeLanguage;
    const current=()=>workspace===originWorkspace&&activeLanguage===originLanguage;
    const view=captureLexemeView();
    const b={...readMorphEntry(),homonym_number:$('lexeme-number').value?Number($('lexeme-number').value):null,homonym_note:$('lexeme-homonym').value,notes:$('lexeme-notes').value,tags:readTags($('lexeme-tags')),
      orthographies:[...$('lexeme-orthographies').children].map(o=>({id:o.dataset.id,type_id:o.querySelector('.orthography-type')?.value||'',label:o.querySelector('.orthography-label').value,text:o.querySelector('.orthography-text').value,font:o.querySelector('.orthography-font').value})),
      usages:[...$('lexeme-usages').children].map(u=>({id:u.dataset.id,pos:u.querySelector('.usage-pos').value,subclass:u.querySelector('.usage-subclass').value,features:readFeatures(u.querySelector('.usage-features')),notes:u.querySelector('.usage-notes').value,tags:readTags(u.querySelector('.usage-tags')),senses:[...u.querySelector('.sense-editors').children].map(s=>({id:s.dataset.id,features:readFeatures(s.querySelector('.sense-features')),short_gloss:s.querySelector('.sense-short').value,...readGlossAddition(s.querySelector('.sense-addition-controls')?s:document.querySelector('[data-addition-for="'+s.dataset.id+'"]')),definition:s.querySelector('.sense-definition').value,notes:s.querySelector('.sense-notes').value,tags:readTags(s.querySelector('.sense-tags'))}))})),
      variants:[...$('lexeme-variants').children].map(v=>({...readMorphForm(v),id:v.dataset.id,form:v.querySelector('.variant-form').value,notes:v.querySelector('.variant-notes').value,tags:readTags(v.querySelector('.variant-tags'))}))};
    pruneNewLexemeRows(b,editingLexeme?.body);
    if(await globalThis.CorporiumParadigms?.prepareSave?.(b)===false)return;
    const headword=$('lexeme-headword').value,language=$('lexeme-language').value;
    let hp;
    if(!editingLexeme||editingLexeme.headword!==headword.trim()){
      hp=await api('homonym-preview?'+new URLSearchParams({lexical_language:language,form:headword,exclude:editingLexeme?.id||''}));
      if(hp.peers.length&&!await corporiumConfirm((globalThis.CorporiumI18n?.f("b490f47f9bc359",()=>[hp.peers.map(p=>lexemePlainLabel({headword:p.headword,body:{homonym_number:p.number}})).join('、')])??'此词形与已有词条「'+hp.peers.map(p=>lexemePlainLabel({headword:p.headword,body:{homonym_number:p.number}})).join('、')+'」同形。确认建立独立同形词条？系统会分配互不重复的下标。')))return;
    }
    const mp=await prepareMorphemeSave(b,editingLexeme?.id,language,editingLexeme?.body.word_structure||{});if(!mp)return;
    const request=await prepareDictionaryLinkChanges({...mp,homonym_confirmation:hp?.token,id:editingLexeme?.id,revision:editingLexeme?.revision,headword,body:b,_language:language,...(creating?{_history_language:activeLanguage,_include_counts:true}:{})},'lexeme',editingLexeme?.body);if(!request)return;
    if(view)request._view_revision=view.base;
    const x=await (globalThis.CorporiumExpressions?.saveParent($('lexeme-form'),'lexeme-save',request)??api('lexeme-save',request));
    if(x._view_update){
      let updated=false;
      try{updated=await updateSavedLexeme(view,x);}catch{window.corporiumInvalidateViews?.();}
      if(updated){
        lexemeDirty=false;$('lexeme-editor').close();
        // Modal close normally restores the original focus. Force it only
        // when neither editor has a remaining focus target.
        requestAnimationFrame(()=>{
          if(view.sameDetail()&&!$('lexeme-quick-editor')?.open&&document.activeElement===document.body)
            $('edit-lexeme')?.focus({preventScroll:true});
        });
        return;
      }
      await refreshUndo().catch(()=>{});
    }
    const {_history,_counts,...createdRecord}=x;
    lexemeDirty=false;$('lexeme-editor').close();
    if($('word-link-dialog').open){$('link-query').value='';await searchLinkLexemes(x.id);}
    else if(creating&&current()){
      const located=await createdDictionaryPage('lexeme',x.id,current);if(located===null)return;
      dictionarySelection=x.id;dictionaryPage=located.page;
      const preloaded={listResult:located,record:createdRecord,isNew:true,counts:_counts};
      if(workspace==='dictionary')await loadDictionary(true,preloaded);else await setWorkspace('dictionary');
      await revealCreatedDictionaryItem($('dictionary-list'),x.id,'data-lexeme',()=>dictionarySelection===x.id&&workspace==='dictionary');
      await revealCreatedRecord($('dictionary-detail'),()=>dictionarySelection===x.id&&workspace==='dictionary');
    }
    else if(!creating){dictionarySelection=x.id;await setWorkspace('dictionary');}
  }catch(e){$('lexeme-error').textContent=e.message;}finally{$('save-lexeme').disabled=false;}
};

makeDialog('word-link-dialog',(globalThis.CorporiumI18n?.f("479b5dbf3a6ab5",()=>[])??'<h2>词典关联</h2><p id="link-context"></p><div class="link-unit-field"><span id="link-unit-label">关联单位</span><select id="link-unit" hidden aria-hidden="true" tabindex="-1"></select><details id="link-unit-picker"><summary aria-labelledby="link-unit-label link-unit-current"><span id="link-unit-current"></span></summary><div id="link-unit-options" role="group" aria-label="选择关联单位"></div></details></div><p id="link-existing"></p><div class="search-row"><input id="link-query" aria-label="查找关联词条" placeholder="查找词形、变体或释义"><button id="link-search">查找</button><button id="link-create">＋ 建立新词条</button></div><p id="link-result-count"></p><label>选择条目<select id="link-lexeme" size="5"></select></label><label>词类用法<select id="link-usage"></select></label><label>义项<select id="link-sense"></select></label><p id="link-suggestion"></p><label>本用例分析备注<textarea id="link-notes" rows="2"></textarea></label><p><small>选定义项后默认跟随词典释义，可在“标注来源”中单独覆盖；解除关联保留当前标注。未指定具体意义时保留手写标注。</small></p><p id="link-error" role="alert"></p><button id="save-link" class="primary">保存关联</button><button id="unlink-unit">解除当前关联</button><button id="view-linked-lexeme">查看词条与例证</button>'));
let independentLink=null,linkColorWord=null;
const linkEditorFields=document.createElement('div');
linkEditorFields.id='link-edit-fields';
const linkSearchRow=$('link-query').closest('.search-row');
linkSearchRow.before(linkEditorFields);
while(linkEditorFields.nextElementSibling!==$('link-error'))linkEditorFields.append(linkEditorFields.nextElementSibling);
const linkOverview=document.createElement('section');
linkOverview.id='link-overview';linkOverview.hidden=true;
const linkMeaning=document.createElement('div'),linkActions=document.createElement('div'),changeLink=document.createElement('button');
linkMeaning.className='link-current-meaning';linkActions.className='link-overview-actions ui-controls ui-controls--compact';
changeLink.id='change-word-link';changeLink.type='button';
changeLink.textContent=globalThis.CorporiumI18n?.ui('更换关联','Change link')??'更换关联';
changeLink.setAttribute('aria-controls',linkEditorFields.id);
linkActions.append(changeLink);linkOverview.append(linkMeaning,linkActions);$('link-context').after(linkOverview);
function linkPanelMode(mode){
 const read=mode==='overview',edit=mode==='edit',button=$('view-linked-lexeme');
 $('word-link-dialog').dataset.linkMode=mode;linkEditorFields.hidden=!edit;linkOverview.hidden=!read;
 $('save-link').hidden=!edit;$('unlink-unit').hidden=!edit;button.hidden=mode==='loading';
 if(read)linkActions.prepend(button);else if(button.parentElement===linkActions)$('unlink-unit').after(button);
}
function showLinkedMeaning(u,x){
 const ui=(zh,en)=>globalThis.CorporiumI18n?.ui(zh,en)??zh;
 const usages=paradigmUsages(x.body,u.link.form_id||null),usage=usages.find(row=>row.id===u.link.usage_id);
 const sense=usage?.senses.find(row=>row.id===u.link.sense_id);
 const morph=x.target_kind==='morpheme';
 const heading=usage?[usage.pos,usage.subclass].filter(Boolean).map(esc).join(' · '):'';
 const number=sense?(usages.indexOf(usage)+1)+'.'+(usage.senses.indexOf(sense)+1):'';
 const gloss=sense?.short_gloss?richGloss(sense.short_gloss,x.language_id):'';
 const unspecified=morph?ui('意义／功能暂未指定','Meaning or function unspecified'):ui('义项暂未指定','Sense unspecified');
 const meaning=sense?[number,gloss,sense.definition&&sense.definition!==sense.short_gloss?rich(sense.definition):''].filter(Boolean).join(' · '):
  esc(u.link.sense_id?ui('原义项待核对','Linked sense needs review'):unspecified);
 const typography=languageTypography(JSON.parse(languageList.find(l=>l.id===x.language_id)?.metadata||'{}'));
 linkMeaning.innerHTML='<strong class="dictionary-wordform" style="'+typography+'">'+lexemeLabel(x)+'</strong>'+
  '<div>'+[heading,meaning].filter(Boolean).join(' · ')+'</div>';
 const view=$('view-linked-lexeme');
 view.textContent=morph?ui('查看语素与例证','View morpheme and examples'):ui('查看词条与例证','View entry and examples');
 view.disabled=false;linkPanelMode('overview');
}
changeLink.onclick=linkSafe(async()=>{
 if(!linkUnit)return;
 const unit=linkUnit;
 linkPanelMode('edit');$('view-linked-lexeme').disabled=true;$('save-link').disabled=true;
 $('link-query').focus();await searchLinkLexemes(unit.link.lexeme_id,{auto:true});
});
function initialWordLinkKey(word,independent,targets,requested){
 if(requested)return requested;
 if(!independent)return word.linked_lexeme?'@word':word.morphemes?.find(part=>part.linked_lexeme)?.key||'@word';
 const keys=new Set((targets||[]).filter(target=>target.lexeme_id&&target.segmentation_ref?.word===independent.word&&!target.segmentation_ref.detached).map(target=>target.segmentation_ref.key));
 return keys.has('@word')?'@word':word.morphemes?.find(part=>keys.has(part.key))?.key||'@word';
}
async function openWordLink(entry,word,options={}){
  independentLink=entry.independentLink||null;
  linkColorWord=word;
  const lid=word.language_id||entry.text_language_id||entry.language_id||activeLanguage;
  const opts=[{...word,id:independentLink?'@word':word.unit_id,type:'整词'},...(word.morphemes||[]).filter(m=>independentLink||m.unit_id).map(m=>({...m,id:independentLink?m.key:m.unit_id,type:'语素'}))].map(o=>({...o,label:(globalThis.CorporiumI18n?.term(o.type==='整词'?'T0337':'T0146',o.type)??o.type)+' · '+o.form+' — '+o.gloss}));
  $('link-unit-options').innerHTML=opts.map(o=>{const p=CorporiumMorphColors.unit(word,o.type==='整词'?word:o,lid);return `<button type="button" data-link-unit="${esc(o.id)}" style="${languageTypography(JSON.parse(languageList.find(l=>l.id===lid)?.metadata||'{}'))}"><span class="link-unit-kind">${(globalThis.CorporiumI18n?.term(o.type==='整词'?'T0337':'T0146',o.type)??o.type)} · </span><span class="link-unit-form">${p.form}</span> — <span class="gloss">${p.gloss}</span></button>`;}).join('');
  $('link-unit-picker').open=false;
  $('link-context').textContent=independentLink?(globalThis.CorporiumI18n?.f("15688704eb1230",()=>[independentLink.word+1])??'独立例句 · 第 '+(independentLink.word+1)+' 词'):(globalThis.CorporiumI18n?.f("41932c52b49676",()=>[entry.title,entry.position])??entry.title+' · 第 '+entry.position+' 句');$('link-unit').innerHTML=opts.map(o=>`<option value="${esc(o.id)}">${esc(o.label)}</option>`).join('');
  const key=initialWordLinkKey(word,independentLink,entry.targets,options.unitKey);
  const selected=key==='@word'?opts[0]:opts.find(o=>o.key===key);if(selected)$('link-unit').value=selected.id;
  syncLinkUnitPicker();$('link-error').textContent='';$('word-link-dialog').showModal();await loadLinkUnit(options,entry.segmentation);
}
function syncLinkUnitPicker(){
 const selected=[...$('link-unit-options').querySelectorAll('[data-link-unit]')].find(b=>b.dataset.linkUnit===$('link-unit').value);
 if(selected){$('link-unit-current').innerHTML=selected.innerHTML;$('link-unit-current').setAttribute('style',selected.getAttribute('style'));}
 for(const b of $('link-unit-options').children)b.setAttribute('aria-pressed',String(b===selected));
}
$('link-unit-options').onclick=async event=>{const b=event.target.closest('[data-link-unit]');if(!b)return;$('link-unit').value=b.dataset.linkUnit;$('link-unit-picker').open=false;try{await $('link-unit').onchange();}finally{syncLinkUnitPicker();$('link-unit-picker').querySelector('summary').focus();}};
$('link-unit-picker').addEventListener('keydown',e=>{const buttons=[...$('link-unit-options').children];if(e.key==='Escape'){$('link-unit-picker').open=false;$('link-unit-picker').querySelector('summary').focus();}else if(['ArrowDown','ArrowUp','Home','End'].includes(e.key)){e.preventDefault();$('link-unit-picker').open=true;const i=buttons.indexOf(document.activeElement);buttons[e.key==='Home'?0:e.key==='End'?buttons.length-1:(i+(e.key==='ArrowDown'?1:-1)+buttons.length)%buttons.length]?.focus();}});
document.addEventListener('click',e=>{if(!$('link-unit-picker').contains(e.target))$('link-unit-picker').open=false;});
async function loadLinkUnit(options={},segmentation){
  const uid=$('link-unit').value,seq=++linkRequest;$('save-link').disabled=true;
  linkPanelMode('loading');$('view-linked-lexeme').disabled=true;linkLexeme=null;
  const u=independentLink?await independentLinkUnit(uid,segmentation):await api('unit-dictionary?id='+encodeURIComponent(uid));if(seq!==linkRequest)return;
  const d=independentLink?independentLink.data:segmentation&&segmentation.revision===u.entry_revision?segmentation:await api('segmentation?'+new URLSearchParams({kind:'corpus',id:u.entry_id}));if(seq!==linkRequest)return;
  linkColorWord=d.body.words.find(w=>independentLink?w===d.body.words[independentLink.word]:w.unit_id===uid||w.morphemes?.some(m=>m.unit_id===uid))||linkColorWord;
  for(const button of $('link-unit-options').children){const id=button.dataset.linkUnit,unit=independentLink?(id==='@word'?linkColorWord:linkColorWord?.morphemes?.find(m=>m.key===id)):(linkColorWord?.unit_id===id?linkColorWord:linkColorWord?.morphemes?.find(m=>m.unit_id===id));if(!unit)continue;const p=CorporiumMorphColors.unit(linkColorWord,unit,u.effective_language_id);button.querySelector('.link-unit-form').innerHTML=p.form;button.querySelector('.gloss').innerHTML=p.gloss;}syncLinkUnitPicker();
  linkUnit=u;linkLexeme=null;$('link-notes').value=u.link.notes||'';
  const currentUnit=u.kind==='word'?linkColorWord:linkColorWord?.morphemes?.find(m=>independentLink?m.key===uid:m.unit_id===uid);
  const query=$('link-query'),sourceIdentity=(independentLink?'independent:'+independentLink.id+':'+(linkColorWord?.annotation_id??independentLink.word):'corpus:'+u.entry_id)+':'+uid,keepQuery=query.dataset.sourceIdentity===sourceIdentity&&query.dataset.userSearch==='true';
  query.dataset.sourceIdentity=sourceIdentity;if(!keepQuery){query.value=currentUnit?.lookup_form||(u.kind==='word'&&currentUnit?.morphemes?.length===1?currentUnit.morphemes[0].lookup_form:null)||u.form;delete query.dataset.userSearch;}
  const colored=linkColorWord&&currentUnit?CorporiumMorphColors.unit(linkColorWord,currentUnit,u.effective_language_id).gloss:richGloss(u.display_gloss??u.gloss,u.effective_language_id);
  $('link-existing').innerHTML=(globalThis.CorporiumI18n?.f("cd845369accf38",()=>[colored,u.link.id?(globalThis.CorporiumI18n?.f("8d1baefba0f0bf",()=>[])??' · 已有关联'):(globalThis.CorporiumI18n?.f("7d0a3715d71478",()=>[])??' · 尚未关联')])??'本句标注：<span class="gloss">'+colored+'</span>'+(u.link.id?' · 已有关联':' · 尚未关联'));
  if(u.link.review_reason){const warning=document.createElement('p');warning.className='warning';warning.textContent=(globalThis.CorporiumI18n?.f("02e0952efc3c0d",()=>[u.link.review_reason])??'待核对：'+u.link.review_reason);$('link-existing').append(warning);}
  for(const relation of u.gloss_relations||[]){const p=document.createElement('span');p.className='morph-evidence';p.textContent=(globalThis.CorporiumI18n?.f("5f89aafbd8d7e7",()=>[relation.sides.join(' → ')])??'语义与论元关系：'+relation.sides.join(' → '));$('link-existing').append(p);}
  $('unlink-unit').disabled=!u.link.id;
  if(u.link.lexeme_id&&!options.edit){
   let target;
   try{target=await api('lexeme?id='+encodeURIComponent(u.link.lexeme_id));}
   catch(error){
    if(seq!==linkRequest)return;
    $('link-error').textContent=error.message;
   }
   if(seq!==linkRequest)return;
   if(target?.body){linkLexeme=target;showLinkedMeaning(u,target);return;}
  }
  linkPanelMode('edit');await searchLinkLexemes(options.edit?u.link.lexeme_id:null,{...options,auto:!keepQuery});
}
async function searchLinkLexemes(preferred,options={}){
  if(!linkUnit)return;const seq=++linkRequest;
  const ui=(zh,en)=>globalThis.CorporiumI18n?.ui(zh,en)??zh;
  const linkedOnly=!!(options.linkedOnly&&preferred);
  const automatic=!!options.auto&&!linkedOnly;
  if(!options.auto&&!linkedOnly)$('link-query').dataset.userSearch='true';
  const data=linkedOnly?{items:[await api('lexeme?id='+encodeURIComponent(preferred))],total:1}:automatic?await api('dictionary-link-candidates?'+new URLSearchParams({lexical_language:linkUnit.effective_language_id,form:$('link-query').value,gloss:linkUnit.display_gloss??linkUnit.gloss??'',similar:options.similar?'1':'0'})):await api('lexemes?'+new URLSearchParams({targets:'all',counts:'0',search:JSON.stringify({scope:'entry'}),lexical_language:linkUnit.effective_language_id,q:$('link-query').value}));if(seq!==linkRequest)return;
  if(preferred&&!data.items.some(x=>x.id===preferred))data.items.unshift(await api('lexeme?id='+encodeURIComponent(preferred)));
  if(seq!==linkRequest)return;
  $('link-result-count').textContent=linkedOnly?(globalThis.CorporiumI18n?.f("50f31c100c81fa",()=>[])??'当前关联条目；可检索其他词条或语素'):(globalThis.CorporiumI18n?.f("de904d48b07809",()=>[data.total,data.total>30?(globalThis.CorporiumI18n?.f("01e25d472ee75e",()=>[])??'，显示前 30 个，请输入更具体的检索词'):''])??data.total+' 个匹配条目'+(data.total>30?'，显示前 30 个，请输入更具体的检索词':''));
  const matchLabels={exact:ui('同形主形式','Same headword'),variant:ui('登记变体','Registered variant'),case:ui('大小写不同','Different case'),boundary:ui('边界不同（参考）','Different boundaries (reference)'),near:ui('近似形式（参考）','Similar form (reference)'),contains:ui('部分形式相同（参考）','Partial form (reference)')};
  $('link-lexeme').innerHTML=data.items.map(x=>`<option value="${esc(x.id)}" ${x.link_match?`data-link-match="${esc(x.link_match.kind)}"`:''}>${x.link_match?'['+esc(matchLabels[x.link_match.kind])+'] ':''}${x.target_kind==='morpheme'?(globalThis.CorporiumI18n?.f("b860d86eceae65",()=>[])??'语素 · '):''}${esc(lexemePlainLabel(x))} · ${esc(dictionaryTargetDescription(x))}${x.body.homonym_note?' · '+esc(x.body.homonym_note):''}${x.link_match?.form&&x.link_match.form!==x.headword?' / '+esc(x.link_match.form):''}</option>`).join('');
  if(preferred)$('link-lexeme').value=preferred;
  else if(automatic)$('link-lexeme').selectedIndex=-1;
  else if(data.items.length)$('link-lexeme').value=data.items[0].id;
  if($('link-more-similar'))$('link-more-similar').hidden=!automatic||!data.more_similar;
  await chooseLinkLexeme();
}
async function chooseLinkLexeme(){
  const id=$('link-lexeme').value,seq=++linkRequest;$('save-link').disabled=true;
  const candidate=id?await api('lexeme?id='+encodeURIComponent(id)):null;if(seq!==linkRequest)return;linkLexeme=candidate;
  const morpheme=linkLexeme?.target_kind==='morpheme',usages=linkLexeme?.body.usages||[];
  $('link-usage').parentElement.firstChild.textContent=morpheme?(globalThis.CorporiumI18n?.f("78fce73cad192e",()=>[])??'意义／功能分组'):(globalThis.CorporiumI18n?.f("e5d8ef52461364",()=>[])??'词类用法');$('link-usage').parentElement.hidden=morpheme&&usages.length<=1;
  $('link-sense').parentElement.firstChild.textContent=morpheme?(globalThis.CorporiumI18n?.f("213c6785d35892",()=>[])??'意义／功能'):(globalThis.CorporiumI18n?.f("065091419383e7",()=>[])??'义项');$('view-linked-lexeme').textContent=morpheme?(globalThis.CorporiumI18n?.f("2ebae7fe93cbe3",()=>[])??'查看语素与例证'):(globalThis.CorporiumI18n?.f("83d5fc7d5720d8",()=>[])??'查看词条与例证');
  $('link-usage').innerHTML='<option value="">'+(morpheme?(globalThis.CorporiumI18n?.f("cd82b1e3acc735",()=>[])??'全部意义／功能'):(globalThis.CorporiumI18n?.f("065fed559cff30",()=>[])??'词类暂不确定'))+'</option>'+usages.map((u,i)=>`<option value="${esc(u.id)}">${i+1}. ${esc(morpheme?(globalThis.CorporiumI18n?.f("5c89b4f7e815a6",()=>[])??'意义／功能组'):usageLabel(u))}</option>`).join('');
  if(linkUnit.link.lexeme_id===id)$('link-usage').value=linkUnit.link.usage_id||'';
  if(morpheme&&usages.length===1)$('link-usage').value=usages[0].id;
  chooseLinkUsage();$('save-link').disabled=!linkLexeme||!linkUnit.active;$('view-linked-lexeme').disabled=!linkLexeme;
}
function chooseLinkUsage(){const usage=paradigmUsages(linkLexeme?.body,$('link-form')?.value||'').find(u=>u.id===$('link-usage').value);$('link-sense').innerHTML='<option value="">'+(linkLexeme?.target_kind==='morpheme'?(globalThis.CorporiumI18n?.f("ec51b0c9d1438f",()=>[])??'意义／功能暂不指定'):(globalThis.CorporiumI18n?.f("2d1a1a3277afd5",()=>[])??'义项暂不确定'))+'</option>'+(usage?.senses||[]).map((s,i)=>`<option value="${esc(s.id)}">${i+1}. ${esc((s.paradigm_label?s.paradigm_label+' — ':'')+(s.short_gloss||s.definition.slice(0,60)||(globalThis.CorporiumI18n?.f("dc1a4d1eeab23b",()=>[])??'待补充')))}</option>`).join('');if(linkUnit.link.lexeme_id===linkLexeme?.id&&linkUnit.link.usage_id===usage?.id)$('link-sense').value=linkUnit.link.sense_id||'';showLinkSuggestion();}
function showLinkSuggestion(){const usage=paradigmUsages(linkLexeme?.body,$('link-form')?.value||'').find(u=>u.id===$('link-usage').value),sense=usage?.senses.find(s=>s.id===$('link-sense').value);$('link-suggestion').textContent=sense?(globalThis.CorporiumI18n?.f("f72b9090e1ecb8",()=>[(linkLexeme?.target_kind==='morpheme'?(globalThis.CorporiumI18n?.f("7f14e71d237068",()=>[])??'语素简短标注建议：'):(globalThis.CorporiumI18n?.f("ba75e4e10c7a6a",()=>[])??'词典简短释义建议：'))+(sense.short_gloss||(globalThis.CorporiumI18n?.f("95572367dde98a",()=>[])??'未填写')),sense.definition])??(linkLexeme?.target_kind==='morpheme'?'语素简短标注建议：':'词典简短释义建议：')+(sense.short_gloss||'未填写')+'；详细释义：'+sense.definition):(linkLexeme?.target_kind==='morpheme'?(globalThis.CorporiumI18n?.f("114dd637414888",()=>[])??'可以先关联语素，意义／功能可暂不指定。'):(globalThis.CorporiumI18n?.f("1fe51d9415fd61",()=>[])??'可以只关联词条，稍后再判断词类与义项。'));}
function linkSafe(fn){return async(...args)=>{try{$('link-error').textContent='';await fn(...args);}catch(e){$('link-error').textContent=e.message;}};}
$('link-unit').onchange=linkSafe(loadLinkUnit);$('link-search').onclick=linkSafe(()=>searchLinkLexemes());$('link-query').onkeydown=e=>{if(e.key==='Enter')$('link-search').click();};$('link-lexeme').onchange=linkSafe(chooseLinkLexeme);$('link-usage').onchange=chooseLinkUsage;$('link-sense').onchange=showLinkSuggestion;
$('link-query').addEventListener('input',()=>{$('link-query').dataset.userSearch='true';});
$('link-create').onclick=()=>{if(linkUnit)openLexemeEditor(null,linkUnit.form,linkUnit.effective_language_id);};
function readWordLinkDraft(){
 return {lexeme:$('link-lexeme').value,usage:$('link-usage').value,sense:$('link-sense').value,form:$('link-form')?.value||'',component:$('link-component')?.value||'',features:readFeatures($('link-features')),query:$('link-query').value,notes:$('link-notes').value};
}
async function restoreWordLinkDraft(draft,current=()=>true){
 let valid=true;
 const put=(id,value)=>{const el=$(id);if(!el){if(value)valid=false;return !value;}if(value&&![...el.options].some(o=>o.value===value)){el.value='';valid=false;return false;}el.value=value;return true;};
 try{
  if(draft.lexeme){await searchLinkLexemes(draft.lexeme,{linkedOnly:true});if(!current())return false;if(linkLexeme?.language_id!==linkUnit.effective_language_id)throw Error('target language changed');}
  else{$('link-lexeme').value='';await chooseLinkLexeme();if(!current())return false;}
  put('link-form',draft.form);if(typeof showMorphLinkForm==='function')showMorphLinkForm();
  put('link-usage',draft.usage);chooseLinkUsage();put('link-sense',draft.sense);showLinkSuggestion();put('link-component',draft.component);
  const features=[...$('link-features').querySelectorAll('input[type=checkbox]')];for(const input of features)input.checked=draft.features.includes(input.value);
  if(draft.features.some(id=>!features.some(input=>input.value===id)))valid=false;
  const component=$('link-component'),button=[...document.querySelectorAll('[data-component-select="link-component"]')].find(b=>b.dataset.componentValue===component?.value);if(button)button.closest('.component-picker')?.querySelector('summary')?.replaceChildren(...[...button.cloneNode(true).childNodes]);
 }catch{if(!current())return false;valid=false;linkLexeme=null;$('link-lexeme').value='';}
 $('link-query').value=draft.query;$('link-notes').value=draft.notes;
 $('save-link').disabled=!valid||!linkLexeme||!linkUnit.active;
 if(!valid)globalThis.corporiumStatus?.(globalThis.CorporiumI18n?.ui('例句已更新；原选择已变化，请重新核对关联目标。','Example updated; review the changed dictionary selection before saving.')??'例句已更新；原选择已变化，请重新核对关联目标。','sentence-inspector');
 return valid;
}
function linkedSentenceSource(){
 const current=window.corporiumSentenceInspector?.current(),kind=independentLink?'independent':'corpus';
 return {kind,id:independentLink?.id||linkUnit.entry_id,word:independentLink?.word??current?.word,key:independentLink?$('link-unit').value:linkUnit.kind==='word'?'@word':linkColorWord?.morphemes?.find(m=>m.unit_id===linkUnit.id)?.key};
}
async function refreshLinkedSentence(source){
 if(window.corporiumRefreshExampleSource)return window.corporiumRefreshExampleSource(source);
 await loadLinkUnit();await refreshExampleViews();
}
$('save-link').onclick=linkSafe(async()=>{
  if(!linkLexeme)return;$('save-link').disabled=true;
  try{if(independentLink){await saveIndependentLink();return;}const source=linkedSentenceSource();await originalApi('lexeme-link',{unit_id:linkUnit.id,unit_revision:linkUnit.revision,entry_revision:linkUnit.entry_revision,revision:linkUnit.link.revision||0,lexeme_id:linkLexeme.id,lexeme_revision:linkLexeme.revision,usage_id:$('link-usage').value,sense_id:$('link-sense').value,form_id:$('link-form').value,component_selection:readComponentSelection('link-component'),features:readFeatures($('link-features')),notes:$('link-notes').value,_language:linkUnit.language_id});await refreshLinkedSentence(source);$('link-error').textContent=(globalThis.CorporiumI18n?.f("0168c35f9a8885",()=>[])??'关联已保存，本句 gloss 未改变。');}finally{$('save-link').disabled=!linkLexeme;}
});
$('unlink-unit').onclick=linkSafe(async()=>{if(independentLink){await saveIndependentLink(true);return;}const source=linkedSentenceSource(),l=linkUnit.link;await originalApi('lexeme-unlink',{id:l.id,revision:l.revision,_language:l.language_id});await refreshLinkedSentence(source);});
$('view-linked-lexeme').onclick=linkSafe(async()=>{
 const target=linkLexeme;if(!target)return;
 const inspector=window.corporiumSentenceInspector;
 await window.CorporiumSearchReturn.follow(inspector?.current(),async()=>{
  await leaveSentenceDrafts();
  if(inspector&&!await inspector.prepare())return;
  await $('word-link-dialog').close();
  if(target.target_kind==='morpheme')await openMorphemeRecord(target.id);
  else await openDictionaryLexeme(target.id,target);
 });
});
$('results').addEventListener('click',e=>{const button=e.target.closest('[data-unit]');if(!button)return;const entry=items.find(x=>x.words.some(w=>w.unit_id===button.dataset.unit));const word=entry?.words.find(w=>w.unit_id===button.dataset.unit);if(word)selectWordByClick(e,unitKey=>linkSafe(()=>openWordLink(entry,word,{unitKey}))());});
window.corporiumResetDictionaryLanguage=()=>{
  dictionarySelection=null;dictionaryPage=1;dictionaryRequest++;exampleRequest++;
  displayedLexeme=null;displayedLexemeContext=null;
  $('dictionary-detail').innerHTML=(globalThis.CorporiumI18n?.f("9e20e238717848",()=>[])??'<p>选择词条查看释义和例证。</p>');
};
const lexiconRefreshUndo=refreshUndo;
refreshUndo=async function(){await lexiconRefreshUndo();if(workspace==='dictionary'&&!$('lexeme-editor').open&&!$('morpheme-editor')?.open)await loadDictionary();};
const lexiconSwitchLanguage=switchLanguage;
switchLanguage=async function(lid){const old=activeLanguage;await lexiconSwitchLanguage(lid);if(old!==activeLanguage&&workspace==='dictionary')await loadDictionary();};

async function independentLinkUnit(key,segmentation){
 const c=independentLink,d=segmentation||await api('segmentation?'+new URLSearchParams({kind:'independent',id:c.id}));
 c.data=d;const w=d.body.words[c.word];if(!w)throw Error((globalThis.CorporiumI18n?.f("23e22ab8fed5de",()=>[])??'原词已变化，请重新选择'));
 const unit=key==='@word'?w:w.morphemes.find(m=>m.key===key);if(!unit)throw Error((globalThis.CorporiumI18n?.f("4ea2dab12a1f06",()=>[])??'语素已变化，请重新选择'));
 const matches=d.body.targets.map((t,i)=>({...t,index:i})).filter(t=>!t.segmentation_ref?.detached&&t.segmentation_ref?.word===c.word&&t.segmentation_ref?.key===key);
 if(matches.length>1)throw Error((globalThis.CorporiumI18n?.f("78ce75131682b6",()=>[])??'此单位有多个旧关联，请先在例句信息中核对'));const target=matches[0];
 return {...unit,id:key,kind:key==='@word'?'word':'morpheme',active:true,language_id:d.language_id,effective_language_id:d.language_id,link:target?{...target,id:'target:'+target.index}: {}};
}
async function saveIndependentLink(remove=false){
 const c=independentLink,d=c.data,source=linkedSentenceSource();
 await originalApi('segmentation-link',{kind:'independent',id:c.id,revision:d.revision,word:c.word,key:$('link-unit').value,...(remove?{remove_target:linkUnit.link.index}:{lexeme_id:linkLexeme.id,lexeme_revision:linkLexeme.revision,usage_id:$('link-usage').value,sense_id:$('link-sense').value,form_id:$('link-form').value,component_selection:readComponentSelection('link-component'),features:readFeatures($('link-features')),notes:$('link-notes').value}),_language:d.language_id});
 await refreshLinkedSentence(source);$('link-error').textContent=remove?(globalThis.CorporiumI18n?.f("6fba57b4d3f943",()=>[])??'关联已解除。'):(globalThis.CorporiumI18n?.f("08ad91bdda3558",()=>[])??'关联已保存，本句标注未改变。');
}
document.addEventListener('click',e=>{const b=e.target.closest('[data-library-word]');if(!b)return;selectWordByClick(e,unitKey=>linkSafe(async()=>{const card=b.closest('.editable-example'),d=await api('segmentation?'+new URLSearchParams({kind:'independent',id:card.dataset.exampleId})),i=Number(b.dataset.libraryWord);await openWordLink({...d.body,title:(globalThis.CorporiumI18n?.f("3d658126c12527",()=>[])??'独立例句'),position:i+1,independentLink:{id:card.dataset.exampleId,word:i}},d.body.words[i],{unitKey});})());});
