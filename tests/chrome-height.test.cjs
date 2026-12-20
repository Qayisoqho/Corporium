const test=require('node:test'),assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs'),source=fs.readFileSync('web/workbench.js','utf8').replace(/\r\n/g,'\n');
function setup(){
 const values=new Map(),events=[],state={visible:true,height:48,minimum:'48px',reads:0,labelWidth:75,iconWidth:32};
 const width=n=>({hidden:false,getBoundingClientRect:()=>({width:n})}),nav={measuring:false,children:[],querySelector:()=>null,setAttribute(){this.measuring=true;},removeAttribute(){this.measuring=false;}},identity=width(200),tools=width(300);
 nav.children=Array.from({length:8},()=>({hidden:false,getBoundingClientRect:()=>({width:state['chrome-nav-icons']&&!nav.measuring?state.iconWidth:state.labelWidth})}));
 const bar={clientWidth:1440,getClientRects:()=>state.visible?[{}]:[],querySelector:s=>s==='.app-identity'?identity:tools,getBoundingClientRect(){state.reads++;return {height:state.height};}},root={dataset:{},classList:{toggle(name,value){state[name]=value;}},style:{getPropertyValue:k=>values.get(k)||'',setProperty:(k,v)=>values.set(k,v),removeProperty:k=>values.delete(k)}};
 const c=vm.createContext({bar,nav,root,frame:0,getComputedStyle:n=>n===bar?{minHeight:state.minimum}:{display:'flex',fontSize:'16px',paddingLeft:'0',paddingRight:'0',columnGap:'0'},document:{dispatchEvent:e=>events.push(e.type)},Event:class{constructor(type){this.type=type;}}});
 const start=source.indexOf(' function layout(){\n  frame=0;if('),end=source.indexOf(' const resize=new ResizeObserver(schedule)',start);assert.ok(start>0&&end>start);vm.runInContext(source.slice(start,end),c);return {c,values,events,state};
}
test('a home-hidden header never replaces the CSS fallback with zero',()=>{const h=setup();h.state.visible=false;h.state.height=0;h.c.layout();assert.equal(h.state.reads,0);assert.equal(h.values.size,0);assert.equal(h.events.length,0);});
test('an unwrapped header uses the existing CSS height without waking unrelated layouts',()=>{const h=setup();h.c.layout();h.c.layout();assert.equal(h.values.size,0);assert.equal(h.events.length,0);});
test('insufficient label space shows every original icon and restores labels when the bar widens',()=>{
 const h=setup();h.c.bar.clientWidth=960;h.c.layout();assert.equal(h.state['chrome-nav-icons'],true);assert.equal(h.state['chrome-nav-wrapped'],false);
 h.c.layout();assert.equal(h.state['chrome-nav-icons'],true);assert.equal(h.state['chrome-nav-wrapped'],false);assert.equal(h.c.nav.measuring,false);
 h.c.bar.clientWidth=700;h.c.layout();assert.equal(h.state['chrome-nav-wrapped'],true);
 h.c.bar.clientWidth=1200;h.c.layout();assert.equal(h.state['chrome-nav-icons'],false);assert.equal(h.state['chrome-nav-wrapped'],false);
 assert.equal(h.events.length,0);
});
test('label widths are remeasured while icons are active, including font changes without a window resize',()=>{
 const h=setup();h.c.bar.clientWidth=960;h.c.layout();assert.equal(h.state['chrome-nav-icons'],true);
 h.state.labelWidth=40;h.c.layout();assert.equal(h.state['chrome-nav-icons'],false);
 h.state.labelWidth=100;h.c.layout();assert.equal(h.state['chrome-nav-icons'],true);assert.equal(h.c.nav.measuring,false);
});
test('the label threshold remains stable through repeated measurements at the available-width boundary',()=>{
 const h=setup();h.c.bar.clientWidth=1100;for(let i=0;i<8;i++){h.c.layout();assert.equal(h.state['chrome-nav-icons'],false);}
 h.c.bar.clientWidth=1098;for(let i=0;i<8;i++){h.c.layout();assert.equal(h.state['chrome-nav-icons'],true);assert.equal(h.state['chrome-nav-wrapped'],false);}
});
test('wrapped and restored headers notify once and keep the original fractional-pixel rounding',()=>{const h=setup();h.state.height=96;h.c.layout();assert.equal(h.values.get('--app-bar-measured-height'),'96px');h.c.layout();assert.equal(h.events.length,1);h.state.height=48;h.c.layout();assert.equal(h.values.size,0);assert.equal(h.events.length,2);h.state.height=43.2;h.state.minimum='43.2px';h.c.layout();assert.equal(h.values.get('--app-bar-measured-height'),'44px');});

test('Studio owns its chrome measurement without running the legacy navigation layout',()=>{const h=setup();h.c.root.dataset.studio='true';h.c.layout();assert.equal(h.state.reads,0);assert.equal(h.values.size,0);assert.equal(h.c.nav.measuring,false);});
