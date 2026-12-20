// Persistent layout preferences, independent of corpus data and undo history.
const sidebar=document.querySelector('body>aside');sidebar.id='workspace-sidebar';
const toolbar=document.createElement('div');toolbar.id='workspace-toolbar';
const toolbarRow=document.createElement('div');toolbarRow.className='toolbar-row';
const sidebarToggle=document.createElement('button');sidebarToggle.id='sidebar-toggle';sidebarToggle.setAttribute('aria-controls',sidebar.id);
const historyToggle=document.createElement('button');historyToggle.id='history-toggle';historyToggle.textContent=(globalThis.CorporiumI18n?.f("366d3ee37054e2",()=>[])??'历史记录与步数 ▾');historyToggle.setAttribute('aria-expanded','false');historyToggle.setAttribute('aria-controls','workspace-history');
const historyPanel=document.createElement('div');historyPanel.id='workspace-history';historyPanel.hidden=true;
makeDialog('management-dialog',(globalThis.CorporiumI18n?.f("45ab57b86b5c1e",()=>[])??'<h2>管理</h2><div id="management-entries"></div><div id="management-backup"></div>'));
const managementButton=document.createElement('button');managementButton.id='management-open';managementButton.textContent=(globalThis.CorporiumI18n?.f("bd6421171cf233",()=>[])??'管理');managementButton.onclick=()=>$('management-dialog').showModal();workspaceTabs.append(managementButton);
for(const id of ['writing-manager-open','layers-open','classes-open'])$('management-entries').append($(id));
document.body.append(sidebarToggle);
toolbarRow.append(briefLabel,$('auto-link-open'),$('undo-action'),$('redo-action'),historyToggle);
historyPanel.append(undoPanel);
historyPanel.querySelector('details').open=true;
toolbar.append(workspaceTabs,toolbarRow,historyPanel);main.prepend(toolbar);
historyToggle.onclick=()=>{historyPanel.hidden=!historyPanel.hidden;historyToggle.setAttribute('aria-expanded',String(!historyPanel.hidden));historyToggle.textContent=(globalThis.CorporiumI18n?.f("eb04c88b2fb877",()=>[historyPanel.hidden?'▾':'▴'])??'历史记录与步数 '+(historyPanel.hidden?'▾':'▴'));};
let sidebarWidth=260,sidebarCollapsed=false;
let sidebarScope=workspace==='dictionary'?'dictionary':'shared';
const sidebarWidthKey=()=>sidebarScope==='dictionary'?'corporium-dictionary-sidebar-width':'corporium-sidebar-width';
const sidebarDefaultWidth=()=>sidebarScope==='dictionary'?320:260;
try{sidebarWidth=Number(localStorage.getItem(sidebarWidthKey()))||sidebarDefaultWidth();sidebarCollapsed=localStorage.getItem('corporium-sidebar-collapsed')==='true';}catch{}
const resizeHandle=document.createElement('div');resizeHandle.id='sidebar-resize';resizeHandle.tabIndex=0;resizeHandle.role='separator';resizeHandle.setAttribute('aria-label',(globalThis.CorporiumI18n?.f("c16ac9baed1b99",()=>[])??'调整侧栏宽度'));resizeHandle.setAttribute('aria-orientation','vertical');resizeHandle.setAttribute('aria-controls',sidebar.id);resizeHandle.title=(globalThis.CorporiumI18n?.f("26a0b64297c794",()=>[])??'拖动调整宽度；方向键微调；双击恢复默认');document.body.append(resizeHandle);
// Temporary room for a reading inspector never overwrites the user's sidebar preference.
let sidebarPanel='',sidebarPanelPinned='',appliedSidebarState='',sidebarLayoutFrame=0;
function readingPanel(){
 const root=document.documentElement,style=getComputedStyle(root),panels=[];
 if(root.classList.contains('workbench-inspecting'))panels.push(['inspector',360]);
 if(root.classList.contains('hp-inspecting'))panels.push(['homophones',parseFloat(style.getPropertyValue('--hp-width'))||420]);
 if(root.classList.contains('fieldwork-open'))panels.push(['notes',parseFloat(style.getPropertyValue('--fieldwork-width'))||360]);
 return {key:panels.map(p=>p[0]).join(':'),width:Math.max(0,...panels.map(p=>p[1]))};
}
function applySidebar(save=false){
 const root=document.documentElement,rootStyle=getComputedStyle(root);
 const railWidth=parseFloat(rootStyle.getPropertyValue('--studio-rail-width'))||0;
 const availableWidth=Math.max(320,innerWidth-railWidth);
 const max=Math.max(220,Math.min(480,availableWidth*.6));sidebarWidth=Math.round(Math.max(220,Math.min(max,sidebarWidth)));
 const panel=readingPanel(),style=getComputedStyle(main),readingMinimum=520+(parseFloat(style.paddingLeft)||0)+(parseFloat(style.paddingRight)||0);
 if(sidebarPanel!==panel.key){sidebarPanel=panel.key;sidebarPanelPinned='';}
 // Opening a right inspector or fieldwork notes always borrows left sidebar space
 // to keep the central reading column generous, and restores it automatically on close.
 const automatic=!sidebarCollapsed&&!!panel.key&&sidebarPanelPinned!==panel.key;
 const collapsed=sidebarCollapsed||automatic,overlay=!!panel.key&&availableWidth-panel.width<readingMinimum;
 if(root.style.getPropertyValue('--sidebar-width')!==sidebarWidth+'px')root.style.setProperty('--sidebar-width',sidebarWidth+'px');
 root.classList.toggle('sidebar-collapsed',collapsed);root.classList.toggle('sidebar-auto-collapsed',automatic);root.classList.toggle('reading-panel-overlay',overlay);
 sidebar.hidden=collapsed;
 sidebarToggle.innerHTML='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="4" width="18" height="16" rx="2"/><path d="M9 4v16"/></svg>';
 sidebarToggle.title=collapsed?(globalThis.CorporiumI18n?.f("0ea8ce584e433b",()=>[])??'展开侧栏'):(globalThis.CorporiumI18n?.f("bf8ac5603de64d",()=>[])??'收起侧栏');sidebarToggle.setAttribute('aria-label',sidebarToggle.title);sidebarToggle.setAttribute('aria-expanded',String(!collapsed));
 resizeHandle.setAttribute('aria-valuemin','220');resizeHandle.setAttribute('aria-valuemax',String(Math.round(max)));resizeHandle.setAttribute('aria-valuenow',String(sidebarWidth));
 if(save)try{localStorage.setItem(sidebarWidthKey(),String(sidebarWidth));localStorage.setItem('corporium-sidebar-collapsed',String(sidebarCollapsed));}catch{}
 const state=[collapsed,automatic,overlay,sidebarWidth].join(':');
 if(state!==appliedSidebarState){appliedSidebarState=state;document.dispatchEvent(new CustomEvent('corporium-sidebar-layout',{detail:{collapsed,automatic}}));}
}
sidebarToggle.onclick=()=>{if(document.documentElement.classList.contains('sidebar-collapsed')){sidebarCollapsed=false;sidebarPanelPinned=sidebarPanel;}else sidebarCollapsed=true;applySidebar(true);};
resizeHandle.onpointerdown=e=>{if(e.button!==0)return;e.preventDefault();resizeHandle.setPointerCapture(e.pointerId);document.documentElement.classList.add('sidebar-dragging');};
resizeHandle.onpointermove=e=>{if(!resizeHandle.hasPointerCapture(e.pointerId))return;const railLeft=sidebar.getBoundingClientRect().left||parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--studio-rail-width'))||0;sidebarWidth=e.clientX-railLeft;applySidebar();};
function endResize(){document.documentElement.classList.remove('sidebar-dragging');applySidebar(true);}
resizeHandle.onpointerup=resizeHandle.onpointercancel=endResize;resizeHandle.onlostpointercapture=endResize;
resizeHandle.ondblclick=()=>{sidebarWidth=sidebarDefaultWidth();applySidebar(true);};
resizeHandle.onkeydown=e=>{if(['ArrowLeft','ArrowRight','Home','End'].includes(e.key)){e.preventDefault();sidebarWidth=e.key==='Home'?220:e.key==='End'?480:sidebarWidth+(e.key==='ArrowRight'?10:-10);applySidebar(true);}};
window.corporiumApplyWorkspaceSidebar=()=>{
 const scope=workspace==='dictionary'?'dictionary':'shared';
 if(scope!==sidebarScope){
  sidebarScope=scope;sidebarWidth=sidebarDefaultWidth();
  try{sidebarWidth=Number(localStorage.getItem(sidebarWidthKey()))||sidebarDefaultWidth();}catch{}
  applySidebar();
 }
};
window.addEventListener('resize',()=>applySidebar());applySidebar();
new MutationObserver(records=>{
 if(!records.some(r=>r.oldValue!==document.documentElement.getAttribute(r.attributeName))||sidebarLayoutFrame)return;
 sidebarLayoutFrame=requestAnimationFrame(()=>{sidebarLayoutFrame=0;applySidebar();});
}).observe(document.documentElement,{attributes:true,attributeOldValue:true,attributeFilter:['class','style']});
let toolbarHeightFrame=0;
new ResizeObserver(()=>{if(toolbarHeightFrame)return;toolbarHeightFrame=requestAnimationFrame(()=>{toolbarHeightFrame=0;const inBar=!!toolbar.closest('#app-bar');const next=inBar?'0px':toolbar.offsetHeight+'px';if(document.documentElement.style.getPropertyValue('--toolbar-height')!==next)document.documentElement.style.setProperty('--toolbar-height',next);});}).observe(toolbar);
window.CorporiumViewFlows.lexeme.on('after','brief-layout',async()=>{const controls=$('dictionary-example-controls');if(controls)controls.classList.toggle('brief-empty',$('corpus-examples-section')?.classList.contains('brief-empty')&&$('standalone-examples')?.classList.contains('brief-empty'));globalThis.CorporiumDictionaryEvidence?.refresh();},20);
