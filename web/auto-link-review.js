/* Dictionary-link choices use the same sentence/word GUI as auto annotation. */
(()=>{
 const ct=(zh,en)=>globalThis.CorporiumI18n?.ui(zh,en)??zh,dialog=$('auto-link-dialog');
 const scope=$('auto-link-scope').closest('label'),marks=$('auto-mark-options'),preview=$('auto-link-preview'),clear=$('auto-link-clear'),summary=$('auto-link-summary'),results=$('auto-link-results'),error=$('auto-link-error'),unique=$('auto-link-apply'),legacy=$('auto-candidate-actions');
 const explanations=[...dialog.querySelectorAll(':scope>p')].filter(n=>!n.id);
 dialog.classList.add('sentence-dictionary-dialog','sentence-completion-dialog','auto-sentence-review');dialog.dataset.docked='true';
 dialog.innerHTML=`<div class="dialog-top"><h2 class="ui-heading">${ct('自动关联词典','Automatically link dictionary entries')}</h2><form method="dialog"><button class="close" aria-label="${esc(ct('关闭','Close'))}">×</button></form></div><div class="dialog-content"><div id="auto-review-scope" class="ui-controls"></div><details id="auto-review-settings"><summary class="ui-label">${ct('匹配设置与规则','Matching settings and rules')}</summary></details><div id="auto-review-tools" class="ui-controls"><button type="button" id="auto-review-only">${ct('只看待核对','Review only')}</button><button type="button" id="auto-review-clear-selection">${ct('清空选择','Clear selection')}</button></div></div><div class="dialog-bottom ui-controls"><span id="auto-review-selection" class="ui-help" role="status"></span><nav class="ui-controls" aria-label="${esc(ct('句子分页','Sentence pages'))}"><button type="button" id="auto-review-prev">${ct('上一页','Previous')}</button><span id="auto-review-page" class="ui-label"></span><button type="button" id="auto-review-next">${ct('下一页','Next')}</button></nav><button type="button" id="auto-review-apply" class="primary" disabled>${ct('关联所选项','Link selected items')}</button></div>`;
 scope.classList.add('ui-label');$('auto-review-scope').append(scope,preview);if(clear)$('auto-review-scope').append(clear);
 $('auto-review-settings').append(marks,...explanations);for(const p of explanations)p.classList.add('ui-help');
 unique.classList.remove('primary');unique.textContent=ct('选择全部唯一匹配','Select all unique matches');$('auto-review-tools').prepend(unique);
 dialog.querySelector('.dialog-content').append(summary,results,error,legacy);summary.classList.add('ui-help');error.classList.add('ui-help');legacy.hidden=true;
 const inspector=document.createElement('section');inspector.className='completion-inspector auto-review-inspector';inspector.id='auto-review-inspector';inspector.hidden=true;
 let state=null,loading=false,detailSequence=0;
 const oldReset=resetAutoPlan;
 resetAutoPlan=function(){oldReset();state=null;inspector.hidden=true;sync();};
 const identity=e=>e.kind+':'+e.id;
 function selection(b){return state.selected.get(b.unit_id)||(state.all&&b.category==='matches'&&!state.excluded.has(b.choices[0]?.key)?b.choices[0]?.key:'');}
 function count(){if(!state)return 0;return state.all?autoMatchCount(autoPlan)-state.excluded.size+[...state.selected.values()].filter(k=>!k.startsWith('m:')).length:state.selected.size;}
 function sync(){
  autoBusy=loading;results.inert=loading;inspector.inert=loading;
  for(const id of ['auto-link-scope','auto-link-preview','auto-link-clear','auto-review-only','auto-review-clear-selection','auto-review-prev','auto-review-next','auto-link-apply','auto-review-apply'])if($(id))$(id).disabled=loading||!state&&id!=='auto-link-scope'&&id!=='auto-link-preview'&&id!=='auto-link-clear';
  for(const control of marks.querySelectorAll('input,select'))control.disabled=loading;
  if(state){unique.disabled=loading||!autoMatchCount(autoPlan);$('auto-review-prev').disabled=loading||state.page<=1;$('auto-review-next').disabled=loading||state.page>=state.pages;$('auto-review-apply').disabled=loading||!count();$('auto-review-page').textContent=state.page+' / '+state.pages;}
  else $('auto-review-page').textContent='';
  unique.setAttribute('aria-pressed',String(!!state?.all));$('auto-review-only').setAttribute('aria-pressed',String(!!state?.review));
  $('auto-review-selection').textContent=state?ct(`已选 ${count()} 处 · 跨句／跨页保留`,`Selected: ${count()} · Kept across sentences and pages`):'';
 }
 function wordBindings(e,wi){return e.bindings.filter(b=>b.word===wi);}
 function wordTile(e,w,wi){
  const bindings=wordBindings(e,wi),problem=bindings.some(b=>b.category!=='matches'&&!selection(b)&&!state.kept.has(b.unit_id)),active=state.active?.entry===identity(e)&&state.active.word===wi;
  const lid=w.language_id||e.language_id;
  const units=w.morphemes?.length?w.morphemes:[{key:'@word',form:w.form,gloss:w.display_gloss??w.gloss}];
  const represented=new Set();
  let parts=units.map(u=>{const b=bindings.find(b=>b.unit===u.key)||(units.length===1?bindings.find(b=>b.unit==='@word'):null),bi=b?e.bindings.indexOf(b):-1;if(b)represented.add(b);return `<button type="button" class="completion-morph code-pick-morpheme" data-auto-review-entry="${esc(identity(e))}" data-auto-review-binding="${bi}" ${!b?'disabled':''} aria-pressed="${Boolean(b&&selection(b))}"><span class="code-picker-form">${rich(u.form)}</span><span class="code-picker-gloss">${richGloss(u.display_gloss??u.gloss??'—',lid)||'—'}</span>${b?`<span class="ui-help">${b.category==='multipart_warnings'?ct('需核对','Review'):selection(b)?ct('已选择','Selected'):ct(`${b.choices.length} 个候选`,`${b.choices.length} candidates`)}</span>`:u.linked_lexeme?`<span class="ui-help">${ct('已关联','Linked')}</span>`:''}</button>`;}).join('');
  for(const b of bindings)if(!represented.has(b))parts+=`<button type="button" class="completion-morph code-pick-morpheme" data-auto-review-entry="${esc(identity(e))}" data-auto-review-binding="${e.bindings.indexOf(b)}" aria-pressed="${Boolean(selection(b))}"><span class="code-picker-form">${rich(b.form||w.form)}</span><span class="code-picker-gloss">${richGloss(b.gloss||'—',b.language_id||lid)}</span><span class="ui-help">${ct('组合／整词候选','Group / whole-word candidate')}</span></button>`;
  return CorporiumSentenceReview.word({word:wi,form:w.form,parts,attributes:`data-auto-review-word="${wi}" style="${esc(languageTypographyCSS(JSON.parse(languageList.find(l=>l.id===lid)?.metadata||'{}')))}"`,headAttributes:`data-auto-review-entry="${esc(identity(e))}" data-auto-review-word-open="${wi}" ${!bindings.length?'disabled':''}`,selected:active,problem,reason:problem?ct('请选择关联目标或保留原样','Choose a target or keep unchanged'):ct('查看关联候选','Inspect link candidates'),tail:bindings.some(b=>state.kept.has(b.unit_id))?`<span class="ui-help">${ct('含保留项','Includes kept units')}</span>`:''});
 }
 function draw(){
  inspector.hidden=true;dialog.querySelector('.dialog-content').append(inspector);
  results.innerHTML=state.items.map(e=>CorporiumSentenceReview.sentence({attributes:`data-auto-review-sentence="${esc(identity(e))}"`,style:languageTypographyCSS(JSON.parse(languageList.find(l=>l.id===e.language_id)?.metadata||'{}')),title:e.title||ct('独立例句','Independent example'),position:e.position,ipa:e.ipa,translation:e.translation,actions:`<button type="button" data-auto-review-match="${esc(identity(e))}">${ct('匹配本句','Match this sentence')}</button><button type="button" data-auto-review-keep="${esc(identity(e))}">${ct('保留本句','Keep this sentence')}</button>`,words:e.words.map((w,i)=>wordTile(e,w,i)).join('')})).join('')||`<p class="ui-help">${ct('没有符合当前筛选的关联候选。','No link candidates match this filter.')}</p>`;
  if(state.active)drawInspector();sync();
 }
 const label=c=>[ct(c.target_kind==='morpheme'?'语素':'词条',c.target_kind==='morpheme'?'Morpheme':'Entry'),c.headword+(c.homonym_number?' '+c.homonym_number:''),c.pos,c.sense_label,c.short_gloss,c.form_id?ct('形式：','Form: ')+c.matched_form:'',c.definition].filter(Boolean).join(' · ');
 function drawInspector(focusUnit=null){
  const e=state.items.find(e=>identity(e)===state.active?.entry);if(!e)return;const bindings=wordBindings(e,state.active.word);
  const host=results.querySelector(`[data-auto-review-sentence="${CSS.escape(identity(e))}"]`);if(!host)return;host.append(inspector);inspector.hidden=false;
  inspector.innerHTML=`<div class="completion-inspector-head"><strong class="ui-label">${ct('核对关联','Review dictionary links')} · <span class="code-picker-form">${rich(e.words[state.active.word]?.form||'')}</span></strong><button type="button" data-auto-review-close aria-label="${esc(ct('收起候选','Close candidates'))}">×</button></div><p class="ui-help">${ct('本句形式和标注保持显示；同形条目及多个意义由你选择。确认关联前不写入。','The original form and gloss remain visible. Choose the intended homonym and meaning; nothing is saved until you apply.')}</p><div class="completion-choice-fields">${bindings.map(b=>`<label class="ui-label"><span class="code-picker-form">${rich(b.form)}</span><span class="code-picker-gloss">${richGloss(b.gloss||'—',b.language_id||e.language_id)}</span>${b.category==='multipart_warnings'?`<span class="ui-help completion-issue-text">${esc(b.reason||ct('结构待核对，请保留或在形态分析中调整。','Review this structure in morphology, or keep unchanged.'))}</span>`:`<select data-auto-review-choice="${esc(b.unit_id)}"><option value="">${ct('暂不关联，保留原样','Do not link; keep unchanged')}</option>${b.choices.map(c=>`<option value="${esc(c.key)}" ${selection(b)===c.key?'selected':''}>${esc(label(c))}</option>`).join('')}</select><span class="ui-help auto-review-reason">${esc(b.choices.find(c=>c.key===selection(b))?.match_reason||ct(b.category==='matches'?'唯一完整匹配':'需要人工选择',b.category==='matches'?'Unique complete match':'Choose a candidate'))}</span><button type="button" data-auto-review-details="${esc(b.unit_id)}" ${!selection(b)?'disabled':''}>${ct('查看词条与例证','View entry and examples')}</button>`}</label>`).join('')}</div>`;
  for(const select of inspector.querySelectorAll('[data-auto-review-choice]'))select.onchange=()=>{
   const b=bindings.find(b=>b.unit_id===select.dataset.autoReviewChoice);state.selected.delete(b.unit_id);select.value?state.kept.delete(b.unit_id):state.kept.add(b.unit_id);
   if(b.category==='matches'){if(select.value)state.excluded.delete(b.choices[0].key);else state.excluded.add(b.choices[0].key);}
   if(select.value){const c=b.choices.find(c=>c.key===select.value);for(const [id,key] of state.selected)if(c.conflicts?.some(peer=>state.choiceIds.get(key)===peer))state.selected.delete(id);state.selected.set(b.unit_id,select.value);}
   refreshWords(e);drawInspector(b.unit_id);
  };
  if(focusUnit)inspector.querySelector(`[data-auto-review-choice="${CSS.escape(focusUnit)}"]`)?.focus({preventScroll:true});
 }
 function refreshWords(e){for(const [wi,w] of e.words.entries()){const old=results.querySelector(`[data-auto-review-sentence="${CSS.escape(identity(e))}"] [data-auto-review-word="${wi}"]`);if(old)old.outerHTML=wordTile(e,w,wi);}sync();}
 async function loadPage(number=1){
  if(!state||loading)return;const current=state,fromPage=['auto-review-prev','auto-review-next'].includes(document.activeElement?.id);loading=true;sync();error.textContent='';
  try{const data=await api('lexeme-auto-sentences?'+new URLSearchParams({language:autoLanguage,token:autoPlan.token,text_id:autoPlan.text_id,ignore_symbols:autoPlan.ignore_symbols,ignore_position:autoPlan.ignore_position,page:number,page_size:12,review:state.review?'1':'0'}));if(state!==current)return;Object.assign(state,data);state.active=null;
   for(const e of state.items)for(const b of e.bindings)for(const c of b.choices)state.choiceIds.set(c.key,c.candidate_id);draw();if(fromPage){const first=results.querySelector('.completion-sentence');if(first){first.tabIndex=-1;first.classList.add('ui-focus-target');first.focus({preventScroll:true});first.scrollIntoView({block:'start'});}}
  }catch(e){error.textContent=e.message;}finally{loading=false;sync();}
 }
 drawAutoPlan=async function(plan){autoPlan=plan;autoCandidateSelection=null;legacy.hidden=true;state={items:[],page:1,pages:1,total:0,all:false,review:false,selected:new Map(),excluded:new Set(),kept:new Set(),choiceIds:new Map(),active:null};summary.textContent=ct(`唯一匹配 ${autoMatchCount(plan)} 处 · 歧义 ${autoCategoryCount(plan,'ambiguous')} 处 · 需确认候选 ${autoCategoryCount(plan,'suggestions')} 项 · 已有关联 ${plan.already_linked} 处`,`Unique: ${autoMatchCount(plan)} · Ambiguous: ${autoCategoryCount(plan,'ambiguous')} · Candidates to confirm: ${autoCategoryCount(plan,'suggestions')} · Linked: ${plan.already_linked}`);await loadPage();};
 unique.onclick=()=>{if(!state||loading)return;state.all=!state.all;draw();};
 $('auto-review-only').onclick=()=>{if(!state||loading)return;state.review=!state.review;void loadPage();};
 $('auto-review-clear-selection').onclick=()=>{if(!state||loading)return;state.all=false;state.selected.clear();draw();};
 $('auto-review-prev').onclick=()=>void loadPage(state.page-1);$('auto-review-next').onclick=()=>void loadPage(state.page+1);
 results.addEventListener('click',event=>{
  const b=event.target.closest('button');if(!b||loading||!state)return;
  if(b.hasAttribute('data-auto-review-close')){const old=state.active,e=state.items.find(e=>identity(e)===old?.entry);state.active=null;inspector.hidden=true;if(e){refreshWords(e);results.querySelector(`[data-auto-review-sentence="${CSS.escape(identity(e))}"] [data-auto-review-word-open="${old.word}"]`)?.focus({preventScroll:true});}return;}
  const key=b.dataset.autoReviewEntry||b.dataset.autoReviewKeep||b.dataset.autoReviewMatch,e=state.items.find(e=>identity(e)===key);if(!e)return;
  if(b.hasAttribute('data-auto-review-match')){for(const binding of e.bindings){state.kept.delete(binding.unit_id);if(binding.category==='matches'){state.excluded.delete(binding.choices[0].key);if(!state.all&&!state.selected.has(binding.unit_id))state.selected.set(binding.unit_id,binding.choices[0].key);}}refreshWords(e);if(state.active?.entry===key)drawInspector();return;}
  if(b.hasAttribute('data-auto-review-keep')){for(const binding of e.bindings){state.selected.delete(binding.unit_id);state.kept.add(binding.unit_id);if(binding.category==='matches')state.excluded.add(binding.choices[0].key);}refreshWords(e);if(state.active?.entry===key)drawInspector();return;}
  const binding=e.bindings[Number(b.dataset.autoReviewBinding)],wi=b.hasAttribute('data-auto-review-word-open')?Number(b.dataset.autoReviewWordOpen):binding?.word;if(wi===undefined)return;
  state.active={entry:key,word:wi};refreshWords(e);drawInspector();inspector.scrollIntoView({block:'nearest'});if(event.detail===0)inspector.querySelector('select,button')?.focus({preventScroll:true});
 });
 $('auto-review-apply').onclick=async()=>{
  if(loading||!state||!count())return;const current=autoPlan;loading=true;sync();error.textContent='';let applied;
  try{applied=await api('lexeme-auto-link',{_language:autoLanguage,text_id:current.text_id,token:current.token,ignore_symbols:current.ignore_symbols,ignore_position:current.ignore_position,reuse_preview:true,mode:'reviewed',all_unique:state.all,selected:[...state.selected.values()],excluded:[...state.excluded]});
   loading=false;await drawAutoPlan(await api(autoPreviewRequest(current)));loading=true;sync();
   await window.corporiumRefreshUndoState();await refreshExampleViews({texts:false});corporiumStatus(ct(`已关联 ${applied.count} 处，可一步撤销。`,`Linked ${applied.count}. You can undo this step.`),'auto-link-review');
  }catch(e){error.textContent=(applied?ct('关联已保存，刷新失败：','Links saved; refresh failed: '):'')+e.message;}finally{loading=false;sync();}
 };
 dialog.addEventListener('cancel',e=>{if(loading)e.preventDefault();});dialog.querySelector('form[method=dialog]').addEventListener('submit',e=>{if(loading)e.preventDefault();});
 const detail=document.createElement('dialog');detail.className='sentence-dictionary-dialog sentence-completion-dialog';detail.id='auto-review-target';detail.dataset.docked='true';document.body.append(detail);
 inspector.addEventListener('click',async event=>{
  const button=event.target.closest('[data-auto-review-details]');if(!button||loading)return;const e=state.items.find(e=>identity(e)===state.active?.entry),b=e?.bindings.find(b=>b.unit_id===button.dataset.autoReviewDetails),c=b?.choices.find(c=>c.key===selection(b));if(!c)return;
  const ticket=++detailSequence,planToken=autoPlan.token,word=state.active.word;button.disabled=true;
  try{const [target,examples]=await Promise.all([api('lexeme?id='+encodeURIComponent(c.lexeme_id)),api('lexeme-examples?'+new URLSearchParams({id:c.lexeme_id,form_id:c.form_id||'all',sentences:'1'}))]);if(ticket!==detailSequence||!dialog.open||autoPlan?.token!==planToken||state?.active?.entry!==identity(e)||state.active.word!==word||selection(b)!==c.key)return;
   if(target.revision!==c.lexeme_revision)throw Error(ct('词典目标已变化，请重新预览。','The dictionary target changed. Preview again.'));
   detail.innerHTML=`<div class="dialog-top"><h2 class="ui-heading">${esc(ct('词典目标与例证','Dictionary target and examples'))}</h2><form method="dialog"><button class="close" aria-label="${esc(ct('关闭','Close'))}">×</button></form></div><div class="dialog-content"><p class="ui-label">${esc([ct(c.target_kind==='morpheme'?'语素':'词条',c.target_kind==='morpheme'?'Morpheme':'Entry'),c.pos,c.sense_label].filter(Boolean).join(' · '))}</p><div class="language-body" style="${esc(languageTypographyCSS(JSON.parse(languageList.find(l=>l.id===target.language_id)?.metadata||'{}')))}"><span class="code-picker-form">${lexemeLabel(target)}</span> · <span class="code-picker-gloss">${richGloss(c.short_gloss||'',target.language_id)}</span>${c.form_id?`<p><span class="ui-label">${ct('匹配形式','Matched form')}：</span> <span class="code-picker-form">${rich(c.matched_form)}</span></p>`:''}</div>${c.definition?`<p class="preserve-lines">${rich(c.definition)}</p>`:''}${target.body.homonym_note?`<p class="ui-help">${esc(target.body.homonym_note)}</p>`:''}<p class="ui-help">${ct(`例证 ${examples.total??examples.items?.length??0} 处，预览前 5 处。`,`Occurrences: ${examples.total??examples.items?.length??0}. Showing up to 5.`)}</p></div>`;
   for(const r of (examples.items||[]).slice(0,5)){const body=r.entry||r.body||r;if(!body.words)continue;const exampleLanguage=body.effective_language_id||body.language_id||r.text_language||target.language_id;detail.querySelector('.dialog-content').insertAdjacentHTML('beforeend',CorporiumSentenceReview.sentence({style:languageTypographyCSS(JSON.parse(languageList.find(l=>l.id===exampleLanguage)?.metadata||'{}')),title:r.title||ct('独立例句','Independent example'),position:r.position,ipa:body.ipa,translation:body.translation,words:body.words.map((w,i)=>CorporiumSentenceReview.word({word:i,form:w.form,headAttributes:'disabled',parts:`<span class="code-picker-gloss">${richGloss(w.display_gloss??w.gloss,exampleLanguage)}</span>`})).join('')}));}
   detail.showModal();dockDialog(detail);
  }catch(e){error.textContent=e.message;}finally{button.disabled=false;}
 });
 sync();
})();
