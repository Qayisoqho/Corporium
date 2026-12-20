/* Sentence-level media alignment. Corpus text is edited by the existing inline editor. */
(()=>{
const panel=document.createElement('section');panel.id='timeline-workspace';panel.hidden=true;main.append(panel);
const tab=document.createElement('button');tab.id='workspace-timeline';tab.textContent=(globalThis.CorporiumI18n?.f("e0d901b95fde6e",()=>[])??'时间轴');tab.setAttribute('aria-pressed','false');$('workspace-analysis').before(tab);
let sid=null,data=null,selectedInterval=null,pendingEntry=null,pendingPage=1,from=0,span=60000,head=0,request=0,assetId=null,usingProxy=false,loop=false,job=null,importMode='create',importSnapshot=null,importPlan=null,importDescriptor=null,gesture=null;
const remembered=new Map(),waveJobs=new Set();let waveGain=1;let wave=null,waveOverview=null,waveLoading=false,waveAgain=false;const waveCache=new CorporiumWaveform.Cache();let dirtyInterval=false,draftInterval=null,flushTime=null,timeSave=null;window.corporiumTimelineDirty=()=>dirtyInterval&&!draftInterval;
window.corporiumTimelineContextDirty=()=>Boolean(dirtyInterval||timeSave);
// One in-flight save; subsequent edits are drained before navigation continues.
async function flushIntervalTime(){if(timeSave)return timeSave;if(!dirtyInterval||draftInterval||!flushTime)return;const run=flushTime;timeSave=(async()=>{try{await run();}catch(e){const status=$('tl-time-save-state');if(status){status.textContent=(globalThis.CorporiumI18n?.f("6876db07ae95ac",()=>[])??'未保存，请修正时间后重试');status.dataset.error='true';}throw e;}finally{timeSave=null;}})();return timeSave;}
window.corporiumFlushTimeline=flushIntervalTime;
const releasedPointers=new Set();document.addEventListener('pointerdown',e=>releasedPointers.clear(),true);document.addEventListener('pointerup',e=>releasedPointers.add(e.pointerId),true);document.addEventListener('pointercancel',e=>releasedPointers.add(e.pointerId),true);
const sec=n=>(n/1000).toFixed(3),time=n=>{const sign=n<0?'−':'';n=Math.abs(n)/1000;return sign+Math.floor(n/60)+':'+(n%60).toFixed(2).padStart(5,'0');};
const waveTime=n=>{const digits=span<1000?4:span<10000?3:2,sign=n<0?'−':'';n=Math.round(Math.abs(n)/1000*10**digits)/10**digits;return sign+Math.floor(n/60)+':'+(n%60).toFixed(digits).padStart(3+digits,'0');};
const call=(path,body)=>{
 if(body&&window.corporiumRunTask&&['text-order','interval','delete-interval','split','merge'].includes(path)&&(path==='text-order'||data?.auto_order_texts?.length)){
  return window.corporiumRunTask('operation',{language:body._language||activeLanguage,operation:'timeline-'+path,body},(globalThis.CorporiumI18n?.f("54a69608231c41",()=>[])??'按时间轴更新文本句序'));
 }
 if(!body&&path.startsWith('detail?')&&window.corporiumRunTask){
  const params=Object.fromEntries(new URLSearchParams(path.split('?')[1]));
  if(params.complete==='1')return window.corporiumRunTask('timeline',params,(globalThis.CorporiumI18n?.f("97975d39b30c71",()=>[])??'加载时间轴'));
 }
 return originalApi('timeline-'+path,body);
};
const safeTL=fn=>async(...args)=>{if(args[0]?.type==='submit')args[0].preventDefault();try{$('tl-error').textContent='';if(!(args[0]?.type==='keydown'&&args[0]?.target?.closest('input,textarea,select,[contenteditable]')))await flushIntervalTime();await fn(...args);}catch(e){$('tl-error').textContent=e.message;}};
const tlIcons={"play": "<polygon points=\"7 5 19 12 7 19 7 5\" fill=\"currentColor\" stroke=\"currentColor\" stroke-width=\"1.4\"/>", "pause": "<rect x=\"6.5\" y=\"5\" width=\"3.5\" height=\"14\" rx=\"1\" fill=\"currentColor\" stroke=\"none\"/><rect x=\"14\" y=\"5\" width=\"3.5\" height=\"14\" rx=\"1\" fill=\"currentColor\" stroke=\"none\"/>", "region": "<line x1=\"4\" y1=\"5\" x2=\"4\" y2=\"19\"/><line x1=\"20\" y1=\"5\" x2=\"20\" y2=\"19\"/><polygon points=\"9.5 7.5 16.5 12 9.5 16.5 9.5 7.5\" fill=\"currentColor\" stroke=\"currentColor\" stroke-width=\"1.2\"/>", "loop": "<polyline points=\"17 2 21 6 17 10\"/><path d=\"M3 11V9a4 4 0 0 1 4-4h14\"/><polyline points=\"7 22 3 18 7 14\"/><path d=\"M21 13v2a4 4 0 0 1-4 4H3\"/>", "sound": "<polygon points=\"11 5 6 9 2 9 2 15 6 15 11 19 11 5\"/><path d=\"M15.54 8.46a5 5 0 0 1 0 7.07\"/><path d=\"M19.07 4.93a10 10 0 0 1 0 14.14\"/>", "mute": "<polygon points=\"11 5 6 9 2 9 2 15 6 15 11 19 11 5\"/><line x1=\"22\" y1=\"9\" x2=\"16\" y2=\"15\"/><line x1=\"16\" y1=\"9\" x2=\"22\" y2=\"15\"/>", "follow": "<circle cx=\"12\" cy=\"12\" r=\"6.5\"/><line x1=\"12\" y1=\"2.5\" x2=\"12\" y2=\"6.5\"/><line x1=\"12\" y1=\"17.5\" x2=\"12\" y2=\"21.5\"/><line x1=\"2.5\" y1=\"12\" x2=\"6.5\" y2=\"12\"/><line x1=\"17.5\" y1=\"12\" x2=\"21.5\" y2=\"12\"/>"};
const tlIcon=name=>`<svg data-studio-svg="1" class="studio-tl-svg" viewBox="0 0 24 24" aria-hidden="true" focusable="false" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round">${tlIcons[name]}</svg>`;
function transportIcon(id,name,label,pressed){const b=$(id);if(b.dataset.icon!==name){b.innerHTML=tlIcon(name);b.dataset.icon=name;}if(b.classList.contains('studio-tl-tip'))b.dataset.studioTip=label;else b.title=label;b.setAttribute("aria-label",label);if(pressed!==undefined)b.setAttribute("aria-pressed",String(pressed));}
panel.innerHTML=(globalThis.CorporiumI18n?.f("1783e93626eadd",()=>[tlIcon('play'),tlIcon('region'),tlIcon('loop'),tlIcon('sound'),tlIcon('follow')])??`<div class="tl-heading"><h1>时间轴</h1><div class="tl-controls"><button id="tl-manage" title="打开时间轴管理">管理时间轴</button><strong id="tl-session-name"></strong><button id="tl-new">＋ 导入媒体</button><button id="tl-replace">换源 / 重新定位</button></div></div><p id="tl-error" class="tl-error" role="alert"></p><div id="tl-empty" class="tl-empty">请选择一种语言，在「管理时间轴」中新建时间轴，也可以直接导入媒体。</div><div id="tl-content" hidden><div class="tl-layout"><div class="tl-sidebar"><div><video id="tl-media" playsinline preload="metadata"></video><div id="tl-source" class="tl-source-info"></div><button id="tl-proxy">生成 / 使用兼容副本</button><div id="tl-job" class="tl-job" role="status"></div><button id="tl-cancel-job" hidden>取消处理</button></div><div><h3>待对齐句子</h3><select id="tl-text" aria-label="待对齐文本"><option value="">全部文本</option></select><p class="tl-muted">先选一句，再拖选时间，点击轨道工具栏 ✓ 创建区间。</p><div id="tl-pending" class="tl-pending"></div><div class="tl-pages"><button id="tl-prev">上一页</button><span id="tl-pages"></span><button id="tl-next">下一页</button></div><button id="tl-new-sentence">＋ 新建待对齐句子</button></div></div><div class="tl-divider" data-tl-resize="sidebar" role="separator" aria-label="调整左右面板宽度" aria-orientation="vertical" tabindex="0"></div><div class="tl-stage"><div class="tl-toolbar" role="group" aria-label="播放与时间轴操作"><div class="tl-tool-group"><button id="tl-play" class="tl-transport-icon" title="播放" aria-label="播放">${tlIcon('play')}</button><button id="tl-play-region" class="tl-transport-icon" title="播放选中区间" aria-label="播放选中区间">${tlIcon('region')}</button><button id="tl-loop" class="tl-transport-icon" title="循环选中" aria-label="循环选中" aria-pressed="false">${tlIcon('loop')}</button><output id="tl-clock">0:00.00</output><select id="tl-speed" title="播放速度" aria-label="播放速度"><option value="0.5">0.5×</option><option value="0.75">0.75×</option><option value="1" selected>1×</option><option value="1.25">1.25×</option><option value="1.5">1.5×</option><option value="2">2×</option></select></div><div class="tl-tool-group"><button id="tl-mute" class="tl-transport-icon" title="静音" aria-label="静音" aria-pressed="false">${tlIcon('sound')}</button><input id="tl-volume" type="range" min="0" max="1" step="0.01" value="0.3" title="音量" aria-label="音量"><output id="tl-volume-label">30%</output></div><div class="tl-tool-group"><button id="tl-window-back" title="后退 2 秒" aria-label="后退 2 秒">←</button><select id="tl-span" title="时间轴显示范围" aria-label="时间轴显示范围"><option value="10000">10 秒</option><option value="30000">30 秒</option><option value="60000" selected>1 分钟</option><option value="300000">5 分钟</option><option value="1800000">30 分钟</option></select><button id="tl-window-next" title="前进 2 秒" aria-label="前进 2 秒">→</button><button id="tl-follow" class="tl-transport-icon" title="定位播放头" aria-label="定位播放头">${tlIcon('follow')}</button></div><div class="tl-tool-group"><label title="区间边界吸附；按住 Alt 临时关闭"><input id="tl-snap" type="checkbox" checked>吸附</label><button id="tl-commit" class="primary" title="确认当前区间时间" aria-label="确认插入或保存区间" disabled>✓ 确认区间</button><button id="tl-create-child" title="用选区为当前句子创建语言片段或事件">＋ 子标注</button><button id="tl-add-track" title="添加轨道">＋ 轨道</button></div></div><div class="tl-scroll-axes"><div id="tl-ruler" class="tl-ruler"></div><div class="tl-wave-row"><div class="tl-track-title tl-wave-title"><span>音频波形</span><label class="tl-wave-zoom"><input id="tl-wave-gain" type="range" min="0" max="1000" step="1" value="0" aria-label="波形纵向放大" title="波形纵向放大：1×（仅显示）"><output id="tl-wave-gain-label">1×</output></label></div><div class="tl-wave-layer"><canvas id="tl-wave" class="tl-wave" width="1200" height="110"></canvas><div id="tl-wave-head" class="tl-playhead"></div><div class="tl-range-highlight" hidden></div></div></div><div class="tl-axis-resize" data-tl-resize="wave" role="separator" aria-label="调整波形高度" aria-orientation="horizontal" tabindex="0"></div><div id="tl-tracks"></div></div><div class="tl-pan-row"><span>横向浏览</span><input id="tl-pan" type="range" min="0" max="1000" step="1" value="0" aria-label="横向浏览时间轴"><output id="tl-pan-label"></output><button id="tl-zoom-out" title="横向缩小（Ctrl＋滚轮）" aria-label="横向缩小">−</button><button id="tl-zoom-in" title="横向放大（Ctrl＋滚轮）" aria-label="横向放大">＋</button></div><div class="tl-status-row"><p id="tl-range-note" class="tl-muted"></p><output id="tl-selection-label" class="tl-selection-label"></output><span class="tl-status-help" title="拖动中部移动区间，拖动两端调整边界；同轨禁止碰撞。Alt 临时关闭吸附；Shift＋滚轮水平滚动；Ctrl＋滚轮横向缩放。">拖中部移动，两端调边界；同轨禁止碰撞 · Alt 暂停吸附 · Shift＋滚轮水平滚动 · Ctrl＋滚轮缩放</span></div></div></div><div class="tl-height-divider" data-tl-resize="upper" role="separator" aria-label="调整上半部分高度" aria-orientation="horizontal" tabindex="0"></div><section id="tl-editor" class="tl-editor"><p>选择一个区间，在这里编辑时间与句子标注。</p></section></div>`);
// Keep the existing controls and handlers while arranging a track-first workspace.
const interactionHelp=panel.querySelector('.tl-status-help');interactionHelp.textContent=globalThis.CorporiumI18n?.ui('操作帮助','Interaction help')??'操作帮助';interactionHelp.tabIndex=0;interactionHelp.setAttribute('aria-label',interactionHelp.title);
for(const id of ['tl-window-back','tl-window-next'])$(id).classList.add('tl-transport-icon','ui-icon-button');
const candidatePanel=panel.querySelector('.tl-sidebar>div:last-child');candidatePanel.id='tl-candidates';
const videoPanel=panel.querySelector('.tl-sidebar>div:first-child');videoPanel.id='tl-video-panel';
const sideTools=panel.querySelector('.tl-heading .tl-controls');sideTools.id='tl-side-tools';
const title=panel.querySelector('.tl-heading h1');$('tl-session-name').remove();title.id='tl-session-name';
const navigation=document.createElement('div');navigation.id='tl-navigation';navigation.append(sideTools,candidatePanel);panel.append(navigation);
const lower=document.createElement('div');lower.className='tl-lower';
const divider=panel.querySelector('.tl-divider');divider.setAttribute('aria-label',(globalThis.CorporiumI18n?.f("6a238169aaf288",()=>[])??'调整例句与视频宽度'));
const videoToggle=document.createElement('button');videoToggle.id='tl-video-toggle';videoToggle.title=(globalThis.CorporiumI18n?.f("09432fd9aeb114",()=>[])??'收起或展开视频');videoToggle.setAttribute('aria-label',(globalThis.CorporiumI18n?.f("24ccadb284a78b",()=>[])??'收起或展开视频'));
videoPanel.classList.add('tl-video-panel');videoPanel.prepend(videoToggle);
const mediaDetails=document.createElement('details');mediaDetails.className='tl-media-details';mediaDetails.innerHTML=(globalThis.CorporiumI18n?.f("fbced6c42476f3",()=>[])??'<summary>媒体信息与兼容</summary>');for(const id of ['tl-source','tl-proxy','tl-job','tl-cancel-job'])mediaDetails.append($(id));videoPanel.append(mediaDetails);
$('tl-editor').before(lower);lower.append($('tl-editor'),divider,videoPanel);panel.querySelector('.tl-sidebar').remove();
for(const [id,icon,label] of [['tl-manage','list',(globalThis.CorporiumI18n?.f("01c0b34cd922d5",()=>[])??'管理时间轴')],['tl-new','plus',(globalThis.CorporiumI18n?.f("4eaea324f0e729",()=>[])??'导入媒体')],['tl-replace','refresh',(globalThis.CorporiumI18n?.f("11941b8bb42cfb",()=>[])??'换源 / 重新定位')],['tl-commit','check',(globalThis.CorporiumI18n?.f("cbad8d9a866ed7",()=>[])??'确认插入或保存区间')]]){const b=$(id);b.innerHTML=uiIcon(icon);b.classList.add('ui-icon-button');b.title=label;b.setAttribute('aria-label',label);sideTools.append(b);}
candidatePanel.querySelector('.tl-muted').textContent=(globalThis.CorporiumI18n?.f("2f495269f150fa",()=>[])??'选句、拖选时间，再点击上方 ✓。');
const textOrderPanel=document.createElement('div');textOrderPanel.className='tl-text-order';textOrderPanel.innerHTML=(globalThis.CorporiumI18n?.f("60a32fec4a8401",()=>[])??'<label title="每篇文本选择一条时间轴；同句多区间取最早起点，同起点保持原有顺序，未对齐句子放在末尾。"><input id="tl-text-order" type="checkbox" disabled>按时间轴自动排序</label>');$('tl-text').after(textOrderPanel);
let textOrderState=null,textOrderSequence=0;
async function refreshTextOrder(){
 const seq=++textOrderSequence,id=sid,tid=$('tl-text').value,lid=activeLanguage,check=$('tl-text-order');
 textOrderState=null;check.disabled=true;check.checked=false;check.title=(globalThis.CorporiumI18n?.f("df3430a8343570",()=>[])??'选择具体文本后可设置。');
 if(!id||!tid||tid==='@independent')return;
 const state=await call('text-order?'+new URLSearchParams({id,text_id:tid}));
 if(seq!==textOrderSequence||id!==sid||tid!==$('tl-text').value||lid!==activeLanguage)return;
 textOrderState=state;check.disabled=false;check.checked=state.enabled;
 check.title=state.enabled?(globalThis.CorporiumI18n?.f("d8eee8e062986c",()=>[])??'句号随本时间轴的对齐更新并保存。'):state.binding?(globalThis.CorporiumI18n?.f("8c801a6f972a34",()=>[state.session_name])??'当前按「'+state.session_name+'」排序；开启将改用本时间轴。'):(globalThis.CorporiumI18n?.f("8efa2f43326827",()=>[])??'开启时重排并保存句号，可撤销。');
}
$('tl-text-order').onchange=async()=>{
 const state=textOrderState,id=sid,enabled=$('tl-text-order').checked;if(!state)return;
 $('tl-text-order').disabled=true;
 try{
  await noDraft();if(id!==sid||state.text_id!==$('tl-text').value)throw Error((globalThis.CorporiumI18n?.f("799589465f373d",()=>[])??'时间轴或文本已切换，请重新设置'));
  await call('text-order',{id,revision:data.session.revision,text_id:state.text_id,binding:state.binding,enabled});
  await refreshUndo();await loadTexts();$('tl-editor').dataset.intervalKey='';document.dispatchEvent(new Event('corporium-alignment-changed'));if(id===sid)await load();
 }catch(error){$('tl-error').textContent=error.message;await refreshTextOrder().catch(()=>{});}
};
// Project-wide waveform budgets; the browser receives one quarter of the total.
let waveSettingsPromise=null,waveBudgetRevision=-1;
function applyWaveBudget(value){
 const revision=Number(value?.settings_revision)||0;
 if(!Number.isFinite(value?.browser_bytes)||revision<waveBudgetRevision)return;
 waveBudgetRevision=revision;waveCache.setBudget(value.browser_bytes);
 if(![...waveCache.values()].includes(wave))wave=null;
}
async function ensureWaveSettings(){
 if(!waveSettingsPromise)waveSettingsPromise=call('wave-settings').then(value=>{applyWaveBudget(value);return value;}).catch(error=>{waveSettingsPromise=null;throw error;});
 return waveSettingsPromise;
}
const waveSettingsButton=document.createElement('button');waveSettingsButton.id='tl-wave-settings';waveSettingsButton.classList.add('ui-icon-button');waveSettingsButton.innerHTML=uiIcon('settings');waveSettingsButton.title=(globalThis.CorporiumI18n?.f("9104e82043b06b",()=>[])??'波形与缓存');waveSettingsButton.setAttribute('aria-label',(globalThis.CorporiumI18n?.f("154604742bf6cd",()=>[])??'波形与缓存'));panel.querySelector('.tl-wave-title').append(waveSettingsButton);
const waveStatus=document.createElement('span');waveStatus.id='tl-wave-state';waveStatus.hidden=true;waveStatus.setAttribute('role','status');panel.querySelector('.tl-wave-layer').append(waveStatus);
makeDialog('tl-wave-settings-dialog',(globalThis.CorporiumI18n?.f("d326d280ac273a",()=>[])??`<h2>波形与缓存</h2><form id="tl-wave-settings-form"><div class="tl-cache-fields"><label>波形内存预算（MB）<input id="tl-wave-memory" type="number" min="16" max="4096" step="1" required></label><label>磁盘缓存上限（MB）<input id="tl-wave-disk" type="number" min="64" max="65536" step="1" required></label></div><p class="tl-muted">默认 128 MB 内存、2048 MB 磁盘（2 GB）。按当前缩放自动读取原采样率的分声道细节。</p><p class="tl-muted">此预算限制波形缓存；程序运行和媒体解码还会使用额外内存。达到磁盘上限时，优先清理久未使用的细节，之后可重新生成。</p><output id="tl-wave-usage"></output><p id="tl-wave-settings-error" role="alert"></p><div class="tl-controls"><button type="submit" class="primary">保存</button><button type="button" id="tl-wave-defaults">恢复默认</button></div></form>`));
function showWaveSettings(value){applyWaveBudget(value);$('tl-wave-memory').value=value.memory_mb;$('tl-wave-disk').value=value.disk_mb;$('tl-wave-usage').textContent=(globalThis.CorporiumI18n?.f("ae18103f380139",()=>[((value.memory_bytes+waveCache.bytes)/1024**2).toFixed(1),(value.disk_bytes/1024**2).toFixed(1)])??'内存缓存 '+((value.memory_bytes+waveCache.bytes)/1024**2).toFixed(1)+' MB · 磁盘 '+(value.disk_bytes/1024**2).toFixed(1)+' MB');}
waveSettingsButton.onclick=safeTL(async()=>{$('tl-wave-settings-error').textContent='';showWaveSettings(await call('wave-settings'));$('tl-wave-settings-dialog').showModal();});
$('tl-wave-defaults').onclick=()=>{$('tl-wave-memory').value=128;$('tl-wave-disk').value=2048;};
$('tl-wave-settings-form').onsubmit=async event=>{
 event.preventDefault();const submit=$('tl-wave-settings-dialog').querySelector('button[type=submit]');submit.disabled=true;
 try{const value=await call('wave-settings',{memory_mb:Number($('tl-wave-memory').value),disk_mb:Number($('tl-wave-disk').value)});waveSettingsPromise=Promise.resolve(value);applyWaveBudget(value);if(![...waveCache.values()].includes(wave))wave=null;showWaveSettings(value);$('tl-wave-settings-dialog').close();if(assetId)void loadWave();}
 catch(error){$('tl-wave-settings-error').textContent=error.message;}finally{submit.disabled=false;}
};
const missingNotified=new Set();
makeDialog('tl-missing-dialog',(globalThis.CorporiumI18n?.f("b13484fcafcfd6",()=>[])??'<h2>媒体无法链接</h2><p id="tl-missing-message"></p><p>对齐区间和语料会保留。重新链接后可确认保持时间点或整体平移。</p><div class="tl-controls"><button id="tl-missing-skip">暂不链接</button><button id="tl-missing-relink" class="primary">重新链接文件</button></div>'));
$('tl-missing-skip').onclick=()=>$('tl-missing-dialog').close();
$('tl-missing-relink').onclick=safeTL(()=>{$('tl-missing-dialog').close();openImport('replace');});
function missingMedia(){const key=sid+':'+data.media.id;if(workspace!=='timeline'||missingNotified.has(key))return;missingNotified.add(key);$('tl-missing-message').textContent=data.media.name+'：'+data.media.unavailable;$('tl-missing-dialog').showModal();}
async function textOptions(value=''){const lid=activeLanguage,ts=await api('texts');if(lid!==activeLanguage)return;$('tl-text').replaceChildren(new Option((globalThis.CorporiumI18n?.f("8c095e8e4899f2",()=>[])??'全部文本'),''),new Option((globalThis.CorporiumI18n?.f("08e41f6f10bf41",()=>[])??'独立例句库'),'@independent'),...ts.filter(t=>t.language_id===lid).map(t=>new Option(t.title,t.id)));$('tl-text').value=[...$('tl-text').options].some(o=>o.value===value)?value:'';}
const lowerHandle=document.createElement('div');lowerHandle.className='tl-height-divider';lowerHandle.dataset.tlResize='lower';lowerHandle.setAttribute('role','separator');lowerHandle.setAttribute('aria-label',(globalThis.CorporiumI18n?.f("ddc1b91ff4efd0",()=>[])??'调整例句与视频区域高度'));lowerHandle.setAttribute('aria-orientation','horizontal');lowerHandle.tabIndex=0;lower.after(lowerHandle);
// Recenter only when editing or using the interval rail, never when browsing the viewport.
function revealSelected(){const i=currentInterval();if(!i||i.start_ms>=from&&i.end_ms<=from+span)return;from=Math.max(data.extent[0],i.start_ms-Math.max(0,(span-(i.end_ms-i.start_ms))/2));[from,span]=TimelineGeometry.viewport(from,span,data.extent);request++;renderTracks();void safeTL(load)();remember();}
$('tl-editor').addEventListener('click',e=>{if(e.target.closest('.tl-edit-rail,[data-inline-start],[data-inline-save],[data-inline-cancel]')||e.target.closest('.editable-example')?.querySelector('[data-inline-save]'))revealSelected();},true);
$('tl-editor').addEventListener('input',revealSelected,true);
$('tl-editor').addEventListener('wheel',e=>{const body=e.target.closest('.tl-editor-body');if(!body||e.ctrlKey||body.scrollHeight<=body.clientHeight+1)return;e.preventDefault();body.scrollTop+=e.deltaY*(e.deltaMode===1?16:e.deltaMode===2?body.clientHeight:1);},{passive:false});
new MutationObserver(()=>{$('tl-commit').disabled=!$('tl-start');}).observe($('tl-editor'),{childList:true,subtree:true});
function clearSentence(){flushTime=null;dirtyInterval=false;draftInterval=null;pendingEntry=null;selectedInterval=null;queueMicrotask(refreshTimelineVolume);panel.querySelectorAll('.tl-block').forEach(b=>b.classList.remove('selected'));$('tl-pending').querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed','false'));$('tl-editor').replaceChildren();}
const media=$('tl-media');media.volume=1;const boundedPlayer=new RangePlayback(media,()=>{head=Math.round(media.currentTime*1000);updateHead();});let timeSelection=null,selectionSession=null,rangeGesture=null;document.addEventListener('corporium-playback-start',e=>{if(e.detail!==media)boundedPlayer.stop();});
const volumeRoot=$('tl-volume').parentElement;volumeRoot.replaceChildren();
let playingVolumeContext=null;
function timelineVolumeContext(){const i=currentInterval(),range=timeSelection||(loop&&i?[i.start_ms,i.end_ms]:null);return window.CorporiumVolume.timelineContext(i,range,sid);}
const refreshTimelineVolume=window.CorporiumVolume.mountInline(volumeRoot,()=>!media.paused&&playingVolumeContext?playingVolumeContext:timelineVolumeContext());
media.addEventListener('pause',refreshTimelineVolume);

function currentInterval(){return data?.intervals.find(i=>i.id===selectedInterval)||(data?.selected_interval?.id===selectedInterval?data.selected_interval:null);}
window.corporiumTimelineHasSelectedInterval=()=>!!selectedInterval;
globalThis.CorporiumI18n?.registerView('timeline',{
 capture(){remember();return remembered.get(activeLanguage)||null;},
 async restore(saved){if(!saved)return;remembered.set(activeLanguage,saved);sid=saved.sid;from=saved.from;span=saved.span;head=saved.head;selectedInterval=saved.selectedInterval;pendingEntry=saved.pendingEntry;pendingPage=saved.page;$('tl-text').value=saved.text;await list();}
});
function remember(){if(sid)remembered.set(activeLanguage,{sid,from,span,head,selectedInterval,pendingEntry,text:$('tl-text').value,page:pendingPage});}
function timelineHasSentenceDraft(){return [...inlineDrafts.values()].some(d=>d.workspace==='timeline'||!d.workspace&&d.host?.closest('#timeline-workspace'));}
async function noDraft(){await flushIntervalTime();window.discardEmptySentenceDrafts?.();if(dirtyInterval&&!draftInterval)throw Error((globalThis.CorporiumI18n?.f("69377f53a079dc",()=>[])??'时间尚未保存，请修正起止时间后重试。'));if(timelineHasSentenceDraft())throw Error((globalThis.CorporiumI18n?.f("4e9b4bd8473f22",()=>[])??'请先保存或取消正在编辑的句子标注。'));}
window.CorporiumTimeline={async openInterval(target){await noDraft();if(activeLanguage!==target.language_id)await switchLanguage(target.language_id);await setWorkspace('timeline');media.pause();sid=target.session_id;selectedInterval=target.interval_id;pendingEntry=null;from=target.start_ms-500;span=Math.max(5000,target.end_ms-target.start_ms+1000);head=target.start_ms;assetId=null;if(target.text_id)$('tl-text').value=target.text_id;await list();seek(target.start_ms);$('tl-editor').scrollIntoView({block:'nearest'});}};
async function list(){return window.CorporiumViews?window.CorporiumViews.run('timeline',listContent):listContent();}
async function listContent(){const lid=activeLanguage,rows=await call('list');if(lid!==activeLanguage)return;const old=sid;sid=rows.some(r=>r.id===old)?old:rows[0]?.id||null;$('tl-session-name').textContent=rows.find(r=>r.id===sid)?.name||(globalThis.CorporiumI18n?.f("7b6ac8012e38e1",()=>[])??'尚无时间轴');$('tl-empty').hidden=!!sid;$('tl-content').hidden=!sid;$('tl-replace').disabled=!sid;if(!sid){$('tl-pending').replaceChildren();$('tl-pages').textContent='0/0';$('tl-prev').disabled=$('tl-next').disabled=true;pendingEntry=selectedInterval=null;draftInterval=null;dirtyInterval=false;$('tl-editor').innerHTML=(globalThis.CorporiumI18n?.f("3b36fd0ff4bba2",()=>[])??'<p>选择一个区间开始编辑。</p>');data=null;media.pause();media.removeAttribute('src');media.load();assetId=null;return;}await load();}
async function load(){return window.CorporiumViews?window.CorporiumViews.run('timeline',loadContent):loadContent();}
async function loadContent(){if(!sid)return;const seq=++request,lid=activeLanguage,id=sid;const fonts=window.corporiumPrepareFonts?.();const fresh=await call('detail?'+new URLSearchParams({id,complete:1,start:Math.round(from),end:Math.round(from+span),selected_interval:selectedInterval||''}));await fonts;if(seq!==request||lid!==activeLanguage||id!==sid)return;data=fresh;refreshTimelineVolume();const bounded=TimelineGeometry.viewport(from,span,data.extent);if(bounded[0]!==from||bounded[1]!==span){[from,span]=bounded;return load();}if(selectionSession!==sid){selectionSession=sid;timeSelection=null;boundedPlayer.stop();}$('tl-session-name').textContent=data.session.name;syncSpan();renderTracks();if(!data.media||data.media.unavailable){assetId=null;wave=null;waveOverview=null;waveCache.clear();waveStatus.hidden=true;media.pause();media.removeAttribute('src');media.load();media.hidden=true;$('tl-source').textContent=data.media?.unavailable?(globalThis.CorporiumI18n?.f("475afae2cb0ecd",()=>[])??'媒体无法链接，可重新定位；对齐区间保留。'):(globalThis.CorporiumI18n?.f("f73b4c778d615b",()=>[])??'尚未导入媒体，可先标注时间区间。');if(data.media?.unavailable)missingMedia();$('tl-job').textContent='';drawWave();}else if(assetId!==data.media.id){assetId=data.media.id;usingProxy=false;wave=null;waveOverview=null;waveCache.clear();setSource();startWave();}else await loadWave();for(const id of ['tl-play','tl-play-region','tl-proxy'])$(id).disabled=!data.media||!!data.media.unavailable;$('tl-new').title=data.media?(globalThis.CorporiumI18n?.f("7d1306170b2aa6",()=>[])??'导入新媒体'):(globalThis.CorporiumI18n?.f("52b0c88000b2b5",()=>[])??'导入媒体');$('tl-replace').hidden=!data.media;$('tl-replace').title=(globalThis.CorporiumI18n?.f("ad469cc6d914f9",()=>[])??'换源 / 重新定位');await pending();if(selectedInterval){const i=currentInterval();if(!$('tl-editor').querySelector('.tl-edit-layout')||$('tl-editor').dataset.intervalKey!==intervalKey(i))await editor();}else if(!dirtyInterval&&!pendingEntry&&![...inlineDrafts.values()].some(d=>d.isNew&&d.workspace==='timeline'))$('tl-editor').innerHTML=(globalThis.CorporiumI18n?.f("801c56fcf5d33d",()=>[])??'<p>选择一个区间，在这里编辑时间与句子标注。</p>');remember();}
function mediaURL(){const q=new URLSearchParams({asset:assetId,proxy:String(usingProxy)});if(typeof desktopProjectStamp==='string')q.set('project',desktopProjectStamp);return '/api/timeline-file?'+q;}
function setSource(){media.pause();media.src=mediaURL();media.load();const m=data.media;media.hidden=!m.metadata.streams.some(s=>s.type==='video');$('tl-source').textContent=m.name+' · '+time(m.metadata.duration_ms)+(usingProxy?(globalThis.CorporiumI18n?.f("1331d3cda8b58b",()=>[])??' · 兼容副本'):'');$('tl-job').textContent='';}
media.onloadedmetadata=()=>{if(head>=0&&head<=media.duration*1000)media.currentTime=head/1000;if(data?.media?.metadata.streams.some(s=>s.type==='video')&&!media.videoWidth&&!usingProxy)$('tl-job').textContent=(globalThis.CorporiumI18n?.f("3bf0ee150509f4",()=>[])??'该视频没有输出画面，请生成兼容副本。');};
media.onerror=()=>{if(!assetId)return;$('tl-job').textContent=(globalThis.CorporiumI18n?.f("e9e2888dc86f45",()=>[])??'不能直接播放，或文件已移动或改变。可尝试兼容副本，或使用换源重新定位。');};
async function watchJob(id,status){let r;do{r=await call('job?id='+encodeURIComponent(id));status?.(r);if(r.state==='error')throw Error(r.message);if(r.state!=='done')await new Promise(resolve=>setTimeout(resolve,650));}while(r.state!=='done');return r.result;}
async function startWave(){
 const id=sid,mid=assetId,lid=activeLanguage,key=lid+':'+mid;if(waveJobs.has(key))return;waveJobs.add(key);
 const current=()=>mid===assetId&&lid===activeLanguage;
 if(current()){waveStatus.hidden=false;waveStatus.textContent=(globalThis.CorporiumI18n?.f("80ef8c7788edb1",()=>[])??'准备波形…');waveStatus.title='';}
 try{
  await ensureWaveSettings();const r=await call('prepare',{id,kind:'wave'});
  await watchJob(r.job,j=>{if(current()){$('tl-job').textContent=j.message+' '+Math.round(j.progress)+'%';waveStatus.textContent=j.state==='done'?'':j.message+' '+Math.round(j.progress)+'%';}});
  if(current()){wave=null;waveOverview=null;waveCache.clear();waveStatus.hidden=true;await loadWave();}
 }catch(error){if(current()){$('tl-job').textContent=error.message;waveStatus.hidden=false;waveStatus.textContent=(globalThis.CorporiumI18n?.f("7c00fe94e12c78",()=>[])??'波形暂不可用');waveStatus.title=error.message;}}
 finally{waveJobs.delete(key);}
}
async function loadWave(){
 if(!sid||!data?.media||data.media.unavailable)return;
 if(waveLoading){waveAgain=true;return;}waveLoading=true;waveAgain=false;
 const id=sid,mid=assetId,lid=activeLanguage,a=from,z=from+span,pixels=Math.min(8192,$('tl-wave').width||1200),key=mid+':'+a+':'+z+':'+pixels;
 const current=()=>id===sid&&mid===assetId&&lid===activeLanguage;
 try{
  if(!waveOverview){const overview=CorporiumWaveform.decode(await call('wave?'+new URLSearchParams({id,start:0,end:data.media.metadata.duration_ms,pixels:2000,compact:1})));if(!current())return;if(overview.ready){waveOverview=overview;waveCache.setOverview(overview);drawWave();}else{void startWave();return;}}
  if(waveCache.has(key)){wave=waveCache.get(key);drawWave();return;}
  const r=CorporiumWaveform.decode(await call('wave?'+new URLSearchParams({id,start:a,end:z,pixels,compact:1})));
  if(!current())return;
  if(r.ready){applyWaveBudget(r);waveCache.set(key,r);if(a===from&&z===from+span){wave=r;drawWave();}else if(![...waveCache.values()].includes(wave))wave=null;}
  else{wave=waveOverview=null;waveCache.clear();void startWave();}
 }catch(e){if(current())$('tl-job').textContent=e.message;}
 finally{waveLoading=false;if(waveAgain){waveAgain=false;void loadWave();}}
}
let waveDrawFrame=0;
function scheduleWaveDraw(){if(!waveDrawFrame)waveDrawFrame=requestAnimationFrame(()=>{waveDrawFrame=0;drawWave();});}
function drawWave(){const c=$('tl-wave'),ctx=c.getContext('2d');ctx.clearRect(0,0,c.width,c.height);const cached=waveCache.get(assetId+':'+from+':'+(from+span)+':'+Math.min(8192,c.width||1200)),detail=cached||wave;
 ctx.strokeStyle=getComputedStyle(panel).getPropertyValue('--tl-accent').trim()||'#294c6b';ctx.fillStyle=ctx.strokeStyle;
 for(const source of CorporiumWaveform.renderSources(waveOverview,detail,from,span)){
  if(source===detail){const channel=source.channels[0],count=source.count??(source.mode==='samples'||!ArrayBuffer.isView(channel)?channel.length:channel.length/2),left=Math.max(0,(source.start_ms-from)/span*c.width),right=Math.min(c.width,(source.start_ms+count*source.step_ms-from)/span*c.width);if(right>left)ctx.clearRect(left,0,right-left,c.height);}
  CorporiumWaveform.draw(ctx,source,from,span,waveGain,c.width,c.height);
 }
 const cursor=$('tl-wave-head');if(cursor)cursor.style.left=head===from+span?'calc(100% - 1px)':(head-from)/span*100+'%';
}
let pendingRequest=0;
function markPending(){for(const b of $('tl-pending').querySelectorAll('[data-pending-entry]'))b.setAttribute('aria-pressed',String(b.dataset.pendingEntry===pendingEntry));}
async function pending(){
 if(!sid)return;const ticket=++pendingRequest,id=sid,lid=activeLanguage,text=$('tl-text').value;
 const r=await call('pending?'+new URLSearchParams({id,text_id:text,page:pendingPage}));
 await window.corporiumPrepareFonts?.([...new Set(r.items.map(e=>e.language_id))]);
 if(ticket!==pendingRequest||id!==sid||lid!==activeLanguage||text!==$('tl-text').value)return;
 pendingPage=r.page;$('tl-pages').textContent=(globalThis.CorporiumI18n?.f("8303e898e8d843",()=>[r.page,r.pages,r.total])??`${r.page}/${r.pages} · ${r.total} 句`);$('tl-prev').disabled=r.page<=1;$('tl-next').disabled=r.page>=r.pages;
 renderSidebarRows($('tl-pending'),r.items.map(e=>`<button data-pending-entry="${esc(e.id)}" aria-pressed="false"><small>${esc(e.title)} · ${e.position}</small><span class="tl-ipa" style="${ipaStyle(e.language_id)}">${rich(e.text)}</span></button>`).join(''),'data-pending-entry');
 markPending();
 for(const b of $('tl-pending').querySelectorAll('[data-pending-entry]'))b.onclick=safeTL(async()=>{
  await noDraft();clearSentence();pendingEntry=b.dataset.pendingEntry;selectedInterval=null;markPending();
  $('tl-editor').innerHTML=(globalThis.CorporiumI18n?.f("f29b2deaf49b59",()=>[])??'<p>已选待对齐句子。请在句子轨道上拖画区间，或使用下方起止时间。</p>');showDraft(data.tracks.find(t=>t.kind==='sentence')?.id,...(timeSelection||[head,head+2000]));
 });
 await refreshTextOrder();
}
const collapsedTracks=new Set();
function trackLabel(track){const names=[],seen=new Set();let t=track,root=track;while(t&&!seen.has(t.id)){names.unshift(t.name);seen.add(t.id);root=t;t=data.tracks.find(p=>p.id===t.parent_id);}const speaker=(data.speakers||[]).find(s=>s.id===root?.speaker_id);return (speaker?CorporiumPeople.label(speaker)+' · ':'')+names.join(' / ');}

// Derive the clamp from actual block height and the user's IPA line height.
function fitBlockTexts(blocks){
 const updates=[];
 // Measure the complete batch before any writes: alternating height reads and
 // line-clamp writes forced a new layout for each of hundreds of visible blocks.
 for(const block of blocks){const text=block.querySelector('span'),height=block.clientHeight;if(!text||!height)continue;const line=parseFloat(getComputedStyle(text).lineHeight);if(!line)continue;const lines=String(Math.max(1,Math.floor((height-4)/line)));if(text.style.getPropertyValue('--tl-text-lines')!==lines)updates.push([text,lines]);}
 for(const [text,lines] of updates)text.style.setProperty('--tl-text-lines',lines);
}
const blockHeights=new WeakMap();
function fitResizedBlockTexts(entries){const changed=[];for(const entry of entries){const height=entry.borderBoxSize?.[0]?.blockSize??entry.target.clientHeight;if(blockHeights.get(entry.target)===height)continue;blockHeights.set(entry.target,height);changed.push(entry.target);}if(changed.length)fitBlockTexts(changed);}
// Horizontal zoom changes width, but the line clamp depends only on height.
// Typography changes still run the explicit complete batch below.
const blockTextObserver=new ResizeObserver(fitResizedBlockTexts);
let blockTextFrame=0;
function scheduleBlockTextFit(){if(!blockTextFrame)blockTextFrame=requestAnimationFrame(()=>{blockTextFrame=0;fitBlockTexts(panel.querySelectorAll('.tl-block'));});}
new MutationObserver(scheduleBlockTextFit).observe(document.documentElement,{attributes:true,attributeFilter:['style','class']});
function renderTracks(){
 if(!data)return;const trackColors=TimelineTree.colors(data.tracks),visible=new Map(),textStyles=new Map();
 // One pass through the intervals, and one typography conversion per visible
 // language. A language's metadata can also contain thousands of tag definitions.
 for(const i of data.intervals){if(i.end_ms<from||i.start_ms>from+span)continue;if(!visible.has(i.track_id))visible.set(i.track_id,[]);visible.get(i.track_id).push(i);if(i.entry_id&&!textStyles.has(i.language_id))textStyles.set(i.language_id,ipaStyle(i.language_id));}
 blockTextObserver.disconnect();syncPan();$('tl-ruler').innerHTML=Array.from({length:5},(_,i)=>`<span style="left:${i*25}%">${waveTime(from+i*span/4)}</span>`).join('');
 $('tl-tracks').innerHTML=TimelineTree.rows(data.tracks,(data.speakers||[]).map(r=>({...r,name:CorporiumPeople.label(r)})),collapsedTracks).map(row=>{
  if(row.group)return (globalThis.CorporiumI18n?.f("17d8a86e871120",()=>[esc(row.id),!collapsedTracks.has(row.id),collapsedTracks.has(row.id)?'▸':'▾',esc(row.name),row.count])??`<div class="tl-speaker-group"><button data-tree-toggle="${esc(row.id)}" aria-expanded="${!collapsedTracks.has(row.id)}">${collapsedTracks.has(row.id)?'▸':'▾'} ${esc(row.name)} <small>${row.count} 条顶层轨道</small></button></div>`);
  const t=row.track;return (globalThis.CorporiumI18n?.f("dc0f6be39a80cd",()=>[trackHeight(t.id),trackColors.get(t.id),5+row.depth*10,row.children?(globalThis.CorporiumI18n?.f("f78fb5564444c4",()=>[esc(t.id),esc(t.name),!collapsedTracks.has(t.id),collapsedTracks.has(t.id)?'▸':'▾'])??`<button data-tree-toggle="${esc(t.id)}" aria-label="折叠或展开 ${esc(t.name)}" aria-expanded="${!collapsedTracks.has(t.id)}">${collapsedTracks.has(t.id)?'▸':'▾'}</button>`):'',esc(t.name),{sentence:(globalThis.CorporiumI18n?.f("8261c0bc7bf6aa",()=>[])??'句子'),event:(globalThis.CorporiumI18n?.f("31ec8eeaa598e4",()=>[])??'事件'),language:(globalThis.CorporiumI18n?.f("147acdc5a5b33f",()=>[])??'语言片段')}[t.kind],row.children?(globalThis.CorporiumI18n?.f("a100b9eefaee67",()=>[row.children])??' · '+row.children+' 子层'):'',esc(t.id),esc(t.name),t.kind!=='language'?(globalThis.CorporiumI18n?.f("a3e648bde9363e",()=>[esc(t.id),esc(t.name)])??`<button data-child-track="${esc(t.id)}" title="添加子轨道" aria-label="为 ${esc(t.name)} 添加子轨道">＋</button>`):'',esc(t.id),esc(t.name),(head-from)/span*100,(visible.get(t.id)||[]).map(i=>block(i,textStyles.get(i.language_id))).join(''),esc(t.id),esc(t.name)])??`<div class="tl-track" style="--tl-track-height:${trackHeight(t.id)}px;--tl-track-color:${trackColors.get(t.id)}"><div class="tl-track-title" style="padding-left:${5+row.depth*10}px"><div>${row.children?`<button data-tree-toggle="${esc(t.id)}" aria-label="折叠或展开 ${esc(t.name)}" aria-expanded="${!collapsedTracks.has(t.id)}">${collapsedTracks.has(t.id)?'▸':'▾'}</button>`:''}<strong>${esc(t.name)}</strong></div><small>${{sentence:'句子',event:'事件',language:'语言片段'}[t.kind]}${row.children?' · '+row.children+' 子层':''}</small><button data-track-name="${esc(t.id)}" title="轨道设置" aria-label="设置 ${esc(t.name)}">⚙</button>${t.kind!=='language'?`<button data-child-track="${esc(t.id)}" title="添加子轨道" aria-label="为 ${esc(t.name)} 添加子轨道">＋</button>`:''}</div><div class="tl-lane" data-track="${esc(t.id)}" aria-label="${esc(t.name)}"><div class="tl-range-highlight" hidden></div><div class="tl-playhead" style="left:${(head-from)/span*100}%"></div>${(visible.get(t.id)||[]).map(i=>block(i,textStyles.get(i.language_id))).join('')}</div><div class="tl-axis-resize" data-tl-resize="track" data-resize-track="${esc(t.id)}" role="separator" aria-label="调整 ${esc(t.name)} 高度" aria-orientation="horizontal" tabindex="0"></div></div>`);
 }).join('');
 for(const block of $('tl-tracks').querySelectorAll('.tl-block'))blockTextObserver.observe(block);
 $('tl-range-note').textContent=(globalThis.CorporiumI18n?.f("e0ffbe2161ddd5",()=>[data.count,time(data.extent[0]),time(data.extent[1]),data.truncated?(globalThis.CorporiumI18n?.f("a2d3e8858f19ac",()=>[])??' · 当前窗口区间过多，请放大后编辑'):''])??`${data.count} 个区间 · 时间轴 ${time(data.extent[0])}—${time(data.extent[1])}`+(data.truncated?' · 当前窗口区间过多，请放大后编辑':''));
 $('tl-tracks').querySelectorAll('[data-track-name]').forEach(b=>{b.classList.add('ui-icon-button');b.innerHTML=uiIcon('settings');b.onclick=safeTL(()=>openTrack(b.dataset.trackName));});
 $('tl-tracks').querySelectorAll('[data-child-track]').forEach(b=>b.onclick=safeTL(()=>openTrack(null,b.dataset.childTrack)));
 $('tl-tracks').querySelectorAll('[data-tree-toggle]').forEach(b=>b.onclick=()=>{const key=b.dataset.treeToggle;collapsedTracks.has(key)?collapsedTracks.delete(key):collapsedTracks.add(key);renderTracks();});paintSelection();
}

// Viewport changes preserve track controls, focused blocks and their observers.
// Only entering/leaving blocks need DOM creation/removal; retained blocks move.
function renderViewport(){
 if(!data)return;
 if(!data.complete){renderTracks();return;}
 syncPan();$('tl-ruler').innerHTML=Array.from({length:5},(_,i)=>`<span style="left:${i*25}%">${waveTime(from+i*span/4)}</span>`).join('');
 const visible=new Map(),textStyles=new Map();
 for(const i of data.intervals){if(i.end_ms<from||i.start_ms>from+span)continue;if(!visible.has(i.track_id))visible.set(i.track_id,[]);visible.get(i.track_id).push(i);}
 for(const lane of $('tl-tracks').querySelectorAll('.tl-lane')){
  const existing=new Map([...lane.querySelectorAll('.tl-block')].map(el=>[el.dataset.interval,el]));
  const rows=visible.get(lane.dataset.track)||[],ids=new Set(rows.map(i=>i.id));
  for(const [id,el] of existing)if(!ids.has(id)){blockTextObserver.unobserve(el);el.remove();existing.delete(id);}
  for(const i of rows){
   let el=existing.get(i.id);
   if(el){existing.delete(i.id);el.style.left=(Math.max(from,i.start_ms)-from)/span*100+'%';el.style.width=Math.max(0,(Math.min(from+span,i.end_ms)-Math.max(from,i.start_ms))/span*100)+'%';}
   else{if(i.entry_id&&!textStyles.has(i.language_id))textStyles.set(i.language_id,ipaStyle(i.language_id));lane.insertAdjacentHTML('beforeend',block(i,textStyles.get(i.language_id)));el=lane.lastElementChild;const next=existing.values().next().value;if(next)lane.insertBefore(el,next);blockTextObserver.observe(el);}
  }
 }
 panel.querySelectorAll('.tl-playhead').forEach(e=>e.style.left=head===from+span?'calc(100% - 1px)':(head-from)/span*100+'%');paintSelection();
}

function block(i,textStyle){const text=sentenceBlockText(i),research=i.entry_id&&data.tracks.find(t=>t.id===i.track_id)?.kind==='sentence',markup=research?rich(text):esc(text),caption=research?plainRich(text):text,left=(Math.max(from,i.start_ms)-from)/span*100,width=(Math.min(from+span,i.end_ms)-Math.max(from,i.start_ms))/span*100;return (globalThis.CorporiumI18n?.f("ee0d5330a3b8c6",()=>[esc(caption),time(i.start_ms),time(i.end_ms),i.id===selectedInterval?'selected ':'',i.status==='review'?'review ':'',data.media&&(i.start_ms<0||i.end_ms>data.media.metadata.duration_ms)?'outside':'',esc(i.id),left,Math.max(0,width),esc(caption),time(i.start_ms),time(i.end_ms),i.missing_entry?(globalThis.CorporiumI18n?.f("9b982f9e7a0e5d",()=>[])??' · 原句已删除'):'',i.entry_id?'tl-ipa':'',i.entry_id?(textStyle??ipaStyle(i.language_id)):'',i.status==='review'?'? ':'',markup])??`<div tabindex="0" role="button" aria-label="${esc(caption)} ${time(i.start_ms)} 到 ${time(i.end_ms)}" class="tl-block ${i.id===selectedInterval?'selected ':''}${i.status==='review'?'review ':''}${data.media&&(i.start_ms<0||i.end_ms>data.media.metadata.duration_ms)?'outside':''}" data-interval="${esc(i.id)}" style="left:${left}%;width:${Math.max(0,width)}%" title="${esc(caption)} · ${time(i.start_ms)}—${time(i.end_ms)}${i.missing_entry?' · 原句已删除':''}"><i class="tl-edge left" data-edge="left"></i><span class="${i.entry_id?'tl-ipa':''}" style="${i.entry_id?(textStyle??ipaStyle(i.language_id)):''}">${i.status==='review'?'? ':''}${markup}</span><i class="tl-edge right" data-edge="right"></i></div>`);}
function sentenceBlockText(i){
 if(!inlineDrafts.size||!i.entry_id||i.missing_entry||data.tracks.find(t=>t.id===i.track_id)?.kind!=='sentence')return i.text;
 const independent=i.entry_id.startsWith('independent:'),key=inlineKey(independent?'independent':'corpus',independent?i.entry_id.slice(12):i.entry_id),d=inlineDrafts.get(key);
 if(!d||d.owner_language!==activeLanguage)return i.text;
 return d.body.ipa||d.body.translation||(globalThis.CorporiumI18n?.ui('未填写句子','Sentence not entered')??'未填写句子');
}
// Preview only visible references to the edited sentence. Keep the source data,
// interval nodes, selection, playback and the focused editor intact. Save/cancel
// use the normal source reload; offscreen blocks read the same draft on entry.
document.addEventListener('input',e=>{
 if(workspace!=='timeline'||!data||!e.target.matches('[data-inline-field="ipa"],[data-inline-field="translation"]'))return;
 const card=e.target.closest('.editable-example');if(!card)return;
 const entry=card.dataset.exampleKind==='independent'?'independent:'+card.dataset.exampleId:card.dataset.exampleId;
 const intervals=new Map(data.intervals.filter(i=>i.entry_id===entry).map(i=>[i.id,i]));
 const template=document.createElement('template');
 for(const el of panel.querySelectorAll('.tl-block')){
  const i=intervals.get(el.dataset.interval);if(!i)continue;
  template.innerHTML=block(i);const fresh=template.content.firstElementChild;
  const text=el.querySelector('span'),value=fresh.querySelector('span').innerHTML;
  if(text.innerHTML!==value)text.innerHTML=value;
  for(const name of ['title','aria-label'])if(el.getAttribute(name)!==fresh.getAttribute(name))el.setAttribute(name,fresh.getAttribute(name));
 }
});
async function save(action,b,automatic=false){if(!automatic)await noDraft();const id=sid;const result=await call(action,{id,revision:data.session.revision,...b});if(result.renumbered)$('tl-editor').dataset.intervalKey='';await refreshUndo();document.dispatchEvent(new Event('corporium-alignment-changed'));if(id===sid){await load();await listNames();}}
async function listNames(){const rows=await call('list');$('tl-session-name').textContent=rows.find(r=>r.id===sid)?.name||(globalThis.CorporiumI18n?.f("077b7e3ef09df9",()=>[])??'尚无时间轴');}
function seek(ms){boundedPlayer.stop();head=Math.round(ms);if(data.media&&head>=0&&head<=data.media.metadata.duration_ms)media.currentTime=head/1000;updateHead();remember();}
let playFrame=0,followTimer=null,followLoading=false;
function animatePlayback(){if(media.paused||workspace!=='timeline')return;head=Math.round(media.currentTime*1000);updateHead();playFrame=requestAnimationFrame(animatePlayback);}
function followPlayback(){
 if(media.paused||!data||workspace!=='timeline'||gesture||rangeGesture||viewportBusy)return;
 const next=TimelineGeometry.follow(from,span,head,data.extent);if(next===from)return;
 from=next;request++;renderViewport();drawWave();remember();
 if(data.complete){void loadWave();return;}if(!followTimer&&!followLoading)followTimer=setTimeout(refreshPlaybackWindow,120);
}
async function refreshPlaybackWindow(){
 followTimer=null;if(!sid||workspace!=='timeline')return;followLoading=true;
 const id=sid,lid=activeLanguage,seq=request,a=from,z=from+span;
 try{const fonts=window.corporiumPrepareFonts?.();const fresh=await call('detail?'+new URLSearchParams({id,complete:1,start:Math.round(a),end:Math.round(z),selected_interval:selectedInterval||''}));
 if(id===sid&&lid===activeLanguage&&seq===request){data=fresh;renderTracks();await loadWave();}
 }catch(error){if(id===sid&&lid===activeLanguage){boundedPlayer.stop();void corporiumAlert(error.message);}}
 finally{followLoading=false;if(id===sid&&lid===activeLanguage&&seq!==request&&workspace==='timeline'&&!followTimer)followTimer=setTimeout(refreshPlaybackWindow,120);}
}
function updateHead(){followPlayback();$('tl-clock').textContent=time(head);transportIcon('tl-play',media.paused?'play':'pause',media.paused?(globalThis.CorporiumI18n?.f("931afe24dc2376",()=>[])??'播放'):(globalThis.CorporiumI18n?.f("5676dd99aef333",()=>[])??'暂停'));panel.querySelectorAll('.tl-playhead').forEach(e=>e.style.left=head===from+span?'calc(100% - 1px)':(head-from)/span*100+'%');}
media.ontimeupdate=()=>{if(!data?.media)return;if(head<0||head>data.media.metadata.duration_ms){updateHead();return;}head=Math.round(media.currentTime*1000);updateHead();};media.onpause=()=>{cancelAnimationFrame(playFrame);updateHead();};media.onplay=()=>{cancelAnimationFrame(playFrame);animatePlayback();};
function intervalFields(i){const icon=(id,glyph,title,cls='')=>`<button id="${id}" class="${cls}" title="${title}" aria-label="${title}">${glyph}</button>`;return (globalThis.CorporiumI18n?.f("205eef06ab0529",()=>[sec(i.start_ms),sec(i.end_ms),icon('tl-set-in','↤',(globalThis.CorporiumI18n?.f("a6befdb99aa8ea",()=>[])??'起点取播放头')),icon('tl-set-out','↦',(globalThis.CorporiumI18n?.f("95622ad6d97560",()=>[])??'终点取播放头')),i.id?icon('tl-split','✂',(globalThis.CorporiumI18n?.f("d282daccaeb3ff",()=>[])??'在播放头拆分'))+icon('tl-merge',uiIcon('merge'),(globalThis.CorporiumI18n?.f("3247140aaa85f0",()=>[])??'与后一区间合并'))+icon('tl-delete',uiIcon('intervalDelete'),(globalThis.CorporiumI18n?.f("ca527ac880fa38",()=>[])??'仅删除区间，保留原句')):'',dependencyFields(i),i.code_span_id?(globalThis.CorporiumI18n?.f("4910658db83e5b",()=>[])??'<p class="code-time-reference">已关联正文语码标记；语言在正文标记中修改，时间可单独调整。</p>'):'',!i.id?(globalThis.CorporiumI18n?.f("4c96cd22ff07f7",()=>[data.tracks.filter(t=>t.kind===data.tracks.find(x=>x.id===i.track_id)?.kind).map(t=>`<option value="${esc(t.id)}" ${t.id===i.track_id?'selected':''}>${esc(trackLabel(t))}</option>`).join(''),i.entry_id?(globalThis.CorporiumI18n?.f("2e4a59ef823b33",()=>[])??'拖选时间会同步起止位置；'):(globalThis.CorporiumI18n?.f("27333ed82fbf17",()=>[])??'起止时间来自选区，可手动调整；')])??`<label>目标轨道<select id="tl-draft-track" aria-label="目标轨道">${data.tracks.filter(t=>t.kind===data.tracks.find(x=>x.id===i.track_id)?.kind).map(t=>`<option value="${esc(t.id)}" ${t.id===i.track_id?'selected':''}>${esc(trackLabel(t))}</option>`).join('')}</select></label><p class="tl-muted">${i.entry_id?'拖选时间会同步起止位置；':'起止时间来自选区，可手动调整；'}点击左侧 ✓ 保存。同轨重叠时不能创建。</p>`):'',data.tracks.find(t=>t.id===i.track_id)?.kind==='event'?(globalThis.CorporiumI18n?.f("182b6ce2fdf5bd",()=>[esc(i.label||'')])??`<label>事件标签<input id="tl-label" value="${esc(i.label||'')}"></label>`):''])??`<div class="tl-edit-layout"><div class="tl-edit-rail" role="toolbar" aria-label="时间与例句工具"><label>起点 / 秒<input id="tl-start" type="number" step="0.001" value="${sec(i.start_ms)}"></label><label>终点 / 秒<input id="tl-end" type="number" step="0.001" value="${sec(i.end_ms)}"></label><div class="tl-icon-grid">${icon('tl-set-in','↤','起点取播放头')}${icon('tl-set-out','↦','终点取播放头')}${i.id?icon('tl-split','✂','在播放头拆分')+icon('tl-merge',uiIcon('merge'),'与后一区间合并')+icon('tl-delete',uiIcon('intervalDelete'),'仅删除区间，保留原句'):''}</div><small id="tl-time-save-state" role="status"></small></div><div class="tl-editor-body">${dependencyFields(i)}${i.code_span_id?'<p class="code-time-reference">已关联正文语码标记；语言在正文标记中修改，时间可单独调整。</p>':''}${!i.id?`<label>目标轨道<select id="tl-draft-track" aria-label="目标轨道">${data.tracks.filter(t=>t.kind===data.tracks.find(x=>x.id===i.track_id)?.kind).map(t=>`<option value="${esc(t.id)}" ${t.id===i.track_id?'selected':''}>${esc(trackLabel(t))}</option>`).join('')}</select></label><p class="tl-muted">${i.entry_id?'拖选时间会同步起止位置；':'起止时间来自选区，可手动调整；'}点击左侧 ✓ 保存。同轨重叠时不能创建。</p>`:''}${data.tracks.find(t=>t.id===i.track_id)?.kind==='event'?`<label>事件标签<input id="tl-label" value="${esc(i.label||'')}"></label>`:''}</div></div>`);}
function intervalPayload(i){
 const start=$('tl-start').value,end=$('tl-end').value;
 if(!start.trim()||!end.trim()||!Number.isFinite(+start)||!Number.isFinite(+end)||Math.round(+end*1000)<=Math.round(+start*1000))throw Error((globalThis.CorporiumI18n?.f("2c991718c0a233",()=>[])??'时间未保存：起点和终点须为有效数字，且终点晚于起点。请修正输入。'));
 return {interval_id:i.id,track_id:i.track_id,entry_id:i.entry_id,start_ms:Math.round(+start*1000),end_ms:Math.round(+end*1000),status:i.status||'confirmed',label:$('tl-label')?$('tl-label').value:(i.label||''),parent_id:$('tl-parent-interval')?($('tl-parent-interval').value||null):(i.parent_id||null),code_id:$('tl-code')?($('tl-code').value||null):(i.code_id||null)};
}
function bindFields(i){
 bindDependencies(i);
 flushTime=i.id?async()=>{
  while(dirtyInterval){
   const payload=intervalPayload(i),before=JSON.stringify(payload);
   const changed=['start_ms','end_ms','label','parent_id','code_id'].some(k=>(i[k]??(k==='label'?'':null))!==payload[k]);
   if(changed){await save('interval',payload,true);Object.assign(i,payload);setSelection(payload.start_ms,payload.end_ms);}
   dirtyInterval=before!==JSON.stringify(intervalPayload(i));
   if(!dirtyInterval){$('tl-editor').dataset.intervalKey=intervalKey(currentInterval());$('tl-time-save-state').textContent=(globalThis.CorporiumI18n?.f("b9e9dc5ef97117",()=>[])??'已自动保存');$('tl-time-save-state').removeAttribute('data-error');}
  }
 }:null;
 if($('tl-draft-track'))$('tl-draft-track').onchange=()=>{i.track_id=$('tl-draft-track').value;i.parent_id=null;const old=$('tl-dependency-fields');if(old)old.outerHTML=dependencyFields(i);bindDependencies(i);dirtyInterval=true;};
 for(const id of ['tl-start','tl-end','tl-label'])if($(id)){
  $(id).oninput=()=>{dirtyInterval=true;$('tl-time-save-state').textContent=i.id?(globalThis.CorporiumI18n?.f("460f2f38943708",()=>[])??'离开输入框自动保存'):(globalThis.CorporiumI18n?.f("ad6466482f7201",()=>[])??'新建区间，点击左侧 ✓ 保存');};
   $(id).addEventListener('blur',e=>{if(window.CorporiumContextMenus?.opening||e.relatedTarget?.closest('#corporium-context-menu'))return;if(!e.relatedTarget?.matches('#tl-start,#tl-end,#tl-label'))void safeTL(()=>{})();});
  $(id).addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();void safeTL(()=>{})();}});
 }
 $('tl-set-in').onclick=safeTL(async()=>{$('tl-start').value=sec(head);dirtyInterval=true;await flushIntervalTime();});
 $('tl-set-out').onclick=safeTL(async()=>{$('tl-end').value=sec(head);dirtyInterval=true;await flushIntervalTime();});
 $('tl-commit').onclick=safeTL(async()=>{if(i.id)return;const payload=intervalPayload(i);dirtyInterval=false;try{await save('interval',payload);pendingEntry=null;draftInterval=null;$('tl-editor').innerHTML=(globalThis.CorporiumI18n?.f("1e6d644aaf4aed",()=>[])??'<p>区间已保存，可点击轨道上的块继续编辑。</p>');}catch(e){dirtyInterval=true;throw e;}});
 if(i.id){$('tl-delete').onclick=safeTL(async()=>{if(await corporiumConfirm(i.child_count?(globalThis.CorporiumI18n?.f("398968eedf3911",()=>[])??'此区间有子标注，将一并删除所有下级时间区间。语料句子和词典关联会保留，是否继续？'):(globalThis.CorporiumI18n?.f("f5ab25eac1f938",()=>[])??'仅删除这个时间区间？语料句子和词典关联会保留。'))){await save('delete-interval',{interval_id:i.id,confirmed:true,include_children:!!i.child_count});selectedInterval=null;$('tl-editor').innerHTML=(globalThis.CorporiumI18n?.f("30ffadb9889716",()=>[])??'<p>时间区间已删除；原句仍在语料中。</p>');}});$('tl-split').onclick=safeTL(async()=>{if(i.code_span_id&&!await corporiumConfirm((globalThis.CorporiumI18n?.f("b440b7a53bf40e",()=>[])??'拆分此语言时间片段后，需要重新关联正文词格；正文语码标记会保留，可撤销。继续拆分？')))return;await save('split',{interval_id:i.id,at_ms:head});});$('tl-merge').onclick=safeTL(async()=>{const next=data.intervals.filter(x=>x.track_id===i.track_id&&x.start_ms>=i.end_ms).sort((a,b)=>a.start_ms-b.start_ms)[0];if(!next)throw Error((globalThis.CorporiumI18n?.f("16e8931db3c76a",()=>[])??'当前窗口没有后一区间，请调整显示范围。'));if(await corporiumConfirm(i.code_span_id!==next.code_span_id&&(i.code_span_id||next.code_span_id)?(globalThis.CorporiumI18n?.f("9b2ac0b763b91a",()=>[])??'两个时间片段的正文语码关联不同，合并后需要重新关联正文；标记会保留，可撤销。继续合并？'):(globalThis.CorporiumI18n?.f("d410601ad5d62a",()=>[])??'合并这两个时间区间？仅允许引用同一句子或相同事件，正文不会改变。')))await save('merge',{interval_id:i.id,other_id:next.id});});}}
const intervalKey=i=>i?sid+':'+i.id+':'+i.revision+':'+(i.entry_revision??'')+':'+(data?.gloss_revision??''):'';
async function openOriginal(i){
 await noDraft();
 // Autosaving a time edit can renumber the sentence while this editor stays open.
 const current=data.intervals.find(x=>x.id===i.id)||(data.selected_interval?.id===i.id?data.selected_interval:i);
 if(current.entry_id.startsWith('independent:')){await window.CorporiumSurvey.openExample(current.entry_id.slice(12));return;}
 await setWorkspace('corpus');clearFilters();await loadTexts();window.CorporiumDialogue?.showOriginal(current.text_id);await selectText(current.text_id);page=Math.ceil(current.position/pageSize());await search();$('entry-'+current.entry_id)?.scrollIntoView({block:'center'});
}
let intervalEditorRequest=0;
async function editor(){const ticket=++intervalEditorRequest;refreshTimelineVolume();const i=currentInterval();if(dirtyInterval)return;if(!i){$('tl-editor').innerHTML=(globalThis.CorporiumI18n?.f("4a017b8e99cbf9",()=>[])??'<p>选择当前窗口中的区间以编辑标注。</p>');return;}if(timelineHasSentenceDraft())return;draftInterval=null;const id=i.id,lid=activeLanguage,key=intervalKey(i),linked=i.entry_id&&!i.missing_entry,independent=i.entry_id?.startsWith('independent:'),recordId=independent?i.entry_id.slice(12):i.entry_id,kind=independent?'independent':'corpus';let d;if(linked){d=await api('segmentation?'+new URLSearchParams({kind,id:recordId}));await window.corporiumPrepareSentences?.([{kind,id:recordId,language_id:d.owner_language}]);if(ticket!==intervalEditorRequest||selectedInterval!==id||lid!==activeLanguage||dirtyInterval||timelineHasSentenceDraft()||intervalKey(currentInterval())!==key)return;}const element=$('tl-editor');element.dataset.intervalKey=key;element.innerHTML=intervalFields(i);bindFields(i);if(linked){const holder=document.createElement('article');holder.className='entry';holder.innerHTML=renderEditableExample({...d.body,text_language_id:d.owner_language},kind,recordId);element.querySelector('.tl-editor-body').append(holder);const b=document.createElement('button');b.dataset.tlAction='context';b.innerHTML=uiIcon('context');b.title=(globalThis.CorporiumI18n?.f("b0bb9d46ede489",()=>[])??'原文及上下文');b.setAttribute('aria-label',(globalThis.CorporiumI18n?.f("27307d078160a0",()=>[])??'原文及上下文'));b.onclick=safeTL(()=>openOriginal(i));element.querySelector('.tl-icon-grid').append(b);}else if(i.missing_entry)element.insertAdjacentHTML('beforeend',(globalThis.CorporiumI18n?.f("80d38206282fb8",()=>[])??'<p class="tl-warning">原句已删除。时间区间仍保留，撤销原句删除可恢复关联。</p>'));}
function showDraft(track,start,end){if(!track)throw Error((globalThis.CorporiumI18n?.f("fc811ec5507536",()=>[])??'请先创建句子轨道'));const t=data.tracks.find(t=>t.id===track),i={track_id:track,start_ms:start,end_ms:end,entry_id:t.kind==='sentence'?pendingEntry:null,label:'',status:'confirmed',parent_id:null,code_id:null};if(t.kind==='sentence'&&!pendingEntry)throw Error((globalThis.CorporiumI18n?.f("88922e207a5392",()=>[])??'请先选择一条待对齐句子'));if(t.parent_id){const candidates=data.intervals.filter(p=>p.track_id===t.parent_id&&p.start_ms<=start&&p.end_ms>=end);if(candidates.length!==1)throw Error((globalThis.CorporiumI18n?.f("153b51abdfac3b",()=>[])??'请在一个父区间的时间范围内创建子标注'));i.parent_id=candidates[0].id;}draftInterval=i;$('tl-editor').innerHTML=(globalThis.CorporiumI18n?.f("913353fa284cdf",()=>[intervalFields(i)])??'<h3>新建时间区间</h3>'+intervalFields(i));bindFields(i);}
panel.addEventListener('pointermove',e=>{if(gesture)return;const el=e.target.closest('.tl-block');if(el){const box=el.getBoundingClientRect();el.style.cursor=TimelineGeometry.edgeMode(e.clientX,box.left,box.right)==='move'?'grab':'ew-resize';}});
panel.addEventListener('pointerdown',async e=>{const lane=e.target.closest('.tl-lane');if(!lane||e.button!==0||data.truncated||rangeGesture)return;try{if(dirtyInterval||timeSave)await noDraft();else {window.discardEmptySentenceDrafts?.();if(timelineHasSentenceDraft())throw Error((globalThis.CorporiumI18n?.f("f563b9068c2801",()=>[])??"请先保存或取消正在编辑的句子标注。"));}}catch(error){$('tl-error').textContent=error.message;return;}const box=lane.getBoundingClientRect(),point=from+(e.clientX-box.left)/box.width*span,el=e.target.closest('[data-interval]'),i=el&&data.intervals.find(i=>i.id===el.dataset.interval);if(i){clearSentence();setSelection(i.start_ms,i.end_ms);selectedInterval=i.id;panel.querySelectorAll('.tl-block').forEach(el=>el.classList.toggle('selected',el.dataset.interval===selectedInterval));safeTL(editor)();}const activeLane=panel.querySelector(`[data-track="${lane.dataset.track}"]`);gesture={pointer:e.pointerId,x:e.clientX,box,point,track:lane.dataset.track,i:i?{...i}:null,mode:el?TimelineGeometry.edgeMode(e.clientX,el.getBoundingClientRect().left,el.getBoundingClientRect().right):'move',moved:false,target:activeLane};activeLane.tabIndex=-1;activeLane.focus({preventScroll:true});if(!releasedPointers.has(e.pointerId))activeLane.setPointerCapture(e.pointerId);else gesture=null;e.preventDefault();});
panel.addEventListener('pointermove',e=>{if(!gesture||gesture.pointer!==e.pointerId)return;const g=gesture;g.moved=g.moved||Math.abs(e.clientX-g.x)>3;if(!g.moved)return;let point=from+(e.clientX-g.box.left)/g.box.width*span;if($('tl-snap').checked&&!e.altKey)point=TimelineGeometry.snap(point,[head,...data.intervals.filter(x=>x.id!==g.i?.id&&x.track_id===g.track).flatMap(x=>[x.start_ms,x.end_ms])],span/g.box.width*6);if(g.i){const before=data.intervals.filter(x=>x.id!==g.i.id&&x.track_id===g.track&&x.end_ms<=g.i.start_ms).map(x=>x.end_ms),after=data.intervals.filter(x=>x.id!==g.i.id&&x.track_id===g.track&&x.start_ms>=g.i.end_ms).map(x=>x.start_ms);const parent=data.intervals.find(p=>p.id===g.i.parent_id);g.times=TimelineGeometry.clamp(g.i.start_ms,g.i.end_ms,point-g.point,g.mode,Math.max(parent?.start_ms??-Infinity,g.i.previous_ms??-Infinity,...before),Math.min(parent?.end_ms??Infinity,g.i.next_ms??Infinity,...after));const el=panel.querySelector(`[data-interval="${g.i.id}"]`);el.style.left=(g.times[0]-from)/span*100+'%';el.style.width=(g.times[1]-g.times[0])/span*100+'%';}else{const direction=point>=g.point,start=Math.min(g.point,point),end=Math.max(g.point,point);let a=start,z=end;for(const i of data.intervals.filter(i=>i.track_id===g.track)){if(i.start_ms<=g.point&&i.end_ms>g.point){a=z=g.point;break;}if(direction&&i.start_ms>=g.point)z=Math.min(z,i.start_ms);if(!direction&&i.end_ms<=g.point)a=Math.max(a,i.end_ms);}g.times=[a,z];let el=g.target.querySelector('.tl-draft');if(!el){el=document.createElement('div');el.className='tl-draft';g.target.append(el);}el.style.left=(a-from)/span*100+'%';el.style.width=(z-a)/span*100+'%';}});
panel.addEventListener('pointerup',e=>{if(e.button!==0||!gesture||gesture.pointer!==e.pointerId)return;void safeTL(async()=>{const g=gesture;gesture=null;g.target.releasePointerCapture(e.pointerId);if(!g.moved){if(!g.i)clearSentence();return;}try{if(!g.times||g.times[1]-g.times[0]<1)return;if(g.i)await save('interval',{interval_id:g.i.id,track_id:g.track,entry_id:g.i.entry_id,label:g.i.label,status:g.i.status,start_ms:Math.round(g.times[0]),end_ms:Math.round(g.times[1])});else{showDraft(g.track,Math.round(g.times[0]),Math.round(g.times[1]));dirtyInterval=true;}}finally{renderTracks();}})();});
panel.addEventListener('pointercancel',()=>{gesture=null;renderTracks();});panel.addEventListener('dblclick',e=>{if(e.target.closest('[data-interval]'))$('tl-editor').querySelector('[data-inline-start]')?.click();});panel.addEventListener('keydown',e=>{const block=e.target.closest('[data-interval]');if(!block||e.key!=='Enter')return;void safeTL(async()=>{await noDraft();clearSentence();selectedInterval=block.dataset.interval;renderTracks();await editor();})(e);});
makeDialog('timeline-import-dialog',(globalThis.CorporiumI18n?.f("f4a873fb5ff0bc",()=>[])??`<h2 id="tl-import-title">导入媒体</h2><form id="tl-import-form"><label>本地媒体完整路径<input id="tl-path" required placeholder="C:\\录音\\调查.wav"></label><button id="tl-pick" type="button">选择本地文件（桌面版）</button><label>保存方式<select id="tl-storage"><option value="link">链接原位置</option><option value="copy">复制进项目</option></select></label><label id="tl-name-label">时间轴名称<input id="tl-name" maxlength="200"></label><div id="tl-replace-options" hidden><label>时间处理<select id="tl-offset-mode"><option value="keep">保持原时间点</option><option value="shift">全部区间整体平移</option></select></label><label>平移秒数（正数后移，负数前移）<input id="tl-offset" type="number" step="0.001" value="0" disabled></label><p>不会按新时长缩放。超出媒体的区间仍保留，也允许移动到 0 秒之前。</p></div><p id="tl-import-progress" role="status"></p><div id="tl-import-preview"></div><p id="tl-import-error" class="tl-error"></p><button id="tl-import-submit" type="submit" class="primary">导入</button><button id="tl-import-cancel" type="button" hidden>取消处理</button><p class="tl-muted">JSON 备份保存对齐及媒体引用，不包含音视频文件；复制方式的媒体位于项目 data/media 文件夹。</p></form>`));
async function openImport(mode){await noDraft();if(activeLanguage==='all')throw Error((globalThis.CorporiumI18n?.f("6bcf4da9395c81",()=>[])??'请先选择一种语言'));importMode=mode;importSnapshot=data?{id:sid,revision:data.session.revision}:null;importPlan=null;importDescriptor=null;$('tl-import-preview').replaceChildren();$('tl-import-error').textContent=$('tl-import-progress').textContent='';$('tl-path').value='';$('tl-name').value='';$('tl-offset').value='0';$('tl-offset-mode').value='keep';$('tl-offset').disabled=true;$('tl-replace-options').hidden=mode==='create';$('tl-name-label').hidden=mode!=='create';$('tl-import-title').textContent=mode==='create'?(globalThis.CorporiumI18n?.f("685fdb6ba4acd8",()=>[])??'新建时间轴 · 导入媒体'):(globalThis.CorporiumI18n?.f("3492ac9e90c7ac",()=>[])??'换源 / 重新定位媒体');$('tl-import-submit').textContent=mode==='create'?(globalThis.CorporiumI18n?.f("b53acf47cddce5",()=>[])??'导入并创建'):(globalThis.CorporiumI18n?.f("5743b95ec57ba2",()=>[])??'检查媒体并预览');$('tl-import-submit').disabled=false;$('timeline-import-dialog').showModal();}
$('tl-offset-mode').onchange=()=>{$('tl-offset').disabled=$('tl-offset-mode').value==='keep';importPlan=null;$('tl-import-submit').textContent=(globalThis.CorporiumI18n?.f("85d8982f8acbcb",()=>[])??'检查媒体并预览');};for(const id of ['tl-path','tl-storage','tl-offset'])$(id).oninput=()=>{importPlan=null;if(id!=='tl-offset')importDescriptor=null;$('tl-import-preview').replaceChildren();$('tl-import-submit').textContent=importMode==='create'?(globalThis.CorporiumI18n?.f("8d37e442e1608e",()=>[])??'导入并创建'):(globalThis.CorporiumI18n?.f("f3e2e37a477780",()=>[])??'检查媒体并预览');};
$('tl-pick').onclick=async()=>{if(!window.pywebview?.api?.choose_media){$('tl-import-error').textContent=(globalThis.CorporiumI18n?.f("24c11c56e66628",()=>[])??'浏览器版请填写本机文件的完整路径；桌面版可打开文件选择器。');return;}const r=await window.pywebview.api.choose_media();if(r.error)$('tl-import-error').textContent=r.error;else if(r.path){$('tl-path').value=r.path;$('tl-path').oninput();}};
$('tl-import-form').onsubmit=async e=>{e.preventDefault();const lid=activeLanguage,button=$('tl-import-submit');button.disabled=true;for(const id of ['tl-path','tl-storage','tl-name','tl-offset-mode','tl-offset','tl-pick'])$(id).disabled=true;$('tl-import-error').textContent='';try{if(!importDescriptor){const r=await call('import',{path:$('tl-path').value,storage:$('tl-storage').value});job=r.job;$('tl-import-cancel').hidden=false;await watchJob(job,j=>$('tl-import-progress').textContent=j.message+' '+Math.round(j.progress)+'%');importDescriptor=job;}if(lid!==activeLanguage||!$('timeline-import-dialog').open)throw Error((globalThis.CorporiumI18n?.f("fe18223b21f2de",()=>[])??'导入已取消或语言已切换，请重新操作'));if(importMode==='create'){const r=await call('create',{job:importDescriptor,name:$('tl-name').value});sid=r.id;from=0;head=0;selectedInterval=null;assetId=null;await refreshUndo();document.dispatchEvent(new Event('corporium-alignment-changed'));await list();$('timeline-import-dialog').close();}else{const payload={...importSnapshot,job:importDescriptor,offset_ms:$('tl-offset-mode').value==='shift'?Math.round(Number($('tl-offset').value)*1000):0};if(!importPlan){importPlan=await call('replace-preview',payload);$('tl-import-preview').innerHTML=(globalThis.CorporiumI18n?.f("5f91a31f6cd4a1",()=>[time(importPlan.old_duration_ms),time(importPlan.new_duration_ms),importPlan.count,importPlan.offset_ms<0?(globalThis.CorporiumI18n?.f("07ff2fc67e799b",()=>[])??'前移'):(globalThis.CorporiumI18n?.f("00a203a18a48bc",()=>[])??'后移'),sec(Math.abs(importPlan.offset_ms)),importPlan.outside,importPlan.warnings.map(x=>`<p>${esc(x)}</p>`).join('')])??`<div class="tl-warning"><p>原媒体 ${time(importPlan.old_duration_ms)} → 新媒体 ${time(importPlan.new_duration_ms)}</p><p>${importPlan.count} 个区间，整体${importPlan.offset_ms<0?'前移':'后移'} ${sec(Math.abs(importPlan.offset_ms))} 秒；${importPlan.outside} 个区间超出新媒体范围。</p>${importPlan.warnings.map(x=>`<p>${esc(x)}</p>`).join('')}<strong>确认后更换媒体；语料文字不变，可撤销。</strong></div>`);button.textContent=(globalThis.CorporiumI18n?.f("27b3526032c0d4",()=>[])??'确认换源并保留全部区间');}else{await call('replace',{...payload,token:importPlan.token,confirmed:true});head+=importPlan.offset_ms;from+=importPlan.offset_ms;assetId=null;await refreshUndo();document.dispatchEvent(new Event('corporium-alignment-changed'));await load();await listNames();$('timeline-import-dialog').close();}}}catch(error){$('tl-import-error').textContent=error.message;importPlan=null;}finally{button.disabled=false;for(const id of ['tl-path','tl-storage','tl-name','tl-offset-mode','tl-pick'])$(id).disabled=false;$('tl-offset').disabled=$('tl-offset-mode').value==='keep';job=null;$('tl-import-cancel').hidden=true;}};
$('tl-import-cancel').onclick=()=>job&&call('cancel',{job});$('tl-new').onclick=safeTL(()=>openImport(sid&&!data?.media?'replace':'create'));$('tl-replace').onclick=safeTL(()=>openImport('replace'));
$('tl-proxy').onclick=safeTL(async()=>{const id=sid,mid=assetId;const r=await call('prepare',{id,kind:'proxy'});job=r.job;$('tl-cancel-job').hidden=false;try{await watchJob(job,j=>{if(mid===assetId)$('tl-job').textContent=j.message+' '+Math.round(j.progress)+'%';});if(mid===assetId){usingProxy=true;setSource();}}finally{job=null;$('tl-cancel-job').hidden=true;}});$('tl-cancel-job').onclick=()=>job&&call('cancel',{job});
$('tl-text').onchange=safeTL(async()=>{pendingPage=1;pendingEntry=null;await pending();});$('tl-prev').onclick=safeTL(async()=>{pendingPage--;await pending();});$('tl-next').onclick=safeTL(async()=>{pendingPage++;await pending();});
$('tl-new-sentence').onclick=safeTL(async()=>{await noDraft();if(!sid)throw Error((globalThis.CorporiumI18n?.f("6e41c25dd4164e",()=>[])??'请先新建或打开时间轴。'));const tid=$('tl-text').value;if(!tid)throw Error((globalThis.CorporiumI18n?.f("379cf777290375",()=>[])??'请先选择一个文本或独立例句库。'));clearSentence();$('tl-editor').innerHTML='<div class="tl-editor-body"></div>';await beginSentenceDraft({kind:tid==='@independent'?'independent':'corpus',text_id:tid==='@independent'?undefined:tid,host:$('tl-editor').firstElementChild,onSaved:async r=>{pendingEntry=r.kind==='independent'?'independent:'+r.id:r.id;pendingPage=1;await pending();await renderPendingEditor(pendingEntry);}});});
makeDialog('timeline-track-dialog',(globalThis.CorporiumI18n?.f("b324928f495948",()=>[TimelineTree.palette.map((color,n)=>(globalThis.CorporiumI18n?.f("b63b148550a8f9",()=>[color,color,n+1,color])??`<button type="button" class="tl-color-swatch" data-track-color="${color}" style="--swatch:${color}" aria-label="轨道预设颜色 ${n+1}" title="${color}" aria-pressed="false"></button>`)).join('')])??`<h2 id="tl-track-title">轨道设置</h2><form id="tl-track-form"><label>轨道名称<input id="tl-track-name" required maxlength="200"></label><label>标注类型<select id="tl-track-kind"><option value="sentence">句子</option><option value="event">事件 / 自定义时间层</option><option value="language">语言片段</option></select></label><label>父轨道<select id="tl-track-parent"></select></label><fieldset class="tl-track-colors"><legend>轨道颜色</legend><label id="tl-track-inherit-row" class="tl-color-inherit"><input id="tl-track-color-inherit" type="checkbox">继承父轨道颜色</label><div class="tl-color-controls"><input id="tl-track-color" type="color" aria-label="选择轨道颜色"><input id="tl-track-color-hex" aria-label="颜色代码" maxlength="7" pattern="#[0-9a-fA-F]{6}" required spellcheck="false"><div id="tl-track-color-presets" class="tl-color-presets">${TimelineTree.palette.map((color,n)=>`<button type="button" class="tl-color-swatch" data-track-color="${color}" style="--swatch:${color}" aria-label="轨道预设颜色 ${n+1}" title="${color}" aria-pressed="false"></button>`).join('')}</div></div><p class="tl-muted">用于 DAWoid 的轨道显示，随项目保存。</p></fieldset><label>说话人<select id="tl-track-speaker"></select></label><button id="tl-track-new-speaker" type="button">＋ 新建说话人</button><p id="tl-track-inheritance" class="tl-muted"></p><p class="tl-muted">子轨道继承父轨道说话人；子区间必须属于具体父区间。已有标注时不可直接变更父轨道。</p><button class="primary" type="submit">保存轨道</button><button id="tl-track-delete" type="button" hidden>删除空轨道</button></form>`));
let editingTrack=null,trackDirty=false;
$('tl-track-form').addEventListener('input',()=>trackDirty=true);
$('timeline-track-dialog').addEventListener('cancel',e=>guardDialogDiscard(e,trackDirty,(globalThis.CorporiumI18n?.f("ce3a281772222f",()=>[])??'放弃尚未保存的轨道设置？')));
$('timeline-track-dialog').querySelector('form[method="dialog"]').addEventListener('submit',e=>guardDialogDiscard(e,trackDirty,(globalThis.CorporiumI18n?.f("5d65b8457237b1",()=>[])??'放弃尚未保存的轨道设置？')));
$('timeline-track-dialog').addEventListener('close',()=>trackDirty=false);
function setTrackColor(value){$('tl-track-color').value=value;$('tl-track-color-hex').value=value;$('tl-track-color-presets').querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.trackColor===value.toLowerCase())));}
function trackColorMode(){const parent=$('tl-track-parent').value,inherit=$('tl-track-color-inherit');$('tl-track-inherit-row').hidden=!parent;if(!parent)inherit.checked=false;const inherited=!!parent&&inherit.checked;if(inherited)setTrackColor(TimelineTree.colors(data.tracks).get(parent));for(const el of [$('tl-track-color'),$('tl-track-color-hex'),...$('tl-track-color-presets').querySelectorAll('button')])el.disabled=inherited;}
$('tl-track-color').oninput=()=>setTrackColor($('tl-track-color').value);
$('tl-track-color-hex').oninput=()=>{const value=$('tl-track-color-hex').value;if(TimelineTree.validColor(value))setTrackColor(value.toLowerCase());};
$('tl-track-color-inherit').onchange=trackColorMode;
$('tl-track-color-presets').querySelectorAll('button').forEach(b=>b.onclick=()=>{setTrackColor(b.dataset.trackColor);trackDirty=true;});
function trackSpeakers(){const parent=$('tl-track-parent').value,previous=$('tl-track-speaker').value,root=parent?TimelineTree.root(data.tracks,parent):null;$('tl-track-speaker').replaceChildren(new Option((globalThis.CorporiumI18n?.f("405df5be5836e5",()=>[])??'未指定'),''),...(data.speakers||[]).map(r=>new Option(CorporiumPeople.label(r),r.id)));$('tl-track-speaker').value=parent?(root?.speaker_id||''):previous;$('tl-track-speaker').disabled=!!parent;$('tl-track-new-speaker').hidden=!!parent;$('tl-track-inheritance').textContent=parent?(globalThis.CorporiumI18n?.f("4b8d164d944c8b",()=>[])??'继承父轨道的说话人；修改请打开顶层轨道设置。'):'';}
function trackParents(value=''){const kind=$('tl-track-kind').value;$('tl-track-parent').replaceChildren(new Option(kind==='language'?(globalThis.CorporiumI18n?.f("237048df1fbeee",()=>[])??'请选择句子父轨道'):(globalThis.CorporiumI18n?.f("d886cdd302972e",()=>[])??'无：顶层轨道'),''),...data.tracks.filter(t=>t.id!==editingTrack?.id&&t.kind!=='language'&&(kind!=='language'||t.kind==='sentence')).map(t=>new Option(trackLabel(t),t.id)));$('tl-track-parent').value=value;$('tl-track-parent').disabled=kind==='sentence';if(kind==='sentence')$('tl-track-parent').value='';trackSpeakers();trackColorMode();}
async function openTrack(id=null,parent=null,speakerId=null){await noDraft();trackDirty=false;editingTrack=data.tracks.find(t=>t.id===id)||null;$('tl-track-title').textContent=id?(globalThis.CorporiumI18n?.f("8afe34f4750dec",()=>[])??'轨道设置'):(globalThis.CorporiumI18n?.f("6628aba481020e",()=>[])??'新建轨道');$('tl-track-name').value=editingTrack?.name||(parent?(data.tracks.find(t=>t.id===parent)?.kind==='sentence'?(globalThis.CorporiumI18n?.f("448763641a0388",()=>[])??'语言片段'):(globalThis.CorporiumI18n?.f("adede3d26612f9",()=>[])??'事件标注')):'');$('tl-track-kind').value=editingTrack?.kind||(parent?(data.tracks.find(t=>t.id===parent)?.kind==='sentence'?'language':'event'):'sentence');trackParents(editingTrack?.parent_id||parent||'');if(!editingTrack?.parent_id&&!parent)$('tl-track-speaker').value=editingTrack?editingTrack.speaker_id||'':(speakerId??'');$('tl-track-delete').hidden=!editingTrack;setTrackColor(editingTrack?.color||TimelineTree.colors(data.tracks).get(parent)||TimelineTree.nextColor(data.tracks));$('tl-track-color-inherit').checked=!!$('tl-track-parent').value&&!editingTrack?.color;trackColorMode();$('timeline-track-dialog').showModal();}
$('tl-track-kind').onchange=()=>trackParents($('tl-track-parent').value);$('tl-track-parent').onchange=()=>{trackSpeakers();if($('tl-track-parent').value&&!editingTrack)$('tl-track-color-inherit').checked=true;trackColorMode();};
$('tl-track-new-speaker').onclick=safeTL(async()=>{const id=await CorporiumPeople.open('speaker',true);Object.assign(data,await call('catalog'));trackSpeakers();if(id){$('tl-track-speaker').value=id;trackDirty=true;}renderTracks();});
$('tl-add-track').onclick=safeTL(()=>openTrack());
$('tl-track-form').onsubmit=safeTL(async e=>{e.preventDefault();await save('track',{track_id:editingTrack?.id,name:$('tl-track-name').value,kind:$('tl-track-kind').value,parent_id:$('tl-track-parent').value||null,speaker_id:$('tl-track-speaker').value||null,color:$('tl-track-parent').value&&$('tl-track-color-inherit').checked?null:$('tl-track-color-hex').value});$('timeline-track-dialog').close();});
async function deleteEmptyTrack(trackId){const target=data?.tracks.find(t=>t.id===trackId);if(!target||!await corporiumConfirm((globalThis.CorporiumI18n?.f("37d4c577a4969c",()=>[])??'删除这条空轨道？可撤销；有区间或子轨道时不能删除。')))return false;await save('delete-track',{track_id:target.id,confirmed:true});return true;}
$('tl-track-delete').onclick=safeTL(async()=>{if(editingTrack&&await deleteEmptyTrack(editingTrack.id))$('timeline-track-dialog').close();});
function dependencyFields(i){const t=data.tracks.find(t=>t.id===i.track_id);return `<div id="tl-dependency-fields" class="tl-dependency-fields">${t?.parent_id?(globalThis.CorporiumI18n?.f("f7b8b3bff3bdc0",()=>[data.intervals.filter(p=>p.track_id===t.parent_id).map(p=>`<option value="${esc(p.id)}" ${p.id===i.parent_id?'selected':''}>${esc(time(p.start_ms)+'—'+time(p.end_ms)+' '+p.text)}</option>`).join('')])??`<label>父区间<select id="tl-parent-interval" aria-label="父区间"><option value="">按时间范围匹配</option>${data.intervals.filter(p=>p.track_id===t.parent_id).map(p=>`<option value="${esc(p.id)}" ${p.id===i.parent_id?'selected':''}>${esc(time(p.start_ms)+'—'+time(p.end_ms)+' '+p.text)}</option>`).join('')}</select></label>`):''}${t?.kind==='language'?(globalThis.CorporiumI18n?.f("25a14e29509506",()=>[i.code_span_id?'disabled':'',(data.codes||[]).map(c=>`<option value="${esc(c.id)}" ${c.id===i.code_id?'selected':''}>${esc(CorporiumPeople.label(c))}</option>`).join(''),i.code_span_id?'hidden':''])??`<label>语言<select id="tl-code" aria-label="片段语言" ${i.code_span_id?'disabled':''}><option value="">未确定</option>${(data.codes||[]).map(c=>`<option value="${esc(c.id)}" ${c.id===i.code_id?'selected':''}>${esc(CorporiumPeople.label(c))}</option>`).join('')}</select></label><button id="tl-new-code" type="button" ${i.code_span_id?'hidden':''}>＋ 新建语言标记</button>`):''}</div>`;}
function bindDependencies(i){if(i.id&&i.parent_id){const b=document.createElement('button');b.type='button';b.dataset.tlAction='parent';b.textContent='↑';b.title=(globalThis.CorporiumI18n?.f("02834c7bcc395b",()=>[])??'查看父区间');b.setAttribute('aria-label',(globalThis.CorporiumI18n?.f("20fb8661899395",()=>[])??'查看父区间'));b.onclick=safeTL(async()=>{await noDraft();selectedInterval=i.parent_id;renderTracks();await editor();});$('tl-editor').querySelector('.tl-icon-grid').append(b);}for(const id of ['tl-parent-interval','tl-code'])if($(id))$(id).onchange=()=>dirtyInterval=true;if($('tl-new-code'))$('tl-new-code').onclick=safeTL(async()=>{const id=await CorporiumPeople.open('code',true);Object.assign(data,await call('catalog'));const select=$('tl-code'),old=select.value;select.replaceChildren(new Option((globalThis.CorporiumI18n?.f("bc58eecf164090",()=>[])??'未确定'),''),...data.codes.map(c=>new Option(CorporiumPeople.label(c),c.id)));select.value=id||old;if(id)dirtyInterval=true;renderTracks();});}
makeDialog('timeline-child-dialog',(globalThis.CorporiumI18n?.f("4a546a67a6316f",()=>[])??'<h2>用选区创建子标注</h2><label>子轨道<select id="tl-child-track"></select></label><p>选区必须完整落在一个父区间内。没有对应子轨道时，请先在父轨道标题处点击 ＋。</p><button id="tl-child-confirm" class="primary">使用选中时间</button>'));
async function openChildDialog(preferredTrackId=null){await noDraft();if(!timeSelection)throw Error((globalThis.CorporiumI18n?.f("63bbef42cd7524",()=>[])??'请先拖选一段时间'));$('tl-child-track').replaceChildren(...data.tracks.filter(t=>t.parent_id).map(t=>new Option(trackLabel(t),t.id)));if(!$('tl-child-track').value)throw Error((globalThis.CorporiumI18n?.f("89ffb7a66d8e1e",()=>[])??'请先在父轨道标题旁点击 ＋，创建子轨道'));if(preferredTrackId&&[...$('tl-child-track').options].some(o=>o.value===preferredTrackId))$('tl-child-track').value=preferredTrackId;$('timeline-child-dialog').showModal();}
$('tl-create-child').onclick=safeTL(()=>openChildDialog());
$('tl-child-confirm').onclick=safeTL(()=>{showDraft($('tl-child-track').value,...timeSelection);selectedInterval=null;pendingEntry=null;dirtyInterval=true;$('timeline-child-dialog').close();});
document.addEventListener('corporium-people-changed',safeTL(async()=>{if(data){Object.assign(data,await call('catalog'));renderTracks();}}));
$('tl-play').onclick=safeTL(async()=>{if(!media.paused){boundedPlayer.stop();return;}await playTimeSelection();});$('tl-play-region').onclick=safeTL(async()=>{const i=currentInterval();if(!i)throw Error((globalThis.CorporiumI18n?.f("51146b7a7fbc37",()=>[])??'请先选中区间'));setSelection(i.start_ms,i.end_ms);await playTimeSelection(true);});$('tl-loop').onclick=()=>{loop=!loop;transportIcon('tl-loop','loop',(globalThis.CorporiumI18n?.f("1a11a7d406c8c4",()=>[])??'循环选中'),loop);refreshTimelineVolume();};$('tl-speed').onchange=()=>{media.playbackRate=Number($('tl-speed').value);media.preservesPitch=true;};
async function windowChange(){[from,span]=TimelineGeometry.viewport(from,Number($('tl-span').value),data.extent);schedulePan(false);}
$('tl-span').onchange=safeTL(windowChange);$('tl-window-back').onclick=safeTL(async()=>{setSelection(0,0);seek(Math.max(0,head-2000));if(head<from||head>from+span)from=head;await load();});$('tl-window-next').onclick=safeTL(async()=>{setSelection(0,0);seek(Math.min(data.media?.metadata.duration_ms??data.extent[1],head+2000));if(head<from||head>from+span)from=head;await load();});$('tl-follow').onclick=safeTL(async()=>{from=Math.floor(head/span)*span;await load();});
const oldWorkspace=setWorkspace;setWorkspace=async function(name){if(workspace==='timeline'&&name!=='timeline'){await noDraft();if(draftInterval)clearSentence();remember();media.pause();}await oldWorkspace(name);panel.hidden=name!=='timeline';tab.setAttribute('aria-pressed',String(name==='timeline'));if(name==='timeline'){if(!window.CorporiumViews?.current('timeline'))await reloadView();else{drawWave();paintSelection();}}};tab.onclick=safeTL(()=>setWorkspace('timeline'));
async function reloadView(){missingNotified.clear();await textOptions($('tl-text').value);await list();if(pendingEntry&&!selectedInterval&&!draftInterval&&!timelineHasSentenceDraft())await renderPendingEditor(pendingEntry);}
window.corporiumReloadTimeline=reloadView;
window.corporiumPrepareRecording=noDraft;
window.corporiumOpenRecordedTimeline=async function(id){await noDraft();sid=id;await setWorkspace('timeline');await list();await load();};
document.addEventListener('corporium-independent-saved',()=>{if(workspace==='timeline')void pending();});
const oldLanguage=switchLanguage;switchLanguage=async function(lid){if(workspace==='timeline')await noDraft();remember();media.pause();window.stopSentenceAudio?.();boundedPlayer.stop();await oldLanguage(lid);const state=remembered.get(activeLanguage)||{};sid=state.sid||null;from=state.from||0;span=state.span||60000;head=state.head||0;selectedInterval=state.selectedInterval||null;pendingEntry=state.pendingEntry||null;pendingPage=state.page||1;assetId=null;dirtyInterval=false;if(workspace==='timeline'){missingNotified.clear();await textOptions(state.text||'');await list();}};
async function renderPendingEditor(id){const lid=activeLanguage,kind=id.startsWith('independent:')?'independent':'corpus',rid=kind==='independent'?id.slice(12):id,d=await api('segmentation?'+new URLSearchParams({kind,id:rid}));await window.corporiumPrepareSentences?.([{kind,id:rid,language_id:d.owner_language}]);if(lid!==activeLanguage||pendingEntry!==id||selectedInterval||draftInterval)return;$('tl-editor').innerHTML='<div class="tl-editor-body"><article class="entry">'+renderEditableExample({...d.body,text_language_id:d.owner_language},kind,rid)+'</article></div>';}
const oldRefresh=refreshExampleViews;refreshExampleViews=async function(...args){await oldRefresh(...args);if(workspace==='timeline'){$('tl-editor').dataset.intervalKey='';await load();if(pendingEntry&&!selectedInterval&&!draftInterval)await renderPendingEditor(pendingEntry);}};
const oldUndo=undoCommand;undoCommand=async function(kind){if(workspace==='timeline')await noDraft();await oldUndo(kind);$('tl-editor').dataset.intervalKey='';document.dispatchEvent(new Event('corporium-alignment-changed'));if(workspace==='timeline')await list();};
document.addEventListener('keydown',safeTL(async e=>{if(workspace!=='timeline'||e.target.closest('input,textarea,select,[contenteditable]')||document.querySelector('dialog[open]'))return;if(e.code==='Space'){e.preventDefault();if(!e.repeat)$('tl-play').click();}if(e.key==='i'&&$('tl-set-in'))$('tl-set-in').click();if(e.key==='o'&&$('tl-set-out'))$('tl-set-out').click();}));
window.addEventListener('beforeunload',e=>{if(dirtyInterval&&!draftInterval||$('timeline-track-dialog').open&&trackDirty){e.preventDefault();e.returnValue='';}});
function syncPan(){if(!data)return;const a=Math.min(data.extent[0],from),z=Math.max(data.extent[1],from+span);$('tl-pan').min=a;$('tl-pan').max=Math.max(a,z-span);$('tl-pan').value=from;$('tl-pan').disabled=z-a<=span;$('tl-pan-label').textContent=waveTime(from)+'—'+waveTime(from+span);$('tl-zoom-out').disabled=span>=Math.max(1,data.extent[1]-data.extent[0]||60000);$('tl-zoom-in').disabled=span<=1;}
let panFrame=0,viewportBusy=false,waveOnFrame=false;
// Keep input cheap, paint only the latest viewport, and let playback retain its
// own frame loop. Already complete interval data needs no background task reload.
function schedulePan(fetchWave=true){request++;viewportBusy=true;waveOnFrame||=fetchWave;clearTimeout(wheelTimer);wheelTimer=setTimeout(()=>{viewportBusy=false;void loadWave();},130);if(!panFrame)panFrame=requestAnimationFrame(()=>{panFrame=0;syncSpan();renderViewport();drawWave();remember();if(waveOnFrame){waveOnFrame=false;void loadWave();}});}
$('tl-pan').oninput=safeTL(()=>{from=Number($('tl-pan').value);schedulePan();});
function setSelection(a,z){boundedPlayer.stop();timeSelection=z>a?[Math.round(a),Math.round(z)]:null;paintSelection();queueMicrotask(refreshTimelineVolume);}
function paintSelection(){const label=$('tl-selection-label');label.textContent=timeSelection?(globalThis.CorporiumI18n?.f("872ed6acfc4755",()=>[time(timeSelection[0]),time(timeSelection[1]),sec(timeSelection[1]-timeSelection[0])])??'选中 '+time(timeSelection[0])+'—'+time(timeSelection[1])+' · '+sec(timeSelection[1]-timeSelection[0])+' 秒'):'';
 for(const el of panel.querySelectorAll('.tl-range-highlight')){const a=timeSelection?Math.max(from,timeSelection[0]):0,z=timeSelection?Math.min(from+span,timeSelection[1]):0;el.hidden=!timeSelection||z<=a;el.style.left=(a-from)/span*100+'%';el.style.width=Math.max(0,(z-a)/span*100)+'%';}}

async function playTimeSelection(forceBlock=false){if(!data?.media||data.media.unavailable)throw Error((globalThis.CorporiumI18n?.f("a5b371208eba8d",()=>[])??'请先导入或重新链接媒体'));const duration=data.media.metadata.duration_ms,range=timeSelection||(loop&&currentInterval()?[currentInterval().start_ms,currentInterval().end_ms]:[head>=duration?0:head,duration]);playingVolumeContext=window.CorporiumVolume.timelineContext(currentInterval(),range,sid);window.CorporiumVolume.bind(media,playingVolumeContext);refreshTimelineVolume();await boundedPlayer.start(range[0]/1000,range[1]/1000,{repeat:!timeSelection&&loop||forceBlock&&loop});}
panel.addEventListener('pointerdown',e=>{const area=e.target.closest('.tl-wave,.tl-ruler,.tl-lane');if(!area||e.button!==0||!data)return;const isLane=area.classList.contains('tl-lane'),block=e.target.closest('[data-interval]');if(isLane&&!e.shiftKey&&block)return;
 e.preventDefault();e.stopImmediatePropagation();const box=area.getBoundingClientRect(),at=from+Math.max(0,Math.min(1,(e.clientX-box.left)/box.width))*span;area.tabIndex=-1;area.focus({preventScroll:true});rangeGesture={area,box,start:at,x:e.clientX,pointer:e.pointerId,moved:false};area.setPointerCapture(e.pointerId);setSelection(0,0);
},true);
panel.addEventListener('pointermove',e=>{if(!rangeGesture||e.pointerId!==rangeGesture.pointer)return;e.preventDefault();e.stopImmediatePropagation();const g=rangeGesture;g.moved||=Math.abs(e.clientX-g.x)>3;const at=from+Math.max(0,Math.min(1,(e.clientX-g.box.left)/g.box.width))*span;if(g.moved)setSelection(Math.min(g.start,at),Math.max(g.start,at));},true);
panel.addEventListener('pointerup',e=>{if(!rangeGesture||e.pointerId!==rangeGesture.pointer)return;e.preventDefault();e.stopImmediatePropagation();const g=rangeGesture;rangeGesture=null;g.area.releasePointerCapture(e.pointerId);if(!g.moved){setSelection(0,0);if(g.area.classList.contains('tl-lane')){if(!timelineHasSentenceDraft()&&!dirtyInterval)clearSentence();}else seek(g.start);}else if(timeSelection){if(!timelineHasSentenceDraft()&&draftInterval&&pendingEntry&&!selectedInterval){const track=data.tracks.find(t=>t.id===g.area.dataset.track);if(track?.kind==='sentence'){draftInterval.track_id=track.id;$('tl-draft-track').value=track.id;}[draftInterval.start_ms,draftInterval.end_ms]=timeSelection;$('tl-start').value=sec(timeSelection[0]);$('tl-end').value=sec(timeSelection[1]);dirtyInterval=true;}}},true);
panel.addEventListener('pointercancel',()=>{rangeGesture=null;},true);

// Layout preferences affect only presentation, never alignment times.
let layoutPrefs={};try{layoutPrefs=JSON.parse(localStorage.getItem('corporium-timeline-layout')||'{}')||{};}catch{}
waveGain=Math.max(1,Math.min(4,Number(layoutPrefs.waveGain)||1));
$('tl-wave-gain').value=Math.log(waveGain)/Math.log(4)*1000;
function syncWaveGain(){const label=waveGain.toFixed(2).replace(/\.?0+$/,'')+'×';$('tl-wave-gain-label').textContent=label;$('tl-wave-gain').title=(globalThis.CorporiumI18n?.f("501f83810b0f4d",()=>[label])??'波形纵向放大：'+label+'（仅显示，不改变音量）');$('tl-wave-gain').setAttribute('aria-valuetext',label);}
$('tl-wave-gain').oninput=()=>{waveGain=4**(Number($('tl-wave-gain').value)/1000);layoutPrefs.waveGain=waveGain;syncWaveGain();scheduleWaveDraw();};$('tl-wave-gain').onchange=storeLayout;syncWaveGain();
const trackHeight=id=>Math.max(40,Math.min(300,Number(layoutPrefs.tracks?.[id])||64));
const ipaStyle=lid=>languageTypography(JSON.parse(languageList.find(l=>l.id===(lid||activeLanguage))?.metadata||'{}'));
function storeLayout(){try{localStorage.setItem('corporium-timeline-layout',JSON.stringify(layoutPrefs));}catch{}}
videoToggle.onclick=()=>{layoutPrefs.videoCollapsed=!layoutPrefs.videoCollapsed;applyLayout();storeLayout();};
function applyLayout(){
 if(workspace!=='timeline'||panel.hidden)return;
 // Default sizing reserves the ruler, waveform and first sentence track.
 // Explicit divider preferences continue to control the user's own layout.
 const box=panel.querySelector('.tl-layout');if(!box.getClientRects().length)return;
 const appBarBottom=document.querySelector('#app-bar')?.getBoundingClientRect().bottom||0;
 const toolbarEl=document.querySelector('#workspace-toolbar');
 const topChrome=toolbarEl?.closest('#app-bar')?appBarBottom:appBarBottom+(toolbarEl?.getBoundingClientRect().height||0);
 const statusHeight=document.querySelector('#app-status')?.getBoundingClientRect().height||0;
 const room=Math.max(360,innerHeight-topChrome-statusHeight-42);
 const fitLower=Math.max(220,Math.round(room*.38)),height=Math.max(48,Math.min(360,Number(layoutPrefs.wave)||68));
 panel.style.setProperty('--tl-wave-height',height+'px');
 const stage=panel.querySelector('.tl-stage'),axes=panel.querySelector('.tl-scroll-axes'),tracks=[...panel.querySelectorAll('.tl-track')];
 const stageStyle=getComputedStyle(stage),reserved=[...stage.children].filter(n=>n!==axes).reduce((sum,n)=>sum+n.getBoundingClientRect().height+(parseFloat(getComputedStyle(n).marginTop)||0)+(parseFloat(getComputedStyle(n).marginBottom)||0),0)+(parseFloat(stageStyle.paddingTop)||0)+(parseFloat(stageStyle.paddingBottom)||0)+2;
 const visibleTrack=tracks[Math.min(1,tracks.length-1)]||tracks[0];
 const firstTracks=visibleTrack?visibleTrack.getBoundingClientRect().bottom-axes.getBoundingClientRect().top+axes.scrollTop:height+136;
 const fitUpper=Math.max(260,Math.min(room-fitLower,Math.ceil(reserved+firstTracks+10)),Math.round(room*.58));
 panel.style.setProperty('--tl-upper-height',Math.max(260,Math.min(1000,Number(layoutPrefs.upper)||fitUpper))+'px');
 panel.style.setProperty('--tl-lower-height',Math.max(layoutPrefs.lower?280:220,Math.min(800,Number(layoutPrefs.lower)||fitLower))+'px');
 lower.classList.toggle('video-collapsed',!!layoutPrefs.videoCollapsed);videoToggle.textContent=layoutPrefs.videoCollapsed?'‹':'›';videoToggle.setAttribute('aria-expanded',String(!layoutPrefs.videoCollapsed));
 const max=Math.max(170,Math.min(560,box.clientWidth*.52));panel.style.setProperty('--tl-video-width',Math.max(170,Math.min(max,Number(layoutPrefs.sidebar)||240))+'px');
 const canvas=$('tl-wave'),w=Math.max(1,Math.round(canvas.clientWidth*devicePixelRatio)),h=Math.round(height*devicePixelRatio),changed=canvas.width!==w||canvas.height!==h;canvas.height=h;canvas.width=w;drawWave();if(changed&&assetId)void loadWave();
}
new MutationObserver(scheduleWaveDraw).observe(document.documentElement,{attributes:true,attributeFilter:['data-theme']});
const layoutObserver=new ResizeObserver(applyLayout);for(const node of [panel.querySelector('.tl-layout'),panel.querySelector('.tl-toolbar'),panel.querySelector('.tl-status-row'),$('tl-tracks')])layoutObserver.observe(node);window.addEventListener('resize',applyLayout);document.addEventListener('corporium-chrome-layout',applyLayout);
function syncSpan(){let opt=$('tl-custom-span');if(![10000,30000,60000,300000,1800000].includes(span)){if(!opt){opt=new Option('','');opt.id='tl-custom-span';$('tl-span').append(opt);}opt.value=span;opt.textContent=span<1000?(globalThis.CorporiumI18n?.f("6a2a03853fae3f",()=>[span])??span+' 毫秒'):(globalThis.CorporiumI18n?.f("2bbca1ce768e41",()=>[(span/1000).toFixed(span<10000?2:1)])??(span/1000).toFixed(span<10000?2:1)+' 秒');}$('tl-span').value=span;}
panel.querySelector('.tl-scroll-axes').addEventListener('wheel',e=>{const axes=e.currentTarget;if(e.ctrlKey||(e.shiftKey&&e.target.closest('.tl-wave,.tl-lane'))||axes.scrollHeight<=axes.clientHeight+1)return;e.preventDefault();axes.scrollTop+=e.deltaY*(e.deltaMode===1?16:e.deltaMode===2?axes.clientHeight:1);},{passive:false});
let wheelTimer;
for(const [id,delta] of [['tl-zoom-out',100],['tl-zoom-in',-100]])$(id).onclick=safeTL(()=>{[from,span]=TimelineGeometry.zoom(from,span,.5,delta,data.extent);schedulePan(false);});
panel.addEventListener('wheel',e=>{
 if((!e.ctrlKey&&!e.shiftKey)||!data)return;const axis=e.target.closest('.tl-wave,.tl-lane');if(!axis)return;
 e.preventDefault();const area=axis.getBoundingClientRect();if(area.width<=0)return;
 if(e.shiftKey&&!e.ctrlKey){
  // Some browsers report Shift+wheel on deltaX; use the dominant axis once.
  const delta=Math.abs(e.deltaX||0)>Math.abs(e.deltaY)?e.deltaX:e.deltaY,pixels=delta*(e.deltaMode===1?16:e.deltaMode===2?area.width:1);
  const next=TimelineGeometry.viewport(from+Math.sign(pixels)*Math.max(1,Math.abs(pixels)*span/area.width),span,data.extent)[0];
  if(next!==from){from=next;clearTimeout(wheelTimer);schedulePan();}return;
 }
 const ratio=Math.max(0,Math.min(1,(e.clientX-area.left)/area.width)),delta=e.deltaY*(e.deltaMode===1?16:e.deltaMode===2?100:1);
 [from,span]=TimelineGeometry.zoom(from,span,ratio,delta,data.extent);schedulePan(false);
},{passive:false});
let resizing=null;
panel.addEventListener('pointerdown',e=>{const handle=e.target.closest('[data-tl-resize]');if(!handle||e.button!==0)return;e.preventDefault();const kind=handle.dataset.tlResize,track=handle.dataset.resizeTrack;resizing={handle,kind,track,x:e.clientX,y:e.clientY,start:kind==='sidebar'?videoPanel.getBoundingClientRect().width:kind==='lower'?lower.clientHeight:kind==='upper'?panel.querySelector('.tl-layout').clientHeight:kind==='wave'?$('tl-wave').clientHeight:trackHeight(track)};handle.setPointerCapture(e.pointerId);});
function resizeValue(r,value){if(r.kind==='track'){layoutPrefs.tracks||={};layoutPrefs.tracks[r.track]=Math.max(40,Math.min(300,value));const row=r.handle.closest('.tl-track');row.style.setProperty('--tl-track-height',layoutPrefs.tracks[r.track]+'px');}else{layoutPrefs[r.kind]=Math.max(r.kind==='sidebar'?170:r.kind==='lower'?320:r.kind==='upper'?280:48,Math.min(r.kind==='sidebar'?560:r.kind==='lower'?800:r.kind==='upper'?1000:360,value));applyLayout();}}
panel.addEventListener('pointermove',e=>{if(!resizing)return;resizeValue(resizing,resizing.start+(resizing.kind==='sidebar'?resizing.x-e.clientX:e.clientY-resizing.y));});
panel.addEventListener('pointerup',()=>{if(resizing){resizing=null;storeLayout();}});panel.addEventListener('pointercancel',()=>{resizing=null;storeLayout();});
panel.addEventListener('keydown',e=>{const h=e.target.closest('[data-tl-resize]');if(!h||!['ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(e.key))return;e.preventDefault();const kind=h.dataset.tlResize,track=h.dataset.resizeTrack,r={handle:h,kind,track};const current=kind==='track'?trackHeight(track):kind==='sidebar'?videoPanel.clientWidth:kind==='lower'?lower.clientHeight:kind==='upper'?panel.querySelector('.tl-layout').clientHeight:$('tl-wave').clientHeight;resizeValue(r,current+(['ArrowLeft','ArrowUp'].includes(e.key)?-10:10));storeLayout();});
makeDialog('timeline-manager',(globalThis.CorporiumI18n?.f("0e1378a9d9a52b",()=>[])??`<h2>管理时间轴</h2><form id="tl-create-form" class="tl-manager-create"><input id="tl-create-name" aria-label="新时间轴名称" maxlength="200" placeholder="名称可留空，导入后使用媒体名称"><button type="submit" class="primary">新建时间轴</button></form><p class="tl-muted">复制独立的轨道和时间区间，继续引用原句与媒体。删除时间轴不删除原句或媒体文件，可撤销。</p><p id="tl-manager-error" role="alert"></p><div id="tl-manager-list"></div>`));
let managerRows=[],managerLanguage=null,managerBusy=false,managerDrag=null;
const managerList=$('tl-manager-list');managerList.setAttribute('role','list');managerList.setAttribute('aria-label',(globalThis.CorporiumI18n?.f("1813c164cecf55",()=>[])??'时间轴列表，拖动手柄排序'));
function managerLock(busy){managerBusy=busy;for(const el of $('timeline-manager').querySelectorAll('button,input'))el.disabled=busy;}
function clearManagerDrag(){const drag=managerDrag;managerDrag=null;if(drag){drag.row.classList.remove('is-dragging');if(drag.row.hasPointerCapture(drag.pointer))drag.row.releasePointerCapture(drag.pointer);}for(const row of managerList.children)delete row.dataset.rowDrop;}
async function saveManagerOrder(focusId){
 if(managerBusy)return;
 const snapshot=managerRows.map(r=>({id:r.id,revision:r.revision})),order=[...managerList.children].map(r=>r.dataset.sessionRow);
 if(order.every((id,i)=>id===managerRows[i]?.id))return;
 managerLock(true);
 try{
  await noDraft();if(activeLanguage!==managerLanguage)throw Error((globalThis.CorporiumI18n?.f("8f6db32177c9ba",()=>[])??'语言已变化，请重新打开时间轴管理'));
  const result=await call('reorder',{snapshot,order,_language:managerLanguage}),fresh=result.sessions;
  // Keep unsaved name inputs; action handlers read the current snapshot each time.
  managerRows=fresh;
  if(data?.session){const current=fresh.find(r=>r.id===data.session.id);if(current)Object.assign(data.session,current);}
  await refreshUndo();
 }catch(error){for(const model of managerRows){const row=[...managerList.children].find(r=>r.dataset.sessionRow===model.id);if(row)managerList.append(row);}$('tl-manager-error').textContent=error.message;}
 finally{managerLock(false);const row=[...managerList.children].find(r=>r.dataset.sessionRow===focusId);row?.querySelector('.tl-manager-grip').focus({preventScroll:true});}
}
managerList.addEventListener('pointerdown',e=>{
 const grip=e.target.closest('.tl-manager-grip');if(!grip||e.button!==0||managerBusy)return;
 e.preventDefault();const row=grip.closest('.tl-manager-row');managerDrag={row,pointer:e.pointerId,x:e.clientX,y:e.clientY,moved:false};row.setPointerCapture(e.pointerId);grip.focus({preventScroll:true});
});
managerList.addEventListener('pointermove',e=>{
 const drag=managerDrag;if(!drag||e.pointerId!==drag.pointer)return;
 if(!drag.moved&&Math.hypot(e.clientX-drag.x,e.clientY-drag.y)<5)return;
 drag.moved=true;drag.row.classList.add('is-dragging');for(const row of managerList.children)delete row.dataset.rowDrop;drag.target=null;
 const box=managerList.getBoundingClientRect(),target=document.elementFromPoint(e.clientX,e.clientY)?.closest('.tl-manager-row');
 if(e.clientY>=box.top&&e.clientY<=box.bottom&&target&&target!==drag.row&&target.parentElement===managerList){drag.target=target;const rect=target.getBoundingClientRect();drag.where=e.clientY<rect.top+rect.height/2?'before':'after';target.dataset.rowDrop=drag.where;}
 if(e.clientY<box.top+28)managerList.scrollTop-=12;else if(e.clientY>box.bottom-28)managerList.scrollTop+=12;
});
managerList.addEventListener('pointerup',e=>{const drag=managerDrag;if(!drag||e.pointerId!==drag.pointer)return;const changed=drag.moved&&drag.target;if(changed)drag.target[drag.where](drag.row);clearManagerDrag();if(changed)void saveManagerOrder(drag.row.dataset.sessionRow);});
managerList.addEventListener('pointercancel',clearManagerDrag);
managerList.addEventListener('lostpointercapture',clearManagerDrag);
managerList.addEventListener('keydown',e=>{
 const grip=e.target.closest('.tl-manager-grip');if(!grip||managerBusy||!['ArrowUp','ArrowDown'].includes(e.key))return;
 e.preventDefault();const row=grip.closest('.tl-manager-row'),target=e.key==='ArrowUp'?row.previousElementSibling:row.nextElementSibling;
 if(!target)return;target[e.key==='ArrowUp'?'before':'after'](row);void saveManagerOrder(row.dataset.sessionRow);
});
$('timeline-manager').addEventListener('cancel',e=>{if(managerBusy)e.preventDefault();else clearManagerDrag();});
$('timeline-manager').addEventListener('close',clearManagerDrag);
async function showManager(){
 await noDraft();if(activeLanguage==='all')throw Error((globalThis.CorporiumI18n?.f("3f1778341c2b18",()=>[])??'请先选择一种语言'));if(managerBusy)return;
 $('tl-manager-error').textContent='';managerLanguage=activeLanguage;const rows=await call('list');if(activeLanguage!==managerLanguage)return;managerRows=rows;
 const scroll=managerList.scrollTop;
 managerList.innerHTML=rows.map(r=>(globalThis.CorporiumI18n?.f("73e4b796507dca",()=>[r.id===sid?'is-current':'',esc(r.id),esc(r.name),esc(r.name),esc(r.media_name||(globalThis.CorporiumI18n?.f("299b93b27b55a6",()=>[])??'尚未导入媒体')),esc(r.media_name||(globalThis.CorporiumI18n?.f("5e1bcb2617c711",()=>[])??'尚未导入媒体')),r.id===sid?(globalThis.CorporiumI18n?.f("7f9e5e978df4cf",()=>[])??' · 当前时间轴'):''])??`<div class="tl-manager-row ${r.id===sid?'is-current':''}" role="listitem" data-session-row="${esc(r.id)}"><button type="button" class="tl-manager-grip" aria-label="排序：${esc(r.name)}" title="拖动排序；方向键上移或下移">⠿</button><div class="tl-manager-name"><input aria-label="时间轴名称" value="${esc(r.name)}" maxlength="200"><small title="${esc(r.media_name||'尚未导入媒体')}">${esc(r.media_name||'尚未导入媒体')}${r.id===sid?' · 当前时间轴':''}</small></div><div class="tl-manager-actions"><button data-action="open">打开</button><button data-action="rename">保存名称</button><button data-action="duplicate">复制</button><button data-action="delete">删除</button></div></div>`)).join('')||(globalThis.CorporiumI18n?.f("345234d6dbbf2f",()=>[])??'<p>还没有时间轴，先新建一条。</p>');
 managerList.scrollTop=scroll;
 for(const row of managerList.children){if(!row.dataset.sessionRow)continue;row.querySelectorAll('[data-action]').forEach(button=>button.onclick=async()=>{
  if(managerBusy)return;
  const model=managerRows.find(r=>r.id===row.dataset.sessionRow);if(!model)return;
  try{
   await noDraft();const action=button.dataset.action;
   if(action==='open'){media.pause();sid=model.id;selectedInterval=pendingEntry=null;assetId=null;head=from=0;await list();$('timeline-manager').close();return;}
   if(action==='delete'&&!await corporiumConfirm((globalThis.CorporiumI18n?.f("1fe2302d06cadd",()=>[model.name])??'删除「'+model.name+'」及其所有对齐区间？原句和媒体文件保留，可撤销。')))return;
   managerLock(true);const r=await call(action,{id:model.id,revision:model.revision,name:action==='rename'?row.querySelector('input').value:undefined,confirmed:action==='delete'});
   if(action==='duplicate'){sid=r.id;selectedInterval=pendingEntry=null;assetId=null;head=from=0;}
   if(action==='delete'&&sid===model.id){sid=null;selectedInterval=pendingEntry=null;}
   await refreshUndo();document.dispatchEvent(new Event('corporium-alignment-changed'));await list();managerLock(false);await showManager();
  }catch(error){$('tl-manager-error').textContent=error.message;}finally{managerLock(false);}
 });}
 if(!$('timeline-manager').open)$('timeline-manager').showModal();
}
$('tl-manage').onclick=safeTL(showManager);
$('tl-create-form').onsubmit=async e=>{e.preventDefault();const b=e.submitter;b.disabled=true;try{await noDraft();const r=await call('create',{name:$('tl-create-name').value});sid=r.id;selectedInterval=pendingEntry=null;assetId=null;head=from=0;$('tl-create-name').value='';await refreshUndo();document.dispatchEvent(new Event('corporium-alignment-changed'));await list();$('timeline-manager').close();}catch(error){$('tl-manager-error').textContent=error.message;}finally{b.disabled=false;}};
// Resolve only the right-clicked object here; selection and the existing
// editor/save handlers are entered after the user chooses a command.
window.corporiumTimelineContext=(target,event)=>{
 if(!data||!(panel.contains(target)||$('tl-pending').contains(target)||target.closest('#tl-session-name')))return null;
 const {context,buttonAction,saved}=window.CorporiumContextCommands;
 const ui=(zh,en)=>globalThis.CorporiumI18n?.ui(zh,en)??zh,session=sid,source=data;
 const valid=()=>sid===session&&data===source;
 const block=target.closest('.tl-block[data-interval]');
 if(block){
  const id=block.dataset.interval,i=data.intervals.find(x=>x.id===id);if(!i)return null;
  const revision=i.revision,at=head;
  const select=async()=>{saved();await noDraft();if(!valid()||data.intervals.find(x=>x.id===id)?.revision!==revision)throw Error(ui('区间已改变，请重新打开菜单。','The interval changed. Open the menu again.'));clearSentence();selectedInterval=id;setSelection(i.start_ms,i.end_ms);panel.querySelectorAll('.tl-block').forEach(b=>b.classList.toggle('selected',b.dataset.interval===id));await editor();if(selectedInterval!==id)throw Error(ui('当前区间已改变。','The current interval changed.'));};
  const command=async selector=>{await select();const b=panel.querySelector(selector);if(!b||b.disabled||b.hidden)throw Error(ui('当前区间不支持此操作。','This command is unavailable for this interval.'));b.click();};
  return context(block,time(i.start_ms)+'—'+time(i.end_ms),[
   {id:'interval-play',label:ui('播放此区间','Play this interval'),disabled:!data.media||data.media.unavailable,run:()=>command('#tl-play-region')},
   i.entry_id&&!i.missing_entry?{id:'interval-edit',label:ui('编辑原句标注…','Edit source annotation…'),run:()=>command('#tl-editor [data-inline-start=""]')}:null,
   i.entry_id&&!i.missing_entry?{id:'interval-original',label:ui('返回原句','Go to original'),run:async()=>{saved();await openOriginal(i);}}:null,
   {id:'interval-time',label:ui('调整起止时间…','Adjust start and end…'),run:async()=>{await select();$('tl-start').focus();}},
   {separator:true},
   {id:'interval-split',label:ui('在播放头处拆分区间','Split interval at playhead')+' · '+time(at),disabled:at<=i.start_ms||at>=i.end_ms,run:async()=>{await select();seek(at);$('tl-split').click();}},
   {id:'interval-merge',label:ui('与后一区间合并…','Merge with next interval…'),disabled:!data.intervals.some(x=>x.track_id===i.track_id&&x.start_ms>=i.end_ms),run:()=>command('#tl-merge')},
   {id:'interval-delete',label:ui('删除对齐区间…','Delete alignment interval…'),danger:true,run:()=>command('#tl-delete')}
  ],()=>valid()&&data.intervals.find(x=>x.id===id)?.revision===revision);
 }
 const group=target.closest('.tl-speaker-group');
 if(group){
  const toggle=group.querySelector('[data-tree-toggle]');
  const raw=toggle?.dataset.treeToggle||'';
  const speakerId=raw.startsWith('speaker:')?raw.slice(8):'';
  const groupName=(toggle?.childNodes?.[0]?.textContent||toggle?.textContent||'').replace(/^[▸▾]\s*/,'').trim()||ui('未指定说话人','Unassigned speaker');
  const hasChildTracks=data.tracks.some(x=>x.parent_id);
  return {
   ...context(group,groupName,[
    {id:'speaker-add-track',label:ui('新建轨道…','New track…'),run:async()=>{saved();await openTrack(null,null,speakerId);}},
    {id:'speaker-create-child',label:ui('用选区创建子标注…','Create child annotation from selection…'),disabled:!timeSelection||!hasChildTracks,reason:!hasChildTracks?ui('请先在轨道右键新建子轨道','Create a child track from a track context menu first'):!timeSelection?ui('请先在时间轴拖选一段时间','Drag a time range on the timeline first'):'',run:async()=>{saved();await openChildDialog();}}
   ],valid),
   objectControls:toggle?[toggle]:[]
  };
 }
 const track=target.closest('.tl-track-title');
 if(track){const button=track.querySelector('[data-track-name]'),id=button?.dataset.trackName,t=data.tracks.find(x=>x.id===id);if(!t)return null;
  const rootTrack=TimelineTree.root(data.tracks,id),rootSpeaker=rootTrack?.speaker_id||'';
  const hasChildTracks=data.tracks.some(x=>x.parent_id);
  const hasChildren=data.tracks.some(x=>x.parent_id===id),hasIntervals=data.intervals.some(x=>x.track_id===id);
  return {
   ...context(track,t.name,[
    {id:'track-edit',label:ui('轨道设置…','Track settings…'),run:async()=>{saved();await openTrack(id);}},
    t.kind!=='language'?{id:'track-child',label:ui('新建子轨道…','New child track…'),run:async()=>{saved();await openTrack(null,id);}}:null,
    {id:'track-create-child',label:ui('用选区创建子标注…','Create child annotation from selection…'),disabled:!timeSelection||!hasChildTracks,reason:!hasChildTracks?ui('请先新建子轨道','Create a child track first'):!timeSelection?ui('请先在时间轴拖选一段时间','Drag a time range on the timeline first'):'',run:async()=>{saved();await openChildDialog(t.parent_id?id:null);}},
    {separator:true},
    {id:'track-new',label:ui('新建轨道…','New track…'),run:async()=>{saved();await openTrack(null,null,rootSpeaker);}},
    {id:'track-delete',label:ui('删除空轨道…','Delete empty track…'),danger:true,disabled:hasChildren||hasIntervals,reason:hasChildren||hasIntervals?ui('请先处理此轨道的子轨道与标注区间','Remove child tracks and intervals on this track first'):'',run:async()=>{saved();await deleteEmptyTrack(id);}}
   ],valid),
   objectControls:[...track.querySelectorAll('[data-tree-toggle]')]
  };
 }
 const pending=target.closest('[data-pending-entry]');
 if(pending)return context(pending,pending.querySelector('small')?.textContent||ui('待对齐句子','Unaligned sentence'),[{id:'pending-align',label:ui('为此句设置对齐区间…','Set an alignment interval for this sentence…'),run:()=>{saved();pending.click();}}],valid);
 const area=target.closest('.tl-wave,.tl-ruler,.tl-lane');
 if(area){const box=area.getBoundingClientRect(),point=event.type==='keydown'?head:Math.max(from,Math.min(from+span,from+(event.clientX-box.left)/box.width*span));
  const laneTrackId=area.dataset?.track||null;
  const laneSpeaker=laneTrackId?(TimelineTree.root(data.tracks,laneTrackId)?.speaker_id||''):'';
  const hasChildTracks=data.tracks.some(x=>x.parent_id);
  return context(area,time(point),[
   {id:'timeline-seek',label:ui('将播放头移到这里','Move playhead here'),run:()=>seek(point)},
   {id:'timeline-play-here',label:ui('从这里播放','Play from here'),disabled:!data.media||data.media.unavailable,run:async()=>{seek(point);timeSelection=null;paintSelection();await playTimeSelection();}},
   timeSelection?{id:'timeline-play-selection',label:ui('播放所选时间范围','Play selected time range'),run:()=>playTimeSelection()}:null,
   {separator:true},
   {id:'timeline-create-child',label:ui('用选区创建子标注…','Create child annotation from selection…'),disabled:!timeSelection||!hasChildTracks,reason:!hasChildTracks?ui('请先在轨道右键新建子轨道','Create a child track from a track context menu first'):!timeSelection?ui('请先拖选一段时间','Drag a time range first'):'',run:async()=>{saved();await openChildDialog();}},
   {id:'timeline-add-track',label:ui('新建轨道…','New track…'),run:async()=>{saved();await openTrack(null,null,laneSpeaker);}}
  ],valid);
 }
 if(target.closest('#tl-session-name'))return context(target,ui('时间轴','Timeline'),[buttonAction($('tl-manage'))],valid);
 return null;
};
applyLayout();

})();
