/* Small, revision-scoped reads shared by preparation and sentence decorators.
   No timers, persistent project data, or cached failures. */
class CorporiumViewBatch {
 static generation=0;
 static invalidate(){this.generation++;}
 constructor(read,{size=200,limit=600,identity=()=>JSON.stringify([typeof desktopProjectStamp==='string'?desktopProjectStamp:'',activeLanguage,window.corporiumWorkspaceRevision,CorporiumViewBatch.generation])}={}){this.read=read;this.size=size;this.limit=limit;this.identity=identity;this.owner=null;this.values=new Map();}
 clear(){this.values.clear();this.owner=null;}
 put(data){
  const owner=this.identity();if(owner!==this.owner){this.values.clear();this.owner=owner;}
  for(const [id,value] of Object.entries(data))if(!this.values.has(id))this.values.set(id,Promise.resolve(value));
  while(this.values.size>this.limit)this.values.delete(this.values.keys().next().value);
 }
 async get(ids){
  const owner=this.identity();if(owner!==this.owner){this.values.clear();this.owner=owner;}
  ids=[...new Set(ids.filter(id=>id&&!/^(?:new|draft):/.test(String(id))))];
  const missing=ids.filter(id=>!this.values.has(id)),requests=new Map();
  for(let i=0;i<missing.length;i+=this.size){
   const group=missing.slice(i,i+this.size),pending=Promise.resolve().then(()=>this.read(group));
   for(const id of group){const value=pending.then(data=>data[id]);this.values.set(id,value);requests.set(id,value);value.catch(()=>{if(this.values.get(id)===value)this.values.delete(id);});}
  }
  for(const id of ids)if(!requests.has(id))requests.set(id,this.values.get(id));
  while(this.values.size>this.limit)this.values.delete(this.values.keys().next().value);
  return Object.fromEntries(await Promise.all([...requests].map(async([id,value])=>[id,await value])));
 }
}
async function corporiumPrepareSentences(records=[]){
 const corpus=[],independent=[],languages=new Set();
 for(const r of records){if(!r)continue;if(r.language_id)languages.add(r.language_id);(r.kind==='independent'?independent:corpus).push(r.id);}
 if(window.CorporiumSentenceSupport&&records.length)await window.CorporiumSentenceSupport.prepare(records).catch(()=>{});
 await Promise.allSettled([
  window.corporiumPrepareFonts?.([...languages]),
  window.CorporiumSentenceAudio?.prepare([...corpus,...independent.map(id=>'independent:'+id)]),
  window.CollaboratorLinks?.prepare(corpus,independent),
  window.CorporiumObjectMedia?.prepare('independent',independent)
 ]);
}
function corporiumPrepareEvidence(corpus,independent){
 return corporiumPrepareSentences([
  ...(corpus?.items||[]).filter(e=>e.entry).map(e=>({kind:'corpus',id:e.entry_id,language_id:e.entry.language_id||e.text_language})),
  ...(independent?.items||[]).map(e=>({kind:'independent',id:e.id,language_id:e.language_id}))
 ]);
}
if(typeof module!=='undefined')module.exports={CorporiumViewBatch};

if(typeof window!=='undefined'){
 const support=new CorporiumViewBatch(async keys=>{
  const data=await originalApi('sentence-support?ids='+encodeURIComponent(keys.join(',')));
  const clips={},corpus={},independent={},media={};
  for(const [key,item] of Object.entries(data.items)){
   const at=key.indexOf(':'),kind=key.slice(0,at),id=key.slice(at+1);
   clips[kind==='corpus'?id:'independent:'+id]=item.audio;
   (kind==='corpus'?corpus:independent)[id]=item.people;
   if(kind==='independent')media[id]=item.media;
  }
  window.CorporiumSentenceAudio?.seed(clips);window.CollaboratorLinks?.seed(corpus,independent,data.people);window.CorporiumObjectMedia?.seed(media,data.people);
  return data.items;
 },{size:100});
 window.CorporiumSentenceSupport={
  prepare:records=>support.get(records.map(r=>(r.kind==='independent'?'independent:':'corpus:')+r.id)),
  seedEmpty:(kind,id)=>{
   const key=(kind==='independent'?'independent:':'corpus:')+id;
   const people={revision:0,mode:'auto',people:[],inherited:[],effective:[],conflict:false};
   support.put({[key]:kind==='independent'?{audio:[],people,media:[]}:{audio:[],people}});
   window.CorporiumSentenceAudio?.seed({[kind==='independent'?'independent:'+id:id]:[]});
   window.CollaboratorLinks?.seed(kind==='corpus'?{[id]:people}:{},kind==='independent'?{[id]:people}:{});
  }
 };
 for(const event of ['corporium-alignment-changed','corporium-people-changed'])document.addEventListener(event,()=>support.clear());
window.corporiumInvalidateSentenceReads=()=>CorporiumViewBatch.invalidate();
// Start the selected language's faces while its data is being read. A face
// already loaded is free; missing/unavailable fonts retain the normal fallback.
window.corporiumPrepareFonts=async function(ids=[activeLanguage]){
 if(!document.fonts)return;
 await window.corporiumFontsReady;
 const specs=new Set(),add=(font,variant)=>{
  const v=variantStyle(variant),stack=font==='@global'?fontStackCSS(savedFontStack(typography)):rowFontCSS(font).replace(/var\(--global-font-stack,var\(--default-ui-font\)\)/g,fontStackCSS(savedFontStack(typography)));
  specs.add(`${v.style} ${v.weight} 16px ${stack}`);
 };
 add('@global',typography.uiVariant);add('@global','bold');
 for(const id of new Set(ids.length?ids:[activeLanguage])){
  const language=languageList.find(l=>l.id===id);if(!language)continue;
  const settings=languageTypographySettings(JSON.parse(language.metadata||'{}'));
  for(const [row,font] of [['ipa','ipa'],['morpheme','annotation'],['gloss','gloss'],['translation','translation']])add(settings[font+'_font'],settings[row+'_variant']);
 }
 await Promise.allSettled([...specs].map(spec=>document.fonts.load(spec,'Aaŋəɐʰː́ 中文')));
};
const prepareLanguageFonts=()=>{void window.corporiumPrepareFonts().catch(()=>{});};
void initialLanguageReady.then(prepareLanguageFonts);
window.addEventListener('corporium-fonts-changed',prepareLanguageFonts);
const renderLanguageBeforeFontPreparation=renderLanguage;
renderLanguage=function(...args){const result=renderLanguageBeforeFontPreparation(...args);prepareLanguageFonts();return result;};
}
