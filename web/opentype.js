// CSS common ligatures and contextual alternates are on by default.
// Kerning is automatic. Returning to a default removes the row override.
function openTypeChoices(tag,choices,t){
 const implicit=tag==='kern'?'':(['liga','calt'].includes(tag)?'1':'0');
 const items=[['0',t('关闭','Off')]];
 const enabled=choices.length?choices:[t('开启','On')];
 enabled.forEach((name,i)=>items.push([String(i+1),name]));
 if(tag==='kern')items.unshift(['',t('自动','Auto')]);
 const index=items.findIndex(([value])=>value===implicit);
 const [initial]=items.splice(index,1);
 initial[1]+=t('（默认）',' (default)');
 return [initial,...items];
}

// Only the hidden field participates in the language form's dirty snapshot.
// Opening a feature list or typing a sample must not count as editing a language.
function createOpenTypeRow(row,font,label,globalStack=null){
 const t=fontUI;
 const family=globalStack?$('global-ui-font'):$('language-'+font+'-font');
 const variant=globalStack?$('global-ui-variant'):$('language-'+row+'-variant');
 const familyId=()=>globalStack?picker.value:family.value;
 const prefix=globalStack?'global-ui':'language-'+row;
 const node=(tag,cls,text)=>{
  const el=document.createElement(tag);
  if(cls)el.className=cls;
  if(text)el.textContent=text;
  return el;
 };
 const line=node('div','language-font-row');
 const bar=node('div','language-opentype-bar ui-controls ui-controls--compact');
 const toggle=node('button','','OpenType');
 const panel=node('div','opentype-editor ui-controls');
 panel.id=prefix+'-opentype';
 toggle.type='button';
 toggle.setAttribute('aria-controls',panel.id);
 toggle.setAttribute('aria-label',label+' · OpenType');
 function expand(open){
  panel.hidden=!open;
  toggle.setAttribute('aria-expanded',String(open));
 }
 toggle.onclick=()=>{expand(panel.hidden);render();};
 bar.append(toggle);
 if(globalStack){
  line.classList.add('global-feature-row');
  const variantLabel=variant.closest('label');
  variantLabel.before(line);
  line.append(variantLabel,bar);
 }else{
  family.closest('label').before(line);
  line.append(family.closest('label'),variant.closest('label'),$('language-'+row+'-scale').closest('label'),bar);
 }
 const status=node('p','ui-help'),list=node('div','opentype-list');
 const field=node('input'),sample=node('textarea'),caption=node('label','ui-label',t('试写（不保存）','Sample (not saved)'));
 const reset=node('button','',t('恢复字体默认值','Reset to font defaults'));
 field.type='hidden';field.id=prefix+'-features';
 reset.type='button';status.setAttribute('role','status');
 sample.rows=1;sample.spellcheck=false;
 sample.addEventListener('keydown',e=>{if(e.key==='Enter')e.preventDefault();});
 caption.append(sample);
 const picker=globalStack?node('select'):null;
 if(globalStack){
  const source=node('label','ui-label',t('设置字体','Font to configure'));
  picker.id='global-feature-font';
  picker.dataset.settingsTransient='';
  picker.onchange=render;
  source.append(picker);
  sample.dataset.settingsTransient='';
  panel.append(source);
 }
 panel.append(caption,status,list,reset);
 line.append(field,panel);
 const descriptions={
  salt:t('风格替代','Stylistic alternates'),liga:t('标准连字','Standard ligatures'),
  dlig:t('自选连字','Discretionary ligatures'),smcp:t('小型大写','Small capitals'),
  c2sc:t('大写转小型大写','Capitals to small capitals'),hist:t('历史字形','Historical forms'),
  calt:t('上下文替代','Contextual alternates'),hlig:t('历史连字','Historical ligatures'),
  swsh:t('花饰字形','Swash'),onum:t('旧式数字','Oldstyle figures'),lnum:t('齐线数字','Lining figures'),
  tnum:t('等宽数字','Tabular figures'),pnum:t('比例数字','Proportional figures'),
  zero:t('斜线零','Slashed zero'),frac:t('分数','Fractions'),ordn:t('序数','Ordinals'),kern:t('字偶距','Kerning')
 };
 let drafts=new Map(),generation=0;
 function values(){return drafts.get(familyId())||{};}
 function allValues(){
  return Object.fromEntries(globalStack().filter(id=>Object.keys(drafts.get(id)||{}).length).map(id=>[id,drafts.get(id)]));
 }
 function syncPicker(){
  const previous=picker.value,stack=globalStack();
  picker.replaceChildren(...stack.map(id=>new Option(fontLabel(id),id)));
  if(stack.includes(previous))picker.value=previous;
  picker.disabled=!stack.length;
 }
 function preview(){
  const selected=values(),count=Object.keys(selected).length;
  field.value=JSON.stringify(globalStack?allValues():selected);
  const id=familyId();
  const name=id==='@global'?t('跟随全局字体','Global fonts'):id?fontLabel(id):t('系统界面字体','System UI');
  toggle.title=label+' · OpenType · '+name+(count?' ('+count+')':'');
  if(globalStack){
   const settings={uiFonts:globalStack(),uiFeaturesByFont:allValues()};
   $('global-font-preview').style.fontFamily=globalThis.CorporiumFontPreferences.styledStack(settings,'draft');
  }
  reset.disabled=!count;
  if(row==='ipa')$('language-native_name').style.fontFeatureSettings=rowFeatureCSS(selected);
  const v=variantStyle(variant.value);
  Object.assign(sample.style,{fontFamily:globalStack?fontStackCSS(id?[id]:[]):rowFontCSS(id),fontStyle:v.style,fontWeight:v.weight,
    fontFeatureSettings:rowFeatureCSS(selected)});
 }
 function update(tag,value){
  const next={...values()};
  if(value==='')delete next[tag];else next[tag]=Number(value);
  drafts.set(familyId(),Object.fromEntries(Object.entries(next).sort()));
  preview();
 }
 async function render(){
  const ticket=++generation;
  preview();
  list.replaceChildren();
  if(panel.hidden)return;
  const id=familyId()==='@global'?savedFontStack(typography)[0]:familyId();
  if(!id||['serif','sans-serif'].includes(id)){
   status.textContent=t('请选择具体字体以查看可用特性。','Choose a specific font to see its features.');
   return;
  }
  status.textContent=t('正在读取字体…','Reading font…');
  try{
   const options=await api('font-features?'+new URLSearchParams({font:id,variant:variant.value}));
   if(ticket!==generation)return;
   const selected=values();
   status.textContent=options.length?'':t('没有检测到可选特性。','No supported features detected.');
   const missing=Object.keys(selected).filter(tag=>!options.some(o=>o.tag===tag));
   if(missing.length)status.textContent+=t(' 已保留未检测到的设置 ',' Preserved unavailable settings ')+missing.join(', ');
   for(const {tag,label:name,choices} of options){
    const description=name||descriptions[tag]||(tag.startsWith('ss')?t('风格集','Stylistic set'):t('字符变体','Character variant'));
    const cell=node('label','ui-label',tag+' · '+description);
    const select=node('select');
    select.dataset.feature=tag;
    if(globalStack)select.dataset.settingsTransient='';
    const items=openTypeChoices(tag,choices,t);
    const defaultValue=items[0][0];
    for(const [value,text] of items)select.add(new Option(text,value));
    select.value=String(selected[tag]??defaultValue);
    select.onchange=()=>update(tag,select.value===defaultValue?'':select.value);
    cell.append(select);list.append(cell);
   }
  }catch(e){if(ticket===generation)status.textContent=t('读取字体失败。','Could not read font. ')+e.message;}
 }
 reset.onclick=()=>{
  drafts.delete(familyId());render();
  field.dispatchEvent(new Event('change',{bubbles:true}));
  toggle.focus();
 };
 family.addEventListener(globalStack?'input':'change',()=>{if(globalStack)syncPicker();render();});
 variant.addEventListener('change',render);
 window.addEventListener('corporium-fonts-changed',()=>{if(globalStack)syncPicker();render();});
 return {values,allValues,load(saved){
  expand(false);
  if(globalStack){
   drafts=new Map(Object.entries(saved||{}));
   picker.replaceChildren();
   syncPicker();
  }else drafts=new Map([[familyId(),Object.fromEntries(Object.entries(saved||{}).sort())]]);
  sample.value='office · affinity · flight · language · 0123456789';
  render();
 }};
}
