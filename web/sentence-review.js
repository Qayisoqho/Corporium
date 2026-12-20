/* Shared dense sentence/word GUI for annotation and dictionary-link review.
   Callers own their choices; research forms/glosses keep language typography. */
window.CorporiumSentenceReview={
 sentence({attributes='',style='',title='',position,actions='',ipa='',words='',translation=''}){
  return `<article class="completion-sentence" ${attributes} style="${esc(style)}"><div class="completion-sentence-head"><strong class="ui-label">${esc(title)}${position?' / '+esc(position):''}</strong><div class="ui-controls">${actions}</div></div>${ipa?`<div class="completion-context ipa">${rich(ipa)}</div>`:''}<div class="completion-word-picker">${words}</div>${translation?`<div class="completion-context translation">${rich(translation)}</div>`:''}</article>`;
 },
 word({word,form,parts,attributes='',headAttributes='',selected=false,problem=false,reason='',tail=''}){
  const label=globalThis.CorporiumI18n?.ui('需核对','Needs review')??'需核对';
  return `<div class="completion-word code-picker-word ${problem?'completion-needs-review':''}" ${attributes}><button type="button" class="completion-word-head code-pick-whole" ${headAttributes} aria-pressed="${selected}" title="${esc(reason)}"><span class="ui-help">${word+1}.</span><span class="code-picker-form">${rich(form)}</span>${problem?`<span class="completion-review-mark" aria-label="${esc(label)}">!</span>`:''}</button><div class="completion-parts code-picker-parts">${parts}</div>${tail}</div>`;
 }
};
