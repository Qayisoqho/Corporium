/* Ordering never changes a class's parent. */
(()=>{
const ui=(zh,en)=>globalThis.CorporiumI18n?.ui(zh,en)??zh;
const hint=ui('上下拖动调整同级顺序，或按 ↑ / ↓','Drag to reorder within the same level, or press ↑ / ↓');
window.CorporiumClassOrder={mount(host,rows,save){let moving=null,busy=false;
const names=new Map(rows.map(r=>[r.id,r.name]));
for(const row of host.querySelectorAll('[data-class-row]')){
 const handle=document.createElement('button');handle.type='button';handle.className='class-drag-handle';handle.draggable=true;handle.textContent='⠿';handle.title=hint;
 const name=names.get(row.dataset.classRow);
 handle.setAttribute('aria-label',name?hint+' · '+name:hint);
 handle.setAttribute('aria-keyshortcuts','ArrowUp ArrowDown Alt+ArrowUp Alt+ArrowDown');
 row.prepend(handle);
handle.ondragstart=e=>{if(busy){e.preventDefault();return;}moving=row.dataset.classRow;e.dataTransfer.setData('text/plain',moving);e.dataTransfer.effectAllowed='move';};handle.ondragend=()=>{moving=null;host.querySelectorAll('.class-drop-before').forEach(el=>el.classList.remove('class-drop-before'));};
row.ondragover=e=>{const a=rows.find(r=>r.id===moving),b=rows.find(r=>r.id===row.dataset.classRow);if(a&&b&&a.parent_id===b.parent_id){e.preventDefault();row.classList.add('class-drop-before');}};row.ondragleave=()=>row.classList.remove('class-drop-before');row.ondrop=e=>{e.preventDefault();row.classList.remove('class-drop-before');move(moving,row.dataset.classRow);};
handle.onkeydown=e=>{if(e.ctrlKey||e.metaKey||e.shiftKey||!['ArrowUp','ArrowDown'].includes(e.key))return;e.preventDefault();const a=rows.find(r=>r.id===row.dataset.classRow),siblings=rows.filter(r=>r.parent_id===a.parent_id),i=siblings.findIndex(r=>r.id===a.id),j=i+(e.key==='ArrowUp'?-1:1);if(siblings[j])move(a.id,siblings[j].id);};}
async function move(from,to){if(busy||from===to)return;const a=rows.find(r=>r.id===from),b=rows.find(r=>r.id===to);if(!a||!b||a.parent_id!==b.parent_id)return;const siblings=rows.filter(r=>r.parent_id===a.parent_id),i=siblings.findIndex(r=>r.id===from),j=siblings.findIndex(r=>r.id===to);siblings.splice(i,1);siblings.splice(j,0,a);busy=true;host.querySelectorAll('button').forEach(b=>b.disabled=true);try{await save(siblings,a.parent_id);
 if(host.isConnected)host.querySelector(`[data-class-row="${CSS.escape(from)}"] .class-drag-handle`)?.focus();
}catch(error){await corporiumAlert(error.message);}finally{busy=false;host.querySelectorAll('button').forEach(b=>b.disabled=false);}}}};})();
