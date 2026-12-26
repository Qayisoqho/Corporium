/* Publishing snapshots only: no edits, record identities or target counters are written back. */
(function(root,factory){const api=factory(typeof module==='object'&&module.exports?require('./formatted-copy-format.js'):root.CorporiumFormattedCopyFormat);if(typeof module==='object'&&module.exports)module.exports=api;else root.CorporiumPublishingFormat=api;})(typeof globalThis!=='undefined'?globalThis:this,function(core){
 'use strict';
 const VERSION=1,MAX_BYTES=12*1024*1024;
 const PROFILES=Object.freeze({expex:{name:'ExPex',rows:20},gb4e:{name:'gb4e',rows:3},'langsci-gb4e':{name:'langsci-gb4e',rows:8},linguex:{name:'linguex',rows:3},covington:{name:'covington',rows:3}});
 const ui=(zh,en)=>globalThis.CorporiumI18n?.ui(zh,en)??zh;
 const plain=r=>(r||[]).map(v=>v.text).join('');
 const xml=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&apos;'}[c]));
 function number(v,d,min,max){if(v===undefined)return d;if(typeof v!=='number'||!Number.isFinite(v)||v<min||v>max)throw Error(ui('输出尺寸超出范围。','Output size is out of range.'));return v;}
 function options(input={}){
  const type=['word','png','typst','latex'].includes(input.type)?input.type:'word';
  return {type,profile:Object.hasOwn(PROFILES,input.profile)?input.profile:'expex',mode:['fragment','gloss','document'].includes(input.mode)?input.mode:'fragment',numbering:['renumber','source','none'].includes(input.numbering)?input.numbering:'renumber',
   rows:Object.fromEntries(['ipa','form','gloss','translation'].map(k=>[k,input.rows?.[k]!==false])),layers:Array.isArray(input.layers)?input.layers.map(String):null,
   includeNotes:input.includeNotes===true,includeSource:input.includeSource===true,references:input.references===true,
   fontMode:input.fontMode==='corpus'?'corpus':'inherit',basePt:number(input.basePt,type==='png'?24:11,8,type==='png'?48:24),widthCm:number(input.widthCm,type==='png'?25.4:15,type==='word'?6.5:5,type==='word'?35:40),foreground:input.foreground==='white'?'white':'black',background:input.background==='white'?'white':'transparent',engine:input.engine==='lualatex'?'lualatex':'xelatex'};
 }
 function prepare(items,input={}){
  const o=options(input);
  if(o.type==='png'&&o.foreground==='white'&&o.background==='white')throw Error(ui('白色文字请选择透明背景。','Choose a transparent background for white text.'));
  const limit=input.exportMode===true?20000:core.MAX_SELECTION;
  if(!Array.isArray(items)||!items.length||items.length>limit)throw Error(ui('例句数量超出本次输出范围（最多'+limit+'句）。','Example count is outside the output limit ('+limit+').'));
  let cloned=items.map(x=>({...x,body:{...x.body},group:x.group?{...x.group}:null,layers:(x.layers||[]).filter(l=>l.visible!==false&&(o.layers===null||o.layers.includes(l.id||l.name))),sentenceLayers:(x.sentenceLayers||[]).filter(l=>l.visible!==false&&(o.layers===null||o.layers.includes(l.id||l.name||l.anchor)))}));
  if(o.numbering==='renumber')cloned=core.numberSelection(cloned);
  if(o.numbering==='none')cloned=cloned.map(x=>({...x,label:x.group?x.label:'',group:x.group?{...x.group,number:''}:null}));
  const seen=new Set(),groups=new Map();let bytes=0;
  const examples=cloned.map((item,i)=>{
   if(seen.has(item.key))throw Error(ui('同一展示位置不能重复选择。','An occurrence cannot be selected twice.'));seen.add(item.key);
   const notes=[o.includeNotes?item.body.notes:'',o.includeSource&&item.sourceLabel?ui('来源：','Source: ')+item.sourceLabel:''].filter(Boolean).join('\n');item.body.notes=notes;
   const x=core.normalize(item,i,{basePt:o.basePt,includeNotes:true,rows:o.rows});
   Object.assign(x,{label:item.label||'',role:item.role||'',judgment:item.judgment?.symbol||''});
   if(x.group){const signature=JSON.stringify(x.group);if(groups.has(x.group.key)&&groups.get(x.group.key)!==signature)throw Error(ui('同一组的标题或语境不一致。','Inconsistent group heading or context.'));groups.set(x.group.key,signature);}
   bytes+=new TextEncoder().encode(JSON.stringify(x)).length;if(bytes>MAX_BYTES)throw Error(ui('输出内容超过12MB，请分批处理。','Output exceeds 12 MB; use smaller batches.'));
   return x;
  });
  return {options:o,items:cloned,examples,summary:{sentences:examples.length,groups:groups.size,warnings:[]}};
 }
 function word(items,input={}){const p=prepare(items,{...input,type:'word'});return core.build(p.items,{basePt:p.options.basePt,referenceWidthPt:p.options.widthCm*72/2.54,maxTableWidthPt:p.options.widthCm*72/2.54,includeNotes:true,rows:p.options.rows});}
 function tiers(x,o){return [...(o.rows.form?[{name:'form',type:x.type.form,values:x.words.map(w=>w.form)}]:[]),...(o.rows.gloss?[{name:'gloss',type:x.type.gloss,values:x.words.map(w=>w.gloss)}]:[]),...x.layers];}
 function blocks(examples){const out=[];for(const x of examples){let b=out.at(-1);if(!x.group||b?.key!==x.group.key){b={key:x.group?.key||x.key,group:x.group,examples:[]};out.push(b);}b.examples.push(x);}return out;}
 function tex(s){return String(s??'').replace(/[\\{}%$&#_^~\r\n]/g,c=>({'\\':'\\textbackslash{}','{':'\\{','}':'\\}','%':'\\%','$':'\\$','&':'\\&','#':'\\#','_':'\\_','^':'\\textasciicircum{}','~':'\\textasciitilde{}','\r':'','\n':'\\newline{}'}[c]));}
 function fontFeatures(type){
  if(!type.features)return '';
  const tags=Object.entries(type.features).map(([tag,n])=>n===0?'-'+tag:'+'+tag+(n===1?'':'='+n));
  return '[RawFeature={'+tags.join(';')+'}]';
 }
 function texRuns(rs,type,o){if(!plain(rs))return '';let value=rs.map(r=>{let s=tex(r.text);if(r.smallCaps)s='\\textsc{\\MakeLowercase{'+s+'}}';if(r.script)s='\\text'+(r.script==='sub'?'sub':'super')+'script{'+s+'}';if(r.italic)s='\\textit{'+s+'}';if(r.bold)s='\\textbf{'+s+'}';if(r.italic===false)s='\\textup{'+s+'}';if(r.code)s='\\underline{'+s+'}';return s;}).join('');
  if(o.fontMode==='corpus'&&type){const font=type.font.match(/^"((?:[^"\\]|\\.)*)"/)?.[1]?.replace(/\\(["\\])/g,'$1')||'Junicode';value='{\\IfFontExistsTF{'+tex(font)+'}{\\fontspec'+fontFeatures(type)+'{'+tex(font)+'}}{\\PackageWarning{Corporium}{Missing font: '+tex(font)+'; using document font}}\\fontsize{'+type.pt+'}{'+(type.pt*1.4).toFixed(2)+'}\\selectfont '+(type.bold?'\\bfseries ':'')+(type.italic?'\\itshape ':'\\upshape ')+value+'}';}
  if(o.fontMode!=='corpus'&&type)value='{'+(type.bold?'\\bfseries ':'')+(type.italic?'\\itshape ':'\\upshape ')+value+'}';
  return value;
 }
 function latexSetup(o){let s='\\usepackage{fontspec}\n';
  s+=o.engine==='lualatex'?'\\usepackage{luatexja-fontspec}\n'+(o.mode==='document'?'\\IfFontExistsTF{Source Han Serif SC}{\\setmainjfont{Source Han Serif SC}}{\\setmainjfont{FandolSong-Regular}}\n':''):'\\usepackage{xeCJK}\n'+(o.mode==='document'?'\\IfFontExistsTF{Source Han Serif SC}{\\setCJKmainfont{Source Han Serif SC}}{\\setCJKmainfont{FandolSong-Regular}}\n':'');
  if(o.mode==='document')s+='\\IfFontExistsTF{Junicode}{\\setmainfont{Junicode}}{\\setmainfont{TeX Gyre Termes}}\n';
  s+='\\usepackage{'+o.profile+'}\n';
  if(o.profile==='gb4e')s+='\\noautomath\n';
  if(o.profile==='linguex')s+='\\providecommand{\\CorpPublishingPar}{\\par}\n';
  return s;
 }
 function latex(items,input={}){
  const p=prepare(items,{...input,type:'latex'}),o=p.options,profile=PROFILES[o.profile];
  if(o.references&&(o.numbering!=='renumber'||o.mode==='gloss'))throw Error(ui('引用标签需要连续编号的例句片段或完整文档。','Reference labels require consecutively numbered examples or a complete document.'));
  for(const x of p.examples){const n=tiers(x,o).length;if(x.words.length&&n>profile.rows)throw Error(ui(profile.name+' 原生方案最多支持 '+profile.rows+' 行逐词对齐；本例选择了 '+n+' 行。请取消部分附加行，或选用 ExPex。',profile.name+' supports '+profile.rows+' aligned tiers; '+n+' are selected. Deselect tiers or use ExPex.'));}
  const tr=(rs,t)=>texRuns(rs,t,o),label=s=>'{'+tex(s)+'}',content=x=>{
   const lines=[],before=[...(o.rows.ipa&&plain(x.ipa)?[tr(x.ipa,x.type.ipa)]:[]),...x.sentenceLayers.filter(l=>l.anchor==='ipa').map(l=>tr(l.value,l.type))];
   const mark=[x.role?tex(x.role)+':':'',tex(x.judgment)].filter(Boolean).join(' ');if(mark)lines.push(mark+'\\quad');

   const ts=tiers(x,o),rows=ts.map(l=>l.values.map(v=>'{'+(o.profile==='expex'?'\\relax ':'')+(tr(v,l.type)||'\\strut')+'}').join(' ')),translation=o.rows.translation?tr(x.translation,x.type.translation):'';
   const aligned=rows.length&&x.words.length,preamble=before.join('\\newline{}');
   if(preamble&&(!aligned||o.profile!=='expex'))lines.push(preamble+'\\par\n\\nobreak');
   if(aligned){
    if(o.profile==='expex'){
     lines.push('\\begingl');
     if(preamble)lines.push('\\glpreamble '+preamble+' //');
     // ExPex permits repeated levels, so fragments need no custom definitions.
     rows.forEach((s,i)=>lines.push((i===0?'\\gla':i===1?'\\glb':'\\glc')+' '+s+' //'));
     if(translation)lines.push('\\glft '+translation+' //');
     lines.push('\\endgl');
    }
    else if(rows.length===1){lines.push(rows[0]+'\\par'+(translation?'\n'+translation:''));}
    else if(o.profile==='covington'){lines.push('\\'+(rows.length===2?'di':'tri')+'gloss\n'+[...rows,translation].map(s=>'{'+s+'}').join('\n'));}
    else{lines.push('\\g'+'l'.repeat(rows.length)+' '+rows.join(' \\\\\n')+' \\\\'+(translation?'\n\\glt '+translation:''));}
   }else if(translation)lines.push(translation);
   for(const l of x.sentenceLayers.filter(l=>l.anchor==='translation'))lines.push('\\par '+tr(l.value,l.type));
   if(x.localJudgment)lines.push('\\par '+tex(ui('本处判断：','Local judgment: ')+x.localJudgment));
   if(x.notes)lines.push('\\par '+tex(x.notes));
   return lines.join('\n');
  };
  let body='';let ordinal=0;
  for(const b of blocks(p.examples)){
   const first=b.examples[0],custom=o.numbering==='renumber'?null:(o.numbering==='none'?'':(b.group?.number||first.label)),heading=b.group?[b.group.name,b.group.context].filter(Boolean).map(tex).join('\\par '):'';
   const ref=o.references?'corp:'+String(++ordinal)+'-'+Array.from(first.key).map(c=>c.codePointAt(0).toString(16)).join(''):'';
   if(o.mode==='gloss'){body+=(heading?heading+'\\par\n':'')+b.examples.map(x=>(b.group?tex(x.label)+'\\quad\n':'')+content(x)).join('\n\\par\n')+'\n\\par\n';continue;}
   if(o.profile==='expex'){
    const open=b.group?'\\pex':'\\ex',keys=[...(custom===null?[]:['exno='+label(custom),'exnoformat=X']),...(b.group?['labelformat=A']:[])],opt=keys.length?'['+keys.join(',')+']':'';
    body+=open+opt+(ref?'<'+ref+'>':'')+'\n'+(heading?heading+'\n':'');
    body+=b.examples.map(x=>(b.group?'\\a[label={\\relax '+tex(x.label)+'}]\n':'')+content(x)).join('\n')+'\n\\xe\n\n';
   }else if(['gb4e','langsci-gb4e'].includes(o.profile)){
    body+=(o.profile==='langsci-gb4e'&&custom===null?'\\ea':'\\begin{exe}\n'+(custom===null?'\\ex':'\\exi'+label(custom)))+(ref?'\\label{'+ref+'}':'')+'\n'+(heading?heading+'\n':'');
    if(b.group)body+='\\begin{xlist}\n';body+=b.examples.map(x=>(b.group?'\\exi'+label(x.label)+'\n':'')+content(x)).join('\n');
    body+='\n'+(b.group?'\\end{xlist}\n':'')+(o.profile==='langsci-gb4e'&&custom===null?'\\z':'\\end{exe}')+'\n\n';
   }else if(o.profile==='linguex'){
    const protectedPar=s=>s.replace(/\\par\b/g,'\\CorpPublishingPar');
    body+='\\ex.'+(custom===null?'':'['+label(custom)+']')+' '+(ref?'\\label{'+ref+'}\n':'')+(heading?'{'+protectedPar(heading)+'}\n':'');
    // linguex reads an entire example up to a top-level paragraph token.
    body+=b.examples.map((x,i)=>(b.group?(i===0?'\\a.':'\\b.')+'['+label(x.label)+'] ':'')+'{'+protectedPar(content(x))+'}').join('\n')+'\n\n';
   }else if(b.group){
    // covsubexamples already creates its own numbered parent. Nesting it in
    // covexamples would recursively redefine the package's item handler.
    body+='\\begingroup\n'+(custom===null?'':'\\def\\CorpPublishingNumber'+label(custom)+'\n')+'\\begin{covsubexamples}['+(custom===null?'':'numberformat={\\CorpPublishingNumber},')+'preamble={'+heading+'}]\n'+(ref?'\\label{'+ref+'}\n':'');
    body+=b.examples.map(x=>'\\item['+label(x.label)+']\n'+content(x)).join('\n')+'\n\\end{covsubexamples}\n\\endgroup\n\n';
   }else{
    body+='\\begin{covexamples}\n\\item'+(custom===null?'':'['+label(custom)+']')+(ref?'\\label{'+ref+'}':'')+'\n'+(heading?heading+'\n':'');
    body+=content(first)+'\n\\end{covexamples}\n\n';
   }
  }
  const setup=latexSetup(o),comment='% Corporium publishing v1 · '+profile.name+' · '+o.engine+'\n% Unicode text is escaped; paste into a document using this package.\n';
  const source=o.mode==='document'?comment+'\\documentclass{article}\n\\usepackage[paperwidth='+(o.widthCm+4)+'cm,margin=2cm]{geometry}\n'+setup+'\\begin{document}\n\\fontsize{'+o.basePt+'}{'+Number((o.basePt*1.4).toFixed(2))+'}\\selectfont\n'+body+'\\end{document}\n':comment+'% Preamble (once):\n'+setup.split('\n').filter(Boolean).map(s=>'% '+s).join('\n')+'\n% Body:\n'+body;
  return {...p,source,setup,extension:'tex'};
 }
 const TYPST_HELPER_NAME='corporium-examples-v2.typ';
 const TYPST_HELPER=String.raw`// Corporium publishing helper v2.0.0 — local, no counter resets.
// Edit shared styles and spacing here. Per-language overrides are at the document's start.
#let styles = (ipa: (style: "normal", weight: "regular"),
  form: (style: "italic", weight: "regular"), gloss: (style: "normal", weight: "regular"),
  translation: (style: "normal", weight: "regular"), note: (size: .9em),
  title: (style: "normal", weight: "bold"), label: (style: "normal", weight: "regular"))
#let gaps = (word: .7em, tier: .3em, wrap: .6em, part: .35em,
  example: .7em, member: .7em, number: 2.5em, letter: 1.4em, mark: 1.1em, column: .25em)
#let leading = (ipa: .2em, translation: .3em)
#let gram(body) = smallcaps(lower(body))

// Values are strings, content, or tuples of strings and semantic run records.
#let rich(value) = if type(value) != array {
  if type(value) == str { value.split("\n").join(linebreak()) } else { value }
} else {
  for r in value {
    if type(r) != dictionary { rich(r) } else {
      let body = rich(r.text)
      if r.at("smallCaps", default: false) { body = gram(body) }
      if "script" in r { body = if r.script == "sub" { sub(body) } else { super(body) } }
      if r.at("code", default: false) { body = underline(body) }
      if "italic" in r { body = text(style: if r.italic { "italic" } else { "normal" }, body) }
      if "bold" in r { body = text(weight: if r.bold { "bold" } else { "regular" }, body) }
      body
    }
  }
}
#let paint(name, body, theme: (:)) = {
  set text(..(styles.at(name, default: (style: "normal", weight: "regular")) + theme.at(name, default: (:)))); rich(body)
}
#let fmt(n) = "(" + str(n) + ")"
#let attach(body, target) = if target == none { body } else { [#body#target] }

// Native paragraph wrapping keeps each word together; measured tier heights align all cells.
#let word-lines(words, layers, rows, theme) = layout(size => {
  let tiers = ()
  if "form" in rows { tiers.push((style: "form", values: words.map(w => w.at(0)))) }
  if "gloss" in rows { tiers.push((style: "gloss", values: words.map(w => w.at(1)))) }
  tiers += layers
  if words.len() == 0 or tiers.len() == 0 { return [] }
  let columns = range(words.len()).map(i => tiers.map(t => paint(t.style,
    if t.values.at(i) == [] or t.values.at(i) == "" {
      box(width: .3em)[#sym.space.nobreak]
    } else { t.values.at(i) }, theme: theme)))
  let heights = range(tiers.len()).map(i => calc.max(..columns.map(c => measure(c.at(i)).height)))
  set par(spacing: 0pt, leading: gaps.wrap, justify: false)
  for column in columns {
    let word = box(grid(columns: 1, rows: heights, row-gutter: gaps.tier,
      align: left + bottom, ..column))
    assert(measure(word).width <= size.width + .1pt, message: "One word is too wide; increase output width")
    word; h(gaps.word, weak: true)
  }
})

// Shared sentence content, without a main number.
#let ex-body(ipa, words, translation, kind: "corpus", judgment: "", role: "",
  local: [], layers: (), fields: (), rows: ("form", "gloss"), theme: (:)) = context {
  assert(kind in ("corpus", "independent"))
  assert(kind == "independent" or (judgment == "" and local == []))
  assert(words.all(w => w.len() == 2))
  assert(layers.all(t => t.values.len() == words.len()))
  assert(fields.all(f => f.after in ("ipa", "translation", "end")))
  assert(rows.all(r => r in ("form", "gloss")))
  let parts = ()
  if ipa != [] and ipa != "" { parts.push((style: "ipa", body: ipa)) }
  parts += fields.filter(f => f.after == "ipa")
  if words.len() > 0 and (rows.len() > 0 or layers.len() > 0) {
    parts.push((style: "", body: word-lines(words, layers, rows, theme)))
  }
  if translation != [] and translation != "" { parts.push((style: "translation", body: translation)) }
  parts += fields.filter(f => f.after == "translation")
  if local != [] { parts.push((style: "note", body: local)) }
  parts += fields.filter(f => f.after == "end")
  let has-mark = kind == "independent" or role != ""
  let mark = [#if role != "" { [#rich(role): ] }#rich(judgment)]
  let width = calc.max(measure(h(gaps.mark)).width, measure(paint("label", mark, theme: theme)).width)
  grid(columns: if has-mark { (width, 1fr) } else { (1fr,) },
    column-gutter: gaps.column, align: left + top,
    ..if has-mark { (paint("label", mark, theme: theme),) } else { () }, {
      for (i, part) in parts.enumerate() {
        block(above: if i == 0 { 0pt } else { gaps.part }, below: 0pt,
          breakable: true, sticky: part.style != "" and i + 1 < parts.len(), {
          set align(left)
          set par(spacing: 0pt, leading: leading.at(part.style, default: .2em), justify: false)
          paint(part.style, part.body, theme: theme)
        })
      }
    })
}

// Native figure counters and labels provide clickable references; imports never reset them.
#let numbered(body, label: none, number: auto, theme: (:)) = {
  assert(number != none or label == none)
  let kind = if number == auto { "sent" } else { "sent-source" }
  let numbering = if number == none { none } else if number == auto { fmt } else { _ => fmt(number) }
  show figure.where(kind: kind): set block(breakable: true, above: gaps.example, below: gaps.example)
  set align(left)
  attach(figure(context {
    let n = if number == auto { counter(figure.where(kind: "sent")).get().first() } else { number }
    let mark = if number == none { [] } else { paint("label", fmt(n), theme: theme) }
    let width = calc.max(measure(h(gaps.number)).width, measure(mark).width)
    grid(columns: (width, 1fr), column-gutter: gaps.column, align: left + top, mark, body)
  }, kind: kind, supplement: none, numbering: numbering, outlined: false), label)
}
#let ex(ipa, words, translation, label: none, number: auto, theme: (:), ..options) = {
  numbered(ex-body(ipa, words, translation, theme: theme, ..options.named()),
    label: label, number: number, theme: theme)
}

// Member letters are data: selecting a and c never renumbers c to b.
#let ex-group(items, title: [], context-text: [], label: none, number: auto, theme: (:)) = {
  assert(items.len() > 0)
  assert(number != none or items.all(m => m.at("label", default: none) == none))
  numbered(context {
    let n = if number == auto { counter(figure.where(kind: "sent")).get().first() } else { number }
    let heads = items.map(m => paint("label", {
      if m.member != "" { [#m.member.] }
      if m.at("role", default: "") != "" { [ #rich(m.role):] }
    }, theme: theme))
    let width = calc.max(measure(h(gaps.letter)).width, ..heads.map(h => measure(h).width))
    show figure.where(kind: "sent-member"): set block(breakable: true, above: 0pt, below: 0pt)
    if title != [] and title != "" { block(above: 0pt, below: gaps.part, sticky: true, paint("title", title, theme: theme)) }
    if context-text != [] and context-text != "" {
      block(above: 0pt, below: gaps.part, sticky: true, paint("note", context-text, theme: theme))
    }
    for (i, m) in items.enumerate() {
      let subnumber = if number == none { none } else { _ => fmt(str(n) + str(m.member)) }
      attach(figure(grid(columns: (width, 1fr), column-gutter: gaps.column, align: left + top,
        heads.at(i), m.body), kind: "sent-member", supplement: none,
        numbering: subnumber, outlined: false), m.at("label", default: none))
      if i + 1 < items.len() { v(gaps.member) }
    }
  }, label: label, number: number, theme: theme)
}
`;
 const typstTuple=values=>'('+values.join(', ')+(values.length?',':'')+')';
 let typstRefSequence=0;
 // Merge parser atoms before writing data. Only semantic distinctions survive in run records.
 function typstValue(runs){
  const merged=[];
  for(const run of runs){
   const flags={};for(const key of ['script','bold','italic','smallCaps','code'])if(run[key]!==undefined&&!(key==='smallCaps'&&!run[key])&&!(key==='code'&&!run[key]))flags[key]=run[key];
   if(run.codeLabel)Object.assign(flags,{italic:false,bold:false});
   const signature=JSON.stringify(flags),last=merged.at(-1);
   if(last?.signature===signature)last.text+=run.text;else merged.push({text:run.text,flags,signature});
  }
  if(merged.every(r=>!Object.keys(r.flags).length))return JSON.stringify(merged.map(r=>r.text).join(''));
  return typstTuple(merged.map(r=>Object.keys(r.flags).length?'(text: '+JSON.stringify(r.text)+', '+Object.entries(r.flags).map(([k,v])=>k+': '+JSON.stringify(v)).join(', ')+')':JSON.stringify(r.text)));
 }
 function typstStyle(type,o,role){
  if(o.fontMode!=='corpus'&&type.italic===(role==='form')&&type.bold===(role==='title'))return null;
  const values=['style: "'+(type.italic?'italic':'normal')+'"','weight: "'+(type.bold?'bold':'regular')+'"'];
  if(o.fontMode==='corpus'){
   const fonts=[...type.font.matchAll(/"((?:[^"\\]|\\.)*)"/g)].map(m=>m[1].replace(/\\(["\\])/g,'$1'));
   if(type.features)values.push('features: '+typstTuple(Object.entries(type.features).map(([tag,n])=>JSON.stringify(tag)+': '+n)));
   values.push('font: '+typstTuple(fonts.map(s=>JSON.stringify(s))),'size: '+type.pt+'pt');
  }
  return '('+values.join(', ')+')';
 }
 function typst(items,input={}){
  const p=prepare(items,{...input,type:'typst'}),o=p.options;
  if(o.references&&(o.numbering==='none'||o.mode==='gloss'))throw Error(ui('引用标签需要显示主号的例句片段或完整文档。','Reference labels require numbered examples or a complete document.'));
  const themes=[],themeIds=new Map(),refs=[];
  for(const [index,x] of p.examples.entries()){
   const original=p.items[index];x.typstKind=original.kind||(original.sourceId?.startsWith('corpus:')?'corpus':'independent');
   const style=Object.entries(x.type).map(([k,t])=>[k,typstStyle(t,o,k)]);
   style.push(['note',typstStyle(x.type.translation,o,'note')],['title',typstStyle({...x.type.label,bold:true},o,'title')]);
   x.layers.forEach((l,i)=>style.push(['layer-'+(i+1),typstStyle(l.type,o)]));
   x.sentenceLayers.forEach((l,i)=>style.push(['field-'+(i+1),typstStyle(l.type,o)]));
   const overrides=style.filter(([,v])=>v!==null);if(!overrides.length){x.typstTheme=null;continue;}
   const signature=JSON.stringify(overrides);if(!themeIds.has(signature)){themeIds.set(signature,'style-'+(themes.length+1));themes.push(overrides);}
   x.typstTheme=themeIds.get(signature);
  }
  const namespace=globalThis.crypto?.randomUUID?.()||(Date.now().toString(36)+'-'+(++typstRefSequence));
  const label=(key)=>'<corp-'+namespace+'-'+Array.from(key).map(c=>c.codePointAt(0).toString(16)).join('-')+'>';
  const sourceNumber=s=>String(s||'').trim().replace(/^\((.*)\)$/u,'$1');
  const mainNumber=b=>{const source=sourceNumber(b.group?b.group.number:b.examples[0].label);return o.numbering==='none'||o.mode==='gloss'?'none':o.numbering==='renumber'?'auto':source?JSON.stringify(source):'none';};
  const reference=(key,kind)=>{const tag=label(kind+':'+key);refs.push({key,kind,label:tag,reference:'@'+tag.slice(1,-1)});return tag;};
  const content=(x,grouped=false)=>{
   const kind=x.typstKind;
   const args=[o.rows.ipa?typstValue(x.ipa):'""',typstTuple(x.words.map(w=>'('+typstValue(w.form)+', '+typstValue(w.gloss)+')')),o.rows.translation?typstValue(x.translation):'""'];
   if(x.typstTheme)args.push('theme: '+x.typstTheme);
   if(kind==='independent')args.push('kind: "independent"');
   if(kind==='independent'&&x.judgment)args.push('judgment: '+JSON.stringify(x.judgment));
   if(!grouped&&x.role)args.push('role: '+JSON.stringify(x.role));
   if(kind==='independent'&&x.localJudgment)args.push('local: '+JSON.stringify(ui('本处判断：','Local judgment: ')+x.localJudgment));
   if(!o.rows.form||!o.rows.gloss)args.push('rows: '+typstTuple(['form','gloss'].filter(k=>o.rows[k]).map(s=>JSON.stringify(s))));
   if(x.layers.length)args.push('layers: '+typstTuple(x.layers.map((l,i)=>'(style: "layer-'+(i+1)+'", values: '+typstTuple(l.values.map(typstValue))+')')));
   const fields=x.sentenceLayers.map((l,i)=>'(after: '+JSON.stringify(l.anchor)+', style: "field-'+(i+1)+'", body: '+typstValue(l.value)+')');
   if(x.notes)fields.push('(after: "end", style: "note", body: '+JSON.stringify(x.notes)+')');
   if(fields.length)args.push('fields: '+typstTuple(fields));
   return args;
  };
  let body='';
  for(const b of blocks(p.examples)){
   const n=mainNumber(b);
   if(o.references&&n==='none')throw Error(ui('此例句或组没有来源主号，请选择连续编号以生成引用标签。','This example or group has no source number. Choose consecutive numbering for reference labels.'));
   if(b.group){
    const members=b.examples.map(x=>'(member: '+JSON.stringify(x.label.replace(/\.$/u,''))+', role: '+JSON.stringify(x.role)+(o.references?', label: '+reference(x.key,'member'):'')+',\n    body: ex-body(\n      '+content(x,true).join(',\n      ')+'\n    ))');
    body+='#ex-group(('+members.join(',\n  ')+',),\n  title: '+JSON.stringify(b.group.name)+', context-text: '+JSON.stringify(b.group.context)+',\n  '+(b.examples[0].typstTheme?'theme: '+b.examples[0].typstTheme+', ':'')+'number: '+n+(o.references?', label: '+reference(b.key,'group'):'')+'\n)\n\n';
   }else{
    const x=b.examples[0],args=content(x);if(o.mode!=='gloss'){args.push('number: '+n);if(o.references)args.push('label: '+reference(x.key,'example'));}
    body+='#'+(o.mode==='gloss'?'ex-body':'ex')+'(\n  '+args.join(',\n  ')+'\n)\n\n';
   }
  }
  const header='// Corporium publishing v2 · import the bundled helper once.\n#import "'+TYPST_HELPER_NAME+'": ex, ex-body, ex-group\n';
  const setup=header+'\n'+(themes.length?'// Shared typography overrides; sentence calls below contain data only.\n':'')+themes.map((entries,i)=>'#let style-'+(i+1)+' = (\n'+entries.map(([k,v])=>'  '+JSON.stringify(k)+': '+v+',').join('\n')+'\n)\n').join('')+'\n';
  return {...p,source:setup+(o.mode==='document'?'#set page(margin: 2cm, width: '+(o.widthCm+4)+'cm)\n#set text(size: '+o.basePt+'pt, font: ("Junicode", "Source Han Serif SC", "SimSun"))\n\n':'')+body,helper:TYPST_HELPER,helperName:TYPST_HELPER_NAME,setup,references:refs,extension:'typ'};
 }
 /* A measured layout shared by Canvas PNG and plain-text SVG. No foreignObject or HTML. */
 function layout(items,input={},measure){
  const p=prepare(items,{...input,type:'png'}),o=p.options,scale=96/72,pad=16,width=Math.round(o.widthCm*96/2.54),commands=[];let y=pad,last=null;
  const metric=measure||((s,t)=>Array.from(s).reduce((n,c)=>n+(/\p{Mark}/u.test(c)?0:/[\u2e80-\uffef]/u.test(c)?1:.57),0)*t.pt*scale);
  function draw(rs,t,x,baseline){let left=x;for(const r of rs){const st={...t,bold:r.bold??t.bold,italic:r.italic??t.italic,pt:t.pt*(r.script ? .8 : 1)*(r.smallCaps ? .8 : 1)};const text=r.smallCaps?r.text.toUpperCase():r.text;const dy=r.script==='sub'?t.pt*.23:r.script==='sup'?-t.pt*.4:0;commands.push({text,x:left,y:baseline+dy*scale,type:st,underline:!!r.code});left+=metric(text,st);}return left-x;}
  function wrapped(rs,t,x=pad,available=width-pad-x){let line=[],w=0;const advance=()=>{draw(line,t,x,y+t.pt*scale);y+=t.pt*scale*1.4;line=[];w=0;};for(const r of rs)for(const atom of r.text.split(/(\s+|[\u2e80-\uffef])/u)){if(!atom)continue;if(/[\r\n]/u.test(atom)){advance();continue;}const next=metric(atom,{...t,pt:t.pt*(r.smallCaps ? .8 : 1)*(r.script ? .8 : 1)});if(next>available)throw Error(ui('单个文字片段超过输出宽度，请增加宽度或减小输出字号；内容未截断。','A text run exceeds the output width. Increase width or reduce output font size; nothing was truncated.'));if(w+next>available&&line.length)advance();line.push({...r,text:atom});w+=next;}if(line.length)advance();}
  for(const x of p.examples){
   if(x.group&&last!==x.group.key){wrapped(core.runs([x.group.number,x.group.name].filter(Boolean).join(' ')),x.type.label);if(x.group.context)wrapped(core.runs(x.group.context),x.type.translation);}last=x.group?.key||null;
   const prefix=core.runs(x.prefix);if(prefix.length)wrapped(prefix,x.type.label);
   if(o.rows.ipa&&plain(x.ipa))wrapped(x.ipa,x.type.ipa);
   for(const l of x.sentenceLayers.filter(l=>l.anchor==='ipa'))wrapped(l.value,l.type);
   const ts=tiers(x,o),heights=ts.map(l=>l.type.pt*scale*1.4),lineHeight=heights.reduce((a,b)=>a+b,0);let cursor=pad;
   for(let i=0;i<x.words.length&&ts.length;i++){const w=Math.max(12,...ts.map(l=>l.values[i].reduce((n,r)=>n+metric(r.smallCaps?r.text.toUpperCase():r.text,{...l.type,bold:r.bold??l.type.bold,italic:r.italic??l.type.italic,pt:l.type.pt*(r.script ? .8 : 1)*(r.smallCaps ? .8 : 1)}),0)))+o.basePt*scale*.65;
    if(w>width-2*pad)throw Error(ui('单个词格超过输出宽度，请增加宽度或减小输出字号；内容未截断。','A word cell exceeds the output width. Increase width or reduce font size; nothing was truncated.'));
    if(cursor+w>width-pad){cursor=pad;y+=lineHeight+o.basePt*.35*scale;}let baseline=y;ts.forEach((l,j)=>{draw(l.values[i],l.type,cursor,baseline+l.type.pt*scale);baseline+=heights[j];});cursor+=w;
   }if(x.words.length&&ts.length)y+=lineHeight+o.basePt*.25*scale;
   if(o.rows.translation&&plain(x.translation))wrapped(x.translation,x.type.translation);
   for(const l of x.sentenceLayers.filter(l=>l.anchor==='translation'))wrapped(l.value,l.type);
   if(x.localJudgment)wrapped(core.runs(ui('本处判断：','Local judgment: ')+x.localJudgment),x.type.translation);
   if(x.notes)wrapped(core.runs(x.notes),x.type.translation);y+=o.basePt*scale*.7;
  }
  return {...p,width,height:Math.ceil(y+pad),commands};
 }
 function svgFromLayout(p){const o=p.options,background=o.background==='white'?'<rect width="100%" height="100%" fill="white"/>':'';return '<svg xmlns="http://www.w3.org/2000/svg" width="'+p.width+'" height="'+p.height+'" viewBox="0 0 '+p.width+' '+p.height+'">'+background+p.commands.map(c=>'<text x="'+c.x+'" y="'+c.y+'" fill="'+o.foreground+'" font-family="'+xml(c.type.font)+'" font-size="'+(c.type.pt*96/72)+'" font-style="'+(c.type.italic?'italic':'normal')+'" font-weight="'+(c.type.bold?'700':'400')+'"'+(c.type.features?' style="'+xml(core.featureCSS(c.type))+'"':'')+(c.underline?' text-decoration="underline"':'')+' xml:space="preserve">'+xml(c.text)+'</text>').join('')+'</svg>';}
 function pngWithDpi(bytes,dpi=192){
  if(!(bytes instanceof Uint8Array)||bytes.length<33||bytes.slice(0,8).join(',')!=='137,80,78,71,13,10,26,10')throw Error('Invalid PNG');
  const phys=new Uint8Array(21),view=new DataView(phys.buffer);view.setUint32(0,9);phys.set([112,72,89,115],4);view.setUint32(8,Math.round(dpi/0.0254));view.setUint32(12,Math.round(dpi/0.0254));phys[16]=1;let crc=0xffffffff;
  for(const value of phys.slice(4,17)){crc^=value;for(let i=0;i<8;i++)crc=(crc>>>1)^((crc&1)?0xedb88320:0);}view.setUint32(17,(crc^0xffffffff)>>>0);
  const chunks=[bytes.slice(0,8)],input=new DataView(bytes.buffer,bytes.byteOffset,bytes.byteLength);let inserted=false;
  for(let at=8;at<bytes.length;){if(at+12>bytes.length)throw Error('Invalid PNG');const length=input.getUint32(at),end=at+12+length;if(end>bytes.length)throw Error('Invalid PNG');const tag=String.fromCharCode(...bytes.slice(at+4,at+8));if(tag!=='pHYs')chunks.push(bytes.slice(at,end));if(tag==='IHDR'){chunks.push(phys);inserted=true;}at=end;}
  if(!inserted)throw Error('Invalid PNG');const result=new Uint8Array(chunks.reduce((n,c)=>n+c.length,0));let at=0;for(const c of chunks){result.set(c,at);at+=c.length;}return result;
 }
 return {VERSION,PROFILES,options,prepare,word,latex,latexSetup,typst,TYPST_HELPER,TYPST_HELPER_NAME,tiers,layout,svgFromLayout,pngWithDpi,tex,plain};
});
