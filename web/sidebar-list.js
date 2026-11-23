// Preserve mounted navigation rows (and their adapted labels, focus and scroll)
// when a fresh read contains the same presentation. Selection is updated by the
// caller, independently of the row's content.
function renderSidebarRows(host,markup,keyAttribute='id'){
 const supplied=Array.isArray(markup)?markup:null;
 if(supplied)markup=supplied.map(node=>node.outerHTML).join('');
 const previous=host.sidebarRows;
 if(previous?.markup===markup&&previous.rows.every(row=>row.node.parentElement===host))return false;
 let freshRows=supplied;
 if(!freshRows){const template=document.createElement('template');template.innerHTML=markup;freshRows=[...template.content.children];}
 const available=new Map((previous?.rows||[]).map(row=>[row.key,row]));
 let scroller=host;while(scroller&&!/auto|scroll/.test(getComputedStyle(scroller).overflowY))scroller=scroller.parentElement;
 const top=scroller?.scrollTop,left=scroller?.scrollLeft,active=document.activeElement;
 const rows=[];let focus=null;
 for(const [index,fresh] of freshRows.entries()){
  const key=fresh.getAttribute(keyAttribute)||fresh.id||'@'+index,content=fresh.innerHTML;
  const attributes=new Map([...fresh.attributes].map(a=>[a.name,a.value]));
  const old=available.get(key);let node=fresh;
  if(old&&old.node.parentElement===host&&old.node.tagName===fresh.tagName){
   node=old.node;
   if(old.content!==content){
    const selector='button,input,select,textarea,a[href],[tabindex]';
    const focused=node.contains(active),index=[...node.querySelectorAll(selector)].indexOf(active);
    node.replaceChildren(...fresh.childNodes);
    if(focused)focus=active===node?node:node.querySelectorAll(selector)[index];
   }
   // Preserve classes installed by shared control/typography adapters.
   const oldClasses=new Set((old.attributes.get('class')||'').split(/\s+/).filter(Boolean));
   const newClasses=new Set((attributes.get('class')||'').split(/\s+/).filter(Boolean));
   for(const name of oldClasses)if(!newClasses.has(name))node.classList.remove(name);
   for(const name of newClasses)if(!oldClasses.has(name))node.classList.add(name);
   for(const [name,value] of attributes)if(name!=='class'&&old.attributes.get(name)!==value)node.setAttribute(name,value);
   for(const name of old.attributes.keys())if(name!=='class'&&!attributes.has(name))node.removeAttribute(name);
  }
  rows.push({key,node,content,attributes});available.delete(key);
 }
 const wanted=new Set(rows.map(row=>row.node));
 for(const child of [...host.children])if(!wanted.has(child))child.remove();
 let cursor=host.firstElementChild;
 for(const {node} of rows){if(node!==cursor)host.insertBefore(node,cursor);cursor=node.nextElementSibling;}
 host.sidebarRows={markup,rows};
 if(scroller){scroller.scrollTop=top;scroller.scrollLeft=left;}
 const target=focus||(active?.isConnected&&host.contains(active)?active:null);
 if(target&&document.activeElement!==target)target.focus({preventScroll:true});
 return true;
}
