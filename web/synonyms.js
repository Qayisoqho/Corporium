/* Explicit links between individual meanings, shared by lexemes and morphemes. */
let synonymContext=null,synonymResults=[];
const synonymCards=new WeakMap(),synonymUi=(zh,en)=>globalThis.CorporiumI18n?.ui(zh,en)??zh;
window.CorporiumSynonyms={context:target=>{const card=target.closest('.synonym-card'),data=card&&synonymCards.get(card);return data?{target:card,title:synonymUi('同义词','Synonym'),focus:card,valid:()=>card.isConnected,actions:[{id:'synonym-open',label:synonymUi('查看义项','View sense'),disabled:data.missing,run:data.open},{id:'synonym-unlink',label:synonymUi('解除同义关系','Unlink synonym'),run:data.unlink}]}:null;}};
let clearSynonymDestination=null;
function synonymSenseLabel(ref,lid){
 if(!Array.isArray(ref.label_parts))return rich(ref.label);
 return ref.label_parts.map(part=>part.kind==='gloss'?glossDisplay(part.text,lid):rich(part.text)).join(' · ');
}
function focusSynonymDestination(dest){
 clearSynonymDestination?.();
 // This cue locates the linked sense; it is not a persistent selection.
 const clear=()=>{
  clearTimeout(timer);dest.classList.remove('synonym-destination');
  dest.removeEventListener('blur',clear);
  document.removeEventListener('pointerdown',clear,true);
  document.removeEventListener('keydown',clear,true);
  if(clearSynonymDestination===clear)clearSynonymDestination=null;
 };
 const timer=setTimeout(clear,1500);clearSynonymDestination=clear;
 dest.classList.add('synonym-destination');dest.tabIndex=-1;
 dest.addEventListener('blur',clear);
 document.addEventListener('pointerdown',clear,true);
 document.addEventListener('keydown',clear,true);
 dest.scrollIntoView({block:'center'});dest.focus({preventScroll:true});
}
makeDialog('synonym-dialog',(globalThis.CorporiumI18n?.f("309de22f423d44",()=>[])??'<h2>义项同义词</h2><p id="synonym-source"></p><div class="search-row"><select id="synonym-kind" aria-label="目标条目类型"><option value="lexeme">词条</option></select><input id="synonym-query" placeholder="搜索形式或释义" aria-label="搜索同义义项"><button id="synonym-search">搜索</button></div><p>搜索最多列出 40 个条目，请选择具体义项。同义关系双向显示，可撤销。</p><div id="synonym-results"></div><p id="synonym-error" role="alert"></p>'));
async function renderSenseSynonyms(container,kind,id,lid=activeLanguage){
 const first=container.firstElementChild;const data=await api('synonyms?'+new URLSearchParams({kind,id,language:lid}));if(!container.isConnected||first!==container.firstElementChild)return;lid=data.language_id||lid;
 container.querySelectorAll('.sense-synonyms').forEach(e=>e.remove());
 const sections=kind==='lexeme'?[...container.querySelectorAll('.lex-sense-view')]:[...container.querySelectorAll('[data-morpheme-sense]')];
 data.senses.forEach((sense,index)=>{const target=sections[index];if(!target)return;target.dataset.synonymSense=sense.sense;const section=document.createElement('div');section.className='sense-synonyms';section.innerHTML='<button type="button" class="synonym-add sense-add ui-controls ui-controls--compact">'+synonymUi('＋ 同义词','＋ Synonym')+'</button>';const items=document.createElement('div');items.className='synonym-items';section.append(items);
 for(const link of data.links){
  const at=link.ends.findIndex(r=>r.kind===kind&&r.id===id&&r.sense===sense.sense);if(at<0)continue;
  const other=link.ends[1-at],card=document.createElement('article');card.className='synonym-card ui-text';card.tabIndex=0;card.setAttribute('role','button');card.setAttribute('aria-haspopup','menu');
  card.innerHTML='<span class="'+(other.kind==='morpheme'?'morpheme-form':'dictionary-wordform')+'">'+rich(other.form)+'</span><span>'+synonymSenseLabel(other,lid)+'</span>'+(other.missing?'<span class="ui-help">'+synonymUi('原条目或义项已删除','Original entry or sense was deleted')+'</span>':'');
  card.title=synonymUi('点击查看义项；右键或 Shift+F10 解除同义关系。','Click to view the sense; right-click or Shift+F10 to unlink.');
  const open=safe(async()=>{if(other.missing)return;if(activeLanguage!==lid)await switchLanguage(lid);await (other.kind==='morpheme'?openMorphemeRecord:openDictionaryLexeme)(other.id);const root=$(other.kind==='morpheme'?'morpheme-detail':'dictionary-detail');const dest=[...root.querySelectorAll('[data-synonym-sense]')].find(el=>el.dataset.synonymSense===other.sense);if(dest)focusSynonymDestination(dest);});
  const unlink=safe(async()=>{await api('synonym-save',{id:link.id,delete:true,_language:lid});await renderSenseSynonyms(container,kind,id,lid);await refreshUndo();});
  card.onclick=open;card.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();open();}};synonymCards.set(card,{open,unlink,missing:other.missing});items.append(card);
 }
 section.querySelector('.synonym-add').onclick=safe(async()=>{synonymContext={source:sense,lid,container,kind,id};$('synonym-source').innerHTML=rich(sense.form)+' · '+synonymSenseLabel(sense,lid);$('synonym-kind').value=kind;$('synonym-query').value='';$('synonym-results').replaceChildren();$('synonym-error').textContent='';$('synonym-dialog').showModal();});target.append(section);
 });
}
$('synonym-search').onclick=async()=>{try{const ctx=synonymContext;const data=await api('synonym-search?'+new URLSearchParams({language:ctx.lid,kind:$('synonym-kind').value,q:$('synonym-query').value}));if(ctx!==synonymContext)return;synonymResults=data.items.filter(r=>!(r.kind===ctx.source.kind&&r.id===ctx.source.id&&r.sense===ctx.source.sense));$('synonym-results').innerHTML=synonymResults.map((r,i)=>`<button type="button" data-synonym="${i}"><span class="form">${rich(r.form)}</span> · ${synonymSenseLabel(r,ctx.lid)}</button>`).join('')||(globalThis.CorporiumI18n?.f("1e2152c67c4fe4",()=>[])??'<p>没有匹配义项。词条须先建立具体义项。</p>');}catch(e){$('synonym-error').textContent=e.message;}};
$('synonym-query').onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();$('synonym-search').click();}};
$('synonym-results').onclick=async e=>{const button=e.target.closest('[data-synonym]');if(!button)return;button.disabled=true;try{const ctx=synonymContext;await api('synonym-save',{source:ctx.source,target:synonymResults[+button.dataset.synonym],_language:ctx.lid});$('synonym-dialog').close();await renderSenseSynonyms(ctx.container,ctx.kind,ctx.id,ctx.lid);await refreshUndo();}catch(err){$('synonym-error').textContent=err.message;button.disabled=false;}};
window.CorporiumViewFlows.lexeme.on('after','synonyms',async({args:[id]})=>{if(dictionarySelection===id){const root=$('dictionary-detail');await renderSenseSynonyms(root,'lexeme',id,activeLanguage);}},70);
function fillMorphemeSenses(values=[],catalogue,tags=[]){const root=$('morpheme-senses');root.innerHTML=(globalThis.CorporiumI18n?.f("ac2c90deee1fc1",()=>[])??'<div class="morpheme-evidence-heading"><strong>其他意义／功能</strong><button type="button" data-add-sense>＋ 添加</button></div><div data-sense-rows></div>');function changed(){root.dispatchEvent(new Event('input',{bubbles:true}));}function add(s={}){const row=document.createElement('section');row.className='morpheme-sense-editor';row.dataset.id=s.id||crypto.randomUUID();row._senseOriginal=s;row.innerHTML=(globalThis.CorporiumI18n?.f("99d5268f1d0268",()=>[esc(s.gloss||''),esc(s.definition||'')])??`<div class="morpheme-core-fields"><label>简短标注<input class="morpheme-sense-gloss" value="${esc(s.gloss||'')}"></label><label>意义／功能<textarea rows="1">${esc(s.definition||'')}</textarea></label><button type="button" data-remove-sense aria-label="移除此意义">×</button></div><details><summary>使用标签</summary><div class="morpheme-sense-tags"></div></details>`);mountGlossAddition(row.querySelector('.morpheme-sense-gloss'),s,tags,changed);tagEditor(row.querySelector('.morpheme-sense-tags'),s.tags||[],changed,catalogue);row.querySelector('[data-remove-sense]').onclick=()=>{row.remove();changed();};root.querySelector('[data-sense-rows]').append(row);}values.forEach(add);root.querySelector('[data-add-sense]').onclick=()=>{add();changed();};}
function readMorphemeSenses(){return [...$('morpheme-senses').querySelectorAll('.morpheme-sense-editor')].map(r=>({...r._senseOriginal,id:r.dataset.id,gloss:r.querySelector('.morpheme-sense-gloss').value,...readGlossAddition(r),definition:r.querySelector('textarea').value,tags:readTags(r.querySelector('.morpheme-sense-tags'))})).filter(s=>s.gloss.trim()||s.gloss_addition.trim()||s.definition.trim()||s.tags.some(t=>t.value.trim())||s.features?.length);}
