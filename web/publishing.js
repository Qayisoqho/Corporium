/* The existing copy/export entry points share local publishing preferences. */
(()=>{
 'use strict';
 const fmt=window.CorporiumPublishingFormat,key='corporium-publishing-v1',ui=(a,b)=>globalThis.CorporiumI18n?.ui(a,b)??a;
 const names={word:()=>ui('Word · 可编辑','Word · editable'),png:()=>ui('PowerPoint · PNG 图片','PowerPoint · PNG image'),typst:()=>ui('Typst · 排版源码','Typst · source'),latex:()=>ui('LaTeX · 排版源码','LaTeX · source')};
 let prefs={type:'word',common:{},targets:{}},menu=null,menuButton=null,optionsDialog=null;
 try{const saved=JSON.parse(localStorage.getItem(key)||'null');if(saved&&Object.hasOwn(names,saved.type)&&saved.common&&typeof saved.common==='object'&&!Array.isArray(saved.common)&&saved.targets&&typeof saved.targets==='object'&&!Array.isArray(saved.targets))prefs=saved;if(prefs.layersByLanguage&&(typeof prefs.layersByLanguage!=='object'||Array.isArray(prefs.layersByLanguage)))prefs.layersByLanguage={};}catch{}
 const selectedType=()=>prefs.type;
 function settings(type=prefs.type){return fmt.options({...prefs.targets[type],...prefs.common,layers:prefs.layersByLanguage?.[activeLanguage]??null,type});}
 function persist(){try{localStorage.setItem(key,JSON.stringify(prefs));}catch{}document.dispatchEvent(new Event('corporium-publishing-change'));}
 function closeMenu(focus=false){if(!menu)return false;menu.hidden=true;menuButton?.setAttribute('aria-expanded','false');if(focus)menuButton?.focus({preventScroll:true});menu=null;menuButton=null;return true;}
 function attach(copy,wrap,getItems,isBusy,toolbarCopy=false){
  const arrow=document.createElement('button');arrow.type='button';arrow.className='publishing-copy-arrow';arrow.textContent='▾';arrow.setAttribute('aria-haspopup','menu');arrow.setAttribute('aria-expanded','false');arrow.setAttribute('aria-label',ui('选择复制类型','Choose copy type'));
  const list=document.createElement('div');list.className='publishing-copy-menu ui-controls ui-controls--compact';list.setAttribute('role','menu');list.hidden=true;list.id='publishing-menu-'+document.querySelectorAll('.publishing-copy-arrow').length;arrow.setAttribute('aria-controls',list.id);
  if(toolbarCopy){arrow.classList.add('toolbar-icon-command');arrow.innerHTML='<svg class="chrome-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="m6 9 6 6 6-6"/></svg>';}
  function update(){
   const format=names[prefs.type](),choosing=copy.getAttribute('aria-pressed')==='true';
   const copyHelp=(choosing?ui('退出复制选择','Exit copy selection'):ui('选择本页例句进行带格式复制','Select examples on this page for formatted copy'))+' · '+format;
   const formatHelp=ui('选择复制格式与排版选项','Choose copy format and options')+' ('+format+')';
   arrow.disabled=isBusy();
   if(toolbarCopy){copy.setAttribute('aria-label',copyHelp);arrow.setAttribute('aria-label',formatHelp);}
   else{arrow.textContent=({word:'Word',png:'PPT',typst:'Typst',latex:'LaTeX'})[prefs.type]+' ▾';arrow.setAttribute('aria-label',formatHelp);arrow.title=format;copy.title=copyHelp;}
   for(const b of list.querySelectorAll('[data-copy-type]'))b.setAttribute('aria-checked',String(b.dataset.copyType===prefs.type));
  }
  for(const type of Object.keys(names)){
   const b=document.createElement('button');
   b.type='button';
   b.dataset.copyType=type;
   b.setAttribute('role','menuitemradio');
   b.textContent=names[type]();
   b.onclick=()=>{
    if(isBusy())return;
    prefs.type=type;
    persist();
    closeMenu(true);
   };
   list.append(b);
  }
  const opts=document.createElement('button');opts.type='button';opts.setAttribute('role','menuitem');opts.textContent=ui('复制选项…','Copy options…');opts.onclick=()=>{if(isBusy())return;closeMenu();showOptions(prefs.type,getItems);};list.append(opts);
  arrow.onclick=()=>{if(isBusy())return;if(menu===list){closeMenu(true);return;}closeMenu();menu=list;menuButton=arrow;update();list.hidden=false;arrow.setAttribute('aria-expanded','true');const r=arrow.getBoundingClientRect();list.style.left=Math.max(8,Math.min(r.left,innerWidth-list.offsetWidth-8))+'px';list.style.top=Math.max(8,Math.min(r.bottom+4,innerHeight-list.offsetHeight-8))+'px';list.querySelector('[aria-checked="true"]')?.focus({preventScroll:true});};
  arrow.onkeydown=e=>{if(['ArrowDown','ArrowUp'].includes(e.key)){e.preventDefault();if(menu!==list)arrow.click();}};
  list.onkeydown=e=>{const buttons=[...list.querySelectorAll('button')],i=buttons.indexOf(document.activeElement);if(['ArrowDown','ArrowUp','Home','End'].includes(e.key)){e.preventDefault();buttons[e.key==='Home'?0:e.key==='End'?buttons.length-1:(i+(e.key==='ArrowDown'?1:buttons.length-1))%buttons.length]?.focus();}else if(e.key==='Tab')closeMenu();};
  copy.after(arrow);wrap.append(list);copy.classList.add('publishing-copy-main');document.addEventListener('corporium-publishing-change',update);update();
  return {update};
 }
 document.addEventListener('pointerdown',e=>{if(menu&&!menu.contains(e.target)&&e.target!==menuButton)closeMenu();},true);
 document.addEventListener('keydown',e=>{if(e.key==='Escape'&&menu){closeMenu(true);e.preventDefault();e.stopImmediatePropagation();}},true);
 window.addEventListener('resize',()=>closeMenu());window.addEventListener('scroll',()=>closeMenu(),true);
 function fields(type,o,layers=[]){
  const check=(id,text,yes)=>'<label class="publishing-check ui-label"><input type="checkbox" data-pub="'+id+'" '+(yes?'checked':'')+'>'+esc(text)+'</label>';
  return '<fieldset><legend class="ui-label">'+ui('包含内容','Content')+'</legend><div class="publishing-checks">'+Object.entries({ipa:ui('整句 IPA','Sentence IPA'),form:ui('分析词形','Analysed form'),gloss:ui('逐词标注','Word gloss'),translation:ui('自由翻译','Free translation')}).map(([k,v])=>check(k,v,o.rows[k])).join('')+'</div><div class="publishing-checks">'+check('notes',ui('研究笔记','Research notes'),o.includeNotes)+check('source',ui('来源说明','Source information'),o.includeSource)+'</div></fieldset>'+
  '<label class="ui-label">'+ui('编号','Numbering')+'<select data-pub="numbering"><option value="renumber">'+ui('本次连续编号（源码沿用目标文档计数）','Consecutive (source uses document counters)')+'</option><option value="source">'+ui('保留来源编号','Keep source numbers')+'</option><option value="none">'+ui('不显示主号（保留组内标号）','No main number (keep member labels)')+'</option></select></label>'+
  '<fieldset><legend class="ui-label">'+ui('附加标注行','Additional tiers')+'</legend>'+check('allLayers',ui('包含所有可见附加行','Include all visible additional tiers'),o.layers===null)+'<div class="publishing-checks" data-pub-layers>'+layers.map(l=>'<label class="publishing-check ui-label"><input type="checkbox" data-pub-layer="'+esc(l.key)+'" '+(o.layers===null||o.layers.includes(l.key)?'checked':'')+'>'+esc(l.name)+'</label>').join('')+'</div><p class="ui-help">'+ui('只使用例句当时显示的附加行；词典调用层输出当前值。','Only visible tiers are used. Dictionary tiers export their current values.')+'</p></fieldset>'+
  (['latex','typst'].includes(type)?'<label class="ui-label">'+ui('源码范围','Source scope')+'<select data-pub="mode"><option value="fragment">'+ui('例句片段','Example fragment')+'</option><option value="gloss">'+ui('仅标注块','Gloss block only')+'</option><option value="document">'+ui('完整文档','Complete document')+'</option></select></label>':'')+
  (type==='latex'?'<label class="ui-label">'+ui('LaTeX 原生方案','Native LaTeX profile')+'<select data-pub="profile">'+Object.entries(fmt.PROFILES).map(([k,v])=>'<option value="'+k+'">'+v.name+' · '+v.rows+ui(' 行逐词对齐',' aligned tiers')+'</option>').join('')+'</select></label><label class="ui-label">'+ui('编译程序','Compiler')+'<select data-pub="engine"><option value="xelatex">XeLaTeX</option><option value="lualatex">LuaLaTeX</option></select></label>':'')+
  (['latex','typst'].includes(type)?check('references',ui('生成例句引用标签','Generate example reference labels'),o.references):'')+
  (['latex','typst'].includes(type)?'<label class="ui-label">'+ui('字体','Fonts')+'<select data-pub="fontMode"><option value="inherit">'+ui('跟随目标文档','Follow target document')+'</option><option value="corpus">'+ui('使用语料字体（目标电脑须已安装）','Use corpus fonts (must be installed)')+'</option></select></label>':'')+
  '<div class="publishing-size-row"><label class="ui-label">'+ui('输出基础字号（pt）','Output font size (pt)')+'<input data-pub="basePt" type="number" min="8" max="'+(type==='png'?48:24)+'" step=".5" value="'+o.basePt+'"></label><label class="ui-label">'+ui('输出宽度（cm）','Output width (cm)')+'<input data-pub="widthCm" type="number" min="'+(type==='word'?6.5:5)+'" max="'+(type==='word'?35:40)+'" step=".1" value="'+o.widthCm+'"></label></div>'+
  (type==='png'?'<label class="ui-label">'+ui('文字颜色','Text colour')+'<select data-pub="foreground"><option value="black">'+ui('黑色（浅色幻灯片）','Black (light slides)')+'</option><option value="white">'+ui('白色（深色幻灯片）','White (dark slides)')+'</option></select></label><label class="ui-label">'+ui('图片背景','Image background')+'<select data-pub="background"><option value="transparent">'+ui('透明','Transparent')+'</option><option value="white">'+ui('白色','White')+'</option></select></label>':'')+
  '<p class="ui-help">'+ui('字号与宽度用于输出，不随界面缩放。例句组标题、语境、组内标号、角色及合法性标记均保留。','Output size is independent of interface zoom. Group headings, context, member labels, roles and judgments are retained.')+'</p>';
 }
 function readFields(root,type){const get=k=>root.querySelector('[data-pub="'+k+'"]'),yes=k=>get(k)?.checked;
  const old=settings(type),value={...old,rows:Object.fromEntries(['ipa','form','gloss','translation'].map(k=>[k,!!yes(k)])),includeNotes:!!yes('notes'),includeSource:!!yes('source'),layers:yes('allLayers')?null:[...root.querySelectorAll('[data-pub-layer]:checked')].map(e=>e.dataset.pubLayer)};
  for(const k of ['numbering','mode','profile','fontMode','foreground','background','engine'])if(get(k))value[k]=get(k).value;
  for(const k of ['basePt','widthCm'])value[k]=Number(get(k).value);if(get('references'))value.references=yes('references');return fmt.options({...value,type});
 }
 function remember(value,type){prefs.common={rows:value.rows,numbering:value.numbering,includeNotes:value.includeNotes,includeSource:value.includeSource};prefs.layersByLanguage??={};prefs.layersByLanguage[activeLanguage]=value.layers;prefs.targets[type]=value;persist();}
 function bindFields(root,o){for(const k of ['numbering','mode','profile','fontMode','foreground','background','engine']){const el=root.querySelector('[data-pub="'+k+'"]');if(el)el.value=o[k];}const all=root.querySelector('[data-pub="allLayers"]'),refs=root.querySelector('[data-pub="references"]');const refresh=()=>{if(all)for(const box of root.querySelectorAll('[data-pub-layer]'))box.disabled=all.checked;if(refs){const numbering=root.querySelector('[data-pub="numbering"]').value;refs.disabled=(o.type==='typst'?numbering==='none':numbering!=='renumber')||root.querySelector('[data-pub="mode"]').value==='gloss';if(refs.disabled)refs.checked=false;}};if(all)all.onchange=refresh;for(const k of ['numbering','mode']){const el=root.querySelector('[data-pub="'+k+'"]');if(el)el.onchange=refresh;}refresh();}
 function showOptions(type,getItems){
  if(!optionsDialog){
   makeDialog('publishing-options-dialog','<h2></h2><div id="publishing-copy-fields"></div><p id="publishing-setup" class="ui-help"></p><p id="publishing-options-error" class="ui-help" role="alert"></p><button id="publishing-options-apply" class="primary">'+ui('应用','Apply')+'</button>');
   optionsDialog=$('publishing-options-dialog');
   optionsDialog.classList.add('ui-controls');
   optionsDialog.querySelector('.close').setAttribute('aria-label',ui('关闭复制选项','Close copy options'));
  }
  const layers=new Map();try{for(const x of getItems())for(const l of [...(x.layers||[]),...(x.sentenceLayers||[])])layers.set(l.id||l.name||l.anchor,{key:l.id||l.name||l.anchor,name:l.name||l.anchor});}catch{}
  // Keep the header, scroll area and footer created by dockDialog on first open.
  const o=settings(type),root=$('publishing-copy-fields');
  optionsDialog.querySelector('h2').textContent=ui('复制选项 · ','Copy options · ')+names[type]();
  $('publishing-options-error').textContent='';
  root.innerHTML=fields(type,o,[...layers.values()]);
  bindFields(root,o);
  const hint=()=>{$('publishing-setup').textContent=type==='latex'?ui('依赖：fontspec、中文字体支持及所选原生包。复制片段附有可取用的导言区设置；不会重置目标文档的全局计数。','Requires fontspec, CJK support and the selected package. Snippets include commented preamble setup and do not reset document counters.'):type==='typst'?ui('使用本地模板 corporium-examples-v2.typ，样式集中在模板和源码开头。首次使用请从导出入口保存模板包；引用标签可用于整组及组内成员。','Uses the local corporium-examples-v2.typ template. Styles are in the template and source header. Save a template bundle from Export before first use; reference labels support groups and members.'):type==='png'?ui('复制为透明或白底 PNG；SVG 从现有导出入口保存。图片中的文字不作为 PowerPoint 文本框编辑。','Copies a transparent or white PNG. Export SVG from the existing Export entry point. Image text is not an editable PowerPoint text box.'):ui('复制为可编辑 HTML 表格，同时附纯文本；在 Word 中粘贴时保留源格式。','Copies editable HTML tables plus plain text. Use Keep Source Formatting in Word.');};hint();
  $('publishing-options-apply').onclick=()=>{try{const value=readFields(root,type);if(value.type==='png'&&value.foreground==='white'&&value.background==='white')throw Error(ui('白色文字请选择透明背景。','Choose a transparent background for white text.'));remember(value,type);optionsDialog.close();}catch(e){$('publishing-options-error').textContent=e.message;}};
  optionsDialog.showModal();
  const content=optionsDialog.querySelector('.dialog-content');
  if(content)content.scrollTop=0;
 }
 // Canvas has no font-feature-settings property. Use the same temporary
 // faces for measuring and painting, keeping SVG family names portable.
 let imageFaceSequence=0;
 async function withImageFonts(render){
  const aliases=new Map(),sheets=[];
  function family(t){
   const fonts=globalThis.CorporiumFontPreferences;
   if(!t.features||!fonts?.valid(t.fontId))return t.font;
   const key=JSON.stringify([t.fontId,t.features]);
   if(!aliases.has(key)){
    const scope='export-'+(++imageFaceSequence);
    sheets.push('ui-font-faces-'+scope);
    const stack=fonts.styledStack({uiFonts:[t.fontId],uiFeatures:t.features},scope);
    aliases.set(key,stack.split(',')[0]);
   }
   return aliases.get(key)+','+t.font;
  }
  const canvasFont=t=>(t.italic?'italic ':'')+(t.bold?'700 ':'400 ')+(t.pt*96/72)+'px '+family(t);
  try{return await render(canvasFont);}
  finally{for(const id of sheets)document.getElementById(id)?.remove();}
 }
 async function imageLayout(items,o,canvasFont){await document.fonts.ready;const probe=document.createElement('canvas').getContext('2d');
  // Explicit load requests include every script actually being rendered.
  const prepared=fmt.prepare(items,{...o,type:'png'});await Promise.all(prepared.examples.flatMap(x=>[...Object.entries(x.type).map(([k,t])=>document.fonts.load(canvasFont(t),fmt.plain(k==='ipa'?x.ipa:k==='translation'?x.translation:x.words.flatMap(w=>w[k]||[]))||'Aa中ə')),...x.layers.map(l=>document.fonts.load(canvasFont(l.type),l.values.map(fmt.plain).join('')))]));
  return fmt.layout(items,o,(s,t)=>{probe.font=canvasFont(t);return probe.measureText(s).width;});
 }
 function fitsImage(layout){return layout.width*2<=16384&&layout.height*2<=16384&&layout.width*layout.height*4<=32*1024*1024;}
 function png(layout,canvasFont){const scale=2,w=layout.width*scale,h=layout.height*scale;if(!fitsImage(layout))throw Error(ui('所选图片过大，请减少例句后复制，或从导出入口分别保存图片。已保留选择。','The image is too large. Select fewer examples, or export separate images. Selection is retained.'));const canvas=document.createElement('canvas');canvas.width=w;canvas.height=h;const ctx=canvas.getContext('2d');ctx.scale(scale,scale);if(layout.options.background==='white'){ctx.fillStyle='white';ctx.fillRect(0,0,layout.width,layout.height);}ctx.fillStyle=layout.options.foreground;ctx.textBaseline='alphabetic';for(const c of layout.commands){ctx.font=canvasFont(c.type);ctx.fillText(c.text,c.x,c.y);if(c.underline){ctx.fillRect(c.x,c.y+2,ctx.measureText(c.text).width,1);}}return new Promise((resolve,reject)=>canvas.toBlob(async b=>{try{if(!b)throw Error(ui('图片生成失败。','Image generation failed.'));resolve(new Blob([fmt.pngWithDpi(new Uint8Array(await b.arrayBuffer()))],{type:'image/png'}));}catch(error){reject(error);}},'image/png'));}
 async function imageParts(item,o,canvasFont){
  const full=await imageLayout([item],o,canvasFont);if(fitsImage(full))return [full];const n=item.body.words.length;if(n<2)throw Error(ui('整句文字超过单张图片范围，请减小输出字号。','Sentence text exceeds one image. Reduce the output font size.'));
  const pending=[[0,n]],result=[];
  while(pending.length){const [a,b]=pending.shift(),last=b===n,part={...item,label:item.label+(a?ui('（续）',' (continued)'):''),sourceLabel:last?item.sourceLabel:'',body:{...item.body,ipa:a?[]:item.body.ipa,translation:last?item.body.translation:[],notes:last?item.body.notes:'',words:item.body.words.slice(a,b)},layers:item.layers.map(l=>({...l,values:l.values.slice(a,b)})),sentenceLayers:item.sentenceLayers.filter(l=>l.anchor==='ipa'?!a:last)};const layout=await imageLayout([part],o,canvasFont);
   if(fitsImage(layout))result.push(layout);else if(b-a<2)throw Error(ui('单个词格或整句说明超过图片范围，请调整输出字号或宽度。','A word cell or sentence note exceeds image bounds. Adjust output size.'));else{const mid=a+Math.floor((b-a)/2);pending.unshift([a,mid],[mid,b]);}
  }return result;
 }
 async function copy(items){
  const type=prefs.type,o=settings(type);if(!navigator.clipboard?.write||typeof ClipboardItem==='undefined')throw Error(ui('当前窗口不支持剪贴板写入，请使用桌面版或本机浏览器。','Clipboard writing is unavailable. Use the desktop app or a local browser.'));
  let warning=[],message='';
  if(type==='word'){const p=fmt.word(items,o);warning=p.summary.warnings;await navigator.clipboard.write([new ClipboardItem({'text/html':new Blob([p.html],{type:'text/html'}),'text/plain':new Blob([p.plain],{type:'text/plain'})})]);message=ui('已复制 Word 可编辑例句。在 Word 中粘贴请选择“保留源格式”。','Copied editable Word examples. Paste using Keep Source Formatting.');}
  else if(type==='png'){const pending=withImageFonts(async font=>png(await imageLayout(items,o,font),font));await navigator.clipboard.write([new ClipboardItem({'image/png':pending})]);message=ui('已复制 PNG 图片，可直接粘贴到 PowerPoint。','Copied a PNG image. Paste directly into PowerPoint.');}
  else{const p=type==='latex'?fmt.latex(items,o):fmt.typst(items,o);await navigator.clipboard.write([new ClipboardItem({'text/plain':new Blob([p.source],{type:'text/plain'})})]);message=type==='latex'?ui('已复制 LaTeX 源码（','Copied LaTeX source (')+fmt.PROFILES[o.profile].name+ui('）。导言区设置在片段开头。','). Preamble setup is included at the start.'):ui('已复制 Typst 排版源码。请与导出的 corporium-examples-v2.typ 一同使用。','Copied Typst publishing source. Use it with the exported corporium-examples-v2.typ.');}
  return {message,warning};
 }
 async function exportFiles(kind,textId,lid,root){
  const type=kind==='latex'?'latex':kind==='typst-publishing'?'typst':'png',o=readFields(root,type);remember(o,type);const snapshot=await api('publishing-data',{id:textId,_language:lid});
  const items=snapshot.records.map((r,i)=>window.CorporiumFormattedCopy.fromBody(r.body,'corpus',r.id,{key:'export:'+r.id,label:'('+r.position+')',sourceLabel:snapshot.title+' · '+r.position}));
  const files=[];let safe=snapshot.title.replace(/[\\/:*?"<>|\x00-\x1f]/g,'-').slice(0,100)||'Corporium';if(/^(?:CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9])(?:\.|$)/i.test(safe))safe='Corporium-'+safe;
  if(type==='latex'){const p=fmt.latex(items,{...o,exportMode:true});files.push({name:safe+'.tex',text:p.source});}
  else if(type==='typst'){const p=fmt.typst(items,{...o,exportMode:true});if((safe+'.typ').toLowerCase()===p.helperName.toLowerCase())safe+='-text';files.push({name:safe+'.typ',text:p.source},{name:p.helperName,text:p.helper});}
  else await withImageFonts(async font=>{
   let bytes=0;
   for(let i=0;i<items.length;i++){const item={...items[i],label:o.numbering==='renumber'?'('+(i+1)+')':items[i].label},parts=await imageParts(item,{...o,numbering:o.numbering==='none'?'none':'source'},font);
    for(const [part,layout] of parts.entries()){const name=safe+'-'+String(i+1).padStart(3,'0')+(parts.length>1?'-'+String(part+1).padStart(2,'0'):'');if(kind==='svg'){const text=fmt.svgFromLayout(layout);bytes+=new TextEncoder().encode(text).length;files.push({name:name+'.svg',text});}else{const blob=await png(layout,font),data=new Uint8Array(await blob.arrayBuffer());bytes+=data.length;let binary='';for(let offset=0;offset<data.length;offset+=32768)binary+=String.fromCharCode(...data.subarray(offset,offset+32768));files.push({name:name+'.png',data:btoa(binary)});}if(bytes>14*1024*1024)throw Error(ui('图片合计超过14MB，请分文本导出或减小输出字号。','Images exceed 14 MB. Export smaller texts or reduce output size.'));}
   }
  });
  return api('publishing-stage',{name:safe,files,_language:lid});
 }
 window.CorporiumPublishing={selectedType,settings,attach,copy,closeMenu,fields,bindFields,readFields,exportFiles};
})();
