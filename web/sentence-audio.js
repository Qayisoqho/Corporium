/* Batch-discover current alignments for corpus references in every shared sentence view. */
function sentenceAudioMarkup(id,{compact=false}={}){return `<span class="sentence-audio" data-audio-entry="${esc(id)}"${compact?' data-audio-compact="true"':''} hidden></span>`;}
(()=>{
 const render=renderEditableExample;
 renderEditableExample=function(e,kind,id){let html=render(e,kind,id);if(['corpus','independent'].includes(kind))html=html.replace(/(<section\b[^>]*>)/,'$1'+sentenceAudioMarkup((kind==='independent'?'independent:':'')+id));return html;};
 const audio=document.createElement('audio');audio.id='sentence-audio-player';audio.preload='metadata';audio.hidden=true;document.body.append(audio);
 let audioRevision=0,activeButton=null,activeClip=null,sequence=0,scanTimer=null,running=false,again=false;
 const player=new RangePlayback(audio,resetButton);
 function notifyPlayback(holder,active){if(holder)document.dispatchEvent(new CustomEvent('corporium-sentence-audio-state',{detail:{holder,active}}));}
 function resetButton(){const holder=activeButton?.closest('.sentence-audio');if(activeButton?.isConnected){activeButton.textContent='▶';activeButton.title=(globalThis.CorporiumI18n?.f("afcc853928b4f2",()=>[])??'播放句子音频');activeButton.setAttribute('aria-label',(globalThis.CorporiumI18n?.f("9b7a7dea0fbd6b",()=>[])??'播放句子音频'));}activeButton=null;activeClip=null;window.CorporiumVolume?.unbind(audio);notifyPlayback(holder,false);}
 function stop(){sequence++;player.stop();resetButton();}
 window.stopSentenceAudio=stop;
 document.addEventListener('corporium-playback-start',e=>{if(e.detail!==audio)stop();});
 audio.onerror=()=>{const holder=activeButton?.closest('.sentence-audio'),message=(globalThis.CorporiumI18n?.f("9f9bd10bcde738",()=>[])??'播放失败，请到时间轴检查媒体或生成兼容副本');if(holder?.dataset.audioCompact==='true'||document.documentElement.classList.contains('brief-mode')){stop();void corporiumAlert(message);return;}player.stop();if(holder)holder.querySelector('.sentence-audio-status').textContent=message;resetButton();};
 function renderControls(holder,clips){if(holder.dataset.audioInterval)clips=clips.filter(c=>c.id===holder.dataset.audioInterval);holder._clips=clips;holder.dataset.audioReady='1';holder.hidden=!clips.length;document.dispatchEvent(new CustomEvent('corporium-sentence-audio-ready',{detail:holder}));if(!clips.length)return;
  const compact=holder.dataset.audioCompact==='true';
  holder.innerHTML=(globalThis.CorporiumI18n?.f("6b5a34c25f8faa",()=>[!compact&&clips.length>1?(globalThis.CorporiumI18n?.f("4a4d772e832863",()=>[])??'<select class="sentence-audio-choice" aria-label="选择句子音频区间" title="此句有多个时间区间"></select>'):'',compact?' hidden':''])??'<button type="button" class="sentence-audio-play" title="播放句子音频" aria-label="播放句子音频">▶</button>'+(!compact&&clips.length>1?'<select class="sentence-audio-choice" aria-label="选择句子音频区间" title="此句有多个时间区间"></select>':'')+'<span class="sentence-audio-status" role="status"'+(compact?' hidden':'')+'></span>');
  const select=holder.querySelector('select');if(select)select.replaceChildren(...clips.map((c,i)=>new Option((globalThis.CorporiumI18n?.f("7d9271685aa8d9",()=>[c.session_name,(c.start_ms/1000).toFixed(2),(c.end_ms/1000).toFixed(2)])??c.session_name+' · '+(c.start_ms/1000).toFixed(2)+'–'+(c.end_ms/1000).toFixed(2)+' 秒'),i)));
  window.CorporiumVolume?.mount(holder.querySelector('.sentence-audio-play'),()=>window.CorporiumVolume.sentence(holder.dataset.audioEntry,holder._clips[Number(holder.querySelector('select')?.value||0)]?.text_id));
  holder.title=(globalThis.CorporiumI18n?.f("c4ace1146618fb",()=>[clips.some(c=>c.clipped)?(globalThis.CorporiumI18n?.f("7c22f8a90f6046",()=>[])??'；超出媒体的部分不播放'):''])??'播放当前时间轴对齐的录音'+(clips.some(c=>c.clipped)?'；超出媒体的部分不播放':''));
 }
 async function scan(){if(running){again=true;return;}const nodes=[...document.querySelectorAll('.sentence-audio:not([data-audio-ready])')];if(!nodes.length)return;running=true;const ids=[...new Set(nodes.map(n=>n.dataset.audioEntry))];try{for(let at=0;at<ids.length;at+=200){const version=audioRevision,data=await clipsCache.get(ids.slice(at,at+200));if(version!==audioRevision){again=true;return;}for(const n of nodes)if(n.isConnected&&Object.hasOwn(data,n.dataset.audioEntry))renderControls(n,data[n.dataset.audioEntry]);}}catch(error){for(const n of nodes)n.dataset.audioReady='error';}finally{running=false;if(again){again=false;schedule();}}}
 const clipsCache=new CorporiumViewBatch(ids=>originalApi('timeline-clips?ids='+encodeURIComponent(ids.join(','))));
 window.CorporiumSentenceAudio={prepare:ids=>clipsCache.get(ids),seed:values=>clipsCache.put(values)};
 function schedule(){if(scanTimer)return;scanTimer=true;queueMicrotask(()=>{scanTimer=false;void scan();});}
 new MutationObserver(records=>{if(records.some(r=>[...r.addedNodes].some(n=>n.nodeType===1&&(n.matches?.('.sentence-audio:not([data-audio-ready])')||n.querySelector?.('.sentence-audio:not([data-audio-ready])')))))schedule();}).observe(document.body,{childList:true,subtree:true});
 document.addEventListener('corporium-alignment-changed',()=>{audioRevision++;clipsCache.clear();stop();for(const n of document.querySelectorAll('.sentence-audio')){n.removeAttribute('data-audio-ready');n.hidden=true;}schedule();});
 document.addEventListener('click',async e=>{const button=e.target.closest('.sentence-audio-play');if(!button)return;e.preventDefault();e.stopPropagation();const holder=button.closest('.sentence-audio');if(activeButton===button&&!audio.paused){stop();return;}stop();const ticket=sequence;activeButton=button;notifyPlayback(holder,true);button.textContent='…';const status=holder.querySelector('.sentence-audio-status');status.textContent='';try{
  // Fetch again on activation so source replacement/undo never plays a stale asset.
  const data=await originalApi('timeline-clips?ids='+encodeURIComponent(holder.dataset.audioEntry));if(ticket!==sequence)return;const selected=holder._clips[Number(holder.querySelector('select')?.value||0)];const clip=data[holder.dataset.audioEntry]?.find(c=>c.id===selected?.id);if(!clip)throw Error((globalThis.CorporiumI18n?.f("91c0b496a177b8",()=>[])??'这个对齐区间已改变，请刷新例句'));activeClip=clip;
  const q=new URLSearchParams({asset:clip.asset,proxy:String(clip.proxy)});if(typeof desktopProjectStamp==='string')q.set('project',desktopProjectStamp);audio.src='/api/timeline-file?'+q;
  if(window.CorporiumVolume)window.CorporiumVolume.bind(audio,window.CorporiumVolume.sentence(holder.dataset.audioEntry,clip.text_id));else audio.volume=1;await player.start(clip.play_start_ms/1000,clip.play_end_ms/1000);if(ticket!==sequence)return;button.textContent='■';button.title=(globalThis.CorporiumI18n?.f("440769f99e2d07",()=>[])??'停止句子音频');button.setAttribute('aria-label',(globalThis.CorporiumI18n?.f("c1cef1cf886dcd",()=>[])??'停止句子音频'));
 }catch(error){if(ticket===sequence){player.stop();resetButton();void corporiumAlert(error.message);}}});
 document.addEventListener('change',e=>{if(e.target.matches('.sentence-audio-choice'))stop();});
 schedule();
})();
