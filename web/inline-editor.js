const inlineDrafts=new Map();
const inlineOpening=new Map();
// A hidden draft belongs to the workspace where the user last edited it.
for(const event of ['pointerdown','focusin'])document.addEventListener(event,e=>{const card=e.target.closest('.editable-example'),d=inlineDrafts.get(card?.dataset.exampleKey);if(d)d.workspace=workspace;},true);
let inlineDrag=null;
// Pointer sorting also works on read-only input surfaces and in embedded WebViews.
let inlinePointer=null,inlinePointerMoved=false;
document.addEventListener('pointerdown',e=>{
 const slot=e.target.closest('[data-inline-slot]'),card=slot?.closest('.editable-example'),d=inlineDrafts.get(card?.dataset.exampleKey);
 if(!d?.dragEnabled||d.saving||e.button!==0)return;
 inlinePointer={key:card.dataset.exampleKey,id:slot.dataset.inlineSlot,x:e.clientX,y:e.clientY,pointer:e.pointerId,slot};inlinePointerMoved=false;
 e.preventDefault();slot.setPointerCapture(e.pointerId);
});
document.addEventListener('pointermove',e=>{
 const p=inlinePointer;if(!p||e.pointerId!==p.pointer)return;
 if(Math.hypot(e.clientX-p.x,e.clientY-p.y)<5&&!inlinePointerMoved)return;
 inlinePointerMoved=true;const d=inlineDrafts.get(p.key);if(!d)return;
 if(!d.selectedSlots?.has(p.id))d.selectedSlots=new Set([p.id]);
 const slot=document.elementFromPoint(e.clientX,e.clientY)?.closest('[data-inline-slot]');
 for(const n of document.querySelectorAll('[data-slot-drop]'))delete n.dataset.slotDrop;
 if(slot?.closest('.editable-example')?.dataset.exampleKey!==p.key){p.target=null;return;}
 const box=slot.getBoundingClientRect();p.target=slot.dataset.inlineSlot;p.after=e.clientX>box.left+box.width/2;slot.dataset.slotDrop=p.after?'after':'before';
});
document.addEventListener('pointerup',e=>{
 const p=inlinePointer;if(!p||e.pointerId!==p.pointer)return;inlinePointer=null;
 if(p.slot.hasPointerCapture(e.pointerId))p.slot.releasePointerCapture(e.pointerId);
 const d=inlineDrafts.get(p.key);
 if(inlinePointerMoved&&p.target&&d&&!d.saving){const before=d.words.map(w=>w.id),after=CorporiumOrder.move(before,[...d.selectedSlots],p.target,p.after);if(after.some((id,i)=>id!==before[i])){const indices=new Map(before.map((id,i)=>[id,i]));d.words=after.map(id=>d.words[indices.get(id)]);d.body.words=after.map(id=>d.body.words[indices.get(id)]);d.dirty=true;repaintInline(p.key);}}
 for(const n of document.querySelectorAll('[data-slot-drop]'))delete n.dataset.slotDrop;
 setTimeout(()=>inlinePointerMoved=false,0);
});
document.addEventListener('pointercancel',()=>{inlinePointer=null;inlinePointerMoved=false;for(const n of document.querySelectorAll('[data-slot-drop]'))delete n.dataset.slotDrop;});
document.addEventListener('change',e=>{if(!e.target.matches('[data-slot-drag]'))return;const card=e.target.closest('.editable-example'),d=inlineDrafts.get(card.dataset.exampleKey);if(!d||d.saving)return;d.dragEnabled=e.target.checked;d.selectedSlots=new Set(d.selectedSlot?[d.selectedSlot]:[]);inlineSelection(card,d);});
document.addEventListener('click',e=>{
 const slot=e.target.closest('[data-inline-slot]'),card=slot?.closest('.editable-example'),d=inlineDrafts.get(card?.dataset.exampleKey);if(!d?.dragEnabled||d.saving)return;
 e.preventDefault();e.stopImmediatePropagation();if(inlinePointerMoved)return;const id=slot.dataset.inlineSlot;d.selectedSlots??=new Set();
 if(e.shiftKey&&d.selectedSlot){const ids=d.words.map(w=>w.id),a=ids.indexOf(d.selectedSlot),b=ids.indexOf(id);d.selectedSlots=new Set(ids.slice(Math.min(a,b),Math.max(a,b)+1));}
 else if(e.ctrlKey||e.metaKey){d.selectedSlots.has(id)?d.selectedSlots.delete(id):d.selectedSlots.add(id);d.selectedSlot=id;}
 else{d.selectedSlots=new Set([id]);d.selectedSlot=id;}
 inlineSelection(card,d);
},true);
document.addEventListener('dragstart',e=>{const slot=e.target.closest('[data-inline-slot]'),card=slot?.closest('.editable-example'),d=inlineDrafts.get(card?.dataset.exampleKey);if(!d?.dragEnabled||d.saving)return;const id=slot.dataset.inlineSlot;if(!d.selectedSlots?.has(id))d.selectedSlots=new Set([id]);d.selectedSlot=id;inlineSelection(card,d);inlineDrag={key:card.dataset.exampleKey,ids:[...d.selectedSlots]};e.dataTransfer.effectAllowed='move';e.dataTransfer.setData('text/plain',inlineDrag.ids.join(','));});
document.addEventListener('dragover',e=>{const slot=e.target.closest('[data-inline-slot]'),card=slot?.closest('.editable-example');if(!inlineDrag||card?.dataset.exampleKey!==inlineDrag.key)return;e.preventDefault();e.dataTransfer.dropEffect='move';for(const n of card.querySelectorAll('[data-slot-drop]'))delete n.dataset.slotDrop;const box=slot.getBoundingClientRect();slot.dataset.slotDrop=e.clientX>box.left+box.width/2?'after':'before';});
document.addEventListener('drop',e=>{
 const slot=e.target.closest('[data-inline-slot]'),card=slot?.closest('.editable-example');if(!inlineDrag||card?.dataset.exampleKey!==inlineDrag.key)return;e.preventDefault();const d=inlineDrafts.get(inlineDrag.key);if(!d||d.saving)return;
 const before=d.words.map(w=>w.id),box=slot.getBoundingClientRect(),after=CorporiumOrder.move(before,inlineDrag.ids,slot.dataset.inlineSlot,e.clientX>box.left+box.width/2);
 if(after.some((id,i)=>id!==before[i])){const positions=new Map(before.map((id,i)=>[id,i]));d.words=after.map(id=>d.words[positions.get(id)]);d.body.words=after.map(id=>d.body.words[positions.get(id)]);d.dirty=true;repaintInline(inlineDrag.key);}
 inlineDrag=null;for(const n of document.querySelectorAll('[data-slot-drop]'))delete n.dataset.slotDrop;
});
document.addEventListener('dragend',()=>{inlineDrag=null;for(const n of document.querySelectorAll('[data-slot-drop]'))delete n.dataset.slotDrop;});
function fitInlineTextareas(fields){
 const visible=[...fields].filter(field=>field.isConnected&&field.getClientRects().length);
 for(const field of visible)field.style.height='auto';
 const heights=visible.map(field=>field.scrollHeight+2);
 visible.forEach((field,i)=>{field.style.height=heights[i]+'px';});
}
function fitInlineTextarea(field){fitInlineTextareas([field]);}
document.addEventListener('input',e=>{if(e.target.matches('.editable-example textarea'))fitInlineTextarea(e.target);});
document.addEventListener('toggle',e=>{if(e.target.matches('.example-notes')&&e.target.open)fitInlineTextareas(e.target.querySelectorAll('textarea'));},true);
new MutationObserver(records=>{const fields=new Set();for(const record of records)for(const node of record.addedNodes){if(node.nodeType===1){if(node.matches('.editable-example textarea'))fields.add(node);node.querySelectorAll('.editable-example textarea').forEach(el=>fields.add(el));if(node.closest('.editable-example'))node.querySelectorAll('textarea').forEach(el=>fields.add(el));}}fitInlineTextareas(fields);}).observe(document.body,{subtree:true,childList:true});
const inlineKey=(kind,id)=>kind+':'+id;
const inlineWidth=(value,compact=false)=>Math.max(compact?1:3,Math.min(40,[...value].reduce((n,c)=>n+(c.codePointAt(0)>255?2:1),compact?0:1)));
const compactWord=w=>phonologicalBoundary(w.form)||!!(w.punctuation&&w.punctuation_form===w.form);
function inlineWordParts(w,key){
 if(compactWord(w))return [w[key]];
 if(key==='gloss'&&inlineSuggested(w))return glossEditParts(w.form,false).map((part,i)=>i%2?part:'');
 return glossEditParts(w[key],key==='gloss');
}
const inlineExplicitBlank=new WeakSet();
function inlineSuggested(w){
 return !w.gloss&&!inlineExplicitBlank.has(w)&&!w._legacy_tilde&&!/[<>]/.test(w.form)&&/[-＝=+~]/.test(w.form)&&!compactWord(w);
}
function inlineMarkers(parts){
 return parts.flatMap((value,i)=>i%2&&'-＝=+~'.includes(value)?[i]:[]);
}
function inlinePairChange(w,field,index,mark,both){
 const parts=inlineWordParts(w,field),indices=inlineMarkers(parts),order=indices.indexOf(index);
 if(order<0||!['','-','=','＝','+','~'].includes(mark))return null;
 const other=field==='form'?'gloss':'form',paired=inlineWordParts(w,other),peers=inlineMarkers(paired);
 const same=indices.length===peers.length&&indices.every((i,j)=>parts[i].replace('＝','=')===paired[peers[j]].replace('＝','='));
 const canPair=same&&!inlineSuggested(w);
 if(both&&!canPair)return null;
 parts[index]=mark;
 const patch={[field]:parts.join('')};
 if(both){paired[peers[order]]=mark;patch[other]=paired.join('');}
 return {patch,caret:parts.slice(0,index+1).join('').length,canPair};
}
function inlineBoundaryText(zh,en){return globalThis.CorporiumI18n?.english?en:zh;}
function inlineMarkerTitle(suggested){
 return inlineBoundaryText(suggested?'按语素行预留，填写后保存':'编辑边界（F2）',suggested?'Suggested slot. Fill it to save.':'Edit boundary (F2)');
}
function inlineMarkerHTML(w,i,key,j,v,style){
 if(!'-＝=+~'.includes(v))return `<span style="${style}">${esc(v)}</span>`;
 const suggested=key==='gloss'&&inlineSuggested(w);
 const title=inlineMarkerTitle(suggested);
 return `<span class="inline-marker${suggested?' suggested':''}" style="${style}" role="button" tabindex="-1" aria-haspopup="dialog" aria-label="${title} ${esc(v)}" title="${title}" data-field="${key}" data-part="${j}" data-word="${i}">${esc(v)}</span>`;
}
function inlineWordLayout(w){
 const rows={form:inlineWordParts(w,'form'),gloss:inlineWordParts(w,'gloss')};
 function chunks(parts){const out=[[]];parts.forEach((value,i)=>{if(i%2&&'-＝=+~'.includes(value)){out.push(i,[]);}else out[out.length-1].push(i);});return out;}
 const f=chunks(rows.form),g=chunks(rows.gloss),layout={form:[],gloss:[],columns:0};
 const aligned=f.length===g.length&&f.every((part,i)=>Array.isArray(part)||rows.form[part].replace('＝','=')===rows.gloss[g[i]].replace('＝','='));
 if(!aligned){for(const key of ['form','gloss'])layout[key]=rows[key].map((_,i)=>({column:i+1,span:1}));layout.columns=Math.max(rows.form.length,rows.gloss.length);return layout;}
 let column=1;
 f.forEach((part,i)=>{const width=Array.isArray(part)?Math.max(part.length,g[i].length):1;
  for(const [key,indices] of [['form',part],['gloss',g[i]]])if(Array.isArray(indices))indices.forEach((index,j)=>{layout[key][index]={column:column+j,span:j===indices.length-1?width-j:1};});else layout[key][indices]={column,span:1};
  column+=width;
 });layout.columns=column-1;return layout;
}
function renderEditableExample(e,kind,id){
  const libraryNumber=kind==='independent'&&Number.isSafeInteger(e.library_number)?` data-library-number="${e.library_number}"`:'';
  if(briefMode&&!inlineDrafts.has(inlineKey(kind,id)))return `<section class="editable-example"${libraryNumber} data-example-kind="${esc(kind)}" data-example-id="${esc(id)}">${briefBody(e,kind)}<div class="inline-tools">${window.CorporiumCodes?.tools(e)||''}</div></section>`;
  const key=inlineKey(kind,id),d=inlineDrafts.get(key);
  return `<section class="editable-example"${libraryNumber} data-example-key="${esc(key)}" data-example-kind="${esc(kind)}" data-example-id="${esc(id)}">${d?inlineStyledFields(d):(globalThis.CorporiumI18n?.f("3407024b6efc16",()=>[renderBody(e,kind),window.CorporiumCodes?.tools(e)||'',e.notes?(globalThis.CorporiumI18n?.f("e63dee05bdeb2f",()=>[])??' · 已填写'):'',rich(e.notes||(globalThis.CorporiumI18n?.f("087910b2197bcc",()=>[])??'暂无备注'))])??`${renderBody(e,kind)}<div class="inline-tools"><button type="button" data-inline-start>编辑标注</button><button type="button" data-punctuation-single>应用自动识别标点</button>${window.CorporiumCodes?.tools(e)||''}</div><details class="example-notes"><summary>备注${e.notes?' · 已填写':''}</summary><div class="preserve-lines">${rich(e.notes||'暂无备注')}</div><button type="button" data-inline-start="notes">编辑备注</button></details>`)}</section>`;
}
function inlinePartsHTML(w,i,key){const layout=inlineWordLayout(w);return inlineWordParts(w,key).map((v,j)=>{const p=layout[key][j],style=`grid-column:${p.column} / span ${p.span}`;return j%2?inlineMarkerHTML(w,i,key,j,v,style):((globalThis.CorporiumI18n?.f("5f467cabdd4021",()=>[key,i,key,j,esc(v),i+1,key==='form'?(globalThis.CorporiumI18n?.f("c12f3d5ac78da5",()=>[])??'语素'):(globalThis.CorporiumI18n?.f("a22e2bf278f503",()=>[])??'标注'),Math.floor(j/2)+1,inlineWidth(v,compactWord(w))])??`<input class="inline-piece ${key}" data-word="${i}" data-field="${key}" data-part="${j}" value="${esc(v)}" aria-label="第 ${i+1} 词 ${key==='form'?'语素':'标注'} ${Math.floor(j/2)+1}" size="${inlineWidth(v,compactWord(w))}">`).replace('<input ',`<input style="${style}" `));}).join('');}
function inlineFields(d){
 const b=d.body,values=new Map(d.cells.map(c=>[c.unit_id+'|'+c.layer_id,c.value]));

 return (globalThis.CorporiumI18n?.f("4044150baed104",()=>[window.CorporiumGrammaticality?.editor(d)||'',d.saving?'disabled':'',d.saving?'disabled':'',esc(b.ipa),inlineSentenceLayers(d,"ipa"),inlineSlotTools(d),b.words.map((w,i)=>`<div class="word ${compactWord(w)?'compact-symbol':''}" style="--inline-columns:${inlineWordLayout(w).columns};--symbol-columns:${Math.max(inlineWidth(w.form,true),inlineWidth(w.gloss,true))}" data-inline-slot="${esc(d.words[i].id)}"><div class="inline-parts">${inlinePartsHTML(w,i,'form')}</div><div class="inline-parts">${inlinePartsHTML(w,i,'gloss')}</div>${d.layers.filter(l=>(l.anchor||'word')==='word').map(l=>inlineWordLayer(l,d,i,values)).join('')}</div>`).join(''),esc(b.translation),inlineSentenceLayers(d,"translation"),d.notesOpen?'open':'',esc(b.notes||''),d.orphaned.length?(globalThis.CorporiumI18n?.f("bbff40d9d02cac",()=>[])??'<p class="warning">另有旧标注待核对，请保存后打开“附加标注”处理。</p>'):'',esc(d.error===d.errorShown?'':d.error||'')])??`<div class="inline-tools"><strong>编辑标注</strong>${window.CorporiumGrammaticality?.editor(d)||''}<button type="button" data-inline-save ${d.saving?'disabled':''}>保存</button><button type="button" data-inline-cancel ${d.saving?'disabled':''}>取消</button><small>已关联标注的手动修改仅用于本句，可在“标注来源”恢复跟随。末尾按 Tab 新增词格；无标注、无分析或关联的明确标点在保存时自动识别，疑似项可保存后预览确认。</small></div><label>IPA<textarea rows="1" class="ipa" data-inline-field="ipa">${esc(b.ipa)}</textarea></label>${inlineSentenceLayers(d,"ipa")}${inlineSlotTools(d)}<div class="words inline-words">${b.words.map((w,i)=>`<div class="word ${compactWord(w)?'compact-symbol':''}" style="--inline-columns:${inlineWordLayout(w).columns};--symbol-columns:${Math.max(inlineWidth(w.form,true),inlineWidth(w.gloss,true))}" data-inline-slot="${esc(d.words[i].id)}"><div class="inline-parts">${inlinePartsHTML(w,i,'form')}</div><div class="inline-parts">${inlinePartsHTML(w,i,'gloss')}</div>${d.layers.filter(l=>(l.anchor||'word')==='word').map(l=>inlineWordLayer(l,d,i,values)).join('')}</div>`).join('')}</div><label>翻译<textarea rows="1" data-inline-field="translation">${esc(b.translation)}</textarea></label>${inlineSentenceLayers(d,"translation")}<details class="example-notes" ${d.notesOpen?'open':''}><summary>备注</summary><textarea rows="1" data-inline-field="notes" aria-label="例句备注" placeholder="填写研究备注、疑问或待核对事项">${esc(b.notes||'')}</textarea></details>${d.orphaned.length?'<p class="warning">另有旧标注待核对，请保存后打开“附加标注”处理。</p>':''}<p class="inline-error" role="alert">${esc(d.error===d.errorShown?'':d.error||'')}</p>`);
}
function repaintInline(key,except=null,visibleOnly=false){const d=inlineDrafts.get(key);if(!d)return;let painted=false;for(const card of document.querySelectorAll('.editable-example'))if(card!==except&&card.dataset.exampleKey===key&&(!visibleOnly||card.getClientRects().length)){delete card.dataset.inlineRefresh;card.innerHTML=inlineStyledFields(d);inlineSelection(card,d);painted=true;}if(painted)d.errorShown=d.error;}
function clearInlineEditView(card){
 if(!card.querySelector('[data-inline-save]'))return false;
 card.dataset.inlineRefresh='true';
 card.innerHTML=(globalThis.CorporiumI18n?.f("3e27a10e05d3bd",()=>[])??'<p class="muted" role="status">正在更新例句显示…</p>');
 return true;
}
function replaceSavedExample(card,next,preserveMedia=false){
 if(!next?.matches('.editable-example'))return false;
 for(const attr of next.attributes)if(card.getAttribute(attr.name)!==attr.value)card.setAttribute(attr.name,attr.value);
 if(preserveMedia){
  const media='.sentence-audio,.collaborator-badge';
  const previous=[...card.querySelectorAll(media)],incoming=[...next.querySelectorAll(media)];
  const direct=previous.every(node=>node.parentNode===card)&&incoming.every(node=>node.parentNode===next);
  if(previous.length===incoming.length&&previous.every((node,i)=>node.className===incoming[i].className)){
   if(direct){
    // The display wrappers place these controls first in normal reading mode.
    for(const node of incoming)node.remove();
    const kept=new Set(previous);
    for(const node of [...card.childNodes])if(!kept.has(node))node.remove();
    card.append(...next.childNodes);
   }else{
    for(const [i,node] of incoming.entries())node.replaceWith(previous[i]);
    card.replaceChildren(...next.childNodes);
   }
  }else card.replaceChildren(...next.childNodes);
 }else card.replaceChildren(...next.childNodes);
 delete card.dataset.inlineRefresh;
 window.corporiumSimplifySentences?.(card);
 window.corporiumUpgradeSentenceCard?.(card);
 return true;
}
function changedExampleCodeSummary(before,after){
 return !!after&&JSON.stringify(before.code_profile??null)!==JSON.stringify(after.code_profile??null);
}
function patchLinkedWords(card,source,record){
 if(briefMode||inlineDrafts.has(inlineKey(source.kind,source.id))||
    JSON.stringify(source.warnings)!==JSON.stringify(record.warnings)||
    JSON.stringify(source.reduplication_info)!==JSON.stringify(record.reduplication_info)||
    !!source.words.some(w=>w.gloss_sources?.length)!==!!record.words.some(w=>w.gloss_sources?.length))return false;
 const words=[...card.querySelectorAll('.words>.word')];
 if(words.length!==source.words.length||words.length!==record.words.length)return false;
 const lid=record.language_id||record.text_language_id||activeLanguage,template=document.createElement('template');
 for(const [i,word] of record.words.entries()){
  if(JSON.stringify(source.words[i])===JSON.stringify(word))continue;
  const markup=renderWord(word,lid,(record.hits||[]).includes(i));
  template.innerHTML=markup;const next=template.content.firstElementChild;
  if(!next)return false;
  // Keep the live card, its controls and disclosure state around the word.
  words[i].replaceWith(next);
 }
 window.CorporiumFormattedCopy?.updateSource(card,record);
 return true;
}
function patchCorpusCard(source,record,replaceWarnings,preserveMedia=false){
 const card=$('results').querySelector('.editable-example[data-example-kind="'+source.kind+'"][data-example-id="'+CSS.escape(source.id)+'"]');
 if(!card)return false;
 if(preserveMedia&&patchLinkedWords(card,source,record)){
  items[items.indexOf(source)]=record;
  return true;
 }
 const template=document.createElement('template');
 template.innerHTML=corpusEntryCard(record);
 const next=template.content.querySelector('.editable-example');
 if(!replaceSavedExample(card,next,preserveMedia))return false;
 items[items.indexOf(source)]=record;
 const annBtn=card.querySelector('[data-annotation-edit]');
 if(annBtn&&source.kind==='corpus'){
  const annLabel=(globalThis.CorporiumI18n?.f("fa9ea12719508f",()=>[record.annotation_review_count?(globalThis.CorporiumI18n?.f("43f7dbc85d0991",()=>[])??'（待核对）'):''])??'附加标注'+(record.annotation_review_count?'（待核对）':''));
  annBtn.dataset.studioLabel=annLabel;annBtn.setAttribute('aria-label',annLabel);
  annBtn.classList.toggle('has-review-dot',!!record.annotation_review_count);
 }
 if(replaceWarnings&&source.kind==='corpus'){
  const article=card.closest('.entry'),previous=article.querySelector(':scope>details.warning');
  const warning=template.content.querySelector('.entry>details.warning');
  if(warning){warning.open=!!previous?.open;if(previous)previous.replaceWith(warning);else article.append(warning);}
  else previous?.remove();
 }
 return true;
}
function captureCorpusLinkUpdate(){
 const q=corpusPageQuery(),key=q.toString();
 if(workspace!=='corpus'||!window.CorporiumViews?.current('corpus')||key!==corpusDisplayedQuery||
    q.get('q')||q.get('warnings')==='true'||q.get('field')==='reduplication'||q.get('code_mode')||q.get('code_id')||
    items.some(row=>row.kind!=='corpus'))return null;
 const view=items,sequence=request,base=window.corporiumWorkspaceRevision,language=activeLanguage,brief=briefMode;
 const current=()=>workspace==='corpus'&&view===items&&sequence===request&&language===activeLanguage&&
  brief===briefMode&&key===corpusPageQuery().toString();
 return {base,ids:view.map(row=>row.id),async apply(update){
  if(!update||update.base!==base||!current())return false;
  if(!await window.corporiumRefreshSavedHistory(update,update.history)||!current())return false;
  const sources=new Map(items.map(row=>[row.id,row]));
  for(const record of update.records){
   const source=sources.get(record.id);
   if(!source||changedExampleCodeSummary(source,record)||!patchCorpusCard(source,record,true,true))return false;
  }
  window.corporiumMarkSavedView('corpus');
  return true;
 }};
}
function captureCorpusCreateUpdate(draft){
 if(!draft.isNew||draft.kind!=='corpus'||!draft.text_id||workspace!=='corpus'||selected!==draft.text_id||
    !window.CorporiumViews?.current('corpus'))return null;
 const q=corpusPageQuery(),key=q.toString();
 if(key!==corpusDisplayedQuery||q.get('q')||q.get('warnings')==='true'||q.get('field')==='reduplication'||
    q.get('code_mode')||q.get('code_id')||q.get('sentence_language'))return null;
 const base=window.corporiumWorkspaceRevision;
 if(!base)return null;
 const sequence=request,view=items,language=activeLanguage,brief=briefMode,textId=draft.text_id,displayedPage=page,size=pageSize(),priorTotal=total;
 const current=()=>workspace==='corpus'&&sequence===request&&view===items&&activeLanguage===language&&
   brief===briefMode&&selected===textId&&page===displayedPage&&pageSize()===size&&corpusPageQuery().toString()===key;
 return {base,async apply(update){
  if(!current()||!update?.create||update.kind!=='corpus'||update.text_id!==textId||update.base!==base||!update.record)return false;
  const targetPage=Math.max(1,Math.ceil(update.text_count/size));
  const appendHere=targetPage===displayedPage&&update.text_count===priorTotal+1&&items.length<size;
  const overflowNext=targetPage===displayedPage+1&&update.text_count===priorTotal+1&&items.length===size;
  if(!appendHere&&!overflowNext)return false;
  if(!await window.corporiumRefreshSavedHistory(update,update.history)||!current())return false;
  const lang=languageList.find(l=>l.id===draft.owner_language);
  if(lang&&typeof lang.entry_count==='number')lang.entry_count++;
  updateTextCountBadge(textId,update.text_count);
  draft.host?.remove();
  window.corporiumMarkSavedView('corpus');
  if(priorTotal===0)await window.corporiumPrepareSentences?.([{kind:'corpus',id:update.id,language_id:update.record.language_id||update.record.text_language_id}]);
  else window.CorporiumSentenceSupport?.seedEmpty?.('corpus',update.id);
  if(!current())return false;
  total=update.text_count;
  if(appendHere){
   const results=$('results');
   if(items.length===0)results.replaceChildren();
   items.push(update.record);
   const staged=results.cloneNode(false);let branch=staged;
   for(let parent=results.parentElement;parent;parent=parent.parentElement){const shell=parent.cloneNode(false);shell.append(branch);branch=shell;if(parent===document.body)break;}
   staged.innerHTML=corpusEntryCard(update.record);
   const article=staged.firstElementChild;
   if(!article)return false;
   window.CorporiumSentencePages?.prepare(staged);
   results.append(article);
   wireCorpusCardActions(article);
   results.dispatchEvent(new CustomEvent('corporium-sentence-page',{bubbles:true}));
   renderCorpusCount(0);renderCorpusPagination();
   corpusDisplayedQuery=corpusPageQuery().toString();
   return true;
  }
  page=targetPage;
  items=[update.record];
  renderCorpusCount(0);
  const nextQuery=corpusPageQuery().toString();
  const pageData={items,total,page,pages:targetPage};
  if(await renderSentencePage($('results'),pageData,()=>corpusEntryCard(update.record),'',()=>workspace==='corpus'&&sequence===request&&activeLanguage===language&&selected===textId)===false)return false;
  corpusDisplayedQuery=nextQuery;
  renderCorpusPagination();
  wireCorpusCardActions($('results'));
  return true;
 }};
}
function captureCorpusTextUpdate(draft,{replacement=false}={}){
 if(draft.isNew||draft.host||draft.onSaved||!window.CorporiumViews?.current('corpus'))return null;
 const source=items.find(row=>row.id===draft.id&&row.kind===draft.kind);
 if(!replacement&&(!source||source.revision!==draft.revision))return null;
 const base=window.corporiumWorkspaceRevision,sequence=request,view=items,language=activeLanguage,brief=briefMode;
 const current=()=>workspace==='corpus'&&sequence===request&&view===items&&activeLanguage===language&&brief===briefMode;
 return {base,async apply(update){
  if(!current()||update.kind!==draft.kind||update.id!==draft.id||update.base!==base||
     (source&&update.before_revision!==source.revision))return false;
  const q=corpusPageQuery();
  const filtered=q.toString()!==corpusDisplayedQuery||q.get('q')||q.get('warnings')==='true'||q.get('field')==='reduplication';
  // A local edit outside the page can keep the rows when their membership
  // and the aggregate code summary are still current.
  if(!source&&(filtered||(update.record&&!update.code_unchanged)))return false;
  if(!await window.corporiumRefreshSavedHistory(update)||!current())return false;
  if(!source){window.corporiumMarkSavedView('corpus');return true;}
  const translated=Object.hasOwn(update.values,'translation');
  const warningsMayChange=translated&&(!source.translation.trim()!==!update.values.translation.trim()||source.translation.includes('#')||update.values.translation.includes('#'));
  if(filtered||warningsMayChange||changedExampleCodeSummary(source,update.record)){
   await search();return true;
  }
  const record=!update.record?{...source,...update.values,revision:update.revision}:source.kind==='corpus'?update.record:
    {...update.record,id:source.id,kind:source.kind,position:source.position,title:source.title,text_id:source.text_id,
     text_language_id:source.text_language_id,text_notes:source.text_notes,hits:source.hits,revision:update.revision};
  if(!patchCorpusCard(source,record,!!update.record))return false;
  window.corporiumMarkSavedView('corpus');
  return true;
 }};
}
function captureDictionaryExampleUpdate(draft,card){
 if(draft.isNew||draft.host||draft.onSaved)return null;
 const section=card.closest('#corpus-examples-section,#standalone-examples');
 if(!section?.refreshCurrentExamples)return null;
 const view=captureLexemeView(displayedLexeme);
 if(!view)return null;
 const current=()=>view.current()&&section.isConnected&&card.isConnected;
 return {base:view.base,async apply(update){
  if(!current()||update.kind!==draft.kind||update.id!==draft.id||update.base!==view.base||update.before_revision!==draft.revision)return false;
  if(!await window.corporiumRefreshSavedHistory(update)||!current())return false;
  const expectedRequest=dictionaryRequest+1;
  await Promise.all([section.refreshCurrentExamples({kind:draft.kind,id:draft.id,redraw:!!update.record}),
                     view.requery&&refreshDictionaryListOnly(false)]);
  if(view.sameDetail()&&(!view.requery||dictionaryRequest===expectedRequest&&$('dictionary-list').dataset.pageKey===dictionaryListKey())&&
     window.corporiumWorkspaceRevision===update.current)window.corporiumMarkSavedView('dictionary');
  return true;
 }};
}
function finishInlineDraft(key){
 inlineOpening.delete(key);inlineDrafts.delete(key);
 // Hidden pages retain DOM as well as data. Retire every old editor before an
 // asynchronous history/read request gives navigation a chance to reveal it.
 for(const card of document.querySelectorAll('.editable-example'))if(card.dataset.exampleKey===key)clearInlineEditView(card);
 window.corporiumInvalidateViews?.();
}
// Cached panels can contain an older rendering of the same shared draft.
window.corporiumSyncInlineDrafts=()=>{let stale=false;for(const card of document.querySelectorAll('.editable-example'))if(!inlineDrafts.has(card.dataset.exampleKey)&&card.querySelector('[data-inline-save]')&&card.getClientRects().length)stale=clearInlineEditView(card)||stale;if(stale)window.corporiumInvalidateViews?.();for(const key of inlineDrafts.keys())repaintInline(key,null,true);};
async function refreshExampleViews(options={}){
 if(options.invalidate!==false)window.corporiumInvalidateViews?.();
 if(workspace==='corpus'){if(options.texts!==false)await loadTexts();await search();}
 if(workspace==='grammar')await loadGrammar();
 if(workspace==='library')await loadLibrary();
 if(workspace==='dictionary')await loadDictionary();
 if(['survey','timeline','analysis'].includes(workspace))await window.corporiumRefreshVisibleWorkspace?.();
}
document.addEventListener('input',e=>{
 const card=e.target.closest('.editable-example');if(!card)return;const d=inlineDrafts.get(card.dataset.exampleKey);if(!d)return;const t=e.target;if(t.matches('[data-slot-drag]'))return;d.dirty=true;if(t.classList.contains('inline-piece'))t.size=inlineWidth(t.value,t.closest('.word').classList.contains('compact-symbol'));

 d.workspace=workspace;d.error='';
 if(t.dataset.inlineField)d.body[t.dataset.inlineField]=t.value;
 if(t.matches('.inline-piece')&&inlinePieceInput(card,d,t,e))return;
 if(t.dataset.inlineLayer){let c=d.cells.find(c=>c.unit_id===t.dataset.inlineUnit&&c.layer_id===t.dataset.inlineLayer);if(!c){c={unit_id:t.dataset.inlineUnit,layer_id:t.dataset.inlineLayer,value:''};d.cells.push(c);}c.value=t.value;}
 // Keep other visible references current without replacing the focused input
 // or rebuilding hidden pages on every keystroke.
 repaintInline(card.dataset.exampleKey,card,true);
});
document.addEventListener('click',async e=>{
 const button=e.target.closest('[data-inline-start],[data-inline-save],[data-inline-cancel]');if(!button)return;
 e.preventDefault();const card=button.closest('.editable-example'),key=card.dataset.exampleKey;
 const run=async()=>{try{
  if(button.hasAttribute('data-inline-start')){
   await window.corporiumSentenceInspector?.prepareExampleEdit?.();
   if(await window.corporiumLeaveCodes?.()===false)return;
   if(inlineDrafts.has(key)){repaintInline(key);return;}
   const owner=activeLanguage,origin=workspace,opening={};inlineOpening.set(key,opening);button.disabled=true;
   try{
    const data=await api('annotations?'+new URLSearchParams({kind:card.dataset.exampleKind,id:card.dataset.exampleId}));
    if(inlineOpening.get(key)!==opening||owner!==activeLanguage||workspace!==origin||!card.isConnected)return;
    if(inlineDrafts.has(key)){repaintInline(key);return;}
    const d={...data,workspace,body:structuredClone(data.body),before:structuredClone(data.cells),cells:structuredClone(data.cells),dirty:false,notesOpen:button.dataset.inlineStart==='notes'};
    // A sentence saved without word slots still opens with one blank box; left empty, saving drops it again.
    if(!d.words?.length&&!d.body.words?.length){d.words=[{id:'new:'+crypto.randomUUID(),protected:false}];d.body.words=[{form:'',gloss:''}];}
    inlineDrafts.set(key,d);repaintInline(key);
   }catch(error){if(inlineOpening.get(key)===opening&&owner===activeLanguage&&workspace===origin&&card.isConnected)throw error;}
   finally{if(inlineOpening.get(key)===opening)inlineOpening.delete(key);button.disabled=false;}
   return;
  }
  const d=inlineDrafts.get(key);if(!d||d.saving)return;
  if(button.hasAttribute('data-inline-cancel')){if(d.dirty&&!(d.isNew&&sentenceDraftEmpty(d))&&!await corporiumConfirm((globalThis.CorporiumI18n?.f("ec0a7463fb2ec1",()=>[])??'放弃这条例句尚未保存的修改？')))return;finishInlineDraft(key);d.host?.remove();await d.onCancel?.();await refreshExampleViews({invalidate:false});return;}
  if(d.splitSpaces)inlineSplitSpaces(d);
  // Send cleared existing slots as well: the server removes empty pairs atomically,
  // preserving their old identities and references for undo.
  const viewUpdate=workspace==='corpus'?(d.isNew?captureCorpusCreateUpdate(d):captureCorpusTextUpdate(d)):workspace==='library'?window.corporiumCaptureLibraryTextUpdate?.(d):
   workspace==='dictionary'?captureDictionaryExampleUpdate(d,card):null;
  const restoreEditFocus=viewUpdate&&!d.isNew&&card.contains(document.activeElement);
  d.saving=true;d.error='';repaintInline(key);
  let saved;
  try{saved=await originalApi(d.isNew?'sentence-create':'inline-save',{...(viewUpdate?{_view_revision:viewUpdate.base}:{}),...(d.isNew?{_history_language:activeLanguage}:{}),kind:d.kind,id:d.id,text_id:d.text_id,targets:d.targets,survey_node:d.survey_node,survey_version:d.survey_version,example_group:d.example_group,example_group_token:d.example_group_token,revision:d.revision,before:d.before,layers:d.layers,body:d.body,slot_ids:d.words.map(w=>w.id),delete_confirmed:!!d.deleteConfirmed,cells:d.cells.filter(c=>(c.unit_id==='@sentence'||d.words.some(w=>w.id===c.unit_id))&&d.layers.some(l=>l.id===c.layer_id)),_language:d.owner_language});}
  catch(error){d.error=error.message;d.saving=false;repaintInline(key);return;}
  finishInlineDraft(key);
  try{
   let updated=false;
   if(viewUpdate&&saved._view_update){
    try{updated=await viewUpdate.apply(saved._view_update);}catch{window.corporiumInvalidateViews?.();}
   }
   if(!updated){
    if(saved._history)window.corporiumRenderUndoState?.(saved._history);
    const moved=d.isNew&&d.workspace&&(workspace!==d.workspace||activeLanguage!==d.owner_language);
    const inPlace=moved||await d.onSaved?.(saved,d);d.host?.remove();
    if(!saved._history)await window.corporiumRefreshUndoState();
    if(!inPlace)await refreshExampleViews({invalidate:false});
   }
   if(updated&&restoreEditFocus&&card.isConnected&&document.activeElement===document.body)card.querySelector('[data-inline-start=""]')?.focus({preventScroll:true});
   if(d.isNew&&workspace===d.workspace&&activeLanguage===d.language_id){
    const root=document.querySelector('dialog:modal')||document;
    const node=[...root.querySelectorAll('.editable-example[data-example-id="'+CSS.escape(saved.id)+'"]')].find(el=>el.getClientRects().length);
    if(node)await revealCreatedRecord(node,()=>workspace===d.workspace&&activeLanguage===d.language_id);
   }
   await window.corporiumSentenceInspector?.afterExampleSave?.({kind:d.kind,id:saved.id||d.id});
  }
  catch(error){d.host?.remove();window.corporiumInvalidateViews?.();$('notice').textContent=(globalThis.CorporiumI18n?.f("a5f2790f965cdc",()=>[error.message])??'例句已保存，但界面刷新失败：'+error.message+'。请刷新页面查看已保存内容。');}
 }catch(error){button.disabled=false;const msg=document.createElement('p');msg.className='inline-error';msg.textContent=error.message;card.append(msg);}};
 const preserve=()=>window.corporiumPreserveSentenceDrafts?window.corporiumPreserveSentenceDrafts(run):run();
 if(window.corporiumPreserveExampleLocation&&!inlineDrafts.get(key)?.isNew)await window.corporiumPreserveExampleLocation({kind:card.dataset.exampleKind,id:card.dataset.exampleId,card},preserve);else await preserve();
});
window.addEventListener('beforeunload',e=>{if([...inlineDrafts.values()].some(d=>d.saving||(d.dirty&&!(d.isNew&&sentenceDraftEmpty(d))))){e.preventDefault();e.returnValue='';}});


function inlineStyledFields(d){const m=JSON.parse(languageList.find(l=>l.id===d.language_id)?.metadata||'{}');const ipa=validFont(m.ipa_font)?m.ipa_font:'IPAPANNEW',annotation=validFont(m.annotation_font)?m.annotation_font:'Junicode';return `<div class="language-body" ${d.saving?'inert':''} style="${languageTypography(m)}">${inlineFields(d)}</div>`;}

function inlineSentenceLayers(d,anchor){return d.layers.filter(l=>l.anchor===anchor).map(l=>{const label=l.name+(l.visible?'':(globalThis.CorporiumI18n?.f("a324d7c89aa886",()=>[])??'（隐藏层）'));return `<label class="sentence-layer-editor" data-line-layer="${esc(l.id)}" ${globalThis.CorporiumLineSpacing?.blockAttrs(l)||''} style="${layerStyle(l,'block')}"><textarea rows="1" aria-label="${esc(label)}" title="${esc(label)}" data-inline-layer="${esc(l.id)}" data-inline-unit="@sentence" style="${layerStyle(l,'none')}">${esc(d.cells.find(c=>c.unit_id==='@sentence'&&c.layer_id===l.id)?.value||'')}</textarea></label>`;}).join('');}

function inlineSlotTools(d){const i=d.words.findIndex(w=>w.id===d.selectedSlot);return (globalThis.CorporiumI18n?.f("dea3c16ceda7cc",()=>[d.dragEnabled?'checked':'',d.splitSpaces?'checked':'',i<0?(globalThis.CorporiumI18n?.f("6e0bf08ede7ffe",()=>[])??'请选择词格'):(globalThis.CorporiumI18n?.f("14e68406dd6c09",()=>[i+1])??`已选第 ${i+1} 个词格`),d.isNew||i<0?'disabled':'',i<0?'disabled':'',i<0||i===d.words.length-1?'disabled':'',i<0?'disabled':''])??`<div class="slot-tools ui-controls" role="group" aria-label="本句词格操作"><label class="slot-drag-toggle"><input type="checkbox" data-slot-drag ${d.dragEnabled?'checked':''}><span class="ui-optical-label">拖动排序 <small class="ui-help">（Ctrl 多选 · Shift 连选）</small></span></label><label class="slot-drag-toggle"><input type="checkbox" data-slot-split ${d.splitSpaces?'checked':''}><span class="ui-optical-label">保存时按语素行空格分词（仅本次编辑）</span></label><span class="ui-optical-label" data-slot-selection>${i<0?'请选择词格':`已选第 ${i+1} 个词格`}</span><button type="button" data-slot-transfer ${d.isNew||i<0?'disabled':''}>跨句转移</button><button type="button" data-slot-add>添加词格</button><button type="button" data-slot-action="insert" ${i<0?'disabled':''}>插入词格</button><button type="button" data-slot-action="merge" title="与后一个词格直接拼接词形和标注；附加层用空格连接，保存后可撤销" ${i<0||i===d.words.length-1?'disabled':''}>向后合并词格</button><button type="button" data-slot-action="delete" ${i<0?'disabled':''}>删除词格</button></div>`);}
// Resolve the actual selection by stable IDs, not the last Ctrl/Shift anchor.
function inlineSelectedSlotIds(d){const selected=d.dragEnabled?d.selectedSlots:new Set([d.selectedSlot]);return d.words.filter(w=>selected?.has(w.id)).map(w=>w.id);}
function inlineSelection(card,d){
 const ids=inlineSelectedSlotIds(d),i=d.words.findIndex(w=>w.id===ids[0]);
 for(const el of card.querySelectorAll('[data-inline-slot]')){el.classList.toggle('slot-selected',d.dragEnabled?d.selectedSlots?.has(el.dataset.inlineSlot):el.dataset.inlineSlot===d.selectedSlot);el.draggable=!!d.dragEnabled;for(const input of el.querySelectorAll('input'))input.readOnly=!!d.dragEnabled;}
 const transfer=card.querySelector('[data-slot-transfer]');if(transfer)transfer.disabled=d.isNew||!ids.length;
 const label=card.querySelector('[data-slot-selection]');if(label)label.textContent=ids.length>1?(globalThis.CorporiumI18n?.f("cb18c1555e2435",()=>[ids.length])??`已选 ${ids.length} 个词格`):i<0?(globalThis.CorporiumI18n?.f("ad0e68e9164b01",()=>[])??'请选择词格'):(globalThis.CorporiumI18n?.f("a6def35721262a",()=>[i+1])??`已选第 ${i+1} 个词格`);
 for(const button of card.querySelectorAll('[data-slot-action]'))button.disabled=button.dataset.slotAction==='delete'?!ids.length:ids.length!==1||(button.dataset.slotAction==='merge'&&i===d.words.length-1);
}
for(const event of ['focusin','click'])document.addEventListener(event,e=>{
 // The selected-slot label can wrap a narrow toolbar (especially on a track).
 // Do not move the marker between pointer down and the resulting click.
 if(event==='focusin'&&e.target.matches('.inline-marker'))return;
 const slot=e.target.closest('[data-inline-slot]'),card=slot?.closest('.editable-example'),d=inlineDrafts.get(card?.dataset.exampleKey);
 if(!d||d.saving||d.dragEnabled)return;
 d.selectedSlot=slot.dataset.inlineSlot;inlineSelection(card,d);
});
function inlineSlotEmpty(d,i){const w=d.body.words[i],id=d.words[i]?.id;return !!w&&!w.form.trim()&&!w.gloss.trim()&&!d.words[i].protected&&!w.redup_id&&!w.morph_groups?.length&&!w.infix_confirmation&&!d.cells.some(c=>c.unit_id===id&&c.value.trim());}
function inlineFocus(card,i){const el=card.querySelectorAll('[data-inline-slot]')[i]?.querySelector('.inline-piece.form');el?.focus();}
function inlineInsert(card,d,i){d.words.splice(i,0,{id:'new:'+crypto.randomUUID(),protected:false});d.body.words.splice(i,0,{form:'',gloss:''});d.dirty=true;repaintInline(card.dataset.exampleKey);inlineFocus(card,i);}
function inlineRemove(d,i){const id=d.words[i].id;d.words.splice(i,1);d.body.words.splice(i,1);d.cells=d.cells.filter(c=>c.unit_id!==id);d.dirty=true;}
function inlineMerge(d,i){
 if(i<0||i>=d.words.length-1)return false;
 const left=d.words[i],right=d.words[i+1],word=d.body.words[i],next=d.body.words[i+1];
 word.form+=next.form;word.gloss+=next.gloss;
 for(const c of d.cells.filter(c=>c.unit_id===right.id)){
  const existing=d.cells.find(v=>v.unit_id===left.id&&v.layer_id===c.layer_id);
  if(existing)existing.value=[existing.value,c.value].filter(Boolean).join(' ');
  else d.cells.push({...c,unit_id:left.id});
 }
 left.protected||=right.protected;
 inlineRemove(d,i+1);d.deleteConfirmed=true;d.selectedSlot=left.id;d.selectedSlots=new Set([left.id]);return true;
}
async function inlineDeleteSelected(card,d){
 const key=card.dataset.exampleKey,ids=inlineSelectedSlotIds(d);
 if(!ids.length||d.saving||d.deletingSlots)return false;
 const selected=new Set(ids),confirm=d.words.some((w,i)=>selected.has(w.id)&&!inlineSlotEmpty(d,i));
 d.deletingSlots=true;
 try{
  if(confirm){
   const zh=`删除选中的 ${ids.length} 个词格及其附加标注？相关词典关联和重叠关系将在保存时解除，保存后可撤销。`;
   const message=ids.length===1?(globalThis.CorporiumI18n?.f("6e4c6609d433c7",()=>[])??'删除这个词格及其附加标注？相关词典关联和重叠关系将在保存时解除，保存后可撤销。'):(globalThis.CorporiumI18n?.ui(zh,`Delete the ${ids.length} selected word cells and their extra annotations? Related dictionary links and reduplication relations will be removed when saved. Undo is available after saving.`)??zh);
   if(!await corporiumConfirm(message))return false;
  }
  // A modal can outlive its draft. Never apply it to a replacement or shifted index.
  if(!card.isConnected||inlineDrafts.get(key)!==d||d.saving||ids.some(id=>!d.words.some(w=>w.id===id)))return false;
  for(let i=d.words.length-1;i>=0;i--)if(selected.has(d.words[i].id))inlineRemove(d,i);
  if(confirm)d.deleteConfirmed=true;
  d.selectedSlot=null;d.selectedSlots=new Set();repaintInline(key);return true;
 }finally{d.deletingSlots=false;}
}

document.addEventListener('click',async e=>{
 const button=e.target.closest('[data-slot-add],[data-slot-action]');if(!button)return;
 const card=button.closest('.editable-example'),d=inlineDrafts.get(card?.dataset.exampleKey);if(!d||d.saving)return;e.preventDefault();
 if(button.hasAttribute('data-slot-add')){const last=d.words.length-1;if(last>=0&&inlineSlotEmpty(d,last))inlineFocus(card,last);else inlineInsert(card,d,d.words.length);return;}
 const action=button.dataset.slotAction;if(action==='delete')return inlineDeleteSelected(card,d);
 const ids=inlineSelectedSlotIds(d),i=d.words.findIndex(w=>w.id===ids[0]);if(ids.length!==1||i<0)return;
 if(action==='insert')return inlineInsert(card,d,i+1);
 if(action==='merge'){if(inlineMerge(d,i)){repaintInline(card.dataset.exampleKey);inlineFocus(card,i);}return;}

});
document.addEventListener('keydown',e=>{
 if(e.key!=='Tab'||e.isComposing||e.keyCode===229||!e.target.matches('.inline-piece'))return;
 const card=e.target.closest('.editable-example'),d=inlineDrafts.get(card.dataset.exampleKey);if(!d||d.saving)return;
 const fields=[...card.querySelectorAll('.inline-piece')],i=fields.indexOf(e.target),next=fields[i+(e.shiftKey?-1:1)];
 const slot=e.target.closest('[data-inline-slot]');
 if(!e.shiftKey&&slot?.dataset.inlineSlot===d.words.at(-1)?.id&&!inlineSlotEmpty(d,d.words.length-1)&&e.target===slot.querySelectorAll('.inline-piece.'+e.target.dataset.field)[slot.querySelectorAll('.inline-piece.'+e.target.dataset.field).length-1]){e.preventDefault();inlineInsert(card,d,d.words.length);return;}
 if(next){e.preventDefault();next.focus();return;}
 if(!e.shiftKey&&!inlineSlotEmpty(d,d.words.length-1)){e.preventDefault();inlineInsert(card,d,d.words.length);}
});
// Boundary spans are outside the inputs. Delete the adjoining boundary while
// retaining both pieces, including text just typed into an unrepainted input.
// Rebuild just the two affected rows, never another tier or the sentence draft.
function inlineRenderPieces(card,d,i,field,caret){
 const w=d.body.words[i],box=card.querySelectorAll('.inline-words [data-inline-slot]')[i];
 if(!box)return;
 box.style.setProperty('--inline-columns',inlineWordLayout(w).columns);
 box.classList.toggle('compact-symbol',compactWord(w));
 box.style.setProperty('--symbol-columns',Math.max(inlineWidth(w.form,true),inlineWidth(w.gloss,true)));
 const rows=box.querySelectorAll(':scope > .inline-parts');
 for(const [n,k] of ['form','gloss'].entries())rows[n].innerHTML=inlinePartsHTML(w,i,k);
 const parts=inlineWordParts(w,field);
 let offset=0;
 for(const [j,value] of parts.entries()){
  if(j%2===0&&caret<=offset+value.length){
   const input=box.querySelector(`.inline-piece.${field}[data-part="${j}"]`);
   input?.focus({preventScroll:true});input?.setSelectionRange(caret-offset,caret-offset);
   input?.scrollIntoView({block:'nearest',inline:'nearest',behavior:'instant'});break;
  }
  offset+=value.length;
 }
}
function inlinePairSnapshot(w){return {form:w.form,gloss:w.gloss,blank:inlineExplicitBlank.has(w)};}
function inlineSetPair(w,patch){
 if('gloss' in patch){
  if(!patch.gloss&&(patch.blank??true))inlineExplicitBlank.add(w);else inlineExplicitBlank.delete(w);
 }
 for(const field of ['form','gloss'])if(field in patch)w[field]=patch[field];
}
function inlineApplyPieces(card,d,i,field,patch,caret,record=true){
 const w=d.body.words[i],before=inlinePairSnapshot(w);
 inlineSetPair(w,patch);
 if(record){
  const history=d.boundaryHistory??=[];
  history.push({w,field,caret,before,after:inlinePairSnapshot(w)});
  if(history.length>50)history.shift();
  d.boundaryRedo=[];
 }
 d.dirty=true;d.error='';d.workspace=workspace;
 inlineRenderPieces(card,d,i,field,caret);
 repaintInline(card.dataset.exampleKey,card,true);
}
function inlinePieceInput(card,d,t,event){
 const i=Number(t.dataset.word),field=t.dataset.field,w=d.body.words[i],slot=t.closest('.word');
 const parts=[...t.parentElement.children].map(x=>x.tagName==='INPUT'?x.value:x.textContent);
 // An IME can emit an empty pre-edit even if the user cancels composition.
 // Keep the projected separators virtual until the user enters a value.
 const projected=field==='gloss'&&inlineSuggested(w);
 if(projected&&(event.isComposing||parts.every((value,j)=>j%2||!value)))return;
 const text=parts.join(''),parsed=compactWord({...w,[field]:text})?[text]:glossEditParts(text,field==='gloss');
 const caret=parts.slice(0,Number(t.dataset.part)).join('').length+t.selectionStart;
 if(!event.isComposing&&!d.dragEnabled&&parsed.length!==parts.length){
  inlineApplyPieces(card,d,i,field,{[field]:text},caret);return true;
 }
 if(slot.classList.contains('compact-symbol')){
  slot.classList.toggle('compact-symbol',compactWord({...w,[field]:text}));
  slot.style.setProperty('--symbol-columns',Math.max(inlineWidth(text,true),inlineWidth(w.gloss,true)));
 }
 if(projected){
  for(const marker of t.parentElement.querySelectorAll('.inline-marker.suggested')){
   marker.classList.remove('suggested');
   marker.title=inlineMarkerTitle(false);
   marker.setAttribute('aria-label',marker.title+' '+marker.textContent);
  }
 }
 if(!event.isComposing||text!==w[field])inlineSetPair(w,{[field]:text});
}
document.addEventListener('compositionend',e=>{
 const t=e.target;if(!t.matches('.inline-piece'))return;
 // Wait for the IME's final input event before changing the focused node.
 queueMicrotask(()=>{
  if(!t.isConnected)return;
  const card=t.closest('.editable-example'),d=inlineDrafts.get(card?.dataset.exampleKey);
  if(d&&!d.saving)inlinePieceInput(card,d,t,e);
 });
});
function inlineBoundaryMenu(anchor){
 const card=anchor.closest('.editable-example'),d=inlineDrafts.get(card?.dataset.exampleKey);
 if(!d||d.dragEnabled||d.saving)return;
 const i=Number(anchor.dataset.word),field=anchor.dataset.field,j=Number(anchor.dataset.part),w=d.body.words[i];
 const current=anchor.textContent,op=inlinePairChange(w,field,j,current,false);
 if(!op)return;
 document.querySelector('.inline-boundary-menu')?.remove();
 const menu=document.createElement('div'),msg=inlineBoundaryText;
 menu.className='inline-boundary-menu ui-controls ui-controls--compact';menu.popover='auto';
 menu.setAttribute('role','dialog');menu.setAttribute('aria-label',msg('编辑语素边界','Edit morpheme boundary'));
 menu.innerHTML=`<div class="ui-action-row">${['-','=','+','~'].map(mark=>`<button type="button" data-mark="${mark}" aria-pressed="${mark===current.replace('＝','=')}">${mark}</button>`).join('')}</div>
 ${op.canPair?`<label class="ui-label"><input type="checkbox"> ${msg('同时修改两行','Change both rows')}</label>`:''}
 <button type="button" data-mark="">${msg('删除边界','Remove boundary')}</button>`;
 const root=anchor.closest('dialog[open]')||document.body;
 root.append(menu);
 const close=()=>{menu.remove();};
 menu.addEventListener('toggle',e=>{if(e.newState==='closed')close();});
 const commit=mark=>{
  if(!anchor.isConnected||inlineDrafts.get(card.dataset.exampleKey)!==d||d.saving||d.dragEnabled||w!==d.body.words[i]){close();return;}
  const action=inlinePairChange(w,field,j,mark,!!menu.querySelector('input')?.checked);
  close();
  if(action)inlineApplyPieces(card,d,i,field,action.patch,action.caret);
 };
 menu.addEventListener('click',e=>{
  const button=e.target.closest('[data-mark]');if(button)commit(button.dataset.mark);
 });
 menu.addEventListener('keydown',e=>{
  if(e.isComposing||e.ctrlKey||e.metaKey||e.altKey)return;
  if(e.key==='Tab'){
   const controls=menu.querySelectorAll('button,input');
   if(e.target===controls[e.shiftKey?0:controls.length-1]){
    e.preventDefault();close();(e.shiftKey?anchor.previousElementSibling:anchor.nextElementSibling)?.focus();
   }
   return;
  }
  if(e.key==='Escape'){e.preventDefault();e.stopPropagation();close();anchor.previousElementSibling?.focus();return;}
  const remove=e.key==='Delete'||e.key==='Backspace';
  if(remove||['-','=','＝','+','~'].includes(e.key)){e.preventDefault();e.stopPropagation();commit(remove?'':e.key);}
 });
 menu.showPopover();
 const a=anchor.getBoundingClientRect(),b=menu.getBoundingClientRect(),box=anchor.closest('[data-inline-slot]').getBoundingClientRect();
 menu.style.left=Math.max(6,Math.min(innerWidth-b.width-6,a.left+a.width/2-b.width/2))+'px';
 menu.style.top=Math.max(6,Math.min(innerHeight-b.height-6,box.bottom+b.height+10<=innerHeight?box.bottom+4:box.top-b.height-4))+'px';
 menu.querySelector('[aria-pressed=true]')?.focus({preventScroll:true});
}
document.addEventListener('click',e=>{
 const mark=e.target.closest('.inline-marker');if(mark)inlineBoundaryMenu(mark);
});
document.addEventListener('keydown',e=>{
 if(e.isComposing||e.keyCode===229||e.defaultPrevented)return;
 const t=e.target;if(!t.matches('.inline-piece,.inline-marker'))return;
 const card=t.closest('.editable-example'),d=inlineDrafts.get(card?.dataset.exampleKey);
 if(!d||d.dragEnabled||d.saving)return;
 const i=Number(t.dataset.word),field=t.dataset.field,w=d.body.words[i];
 if((e.ctrlKey||e.metaKey)&&!e.altKey&&['z','y'].includes(e.key.toLowerCase())){
  const redo=e.shiftKey||e.key.toLowerCase()==='y',from=redo?d.boundaryRedo:d.boundaryHistory,entry=from?.at(-1);
  if(entry?.w!==w)return;
  const check=redo?entry.before:entry.after;
  if(check.form!==w.form||check.gloss!==w.gloss)return;
  e.preventDefault();e.stopPropagation();
  (redo?d.boundaryHistory:d.boundaryRedo).push(from.pop());
  const patch=redo?entry.after:entry.before;
  inlineApplyPieces(card,d,i,entry.field,patch,Math.min(entry.caret,patch[entry.field].length),false);return;
 }
 if(e.ctrlKey||e.metaKey||e.altKey)return;
 if(t.matches('.inline-marker')){
  if(['Enter',' ','F2'].includes(e.key)){e.preventDefault();inlineBoundaryMenu(t);}return;
 }
 if(e.key==='F2'){
  const neighbours=[t.previousElementSibling,t.nextElementSibling];
  if(t.selectionStart>0)neighbours.reverse();
  const mark=neighbours.find(el=>el?.matches('.inline-marker'));
  if(mark){e.preventDefault();inlineBoundaryMenu(mark);}return;
 }
 // Remove both sides of an unambiguous infix without touching its content.
 if((e.key==='Backspace'||e.key==='Delete')&&t.selectionStart===t.selectionEnd){
  const at=t.selectionStart-(e.key==='Backspace'?1:0);
  if(['<','>'].includes(t.value[at])){
   const pair=[...t.value.matchAll(/<[^<>\[\]]+>/g)].find(m=>m.index===at||m.index+m[0].length-1===at);
   if(pair&&!t.value.includes('[')&&!(field==='gloss'&&t.value.indexOf('>',pair.index+pair[0].length)>=0)){
    const j=Number(t.dataset.part),parts=inlineWordParts(w,field);
    parts[j]=t.value.slice(0,pair.index)+pair[0].slice(1,-1)+t.value.slice(pair.index+pair[0].length);
    e.preventDefault();
    inlineApplyPieces(card,d,i,field,{[field]:parts.join('')},parts.slice(0,j).join('').length+at-Number(at>pair.index));
    return;
   }
  }
 }
 // Wrap selected material as a pair. Literal > in a gloss is a relation.
 if(e.key==='<'&&t.selectionEnd>t.selectionStart){
  const a=t.selectionStart,b=t.selectionEnd,value=t.value;
  if(/[<>[\]]/.test(value)||t.readOnly)return;
  e.preventDefault();
  const parts=inlineWordParts(w,field),j=Number(t.dataset.part);
  parts[j]=value.slice(0,a)+'<'+value.slice(a,b)+'>'+value.slice(b);
  inlineApplyPieces(card,d,i,field,{[field]:parts.join('')},parts.slice(0,j).join('').length+b+2);
 }
},true);

function inlineBoundaryDeletion(parts,part,back){
 const index=part+(back?-1:1),mark=parts[index];
 if(part%2||index<1||index>=parts.length-1||mark?.length!==1||!'-＝=+~'.includes(mark))return null;
 const left=parts.slice(0,index).join('');
 return {value:left+parts.slice(index+1).join(''),caret:left.length};
}
document.addEventListener('keydown',e=>{
 if(!['Backspace','Delete'].includes(e.key)||e.defaultPrevented||e.isComposing||e.keyCode===229||e.shiftKey||e.altKey||e.ctrlKey||e.metaKey)return;
 const t=e.target;if(!t.matches?.('input.inline-piece'))return;
 const back=e.key==='Backspace';
 if(t.selectionStart!==t.selectionEnd||t.selectionStart!==(back?0:t.value.length))return;
 const card=t.closest('.editable-example'),d=inlineDrafts.get(card?.dataset.exampleKey);
 if(!d||d.saving||d.dragEnabled||t.readOnly)return;
 const fields=[...t.parentElement.children],part=fields.indexOf(t),neighbour=fields[part+(back?-1:1)];
 if(neighbour?.tagName!=='SPAN')return;
 const change=inlineBoundaryDeletion(fields.map(n=>n.tagName==='INPUT'?n.value:n.textContent),part,back);
 if(!change)return;
 e.preventDefault();
 const word=Number(t.dataset.word),field=t.dataset.field;
 inlineApplyPieces(card,d,word,field,{[field]:change.value},change.caret);
});
// Arrow keys: Up/Down switch between the morpheme, gloss and word-tier rows of one box; Left/Right
// at either end of a field step to the neighbouring piece, then the neighbouring box, in the same row.
document.addEventListener('keydown',e=>{
 if(!['ArrowUp','ArrowDown','ArrowLeft','ArrowRight'].includes(e.key)||e.isComposing||e.keyCode===229||e.shiftKey||e.altKey||e.ctrlKey||e.metaKey)return;
 const t=e.target,slot=t.closest?.('.inline-words [data-inline-slot]');if(!slot||!t.matches('input.inline-piece,.extra-layer input[data-inline-layer]'))return;
 const card=slot.closest('.editable-example'),d=inlineDrafts.get(card?.dataset.exampleKey);if(!d||d.saving||d.dragEnabled)return;
 const rows=box=>[[...box.querySelectorAll('input.inline-piece.form')],[...box.querySelectorAll('input.inline-piece.gloss')],...[...box.querySelectorAll('.extra-layer input[data-inline-layer]')].map(input=>[input])].filter(row=>row.length);
 const own=rows(slot),r=own.findIndex(row=>row.includes(t));if(r<0)return;
 let target,at;
 if(e.key==='ArrowUp'||e.key==='ArrowDown'){
  const row=own[r+(e.key==='ArrowUp'?-1:1)];if(!row)return;
  const centre=n=>{const b=n.getBoundingClientRect();return b.left+b.width/2;},x=centre(t);
  target=row.reduce((a,b)=>Math.abs(centre(b)-x)<Math.abs(centre(a)-x)?b:a);at=target.value.length;
 }else{
  const back=e.key==='ArrowLeft';if(t.selectionStart!==t.selectionEnd||t.selectionStart!==(back?0:t.value.length))return;
  target=own[r][own[r].indexOf(t)+(back?-1:1)];
  if(!target){const boxes=[...card.querySelectorAll('.inline-words [data-inline-slot]')],next=boxes[boxes.indexOf(slot)+(back?-1:1)],kind=input=>input.dataset.inlineLayer||input.dataset.field,row=next&&rows(next).find(row=>kind(row[0])===kind(t));target=row?.[back?row.length-1:0];}
  at=back?target?.value.length:0;
 }
 if(!target)return;e.preventDefault();target.focus();target.setSelectionRange(at,at);
});
document.addEventListener('focusout',e=>{
 const card=e.target.closest('.editable-example'),slot=e.target.closest('[data-inline-slot]');if(!card||!slot)return;
 setTimeout(()=>{const d=inlineDrafts.get(card.dataset.exampleKey);if(!d||d.saving||d.dragEnabled)return;
 // Keep one trailing empty slot for continued typing, including an otherwise empty sentence.
 // Only trim surplus new slots after focus leaves; never rebuild the focused editor.
 let last=d.words.length-1;
 while(last>0&&inlineSlotEmpty(d,last)&&inlineSlotEmpty(d,last-1)){
  const id=d.words[last].id,els=[...document.querySelectorAll('[data-inline-slot]')].filter(el=>el.closest('.editable-example')?.dataset.exampleKey===card.dataset.exampleKey&&el.dataset.inlineSlot===id);
  if(!id.startsWith('new:'))break;
  if(els.some(el=>el.contains(document.activeElement))||(card.querySelector('.slot-tools')?.contains(document.activeElement)&&d.selectedSlot===id)||document.querySelector('dialog[open]'))break;
  inlineRemove(d,last);for(const el of els)el.remove();last--;if(d.selectedSlot===id)d.selectedSlot=d.words[last].id;d.selectedSlots?.delete(id);inlineSelection(card,d);
 }
 },0);
});

function inlineSplitSpaces(d){
 const plans=[];
 for(let i=0;i<d.words.length;i++){
  const w=d.body.words[i],parts=w.form.trim().split(/\s+/u);if(parts.length<2)continue;
  if(d.words[i].protected||w.redup_id||w.morph_groups?.length||w.infix_confirmation||d.cells.some(c=>c.unit_id===d.words[i].id&&c.value.trim()))throw Error((globalThis.CorporiumI18n?.f("d39f265727bd31",()=>[i+1])??'第 '+(i+1)+' 个词格含关联、分析或附加标注，请先处理这些内容再按空格拆分。'));
  const gloss=w.gloss.trim()?w.gloss.trim().split(/\s+/u):[];
  if(gloss.length>1&&gloss.length!==parts.length)throw Error((globalThis.CorporiumI18n?.f("d765818eaf89ae",()=>[i+1])??'第 '+(i+1)+' 个词格的语素与标注分词数量不一致，请调整标注中的空格后再保存。'));
  plans.push({i,words:parts.map((form,n)=>({form,gloss:gloss[n]||''}))});
 }
 for(const p of plans.reverse()){d.body.words.splice(p.i,1,...p.words);d.words.splice(p.i+1,0,...p.words.slice(1).map(()=>({id:'new:'+crypto.randomUUID(),protected:false})));d.dirty=true;}
}
document.addEventListener('change',e=>{if(!e.target.matches('[data-slot-split]'))return;const card=e.target.closest('.editable-example'),d=inlineDrafts.get(card.dataset.exampleKey);if(d)d.splitSpaces=e.target.checked;});

function inlineWordLayer(l,d,i,values){
 if(l.source==='dictionary'){const value=d.dictionary_layers?.[d.words[i].id]?.find(v=>v.id===l.id)||{...l,derived:true,segments:[],unit_id:d.words[i].id};return globalThis.CorporiumDictionaryLayers?.render(value)||'';}
 const hidden=l.visible?'':(globalThis.CorporiumI18n?.ui('（隐藏层）',' (hidden tier)')??'（隐藏层）');
 const label=(globalThis.CorporiumI18n?.ui('词','Word')??'词')+' '+(i+1)+' · '+l.name+hidden;
 return `<label class="extra-layer" data-line-layer="${esc(l.id)}" style="${layerStyle(l)}"><input data-inline-layer="${esc(l.id)}" data-inline-unit="${esc(d.words[i].id)}" aria-label="${esc(label)}" title="${esc(label)}" value="${esc(values.get(d.words[i].id+'|'+l.id)||'')}"></label>`;
}
