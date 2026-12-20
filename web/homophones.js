/* A peer analysis type, with no language-family assumptions. */
(()=>{
 const root=$('analysis-workspace'),layout=root.querySelector('.analysis-layout');
 const nav=document.createElement('nav');nav.className='homophone-types';nav.setAttribute('aria-label',(globalThis.CorporiumI18n?.f("23d239e6300dd6",()=>[])??'分析类型'));
 nav.innerHTML=(globalThis.CorporiumI18n?.f("a382cbf0efce9d",()=>[])??'<button data-analysis-type="query" aria-pressed="true">检索与分布</button><button data-analysis-type="counts" aria-pressed="false">词次、词形与语素统计</button><button data-analysis-type="homophones" aria-pressed="false">同音语素表</button>');layout.before(nav);
 const panel=document.createElement('section');panel.id='homophone-panel';panel.hidden=true;layout.after(panel);
 panel.innerHTML=(globalThis.CorporiumI18n?.f("20d8da72fd74d9",()=>[])??'<form id="homophone-form"><div class="homophone-options"><label>展示书写类型<select id="homophone-writing"><option value="">全部书写类型</option></select></label><label>检索<input id="homophone-query" placeholder="读音、书写、释义或来源词条"></label><label><input type="checkbox" id="homophone-fallback">未填读音时临时使用语素形式</label><label><input type="checkbox" id="homophone-multiple">仅显示含多个语素的读音</label><button class="primary" id="homophone-run">生成同音语素表</button></div><p class="analysis-help">完整读音可按自定义音系归类；声韵调表只显示已确认项。同一语素在同一读音下只列一次；未整理组分分别保留。临时使用形式不会改写读音字段。</p></form><p id="homophone-status" role="status"></p><p id="homophone-error" role="alert"></p><nav id="homophone-pages"></nav><div id="homophone-results"></div><details id="homophone-review"><summary>待整理内容</summary><nav id="homophone-review-pages"></nav><div id="homophone-review-results"></div></details><nav id="homophone-bottom-pages" hidden></nav>');
 const phonologyUI=createHomophonePhonology(panel,()=>run());
 window.CorporiumHomophonePhonology=phonologyUI;
 const ui=(zh,en)=>globalThis.CorporiumI18n?.ui(zh,en)??zh;
 const filterBar=document.createElement('div'),filterToggle=document.createElement('button'),filterSummary=document.createElement('span');
 filterBar.className='homophone-filter-bar ui-controls ui-controls--compact';filterBar.hidden=true;
 filterToggle.type='button';filterToggle.id='homophone-filter-toggle';filterToggle.setAttribute('aria-controls','homophone-form');
 filterSummary.className='ui-help';filterBar.append(filterToggle,filterSummary);$('homophone-form').before(filterBar);
 const results=$('homophone-results');
 results.tabIndex=-1;results.setAttribute('role','region');results.setAttribute('aria-label',ui('同音语素表结果','Homophone results'));
 function filtersExpanded(value){
  panel.dataset.editFilters=String(value);filterToggle.setAttribute('aria-expanded',String(value));
  filterToggle.textContent=value?ui('收起条件','Hide filters'):ui('调整条件','Adjust filters');
 }
 filterToggle.onclick=()=>filtersExpanded(panel.dataset.editFilters!=='true');
 function presentResults(filters,reveal){
  if(!reveal&&!panel.dataset.hasResults)return;
  filterBar.hidden=false;panel.dataset.hasResults='true';
  const conditions=[$('hp-view').selectedOptions[0]?.textContent,$('homophone-writing').selectedOptions[0]?.textContent,filters.q];
  for(const [on,id] of [[filters.fallback,'homophone-fallback'],[filters.only_multiple,'homophone-multiple'],[filters.empty,'hp-empty']]){
   if(on)conditions.push($(id).closest('label').textContent.trim());
  }
  filterSummary.textContent=conditions.filter(Boolean).join(' · ');filterSummary.title=filterSummary.textContent;
  if(!reveal||mode!=='homophones'||workspace!=='analysis')return;
  filtersExpanded(false);
  if(!filterBar.getClientRects().length)return;
  const pending=$('hp-pending');
  const first=results.querySelector('.homophone-group,.hp-final')||(!pending.hidden&&pending.open&&pending.querySelector('.hp-pending-row'))||results;
  const reading=results.contains(first)?results:first;reading.tabIndex=-1;reading.focus({preventScroll:true});
  const top=first.getBoundingClientRect().top,edge=$('workspace-toolbar').getBoundingClientRect().bottom;
  if(top<edge||top>innerHeight-$('app-status').offsetHeight-filterToggle.offsetHeight){
   window.scrollBy({top:top-edge,behavior:'instant'});
  }
 }
 filtersExpanded(false);
 let mode='query',page=1,reviewPage=1,sequence=0,owner=null,generated=false,filterSignature=null,pageSize=null,pageSizeView=null;
 window.corporiumHomophonesSelected=()=>mode==='homophones';window.corporiumHomophonesReady=()=>generated;window.corporiumReloadHomophones=run;
 function choose(next){mode=next;if(mode!=='homophones')phonologyUI.close();panel.hidden=mode!=='homophones';layout.hidden=mode==='homophones';for(const b of nav.children)b.setAttribute('aria-pressed',String(b.dataset.analysisType===mode));if(mode!=='homophones'){$('analysis-counts-panel').hidden=mode!=='counts';$('analysis-counts-panel').open=mode==='counts';$('analysis-query-form').hidden=mode==='counts';}else if(owner!==activeLanguage)void catalog();}
 nav.onclick=safe(async e=>{const b=e.target.closest('[data-analysis-type]');if(!b)return;const next=b.dataset.analysisType;if(next!=='homophones'&&!window.CorporiumViews?.current('analysis'))await window.corporiumReloadAnalysis?.();const refresh=next==='homophones'&&owner===activeLanguage&&generated&&!window.CorporiumViews?.current('homophones');choose(next);if(refresh)await run();});
 async function catalog(){generated=false;filterSignature=null;window.CorporiumViews?.invalidate('homophones');const lid=activeLanguage;owner=lid;sequence++;phonologyUI.reset();page=reviewPage=1;$('homophone-results').replaceChildren();$('homophone-review-results').replaceChildren();$('homophone-pages').replaceChildren();$('homophone-bottom-pages').replaceChildren();$('homophone-bottom-pages').hidden=true;$('homophone-review-pages').replaceChildren();$('homophone-review').querySelector('summary').textContent=(globalThis.CorporiumI18n?.f("9c357d60b2702f",()=>[])??'待整理内容');$('homophone-query').value='';$('homophone-fallback').checked=false;$('homophone-multiple').checked=false;$('homophone-error').textContent='';$('homophone-status').textContent=lid==='all'?(globalThis.CorporiumI18n?.f("f1c8144f622b0f",()=>[])??'请先选择一种语言。'):(globalThis.CorporiumI18n?.f("32af61f98ccfa6",()=>[])??'选择条件后生成同音语素表。');$('homophone-run').disabled=lid==='all';$('homophone-writing').innerHTML=(globalThis.CorporiumI18n?.f("f535798d5a43c8",()=>[])??'<option value="">全部书写类型</option>');
  delete panel.dataset.hasResults;filterBar.hidden=true;filtersExpanded(false);
  if(lid==='all')return;try{const types=await fetchWritingTypes(lid);if(activeLanguage!==lid)return;$('homophone-writing').innerHTML=(globalThis.CorporiumI18n?.f("aaa5e80c1cf765",()=>[types.map(t=>`<option value="${esc(t.id)}">${esc(t.name)}</option>`).join('')])??'<option value="">全部书写类型</option>'+types.map(t=>`<option value="${esc(t.id)}">${esc(t.name)}</option>`).join(''));}catch(e){$('homophone-error').textContent=e.message;}
 }
 function entry(row,types,isReview=false){
  const selectedWriting=$('homophone-writing').value,written=row.writings.filter(w=>w.text.trim());
  // A display choice must not hide a record already counted in the review queue.
  if(selectedWriting&&!written.length&&!isReview)return '';
  const writings=written.map(w=>{const t=types.find(t=>t.id===w.type_id);return `<span class="homophone-writing" ${writingDisplayAttrs(t)}>${esc(w.text)}<small>${esc(t?.name||(globalThis.CorporiumI18n?.f("79dac529e0030d",()=>[])??'旧书写类型'))}</small></span>`;}).join('');
  const typeName=types.find(t=>t.id===selectedWriting)?.name;
  const empty=selectedWriting?(globalThis.CorporiumI18n?.f("54fd217fc0aee7",()=>[typeName?'（'+esc(typeName)+'）':''])??`<span class="muted">未填写所选书写${typeName?'（'+esc(typeName)+'）':''}</span>`):'<span class="form">'+esc(row.form)+'</span>';
  return `<article class="homophone-entry"><div>${writings||empty}${!selectedWriting&&!writings&&row.number?'<sub>'+row.number+'</sub>':''} <span class="gloss">${richGloss(row.gloss,activeLanguage)}</span></div>${isReview&&!selectedWriting&&row.readings?.length?'<p class="ipa">'+esc(row.readings.join(' / '))+'</p>':''}<small>${esc(row.origin)}${row.reason?' · '+esc(row.reason):''}${row.provisional?(globalThis.CorporiumI18n?.f("ed8a220bf1f348",()=>[])??' · 临时使用形式'):''}</small><div class="homophone-links">${!row.identity.startsWith('component:')?(globalThis.CorporiumI18n?.f("1ec11674b03abf",()=>[esc(row.identity)])??`<button type="button" data-homophone-morpheme="${esc(row.identity)}">查看语素</button>`):''}${row.sources.map(s=>`<button type="button" data-homophone-lexeme="${esc(s.lexeme_id)}">${rich(s.headword)}${s.analysis_title?' · '+esc(s.analysis_title):''}${s.form?'  ·  '+rich(s.form):''}</button>`).join('')}</div></article>`;
 }
 function readPageSize(view='phonology'){try{const saved=localStorage.getItem(projectStorageKey(view==='phonology'?'corporium-homophone-final-page-size':'corporium-homophone-reading-page-size'));if(['10','20','50','all'].includes(saved))return saved;}catch{}return '10';}
 async function run(reveal=false){return window.CorporiumViews?window.CorporiumViews.run('homophones',()=>runTable(reveal)):runTable(reveal);}
 let materialPage=null;
 function shownGroups(data){
  return [...(data.pending||[]),...(data.blocks||[]).flatMap(b=>b.rows.flatMap(row=>row.cells.flatMap(c=>c.groups)))];
 }
 async function runTable(reveal=false){
  const view=phonologyUI.query().view;if(pageSizeView!==view){pageSize=readPageSize(view);pageSizeView=view;}
  pageSize??=readPageSize(view);
  let filters={...phonologyUI.query(),view_only:'1',page_size:pageSize,writing:$('homophone-writing').value,q:$('homophone-query').value,fallback:$('homophone-fallback').checked,only_multiple:$('homophone-multiple').checked};
  const signature=JSON.stringify([activeLanguage,filters.view,filters.empty,filters.writing,filters.q,filters.fallback,filters.only_multiple,pageSize]);
  if(signature!==filterSignature){page=reviewPage=1;phonologyUI.firstPage();filters={...filters,...phonologyUI.query()};}
  const seq=++sequence,lid=activeLanguage;$('homophone-error').textContent='';$('homophone-status').textContent=(globalThis.CorporiumI18n?.f("aa111940b98c6a",()=>[])??'正在生成…');$('homophone-run').disabled=true;
  try{
   const previous=materialPage?.scope===signature?materialPage:null;
   const params=new URLSearchParams({...filters,page,review_page:reviewPage});
   if(previous&&view==='phonology'){
    const keys=JSON.stringify([...previous.items.keys()].slice(0,128));
    if(keys.length<=4096){params.set('known',keys);params.set('material_version',previous.version);}
   }
   let data=await api('homophones?'+params);if(seq!==sequence||lid!==activeLanguage)return;
   if(shownGroups(data).some(g=>g.reuse_items&&(previous?.version!==data.material_version||!previous.items.has(g.reading)))){
    params.delete('known');params.delete('material_version');data=await api('homophones?'+params);
    if(seq!==sequence||lid!==activeLanguage)return;
   }
   materialPage=null;
   if(data.material_version){
    const values=new Map();
    for(const g of shownGroups(data)){
     if(g.reuse_items&&data.material_version===previous?.version&&previous.items.has(g.reading))g.items=previous.items.get(g.reading);
     values.set(g.reading,g.items);
    }
    materialPage={scope:signature,version:data.material_version,items:values};
   }
   const chosenWriting=$('homophone-writing').value;$('homophone-writing').innerHTML=(globalThis.CorporiumI18n?.f("7d67ceb5493f3e",()=>[data.writing_types.map(t=>`<option value="${esc(t.id)}">${esc(t.name)}</option>`).join('')])??'<option value="">全部书写类型</option>'+data.writing_types.map(t=>`<option value="${esc(t.id)}">${esc(t.name)}</option>`).join(''));$('homophone-writing').value=chosenWriting;
   panel.setAttribute('style',languageTypographyCSS(JSON.parse(languageList.find(l=>l.id===lid)?.metadata||'{}')));generated=true;page=data.page;reviewPage=data.review_page;$('homophone-status').textContent=(globalThis.CorporiumI18n?.f("468b080e4cbd85",()=>[data.total,data.review_total])??`${data.total} 个读音组 · ${data.review_total} 项待整理内容`);
   if(!phonologyUI.render(data))$('homophone-results').innerHTML=data.groups.map(g=>(globalThis.CorporiumI18n?.f("0562c85176033b",()=>[esc(g.reading),g.items.length,g.items.map(r=>entry(r,data.writing_types)).join('')])??`<section class="homophone-group"><h3 class="ipa">${esc(g.reading)} <small>${g.items.length} 个语素组分</small></h3><div>${g.items.map(r=>entry(r,data.writing_types)).join('')}</div></section>`)).join('')||(globalThis.CorporiumI18n?.f("dc672a44bc5f10",()=>[])??'<p>没有符合条件的读音。可填写语素或组分的读音，或启用临时使用形式。</p>');
   $('homophone-review').querySelector('summary').textContent=(globalThis.CorporiumI18n?.f("cfb8955213a9ee",()=>[data.review_total])??'待整理内容 · '+data.review_total);$('homophone-review-results').innerHTML=data.review.map(r=>entry(r,data.writing_types,true)).join('')||(globalThis.CorporiumI18n?.f("391a31a9a83e10",()=>[])??'<p>没有待整理内容。</p>');
   const onPage=async p=>{page=p;await run();};
   for(const id of ['homophone-pages','homophone-bottom-pages']){
    const nav=$(id),structured=filters.view==='phonology';topPagination(nav,page,data.pages,onPage);nav.setAttribute('aria-label',structured?(globalThis.CorporiumI18n?.f("0e3618dca60d79",()=>[])??'韵母分组分页'):(globalThis.CorporiumI18n?.f("7ceb7d7ecdbc08",()=>[])??'读音分组分页'));nav.hidden=false;
    {
     if(data.pages<=1)for(const child of [...nav.children])child.hidden=true;
     const label=document.createElement('label'),select=document.createElement('select');label.className='hp-page-size';select.id=id+'-size';select.setAttribute('aria-label',structured?(globalThis.CorporiumI18n?.f("c6818388abbc3e",()=>[])??'每页韵母分组数'):(globalThis.CorporiumI18n?.f("f8f031ff422cb9",()=>[])??'每页读音分组数'));select.innerHTML=(globalThis.CorporiumI18n?.f("cfd7ca16b4367d",()=>[])??'<option value="10">10</option><option value="20">20</option><option value="50">50</option><option value="all">全部</option>');select.value=pageSize;
     select.onchange=()=>{const next=select.value;if(!['10','20','50','all'].includes(next)||next===pageSize)return;pageSize=next;try{localStorage.setItem(projectStorageKey(structured?'corporium-homophone-final-page-size':'corporium-homophone-reading-page-size'),next);}catch{}for(const peer of ['homophone-pages-size','homophone-bottom-pages-size'])if($(peer))$(peer).value=next;void run();};
     label.append((globalThis.CorporiumI18n?.f("b4f512a5805c29",()=>[])??'每页 '),select,structured?(globalThis.CorporiumI18n?.f("044e82a7dea71e",()=>[])??' 韵母分组'):(globalThis.CorporiumI18n?.f("f6a06a429b643f",()=>[])??' 读音分组'));nav.prepend(label);
    }
   }
   filterSignature=signature;topPagination($('homophone-review-pages'),reviewPage,data.review_pages,async p=>{reviewPage=p;await run();});
   presentResults(filters,reveal);
  }catch(e){if(seq===sequence){$('homophone-status').textContent=(globalThis.CorporiumI18n?.f("87c966354f3ca1",()=>[])??'未能生成同音语素表');$('homophone-error').textContent=e.message;}return false;}finally{if(seq===sequence)$('homophone-run').disabled=activeLanguage==='all';}
 }
 $('homophone-form').onsubmit=e=>{e.preventDefault();void run(true);};
 panel.onclick=safe(async e=>{const m=e.target.closest('[data-homophone-morpheme]'),x=e.target.closest('[data-homophone-lexeme]');if(m)await openMorphemeRecord(m.dataset.homophoneMorpheme);if(x){await openDictionaryLexeme(x.dataset.homophoneLexeme);const block=$('dictionary-detail').querySelector('.dictionary-morphology-block');if(block)block.open=true;}});
 const oldSwitch=switchLanguage;switchLanguage=async function(...args){await oldSwitch(...args);if(workspace==='analysis'&&mode==='homophones'&&owner!==activeLanguage)await catalog();};
 const oldWorkspace=setWorkspace;setWorkspace=async function(name){await oldWorkspace(name);if(name!=='analysis')phonologyUI.close();if(name==='analysis'){choose(mode);if(mode==='homophones'&&owner===activeLanguage&&!window.CorporiumViews?.current('homophones'))await run();}};
 // Opening a saved corpus analysis reveals its original controls, never an unrelated table.
 $('analysis-records').addEventListener('click',e=>{if(mode==='homophones'&&e.target.closest('[data-recent],[data-saved],[data-group]'))choose('query');},true);
 $('analysis-counts-panel').addEventListener('toggle',()=>{if(mode==='homophones')return;const next=$('analysis-counts-panel').open?'counts':'query';if(next!==mode)choose(next);});
 globalThis.CorporiumI18n?.registerView('analysis:mode',{capture:()=>({mode}),async restore(saved){choose(saved.mode);if(saved.mode==='homophones')await run();}});
 choose('query');
})();
