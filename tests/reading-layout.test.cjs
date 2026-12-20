const test=require('node:test'),assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs');
const source=fs.readFileSync('web/workspace-layout.js','utf8');
function setup(width=1036,collapsed=false){
 const classes=new Set(),styles=new Map(),saved=new Map([['corporium-sidebar-collapsed',String(collapsed)]]),events=[];
 const root={classList:{contains:k=>classes.has(k),toggle(k,v){v?classes.add(k):classes.delete(k);}},style:{getPropertyValue:k=>styles.get(k)||'',setProperty:(k,v)=>styles.set(k,v)},getAttribute:()=>null};
 const element=()=>({setAttribute(){}}),main={},sidebar=element(),sidebarToggle=element(),resizeHandle=element();
 const context=vm.createContext({innerWidth:width,sidebarWidth:260,sidebarCollapsed:collapsed,sidebar,sidebarToggle,resizeHandle,main,sidebarWidthKey:()=> 'corporium-sidebar-width',localStorage:{setItem:(k,v)=>saved.set(k,v)},getComputedStyle:n=>n===root?{getPropertyValue:k=>styles.get(k)||''}:{paddingLeft:'24px',paddingRight:'24px'},document:{documentElement:root,dispatchEvent:e=>events.push(e.detail)},CustomEvent:class{constructor(type,{detail}){this.type=type;this.detail=detail;}}});
 const start=source.indexOf('// Temporary room'),end=source.indexOf('resizeHandle.onpointerdown',start);assert.ok(start>0&&end>start);vm.runInContext(source.slice(start,end),context);
 return {context,classes,styles,saved,events,sidebar,toggle:sidebarToggle,apply:()=>context.applySidebar()};
}
test('opening an inspector borrows sidebar space without changing the saved preference and restores it on close',()=>{
 const s=setup(1440);s.apply();s.classes.add('workbench-inspecting');s.apply();assert.equal(s.sidebar.hidden,true);assert.equal(s.classes.has('sidebar-auto-collapsed'),true);assert.equal(s.saved.get('corporium-sidebar-collapsed'),'false');assert.equal(s.events.at(-1).automatic,true);
 s.classes.delete('workbench-inspecting');s.apply();assert.equal(s.sidebar.hidden,false);assert.equal(s.classes.has('sidebar-auto-collapsed'),false);assert.equal(s.saved.size,1);
});
test('explicitly opening an automatically hidden sidebar stays open until the inspector closes',()=>{
 const s=setup();s.classes.add('workbench-inspecting');s.apply();s.toggle.onclick();s.apply();assert.equal(s.sidebar.hidden,false);assert.equal(s.saved.get('corporium-sidebar-collapsed'),'false');
 s.classes.delete('workbench-inspecting');s.apply();s.classes.add('workbench-inspecting');s.apply();assert.equal(s.sidebar.hidden,true);
});
test('a user-collapsed sidebar remains collapsed after closing the inspector and can be expanded in one click',()=>{
 const s=setup(1036,true);s.apply();s.classes.add('workbench-inspecting');s.apply();s.classes.delete('workbench-inspecting');s.apply();assert.equal(s.sidebar.hidden,true);assert.equal(s.saved.get('corporium-sidebar-collapsed'),'true');
 s.classes.add('workbench-inspecting');s.apply();s.toggle.onclick();s.apply();assert.equal(s.sidebar.hidden,false);assert.equal(s.saved.get('corporium-sidebar-collapsed'),'false');
});
test('smaller windows overlay the inspector while keeping automatic sidebar collapse without rewriting preferences',()=>{
 const s=setup();s.classes.add('workbench-inspecting');s.apply();s.context.innerWidth=1440;s.apply();assert.equal(s.sidebar.hidden,true);assert.equal(s.classes.has('reading-panel-overlay'),false);assert.equal(s.saved.size,1);
 s.context.innerWidth=840;s.apply();assert.equal(s.sidebar.hidden,true);assert.equal(s.classes.has('reading-panel-overlay'),true);s.context.innerWidth=1036;s.apply();assert.equal(s.classes.has('reading-panel-overlay'),false);
});
test('fieldwork notes auto-collapse the sidebar on open and restore it on close without changing saved preferences',()=>{
 const s=setup(1280);s.context.sidebarWidth=480;s.classes.add('fieldwork-open');s.styles.set('--fieldwork-width','360px');s.apply();assert.equal(s.sidebar.hidden,true);
 s.classes.delete('fieldwork-open');s.apply();assert.equal(s.sidebar.hidden,false);assert.equal(s.saved.get('corporium-sidebar-collapsed'),'false');
});
