/* Context commands share the sentence More menu's presentation. Providers
   capture stable identities; merely opening a menu never runs an action. */
function createCorporiumContextMenu(doc,win){
 let current=null,opening=false;
 const providers=[];
 const editable=target=>target?.closest('input,textarea,select,[contenteditable=""],[contenteditable="true"]');
 const selectedText=target=>{const s=win.getSelection();return s&&!s.isCollapsed&&s.rangeCount&&s.containsNode(target,true);};
 // A button may represent a record or word. Only the resolved object itself
 // and its declared content controls are eligible; nested command buttons are not.
 const commandControl=(target,context)=>{
  const control=target?.closest('button,[role="button"],[role="menuitem"],[role="tab"],summary,input[type="button"],input[type="submit"],input[type="reset"]');
  return control&&control!==context?.target&&!context?.objectControls?.includes(control);
 };
 const rows=()=>current?[...current.menu.querySelectorAll('[role="menuitem"]')].filter(b=>!b.disabled):[];
 const scrollPosition=node=>node===doc?[win.scrollX||0,win.scrollY||0]:[node.scrollLeft||0,node.scrollTop||0];
 const scrollPositions=target=>{
  const positions=new Map([[doc,scrollPosition(doc)]]);
  for(let node=target;node;node=node.parentElement)positions.set(node,scrollPosition(node));
  return positions;
 };
 function close(restore=false){
  const old=current;if(!old)return;current=null;
  if(old.menu.matches(':popover-open'))old.menu.hidePopover();old.menu.remove();
  old.target.classList.remove('context-command-target');
  if(restore){const origin=old.focus?.isConnected?old.focus:old.target;origin?.focus?.({preventScroll:true});}
 }
 function open(context,point,parent=null){
  close();if(!context?.actions?.length)return false;
  for(const more of doc.querySelectorAll('.workbench-menu[open]'))more.open=false;
  const {target}=context,focus=doc.activeElement,menu=doc.createElement('div');
  menu.id='corporium-context-menu';menu.className='workbench-menu-items corporium-context-menu';menu.dataset.commandMenu='true';
  menu.setAttribute('role','menu');menu.setAttribute('aria-label',context.title);menu.setAttribute('popover','manual');
  const caption=doc.createElement('div');caption.className='ui-help context-menu-caption';caption.textContent=context.title;menu.append(caption);
  current={...context,menu,focus:parent?.focus||context.focus||focus,parent,point,scrollPositions:scrollPositions(target)};target.classList.add('context-command-target');
  for(const action of context.actions.filter(Boolean)){
   if(action.separator){const rule=doc.createElement('hr');rule.setAttribute('role','separator');menu.append(rule);continue;}
   const button=doc.createElement('button');button.type='button';button.textContent=action.label;
   button.setAttribute('role','menuitem');button.tabIndex=-1;button.disabled=!!action.disabled;
   if(action.danger)button.classList.add('danger');if(action.reason)button.title=action.reason;
   button.dataset.contextCommand=action.id||'';
   if(action.children){button.textContent+=' ›';button.setAttribute('aria-haspopup','menu');}
   button.onclick=async()=>{
    const owner=current;if(!owner||button.disabled)return;
    const valid=owner.target.isConnected&&(!owner.valid||owner.valid())&&(!action.valid||action.valid());
    if(valid&&action.children){open({...context,title:action.label,actions:action.children},point,owner);return;}
    close();
    if(!valid){await win.corporiumContextError?.();return;}
    try{await action.run();}catch(error){await win.corporiumContextError?.(error);}
   };
   menu.append(button);
  }
  menu.addEventListener('pointerdown',e=>e.preventDefault());
  menu.addEventListener('keydown',e=>{
   const list=rows(),index=list.indexOf(doc.activeElement);
   if(['ArrowDown','ArrowUp','Home','End'].includes(e.key)){
    e.preventDefault();const i=e.key==='Home'?0:e.key==='End'?list.length-1:(index+(e.key==='ArrowUp'?-1:1)+list.length)%list.length;list[i]?.focus();
   }else if(e.key==='ArrowRight'&&doc.activeElement?.getAttribute('aria-haspopup')==='menu'){e.preventDefault();doc.activeElement.click();}
   else if(e.key==='ArrowLeft'&&current?.parent){e.preventDefault();const parent=current.parent;open(parent,parent.point,parent.parent);}
   else if(e.key==='Escape'){e.preventDefault();e.stopPropagation();if(current?.parent){const parent=current.parent;open(parent,parent.point,parent.parent);}else close(true);}
   else if(e.key==='Tab')close();
  });
  (target.closest('dialog[open]')||doc.body).append(menu);
  opening=true;
  try{
   if(menu.showPopover)menu.showPopover();
   const view=win.visualViewport,gap=(parseFloat(win.getComputedStyle(doc.documentElement).fontSize)||16)/2;
   const left=view?.offsetLeft||0,top=view?.offsetTop||0,width=view?.width||doc.documentElement.clientWidth,height=view?.height||doc.documentElement.clientHeight;
   Object.assign(menu.style,{position:'fixed',inset:'auto',margin:'0',maxWidth:Math.max(0,width-2*gap)+'px',maxHeight:Math.max(0,height-2*gap)+'px'});
   const box=menu.getBoundingClientRect();
   Object.assign(menu.style,{left:Math.max(left+gap,Math.min(point.x,left+width-gap-box.width))+'px',top:Math.max(top+gap,Math.min(point.y,top+height-gap-box.height))+'px'});
   (rows()[0]||menu).focus({preventScroll:true});
  }finally{opening=false;}
  return true;
 }
 function resolve(target,event){
  if(!target?.closest||target.closest('#corporium-context-menu')||editable(target))return null;
  for(const provider of providers){const context=provider(target,event);if(context)return context;}
  return null;
 }
 doc.addEventListener('contextmenu',event=>{
  if(event.target.closest('#corporium-context-menu')){event.preventDefault();return;}
  const context=resolve(event.target,event);
  if(commandControl(event.target,context)){event.preventDefault();close();return;}
  if(editable(event.target)||selectedText(event.target)){close();return;}
  event.preventDefault();
  if(context)open(context,{x:event.clientX,y:event.clientY});else close();
 });
 doc.addEventListener('pointerdown',event=>{
  if(current&&!current.menu.contains(event.target))close();
  if(event.button===2){const context=resolve(event.target,event);if(commandControl(event.target,context)||context&&!selectedText(event.target))event.preventDefault();}
 },true);
 doc.addEventListener('keydown',event=>{
  if(event.key!=='ContextMenu'&&!(event.shiftKey&&event.key==='F10'))return;
  const context=resolve(event.target,event);
  if(commandControl(event.target,context)){event.preventDefault();close();return;}
  if(!context||selectedText(event.target))return;
  event.preventDefault();const box=context.target.getBoundingClientRect();open(context,{x:box.left,y:box.bottom});
 });
 doc.addEventListener('scroll',event=>{
  if(!current||current.menu.contains(event.target))return;
  // Focusing/revealing the trigger can queue a scroll event before the menu
  // opens. Keep the menu if that container has not moved since opening it.
  const before=current.scrollPositions.get(event.target),after=scrollPosition(event.target);
  if(before&&before[0]===after[0]&&before[1]===after[1])return;
  close();
 },true);
 win.addEventListener('resize',()=>close());win.addEventListener('blur',()=>close());
 new MutationObserver(()=>close()).observe(doc.documentElement,{attributes:true,attributeFilter:['lang','data-workbench','data-home','data-theme']});
 return {register:provider=>providers.push(provider),open,close,get opening(){return opening;},get active(){return current;}};
}
if(typeof module!=='undefined'&&module.exports)module.exports={createCorporiumContextMenu};
if(typeof window!=='undefined')window.CorporiumContextMenus=createCorporiumContextMenu(document,window);
