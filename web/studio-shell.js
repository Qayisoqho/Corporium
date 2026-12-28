/* Corporium Scholarly Studio Shell (studio-shell.js)
   Faithfully brings the redesigned Scholarly Studio GUI (left 60px Activity Rail,
   crisp Feather-style icon set, single 44px unified context topbar, quiet reading
   cards, auto-collapsing left sidebar on right panels, and bottom floating pill
   capsule) onto all authentic Corporium modules, handlers, draft guards & shortcuts. */
(()=>{
 const root=document.documentElement;
 const ui=(zh,en)=>globalThis.CorporiumI18n?.ui(zh,en)??zh;
 const byId=id=>document.getElementById(id);
 const bar=byId('app-bar');
 const toolbar=byId('workspace-toolbar');
 const nav=bar?.querySelector('.workspace-tabs');
 if(!bar||!toolbar||!nav)return;

 root.dataset.studio='true';

 // Preserve the actual command buttons and their listeners. Only named UI
 // glyphs are replaced; phonetic keys and research strings remain text.
 const commandGlyphSelector='.font-stack-handle,.class-drag-handle,.dictionary-layout-grip,.fieldwork-drag,.lx-sort-handle,.hp-row-grip,.ipa-fav-grip,.tl-manager-grip,.layer-drag-grip,.quick-row-grip,.example-group-drag,.docx-split,[data-rich-undo],[data-rich-redo],[data-color-reset],.survey-fold,[data-media-play],[data-row-action],#survey-up,#survey-down,#fieldwork-new';
 const commandGlyphPaths={
  '⠿':'M9 5h.01 M15 5h.01 M9 12h.01 M15 12h.01 M9 19h.01 M15 19h.01',
  '⋮⋮':'M9 5h.01 M15 5h.01 M9 12h.01 M15 12h.01 M9 19h.01 M15 19h.01',
  '↶':'M9 5 4 10l5 5 M4 10h10a6 6 0 0 1 6 6v3',
  '↷':'M15 5l5 5-5 5 M20 10H10a6 6 0 0 0-6 6v3',
  '▸':'m9 5 7 7-7 7', '▾':'m5 9 7 7 7-7',
  '▶':'m7 4 12 8-12 8Z', '■':'M5 5h14v14H5Z',
  '…':'M5 12h.01 M12 12h.01 M19 12h.01',
  '↑':'M12 20V4m-6 6 6-6 6 6', '↓':'M12 4v16m-6-6 6 6 6-6', '＋':'M12 4v16M4 12h16',
  '↵':'M19 5v9H5m5-5-5 5 5 5'
 };
 function upgradeCommandGlyphs(scope){
  const nodes=scope.matches?.(commandGlyphSelector)?[scope]:[];
  nodes.push(...scope.querySelectorAll?.(commandGlyphSelector)||[]);
  for(const button of nodes){
   const value=button.textContent.trim(),path=commandGlyphPaths[value];
   if(!path||button.tagName!=='BUTTON')continue;
   if(!button.hasAttribute('aria-label'))button.setAttribute('aria-label',button.title||value);
   button.classList.add('ui-command-glyph');
   button.innerHTML='<svg viewBox="0 0 24 24" fill="'+(['▶','■'].includes(value)?'currentColor':'none')+'" stroke="currentColor" stroke-width="'+(['⠿','⋮⋮','…'].includes(value)?'3':'1.8')+'" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="'+path+'"/></svg>';
  }
 }
 const ipaToggle=byId('ipa-toggle');
 if(ipaToggle)ipaToggle.innerHTML='<span>IPA</span><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true"><rect x="2" y="5" width="20" height="14" rx="2"/><path d="M5 9h2m3 0h2m3 0h2m2 0h1M5 12h2m3 0h2m3 0h2m2 0h1M7 16h10"/></svg>';

 /* Exact crisp stroke icons matching the approved Scholarly Studio preview */
 const ICONS={
  corpus:'<svg data-studio-svg="1" class="chrome-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/></svg>',
  dictionary:'<svg data-studio-svg="1" class="chrome-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/></svg>',
  library:'<svg data-studio-svg="1" class="chrome-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/><line x1="8" y1="9" x2="16" y2="9"/><line x1="8" y1="13" x2="13" y2="13"/></svg>',
  survey:'<svg data-studio-svg="1" class="chrome-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="M9 11l3 3L22 4"/><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"/></svg>',
  timeline:'<svg data-studio-svg="1" class="chrome-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="M2 12h3l2-6 4 12 3-8 2 4h6"/></svg>',
  analysis:'<svg data-studio-svg="1" class="chrome-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><line x1="18" y1="20" x2="18" y2="10"/><line x1="12" y1="20" x2="12" y2="4"/><line x1="6" y1="20" x2="6" y2="14"/></svg>',
  grammar:'<svg data-studio-svg="1" class="chrome-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="M20.59 13.41l-7.17 7.17a2 2 0 0 1-2.83 0L2 12V2h10l8.59 8.59a2 2 0 0 1 0 2.82z"/><line x1="7" y1="7" x2="7.01" y2="7"/></svg>',
  management:'<svg data-studio-svg="1" class="chrome-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9c.26.604.852.997 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/></svg>',
  search:'<svg data-studio-svg="1" class="chrome-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="M3.5 6h16.5"/><path d="M3.5 11.5h9"/><path d="M3.5 17h6.5"/><circle cx="16.5" cy="15.5" r="3.5"/><path d="m19.1 18.1 2.4 2.4"/></svg>',
  replace:'<svg data-studio-svg="1" class="chrome-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><rect x="3" y="3" width="8" height="8" rx="1.75" fill="currentColor" fill-opacity="0.14"/><rect x="13" y="13" width="8" height="8" rx="1.75"/><path d="M14 5.5h2.5A2.5 2.5 0 0 1 19 8v2"/><polyline points="17 8.2 19 10.2 21 8.2"/><path d="M10 18.5H7.5A2.5 2.5 0 0 1 5 16v-2"/><polyline points="3 15.8 5 13.8 7 15.8"/></svg>',
  copy:'<svg data-studio-svg="1" class="chrome-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>',
  splitChevron:'<svg data-studio-svg="1" class="studio-split-chevron" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="m4.5 6.25 3.5 3.75 3.5-3.75"/></svg>',
  link:'<svg data-studio-svg="1" class="chrome-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/><path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/></svg>',
  punctuation:'<svg data-studio-svg="1" class="chrome-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><line x1="6.75" y1="3.75" x2="6.75" y2="13.25"/><circle cx="6.75" cy="18.35" r="1.5" fill="currentColor" stroke="none"/><circle cx="16.8" cy="7.2" r="1.55" fill="currentColor" stroke="none"/><circle cx="16.8" cy="14.3" r="1.6" fill="currentColor" stroke="none"/><path d="M17.8 15c0 2.5-1.3 4.2-3.4 5.1"/></svg>',
  notes:'<svg data-studio-svg="1" class="studio-btn-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="M4 4h16v16H4z"/><line x1="8" y1="9" x2="16" y2="9"/><line x1="8" y1="13" x2="14" y2="13"/></svg>',
  chevron:'<svg data-studio-svg="1" viewBox="0 0 16 16" width="12" height="12" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m4 6 4 4 4-4"/></svg>',
  edit:'<svg data-studio-svg="1" class="studio-action-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="M12 20h9"/><path d="M16.5 3.5a2.121 2.121 0 0 1 3 3L7 19l-4 1 1-4L16.5 3.5z"/></svg>',
  sparkle:'<svg data-studio-svg="1" class="studio-action-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="M12 3l1.7 4.3L18 9l-4.3 1.7L12 15l-1.7-4.3L6 9l4.3-1.7L12 3z"/><path d="M19 15l.9 2.1L22 18l-2.1.9L19 21l-.9-2.1L16 18l2.1-.9L19 15z"/></svg>',
  layers:'<svg data-studio-svg="1" class="studio-action-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><polygon points="12 2 2 7 12 12 22 7 12 2"/><polyline points="2 12 12 17 22 12"/><polyline points="2 17 12 22 22 17"/></svg>',
  arrowUp:'<svg data-studio-svg="1" class="studio-action-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><line x1="12" y1="19" x2="12" y2="5"/><polyline points="5 12 12 5 19 12"/></svg>',
  arrowDown:'<svg data-studio-svg="1" class="studio-action-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><line x1="12" y1="5" x2="12" y2="19"/><polyline points="19 12 12 19 5 12"/></svg>',
  moveVertical:'<svg data-studio-svg="1" class="studio-action-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><polyline points="8 7 12 3 16 7"/><polyline points="8 17 12 21 16 17"/><line x1="12" y1="3" x2="12" y2="21"/></svg>',
  transfer:'<svg data-studio-svg="1" class="studio-action-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><path d="M9 15h6"/><path d="M12 12l3 3-3 3"/></svg>',
  trash:'<svg data-studio-svg="1" class="studio-action-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6"/><path d="M14 11v6"/><path d="M9 6V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2"/></svg>',
  more:'<svg data-studio-svg="1" class="studio-action-svg" viewBox="0 0 24 24" fill="currentColor" stroke="none" aria-hidden="true" focusable="false"><circle cx="5" cy="12" r="1.75"/><circle cx="12" cy="12" r="1.75"/><circle cx="19" cy="12" r="1.75"/></svg>',
  tlSetIn:'<svg data-studio-svg="1" class="studio-tl-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="M9 5H6a1 1 0 0 0-1 1v12a1 1 0 0 0 1 1h3"/><path d="M19 12H10"/><path d="m13.5 8.5-3.5 3.5 3.5 3.5"/></svg>',
  tlSetOut:'<svg data-studio-svg="1" class="studio-tl-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="M15 5h3a1 1 0 0 1 1 1v12a1 1 0 0 1-1 1h-3"/><path d="M5 12h9"/><path d="m10.5 8.5 3.5 3.5-3.5 3.5"/></svg>',
  tlSplit:'<svg data-studio-svg="1" class="studio-tl-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><circle cx="6.5" cy="6.5" r="2.75"/><circle cx="6.5" cy="17.5" r="2.75"/><path d="M20 4.5 8.5 15.6"/><path d="M8.5 8.4 12 11.9"/><path d="M14.7 14.5 20 19.5"/></svg>',
  tlMerge:'<svg data-studio-svg="1" class="studio-tl-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="M7 5H5a2 2 0 0 0-2 2v10a2 2 0 0 0 2 2h2"/><path d="M17 5h2a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2h-2"/><path d="m7.5 9 3 3-3 3"/><path d="m16.5 9-3 3 3 3"/></svg>',
  tlDelete:'<svg data-studio-svg="1" class="studio-tl-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><polyline points="3.5 6 5.5 6 20.5 6"/><path d="M18.5 6 17.6 19a2 2 0 0 1-2 1.85H8.4a2 2 0 0 1-2-1.85L5.5 6"/><path d="M9.5 6V4a1 1 0 0 1 1-1h3a1 1 0 0 1 1 1v2"/><line x1="10" y1="10.5" x2="10" y2="16.5"/><line x1="14" y1="10.5" x2="14" y2="16.5"/></svg>',
  tlContext:'<svg data-studio-svg="1" class="studio-tl-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="M15 3h6v6"/><path d="M10 14 21 3"/><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/></svg>',
  tlParent:'<svg data-studio-svg="1" class="studio-tl-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><polyline points="14 9 9 4 4 9"/><path d="M20 20h-7a4 4 0 0 1-4-4V4"/></svg>',
  tlBack:'<svg data-studio-svg="1" class="studio-tl-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="M19 12H5"/><path d="m11 18-6-6 6-6"/></svg>',
  tlForward:'<svg data-studio-svg="1" class="studio-tl-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="M5 12h14"/><path d="m13 6 6 6-6 6"/></svg>',
  info:'<svg data-studio-svg="1" class="studio-btn-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><circle cx="12" cy="12" r="9"/><line x1="12" y1="16" x2="12" y2="12"/><line x1="12" y1="8" x2="12.01" y2="8"/></svg>',
  plus:'<svg data-studio-svg="1" class="studio-side-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/></svg>',
  importTray:'<svg data-studio-svg="1" class="studio-side-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>',
  exportTray:'<svg data-studio-svg="1" class="studio-side-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" y1="3" x2="12" y2="15"/></svg>',
  close:'<svg data-studio-svg="1" class="studio-side-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>',
  filter:'<svg data-studio-svg="1" class="studio-side-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><circle cx="11" cy="11" r="7"/><line x1="21" y1="21" x2="16.65" y2="16.65"/></svg>',
  sortArrows:'<svg data-studio-svg="1" class="studio-side-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="m7 15 5 5 5-5"/><path d="m7 9 5-5 5 5"/></svg>',
  batchCheck:'<svg data-studio-svg="1" class="studio-side-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="m3 7 2 2 4-4"/><path d="M13 6h8"/><path d="m3 17 2 2 4-4"/><path d="M13 16h8"/></svg>',
  chipClose:'<svg data-studio-svg="1" class="studio-chip-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>',
  tlManage:'<svg data-studio-svg="1" class="studio-tl-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><line x1="9" y1="6" x2="20" y2="6"/><line x1="9" y1="12" x2="20" y2="12"/><line x1="9" y1="18" x2="20" y2="18"/><circle cx="4.5" cy="6" r="1.25" fill="currentColor" stroke="none"/><circle cx="4.5" cy="12" r="1.25" fill="currentColor" stroke="none"/><circle cx="4.5" cy="18" r="1.25" fill="currentColor" stroke="none"/></svg>',
  tlImportMedia:'<svg data-studio-svg="1" class="studio-tl-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>',
  tlRecordMic:'<svg data-studio-svg="1" class="studio-tl-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><rect x="9" y="2.5" width="6" height="11" rx="3"/><path d="M19 10v1.5a7 7 0 0 1-14 0V10"/><line x1="12" y1="18.5" x2="12" y2="22"/><line x1="8.5" y1="22" x2="15.5" y2="22"/></svg>',
  tlReplaceMedia:'<svg data-studio-svg="1" class="studio-tl-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="M21 12a9 9 0 0 0-9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><polyline points="3 3 3 8 8 8"/><path d="M3 12a9 9 0 0 0 9 9 9.75 9.75 0 0 0 6.74-2.74L21 16"/><polyline points="21 21 21 16 16 16"/></svg>',
  tlCommitCheck:'<svg data-studio-svg="1" class="studio-tl-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><polyline points="20 6 9 17 4 12"/></svg>',
  tlSnapMagnet:'<svg data-studio-svg="1" class="studio-tl-svg studio-snap-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="M5 4h4v7a3 3 0 0 0 6 0V4h4v7a7 7 0 0 1-14 0V4z"/><line x1="5" y1="8.5" x2="9" y2="8.5"/><line x1="15" y1="8.5" x2="19" y2="8.5"/></svg>',
  chevLeft:'<svg data-studio-svg="1" class="studio-tl-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><polyline points="15 18 9 12 15 6"/></svg>',
  chevRight:'<svg data-studio-svg="1" class="studio-tl-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><polyline points="9 18 15 12 9 6"/></svg>',
  tlZoomOut:'<svg data-studio-svg="1" class="studio-tl-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true" focusable="false"><line x1="5" y1="12" x2="19" y2="12"/></svg>',
  tlZoomIn:'<svg data-studio-svg="1" class="studio-tl-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true" focusable="false"><line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/></svg>',
  tlGear:'<svg data-studio-svg="1" class="studio-tl-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9c.26.604.852.997 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/></svg>',
  helpCircle:'<svg data-studio-svg="1" class="studio-tl-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><circle cx="12" cy="12" r="9"/><path d="M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3"/><line x1="12" y1="17" x2="12.01" y2="17"/></svg>',
  starOutline:'<svg data-studio-svg="1" class="studio-tl-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/></svg>',
  snapshotBookmark:'<svg data-studio-svg="1" class="studio-tl-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="M19 21l-7-5-7 5V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2z"/></svg>',
  downloadJson:'<svg data-studio-svg="1" class="studio-tl-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>'
 };

 const RAIL_SPEC=[
  ['workspace-corpus','corpus','文本','Texts'],
  ['workspace-dictionary','dictionary','词典','Lexicon'],
  ['workspace-library','library','例句','Examples'],
  ['workspace-survey','survey','调查','Survey'],
  ['workspace-timeline','timeline','轨道','Tracks'],
  ['workspace-analysis','analysis','分析','Analysis'],
  ['workspace-grammar','grammar','标签','Tags'],
  ['management-open','management','管理','Manage']
 ];

 /* 1. Far-left 60px Activity Rail */
 const rail=document.createElement('aside');
 rail.id='studio-rail';
 rail.setAttribute('aria-label',ui('主导航','Primary navigation'));

 const brandBtn=document.createElement('button');
 brandBtn.type='button';
 brandBtn.id='studio-brand-mark';
 brandBtn.innerHTML='<span class="studio-brand-glyph" aria-hidden="true"></span>';
 brandBtn.title=ui('Corporium · 返回首页','Corporium · Return to home');
 brandBtn.setAttribute('aria-label',brandBtn.title);
 brandBtn.onclick=()=>byId('brand-home')?.click();

 rail.append(brandBtn,nav);
 document.body.prepend(rail);

 let upgradingRail=false;
 function upgradeRail(){
  if(upgradingRail)return;
  upgradingRail=true;
  try{
   for(const [id,key,zh,en] of RAIL_SPEC){
    const btn=byId(id);
    if(!btn)continue;
    const label=ui(zh,en);
    if(!btn.querySelector('svg[data-studio-svg]')||btn.dataset.studioIcon!==key||btn.querySelector('.chrome-caption')?.textContent!==label){
     btn.dataset.studioIcon=key;
     btn.innerHTML=ICONS[key]+'<span class="chrome-caption"></span>';
     btn.querySelector('.chrome-caption').textContent=label;
    }
   }
   const management=byId('management-open');
   if(management&&management.parentElement!==nav)nav.append(management);
  }finally{
   upgradingRail=false;
  }
 }
 upgradeRail();
 new MutationObserver(upgradeRail).observe(nav,{childList:true,subtree:true});

 /* Upgrade toolbar command icons to the crisp Scholarly Studio icon set */
 let upgradingToolbar=false;
 function upgradeToolbarIcons(){
  if(upgradingToolbar)return;
  upgradingToolbar=true;
  try{
   const swaps=[
    ['sentence-search-grip','search'],
    ['toolbar-replace-open','replace'],
    ['formatted-copy-open','copy'],
    ['auto-link-open','link'],
    ['punctuation-text','punctuation'],
    ['sentence-completion-open','sparkle']
   ];
   for(const [id,key] of swaps){
    const btn=byId(id);
    if(!btn||(btn.dataset.studioIcon===key&&btn.querySelector('svg[data-studio-svg]')))continue;
    const oldSvg=btn.querySelector('svg');
    const tpl=document.createElement('template');
    tpl.innerHTML=ICONS[key];
    const fresh=tpl.content.firstElementChild;
    fresh.classList.add('chrome-icon');
    if(oldSvg)oldSvg.replaceWith(fresh);
    else btn.prepend(fresh);
    btn.dataset.studioIcon=key;
   }
   const copyArrow=toolbar.querySelector('.formatted-copy-controls .publishing-copy-arrow.toolbar-icon-command');
   if(copyArrow&&(copyArrow.dataset.studioIcon!=='splitChevron'||!copyArrow.querySelector('svg[data-studio-svg]'))){
    const oldSvg=copyArrow.querySelector('svg');
    const tpl=document.createElement('template');
    tpl.innerHTML=ICONS.splitChevron;
    const fresh=tpl.content.firstElementChild;
    if(oldSvg)oldSvg.replaceWith(fresh);
    else copyArrow.replaceChildren(fresh);
    copyArrow.dataset.studioIcon='splitChevron';
   }
  }finally{
   upgradingToolbar=false;
  }
 }
 new MutationObserver(upgradeToolbarIcons).observe(toolbar,{childList:true,subtree:true});

 /* 2. Unified 44px Top Bar + Sidebar Language Header (auto-docks into topbar when sidebar collapses) */
 const identity=bar.querySelector('.app-identity');
 const tools=bar.querySelector('.app-bar-tools');
 const sidebarToggle=byId('sidebar-toggle');
 const sidebarEl=byId('workspace-sidebar');

 const langPicker=bar.querySelector('.brand-language-picker');
 const brandLanguage=byId('brand-language');
 const brandNative=byId('brand-native');
 const brandLangRow=identity?.querySelector('.brand-language-row');
 if(langPicker&&!langPicker.querySelector('.studio-lang-dot')){
  const dot=document.createElement('span');
  dot.className='studio-lang-dot';
  dot.setAttribute('aria-hidden','true');
  langPicker.prepend(dot);
 }
 let langNamesWrap=langPicker?.querySelector('.studio-lang-names');
 if(langPicker&&brandLanguage&&!langNamesWrap){
  langNamesWrap=document.createElement('span');
  langNamesWrap.className='studio-lang-names';
  brandLanguage.before(langNamesWrap);
  langNamesWrap.append(brandLanguage);
 }

 const sidebarLangHost=document.createElement('div');
 sidebarLangHost.id='studio-sidebar-lang';
 if(sidebarEl){
  sidebarEl.prepend(sidebarLangHost);
 }

 if(tools)bar.insertBefore(toolbar,tools);
 else bar.append(toolbar);

 if(sidebarToggle){
  bar.prepend(sidebarToggle);
 }

 function syncSidebarNative(){
  if(!brandNative)return;
  const text=brandNative.textContent.trim();
  if(text&&brandNative.title!==text)brandNative.title=text;
  else if(!text&&brandNative.hasAttribute('title'))brandNative.removeAttribute('title');
 }
 function syncIdentityPlacement(){
  if(!identity)return;
  const dockInSidebar=Boolean(sidebarEl&&!root.classList.contains('sidebar-collapsed')&&root.dataset.home!=='true'&&!sidebarEl.hidden);
  if(dockInSidebar){
   if(identity.parentElement!==sidebarLangHost)sidebarLangHost.append(identity);
   if(brandNative&&langNamesWrap&&brandNative.parentElement!==langNamesWrap)langNamesWrap.append(brandNative);
   if(root.dataset.studioLangDock!=='sidebar')root.dataset.studioLangDock='sidebar';
  }else{
   if(brandNative&&brandLangRow&&brandNative.parentElement!==brandLangRow){
    if(langPicker&&langPicker.parentElement===brandLangRow)brandLangRow.insertBefore(brandNative,langPicker);
    else brandLangRow.append(brandNative);
   }
   if(identity.parentElement!==bar){
    if(sidebarToggle&&sidebarToggle.parentElement===bar)sidebarToggle.after(identity);
    else bar.prepend(identity);
   }
   if(root.dataset.studioLangDock!=='bar')root.dataset.studioLangDock='bar';
  }
  syncSidebarNative();
 }
 if(brandNative){
  new MutationObserver(syncSidebarNative).observe(brandNative,{attributes:true,attributeFilter:['hidden'],childList:true,characterData:true,subtree:true});
 }
 syncIdentityPlacement();

 /* On-demand Collapsible Sidebar Text Filter (keeps text tree clean until needed) */
 function setupSidebarTextFilter(){
  const corpusNav=byId('workbench-corpus-nav');
  const allBtn=byId('all');
  const filterInput=corpusNav?.querySelector('input.text-filter');
  if(!corpusNav||!allBtn||!filterInput||corpusNav.dataset.studioFilterReady)return;
  corpusNav.dataset.studioFilterReady='true';

  const scopeRow=document.createElement('div');
  scopeRow.className='studio-scope-row';
  const toggleBtn=document.createElement('button');
  toggleBtn.type='button';
  toggleBtn.id='studio-text-filter-toggle';
  toggleBtn.className='studio-sidebar-icon-btn studio-tl-tip';
  toggleBtn.setAttribute('aria-expanded','false');
  toggleBtn.setAttribute('aria-controls','studio-text-filter-bar');
  const filterLabel=ui('筛选文本','Filter texts');
  toggleBtn.setAttribute('aria-label',filterLabel);
  toggleBtn.dataset.studioTip=filterLabel;
  toggleBtn.innerHTML=ICONS.filter;

  const filterBar=document.createElement('div');
  filterBar.id='studio-text-filter-bar';
  filterBar.className='studio-text-filter-bar';
  filterBar.hidden=true;

  const closeBtn=document.createElement('button');
  closeBtn.type='button';
  closeBtn.id='studio-text-filter-close';
  closeBtn.className='studio-filter-close studio-tl-tip';
  const closeLabel=ui('清空并关闭筛选','Clear and close filter');
  closeBtn.setAttribute('aria-label',closeLabel);
  closeBtn.dataset.studioTip=closeLabel;
  closeBtn.innerHTML=ICONS.close;

  allBtn.before(scopeRow);
  scopeRow.append(allBtn,toggleBtn);
  scopeRow.after(filterBar);
  filterBar.append(filterInput,closeBtn);

  const syncFilterState=()=>{
   const active=Boolean(filterInput.value.trim());
   const open=!filterBar.hidden;
   toggleBtn.setAttribute('aria-expanded',String(open));
   toggleBtn.classList.toggle('is-active',open||active);
   toggleBtn.classList.toggle('has-query',active);
   closeBtn.hidden=!open;
  };
  const openFilter=()=>{
   filterBar.hidden=false;
   syncFilterState();
   filterInput.focus({preventScroll:true});
   filterInput.select();
  };
  const closeFilter=({clear=false,restoreFocus=false}={})=>{
   if(clear&&filterInput.value){
    filterInput.value='';
    filterInput.dispatchEvent(new Event('input',{bubbles:true}));
   }
   filterBar.hidden=true;
   syncFilterState();
   if(restoreFocus)toggleBtn.focus({preventScroll:true});
  };

  toggleBtn.onclick=()=>{
   if(filterBar.hidden)openFilter();
   else closeFilter({clear:true,restoreFocus:false});
  };
  closeBtn.onclick=()=>closeFilter({clear:true,restoreFocus:true});
  filterInput.addEventListener('input',()=>{
   if(filterInput.value.trim()&&filterBar.hidden)filterBar.hidden=false;
   syncFilterState();
  });
  filterInput.addEventListener('keydown',e=>{
   if(e.key==='Escape'){
    e.preventDefault();
    e.stopPropagation();
    closeFilter({clear:true,restoreFocus:true});
   }
  });
  filterBar.addEventListener('focusout',()=>{
   queueMicrotask(()=>{
    if(filterBar.hidden||filterInput.value.trim())return;
    const focused=document.activeElement;
    if(focused&&(filterBar.contains(focused)||focused===toggleBtn))return;
    closeFilter({clear:false,restoreFocus:false});
   });
  });
  if(filterInput.value.trim())filterBar.hidden=false;
  syncFilterState();
 }
 setupSidebarTextFilter();

 /* Unified Scholarly Studio Sidebar Bottom Bar (Style A: Soft Primary "+ New" + Ghost Icon Import/Export) */
 let upgradingSideActions=false;
 function upgradeSidebarActions(){
  if(upgradingSideActions)return;
  const host=sidebarEl?.querySelector('.sidebar-text-actions');
  if(!host)return;
  upgradingSideActions=true;
  try{
   const createSummary=host.querySelector('.sidebar-create > summary');
   if(createSummary){
    const label=ui('新建','New');
    const aria=ui('新建文件夹或文本','New folder or text');
    if(!createSummary.querySelector('svg[data-studio-svg]')||createSummary.querySelector('.studio-create-label')?.textContent!==label){
     createSummary.innerHTML=ICONS.plus+'<span class="studio-create-label"></span>'+ICONS.chevron;
     createSummary.querySelector('.studio-create-label').textContent=label;
    }
    createSummary.setAttribute('aria-label',aria);
    if(createSummary.hasAttribute('title'))createSummary.removeAttribute('title');
   }
   const iconSpecs=[
    ['import','importTray',ui('导入文本','Import text')],
    ['export','exportTray',ui('导出文本','Export text')]
   ];
   for(const [id,key,tip] of iconSpecs){
    const btn=byId(id);
    if(!btn)continue;
    if(btn.dataset.studioSideIcon!==key||!btn.querySelector('svg[data-studio-svg]')||btn.querySelector('span')){
     btn.dataset.studioSideIcon=key;
     btn.innerHTML=ICONS[key];
    }
    btn.classList.add('studio-side-icon-btn','studio-tl-tip');
    btn.setAttribute('aria-label',tip);
    btn.dataset.studioTip=tip;
    if(btn.hasAttribute('title'))btn.removeAttribute('title');
   }
  }finally{
   upgradingSideActions=false;
  }
 }
 const sideActionsHost=sidebarEl?.querySelector('.sidebar-text-actions');
 if(sideActionsHost){
  new MutationObserver(upgradeSidebarActions).observe(sideActionsHost,{childList:true,subtree:true});
 }
 upgradeSidebarActions();

 /* Clean Scholarly Document Title Header inside #corpus-workspace (never truncated by topbar tools) */
 const corpusWorkspaceEl=byId('corpus-workspace');
 const corpusDocHeader=document.createElement('header');
 corpusDocHeader.id='studio-corpus-header';
 corpusDocHeader.className='studio-doc-header';
 corpusDocHeader.innerHTML='<div class="studio-doc-heading"><h2 id="studio-corpus-title" class="studio-doc-title"></h2><span id="studio-corpus-meta" class="studio-doc-meta"></span></div><button type="button" id="studio-corpus-info" class="studio-doc-info-btn" hidden>'+ICONS.info+'<span></span></button>';
 if(corpusWorkspaceEl){
  corpusWorkspaceEl.prepend(corpusDocHeader);
 }
 const corpusDocTitle=byId('studio-corpus-title');
 const corpusDocMeta=byId('studio-corpus-meta');
 const corpusDocInfo=byId('studio-corpus-info');
 if(corpusDocInfo){
  corpusDocInfo.onclick=()=>byId('text-reading-open')?.click();
 }
 const DEFAULT_SUBTITLES=new Set(['语料文本和行间语法标注','Corpus texts and interlinear glosses','Texts and interlinear glossing',globalThis.CorporiumI18n?.f?.('01304441e84a6c',()=>[])].filter(Boolean));
 function syncCorpusHeader(){
  if(!corpusDocTitle||!corpusDocMeta||!corpusDocInfo)return;
  const srcTitle=byId('title'),srcSub=byId('subtitle'),addBtn=byId('add');
  const titleText=(srcTitle?.textContent||'').trim();
  const subText=(srcSub?.textContent||'').trim();
  const isText=Boolean(addBtn&&!addBtn.hidden);
  if(corpusDocTitle.textContent!==titleText)corpusDocTitle.textContent=titleText;
  const metaText=isText&&subText&&!DEFAULT_SUBTITLES.has(subText)?subText:'';
  if(corpusDocMeta.textContent!==metaText)corpusDocMeta.textContent=metaText;
  corpusDocInfo.hidden=!isText;
  const infoLabel=ui('文本信息','Text info');
  const infoSpan=corpusDocInfo.querySelector('span');
  if(infoSpan&&infoSpan.textContent!==infoLabel)infoSpan.textContent=infoLabel;
  corpusDocInfo.setAttribute('aria-label',ui('文本信息与阅读设置','Text details and reading settings'));
 }
 for(const id of ['title','subtitle']){
  const el=byId(id);
  if(el)new MutationObserver(syncCorpusHeader).observe(el,{childList:true,characterData:true,subtree:true});
 }
 if(byId('add')){
  new MutationObserver(syncCorpusHeader).observe(byId('add'),{attributes:true,attributeFilter:['hidden']});
 }
 syncCorpusHeader();

 /* Compact Text Volume Popover Trigger (keeps #timeline-workspace inline DAW slider untouched) */
 const textVolumeEl=byId('text-playback-volume');
 let textVolPopover=null,textVolBtn=null;
 function closeTextVolumePopover(restoreFocus=false){
  if(!textVolPopover||textVolPopover.hidden)return;
  textVolPopover.hidden=true;
  textVolBtn?.setAttribute('aria-expanded','false');
  if(restoreFocus)textVolBtn?.focus({preventScroll:true});
 }
 function positionTextVolumePopover(){
  if(!textVolPopover||textVolPopover.hidden||!textVolBtn?.isConnected||!textVolBtn.getClientRects().length){
   closeTextVolumePopover();
   return;
  }
  const r=textVolBtn.getBoundingClientRect(),p=textVolPopover.getBoundingClientRect(),gap=6;
  const left=Math.max(8,Math.min(r.right-p.width,innerWidth-p.width-8));
  const bottomLimit=innerHeight-(byId('app-status')?.offsetHeight||0)-8;
  const top=r.bottom+gap+p.height<=bottomLimit?r.bottom+gap:Math.max(8,r.top-p.height-gap);
  textVolPopover.style.left=left+'px';
  textVolPopover.style.top=top+'px';
 }
 function setupTextVolumePopover(){
  if(!textVolumeEl||textVolumeEl.dataset.studioPopover)return;
  const controls=[...textVolumeEl.children];
  if(controls.length<3)return;
  textVolumeEl.dataset.studioPopover='true';
  textVolPopover=document.createElement('div');
  textVolPopover.id='studio-text-volume-popover';
  textVolPopover.className='studio-volume-popover playback-volume';
  textVolPopover.setAttribute('role','dialog');
  textVolPopover.setAttribute('aria-label',ui('文本音量','Text volume'));
  textVolPopover.hidden=true;
  for(const node of controls)textVolPopover.append(node);
  document.body.append(textVolPopover);

  textVolBtn=document.createElement('button');
  textVolBtn.type='button';
  textVolBtn.id='studio-text-volume-btn';
  textVolBtn.className='studio-tl-tip';
  textVolBtn.setAttribute('aria-haspopup','dialog');
  textVolBtn.setAttribute('aria-expanded','false');
  textVolBtn.setAttribute('aria-controls',textVolPopover.id);
  textVolBtn.innerHTML='<span class="studio-volume-icon" aria-hidden="true"></span><span class="studio-volume-pct"></span>';
  textVolumeEl.append(textVolBtn);

  const muteBtn=textVolPopover.querySelector('button');
  const outEl=textVolPopover.querySelector('.playback-volume-value');
  const sliderEl=textVolPopover.querySelector('input[type=range]');
  const syncVolBtn=()=>{
   if(!textVolBtn)return;
   const pct=(outEl?.textContent||'100%').trim();
   const silent=muteBtn?.getAttribute('aria-pressed')==='true'||pct==='0%';
   const iconHost=textVolBtn.querySelector('.studio-volume-icon');
   const pctHost=textVolBtn.querySelector('.studio-volume-pct');
   if(iconHost&&muteBtn&&iconHost.innerHTML!==muteBtn.innerHTML)iconHost.innerHTML=muteBtn.innerHTML;
   if(pctHost&&pctHost.textContent!==pct)pctHost.textContent=pct;
   textVolBtn.classList.toggle('is-muted',silent);
   const label=ui('文本音量','Text volume');
   textVolBtn.setAttribute('aria-label',label+' · '+pct);
   textVolBtn.dataset.studioTip=label+' · '+pct;
   if(textVolumeEl.hasAttribute('title'))textVolumeEl.removeAttribute('title');
   if(textVolumeEl.hidden)closeTextVolumePopover();
  };
  syncVolBtn();
  new MutationObserver(syncVolBtn).observe(textVolPopover,{childList:true,characterData:true,subtree:true,attributes:true,attributeFilter:['aria-pressed']});
  new MutationObserver(()=>{syncVolBtn();scheduleMeasure();}).observe(textVolumeEl,{attributes:true,attributeFilter:['hidden']});

  textVolBtn.onclick=e=>{
   e.stopPropagation();
   if(!textVolPopover.hidden){closeTextVolumePopover();return;}
   textVolPopover.hidden=false;
   textVolBtn.setAttribute('aria-expanded','true');
   positionTextVolumePopover();
   if(e.detail===0)sliderEl?.focus({preventScroll:true});
  };
  document.addEventListener('pointerdown',e=>{
   if(!textVolPopover.hidden&&!textVolPopover.contains(e.target)&&!textVolBtn.contains(e.target))closeTextVolumePopover();
  },true);
  document.addEventListener('keydown',e=>{
   if(e.key==='Escape'&&!textVolPopover.hidden){e.preventDefault();e.stopPropagation();closeTextVolumePopover(true);}
  },true);
  window.addEventListener('resize',positionTextVolumePopover);
  window.addEventListener('scroll',positionTextVolumePopover,true);
 }
 setupTextVolumePopover();

 /* Move Fieldwork Notes toggle into the top bar right cluster (only visible in Dictionary) */
 const fieldworkToggle=byId('fieldwork-toggle');
 function decorateFieldworkToggle(){
  if(!fieldworkToggle)return;
  if(tools&&fieldworkToggle.parentElement!==tools){
   const cmd=byId('app-command');
   if(cmd)tools.insertBefore(fieldworkToggle,cmd);
   else tools.prepend(fieldworkToggle);
  }
  if(!fieldworkToggle.dataset.studioDecorated){
   fieldworkToggle.dataset.studioDecorated='true';
   fieldworkToggle.innerHTML=ICONS.notes+'<span class="studio-notes-label"></span>';
  }
  const label=fieldworkToggle.querySelector('.studio-notes-label');
  if(label)label.textContent=ui('调查笔记','Fieldwork notes');
 }
 decorateFieldworkToggle();

 /* Keep #sentence-search-dock at top of <main> as a clean sticky drawer */
 const mainEl=document.querySelector('body > main');
 const searchDock=byId('sentence-search-dock');
 if(mainEl&&searchDock&&searchDock.parentElement!==mainEl){
  mainEl.prepend(searchDock);
 }

 /* Enhance primary action emphasis in Lexicon detail, Survey & Labels without altering handlers */
 function enhanceContextualButtons(scope=document){
  for(const id of ['edit-lexeme','morpheme-edit','grammar-new','survey-root']){
   const btn=byId(id);
   if(btn&&!btn.classList.contains('primary'))btn.classList.add('primary');
  }
  for(const barEl of scope.querySelectorAll?.('.editable-example .slot-tools')||[]){
   if(barEl.dataset.studioGrouped)continue;
   barEl.dataset.studioGrouped='true';
   const children=[...barEl.children];
   for(let i=0;i<children.length;i++){
    const el=children[i];
    if(el.tagName==='LABEL'&&children[i+1]&&children[i+1].tagName==='BUTTON'){
     el.classList.add('studio-slot-divider-after');
    }
    if(el.matches?.('[data-slot-redup]')){
     el.classList.add('studio-slot-divider-before');
    }
   }
  }
 }

 /* Measure topbar & rail dimensions cleanly + wrap #app-bar dynamically only when controls genuinely overflow */
 root.style.setProperty('--toolbar-height','0px');
 let measureFrame=0,barWrapThreshold=0,lastBarSignature='';
 function syncBarWrap(){
  if(root.dataset.home==='true'||!bar.getClientRects().length)return;
  const sig=[root.dataset.workbench||'',root.lang||'',root.dataset.density||'',root.style.getPropertyValue('--text-scale')||'',root.classList.contains('sidebar-collapsed'),byId('text-playback-volume')?.hidden,byId('add')?.hidden,byId('new-lexeme')?.hidden,byId('morpheme-new')?.hidden].join('|');
  const barW=Math.floor(bar.clientWidth);
  if(sig!==lastBarSignature){
   lastBarSignature=sig;
   barWrapThreshold=0;
   root.classList.remove('studio-bar-wrapped');
  }
  const barOverflow=()=>bar.scrollWidth>bar.clientWidth+1||(toolbar&&toolbar.scrollWidth>toolbar.clientWidth+1);
  if(root.classList.contains('studio-bar-wrapped')){
   if(barWrapThreshold&&barW>=barWrapThreshold+12){
    root.classList.remove('studio-bar-wrapped');
    if(barOverflow()){
     barWrapThreshold=Math.ceil(Math.max(bar.scrollWidth,barW+(toolbar?Math.max(0,toolbar.scrollWidth-toolbar.clientWidth):0)));
     root.classList.add('studio-bar-wrapped');
    }else{
     barWrapThreshold=0;
    }
   }
  }else if(barOverflow()){
   barWrapThreshold=Math.ceil(Math.max(bar.scrollWidth,barW+(toolbar?Math.max(0,toolbar.scrollWidth-toolbar.clientWidth):0)));
   root.classList.add('studio-bar-wrapped');
  }
 }
 function measureChrome(){
  measureFrame=0;
  if(root.dataset.home==='true')return;
  syncBarWrap();
  const h=bar.getClientRects().length?Math.ceil(bar.getBoundingClientRect().height):0;
  const minH=h?parseFloat(getComputedStyle(bar).minHeight)||0:0;
  const w=rail.getClientRects().length?Math.round(rail.getBoundingClientRect().width):0;
  if(h){
   const measured=Math.abs(h-minH)<.5?'':h+'px';
   const current=root.style.getPropertyValue('--app-bar-measured-height');
   if(h>0&&current!==measured){
    if(measured)root.style.setProperty('--app-bar-measured-height',measured);
    else root.style.removeProperty('--app-bar-measured-height');
    document.dispatchEvent(new Event('corporium-chrome-layout'));
   }
  }
  if(w){
   if(w>0&&root.style.getPropertyValue('--studio-rail-measured')!==w+'px'){
    root.style.setProperty('--studio-rail-measured',w+'px');
   }
  }
  syncCapsuleOffset();
 }
 const scheduleMeasure=()=>{if(!measureFrame)measureFrame=requestAnimationFrame(measureChrome);};
 const chromeObserver=new ResizeObserver(scheduleMeasure);
 chromeObserver.observe(bar);
 chromeObserver.observe(rail);
 window.addEventListener('resize',scheduleMeasure);
 document.addEventListener('corporium-sidebar-layout',()=>{syncIdentityPlacement();scheduleMeasure();});
 let popoverOwner=[root.dataset.home,root.dataset.workbench,root.dataset.corpusScope].join('|');
 let chromeGeometry='';
 function syncStudioChrome(){
  syncIdentityPlacement();syncCorpusHeader();
  const owner=[root.dataset.home,root.dataset.workbench,root.dataset.corpusScope].join('|');
  if(owner!==popoverOwner){
   popoverOwner=owner;
   closeTextVolumePopover();closeTimelineVolumePopover();closeStudioHelpPopover();
  }else{
   // Measured heights, focus and scroll classes can change immediately after
   // opening a popover. Reposition it instead of closing the user's control.
   positionTextVolumePopover();positionTimelineVolumePopover();positionStudioHelpPopover();
  }
  const geometry=[owner,root.dataset.density,root.getAttribute('style'),
   ...['sidebar-collapsed','studio-bar-wrapped','workbench-inspecting','reading-panel-overlay','fieldwork-open','hp-inspecting'].map(name=>root.classList.contains(name))].join('|');
  if(geometry!==chromeGeometry){chromeGeometry=geometry;scheduleMeasure();}
 }
 new MutationObserver(syncStudioChrome).observe(root,{attributes:true,attributeFilter:['data-home','data-workbench','data-density','data-corpus-scope','style','class']});
 new MutationObserver(scheduleMeasure).observe(toolbar,{childList:true,subtree:true,attributes:true,attributeFilter:['hidden']});

 /* 3. Bottom Floating Contextual Selection Capsule (Pill Design) */
 const capsule=document.createElement('section');
 capsule.id='studio-selection-capsule';
 capsule.setAttribute('aria-label',ui('所选句子操作','Selected sentence actions'));
 capsule.hidden=true;

 const corpusSlot=document.createElement('div');
 corpusSlot.id='studio-capsule-corpus';
 corpusSlot.className='studio-capsule-group';
 corpusSlot.hidden=true;

 const librarySlot=document.createElement('div');
 librarySlot.id='studio-capsule-library';
 librarySlot.className='studio-capsule-group';
 librarySlot.hidden=true;

 const copySlot=document.createElement('div');
 copySlot.id='studio-capsule-copy';
 copySlot.className='studio-capsule-group';
 copySlot.hidden=true;

 function activeCopyControls(){
  const controls=[...document.querySelectorAll('.formatted-copy-controls')];
  const open=controls.find(c=>c.querySelector('button.is-copying'));
  if(open)return open;
  return byId('formatted-copy-open')?.closest('.formatted-copy-controls')||controls[0]||null;
 }

 async function triggerContextualCopy(){
  try{await window.CorporiumFormattedCopy?.copySelected();}
  catch(error){corporiumStatus(error.message,'formatted-copy');}
 }

 function openPublishingMenu(anchor){
  const wrap=activeCopyControls();
  const arrow=wrap?.querySelector('.publishing-copy-arrow');
  if(!arrow||arrow.disabled)return;
  arrow.click();
  requestAnimationFrame(()=>{
   const menu=document.querySelector('.publishing-copy-menu:not([hidden])');
   if(!menu||!anchor)return;
   const a=anchor.getBoundingClientRect(),m=menu.getBoundingClientRect();
   const left=Math.max(8,Math.min(a.right-m.width,innerWidth-m.width-8));
   const bar=anchor.closest('#studio-selection-capsule');
   const top=Math.max(8,(bar?.getBoundingClientRect().top??a.top)-m.height-8);
   menu.style.left=left+'px';
   menu.style.top=top+'px';
  });
 }

 function cancelCopyMode(){
  const wrap=activeCopyControls();
  const buttons=wrap?[...wrap.querySelectorAll('button')]:[];
  const cancel=buttons.find(b=>!b.hidden&&!b.classList.contains('publishing-copy-arrow')&&b!==buttons[0]);
  if(cancel)cancel.click();
 }

 function makeCopySplit(idPrefix){
  const group=document.createElement('span');
  group.className='studio-capsule-copy-split';
  const copyBtn=document.createElement('button');
  copyBtn.type='button';
  copyBtn.id=idPrefix+'-copy';
  copyBtn.className='primary studio-capsule-copy-btn';
  copyBtn.innerHTML=ICONS.copy+'<span>'+ui('带格式复制','Formatted copy')+'</span>';
  copyBtn.onclick=triggerContextualCopy;
  const formatBtn=document.createElement('button');
  formatBtn.type='button';
  formatBtn.id=idPrefix+'-format';
  formatBtn.className='studio-capsule-format-btn';
  formatBtn.innerHTML=ICONS.chevron;
  formatBtn.title=ui('选择复制格式','Choose copy format');
  formatBtn.setAttribute('aria-label',formatBtn.title);
  formatBtn.onclick=()=>openPublishingMenu(formatBtn);
  group.append(copyBtn,formatBtn);
  return {group,copyBtn,formatBtn};
 }

 const corpusCopySplit=makeCopySplit('studio-corpus');
 const libraryCopySplit=makeCopySplit('studio-library');
 const genericCopySplit=makeCopySplit('studio-generic');

 const genericCount=document.createElement('span');
 genericCount.id='studio-copy-count';
 genericCount.className='studio-capsule-count';
 genericCount.setAttribute('role','status');
 const genericCancel=document.createElement('button');
 genericCancel.type='button';
 genericCancel.id='studio-copy-cancel';
 genericCancel.textContent=ui('取消','Cancel');
 genericCancel.onclick=cancelCopyMode;
 copySlot.append(genericCount,genericCopySplit.group,genericCancel);

 /* Relocate real .organize-bar (corpus) and .example-group-selection (library) into capsule slots */
 const corpusOrganize=document.querySelector('#corpus-workspace .organize-bar');
 const corpusBatch=document.querySelector('#corpus-workspace > .workbench-batch');
 if(corpusOrganize){
  corpusSlot.append(corpusOrganize);
  const clearBtn=byId('clear-selection');
  if(clearBtn){
   clearBtn.before(corpusCopySplit.group);
   clearBtn.addEventListener('click',()=>{if(root.classList.contains('formatted-copy-mode'))cancelCopyMode();});
  }else{
   corpusOrganize.append(corpusCopySplit.group);
  }
 }
 if(corpusBatch)corpusBatch.hidden=true;

 const librarySelectionBar=document.querySelector('#example-library > .example-group-selection');
 const libraryBatch=document.querySelector('#example-library > .workbench-batch');
 if(librarySelectionBar){
  librarySlot.append(librarySelectionBar);
  const libCreate=byId('example-group-create');
  if(libCreate)libCreate.after(libraryCopySplit.group);
  else librarySelectionBar.append(libraryCopySplit.group);
  const libDone=document.createElement('button');
  libDone.type='button';
  libDone.id='studio-library-done';
  libDone.textContent=ui('关闭','Close');
  libDone.onclick=()=>{
   if(root.classList.contains('formatted-copy-mode'))cancelCopyMode();
   byId('example-group-clear')?.click();
   const selBtn=byId('example-group-select');
   if(selBtn&&selBtn.getAttribute('aria-pressed')==='true')selBtn.click();
  };
  librarySelectionBar.append(libDone);
 }
 if(libraryBatch)libraryBatch.hidden=true;

 capsule.append(corpusSlot,librarySlot,copySlot);
 document.body.append(capsule);

 function syncCapsuleOffset(){
  if(root.dataset.home==='true')return;
  const railW=rail.getBoundingClientRect().width||60;
  const sidebar=byId('workspace-sidebar');
  const sideW=sidebar&&!sidebar.hidden?sidebar.getBoundingClientRect().width:0;
  let rightW=0;
  if(root.classList.contains('workbench-inspecting')&&!root.classList.contains('reading-panel-overlay'))rightW=360;
  else if(root.classList.contains('hp-inspecting')&&!root.classList.contains('reading-panel-overlay'))rightW=parseFloat(getComputedStyle(root).getPropertyValue('--hp-width'))||420;
  else if(root.classList.contains('fieldwork-docked')&&!root.classList.contains('workbench-inspecting'))rightW=parseFloat(getComputedStyle(root).getPropertyValue('--fieldwork-width'))||360;
  const left=railW+sideW;
  const center=left+Math.max(160,(innerWidth-left-rightW)/2);
  for(const [name,value] of [['--studio-capsule-center',Math.round(center)+'px'],['--studio-capsule-max',Math.max(280,Math.round(innerWidth-left-rightW-32))+'px']]){
   if(capsule.style.getPropertyValue(name)!==value)capsule.style.setProperty(name,value);
  }
 }

 function parseCountText(text){
  const m=String(text||'').match(/\d+/);
  return m?Number(m[0]):0;
 }

 function syncCapsule(){
  // These controls are inside the observed selection bars. Unchanged writes
  // would schedule another frame indefinitely, even while the capsule is hidden.
  const update=(node,key,value)=>{if(node&&node[key]!==value)node[key]=value;};
  const home=root.dataset.home==='true';
  const wb=root.dataset.workbench||'corpus';
  const copyActive=root.classList.contains('formatted-copy-mode');
  const wrap=activeCopyControls();
  const copyBtn=wrap?.querySelector('button');
  const copyArrow=wrap?.querySelector('.publishing-copy-arrow');
  const copyCountEl=wrap?.querySelector('.formatted-copy-count');
  const copyText=(copyCountEl?.textContent||'').trim();
  const copyBusy=copyBtn?.getAttribute('aria-busy')==='true';

  const corpusCount=parseCountText(byId('selection-count')?.textContent);
  const corpusHasScope=Boolean(corpusOrganize&&!corpusOrganize.hidden);
  const showCorpus=!home&&wb==='corpus'&&corpusHasScope&&(corpusCount>0||copyActive);

  const libSelecting=Boolean(librarySelectionBar&&!librarySelectionBar.hidden);
  const libCount=parseCountText(byId('example-group-selected')?.textContent);
  const showLibrary=!home&&wb==='library'&&(libSelecting||libCount>0||copyActive);

  const showGeneric=!home&&copyActive&&!showCorpus&&!showLibrary;

  byId('corpus-workspace')?.classList.toggle('studio-has-selection',corpusCount>0||copyActive);
  byId('example-library')?.classList.toggle('studio-has-selection',libSelecting||libCount>0||copyActive);

  update(corpusSlot,'hidden',!showCorpus);
  update(librarySlot,'hidden',!showLibrary);
  update(copySlot,'hidden',!showGeneric);
  update(capsule,'hidden',!(showCorpus||showLibrary||showGeneric));

  const hasArrow=Boolean(copyArrow&&!copyArrow.hidden);
  for(const split of [corpusCopySplit,libraryCopySplit,genericCopySplit]){
   update(split.formatBtn,'hidden',!hasArrow);
   update(split.formatBtn,'disabled',Boolean(copyArrow?.disabled));
   const count=!copyActive&&split===corpusCopySplit?corpusCount:!copyActive&&split===libraryCopySplit?libCount:parseCountText(copyText);
   update(split.copyBtn,'disabled',copyBusy||count===0);
   const span=split.copyBtn.querySelector('span');
   if(span){
    update(span,'textContent',copyBusy?ui('复制中…','Copying…'):copyActive?ui('复制所选','Copy selected'):ui('带格式复制','Formatted copy'));
   }
  }
  if(showGeneric){
   update(genericCount,'textContent',copyText||ui('请勾选需要复制的例句','Select sentences to copy'));
   update(genericCancel,'disabled',copyBusy);
  }

  if(!capsule.hidden)syncCapsuleOffset();
 }

 let capsuleFrame=0;
 const scheduleCapsule=()=>{if(!capsuleFrame)capsuleFrame=requestAnimationFrame(()=>{capsuleFrame=0;syncCapsule();});};

 document.addEventListener('corporium-sentence-selection',scheduleCapsule);
 document.addEventListener('corporium-library-selection',scheduleCapsule);
 document.addEventListener('corporium-sidebar-layout',scheduleCapsule);
 new MutationObserver(scheduleCapsule).observe(root,{attributes:true,attributeFilter:['class','data-home','data-workbench','data-corpus-scope']});
 if(corpusOrganize)new MutationObserver(scheduleCapsule).observe(corpusOrganize,{attributes:true,childList:true,subtree:true,characterData:true});
 if(librarySelectionBar)new MutationObserver(scheduleCapsule).observe(librarySelectionBar,{attributes:true,childList:true,subtree:true,characterData:true});

 let observedCopyWrap=null;
 function observeCopyControls(){
  const wrap=byId('formatted-copy-open')?.closest('.formatted-copy-controls');
  if(wrap&&wrap!==observedCopyWrap){
   observedCopyWrap=wrap;
   new MutationObserver(scheduleCapsule).observe(wrap,{attributes:true,childList:true,subtree:true,characterData:true});
  }
 }

 /* 4. Unified Icon-Only Hover Sentence Action Bar
    Sweeps any late-injected .entry-head buttons (All Texts & Single Text alike),
    orders promoted actions Edit -> Fill Gloss -> Extra Layers | Reorder/Transfer | Delete -> More,
    replaces visible text with crisp Feather icons, and feeds aria-label to #workbench-command-tip. */
 const SENTENCE_ACTION_SPEC=[
  {match:'[data-inline-start]',icon:'edit',group:'a',cls:'studio-icon-edit'},
  {match:'[data-sentence-gloss]',icon:'sparkle',group:'a',cls:''},
  {match:'[data-annotation-edit],[data-library-layers],[data-group-layers]',icon:'layers',group:'a',cls:''},
  {match:'[data-reorder="up"]',icon:'arrowUp',group:'b',cls:''},
  {match:'[data-reorder="down"]',icon:'arrowDown',group:'b',cls:''},
  {match:'[data-reorder="target"]',icon:'moveVertical',group:'b',cls:''},
  {match:'[data-sentence-transfer]',icon:'transfer',group:'b',cls:''},
  {match:'[data-delete],[data-library-delete],[data-group-sentence-delete]',icon:'trash',group:'c',cls:'studio-icon-danger'}
 ];

 function classifySentenceAction(btn){
  for(let i=0;i<SENTENCE_ACTION_SPEC.length;i++){
   if(btn.matches(SENTENCE_ACTION_SPEC[i].match))return {index:i,...SENTENCE_ACTION_SPEC[i]};
  }
  return null;
 }

 function iconizeSentenceControl(el,iconKey,fallbackLabel,extraCls=''){
  const label=(el.dataset.studioLabel||el.getAttribute('aria-label')||el.textContent||el.title||fallbackLabel||'').trim();
  if(label){
   el.dataset.studioLabel=label;
   el.setAttribute('aria-label',label);
  }
  el.removeAttribute('title');
  el.classList.add('studio-sentence-icon');
  if(extraCls)el.classList.add(extraCls);
  if(iconKey==='layers'&&/待核对|review/i.test(label))el.classList.add('has-review-dot');
  if(!el.querySelector('svg[data-studio-svg]'))el.innerHTML=ICONS[iconKey];
 }

 let upgradingSentences=false;
 function upgradeSentenceCard(section,preparing=false){
  if(!section||(!preparing&&!section.isConnected))return;
  if(preparing&&window.CorporiumSentencePages?.isPrepared(section,'studio'))return;
  const commands=section.querySelector(':scope > .sentence-actions, :scope > .sentence-footer > .sentence-actions, :scope > .sentence-footer > .sentence-footer-controls > .sentence-actions, :scope > .sentence-reading-head > .sentence-actions');
  if(!commands||commands.querySelector('[data-inline-save]'))return;
  const entry=section.closest('.example-group-member,.entry,.lex-example');
  let menu=commands.querySelector(':scope > .sentence-menu');
  let menuItems=menu?.querySelector(':scope > .workbench-menu-items')||null;

  /* Collect all candidate buttons from .entry-head, commands, and existing menuItems */
  const candidates=[];
  const seen=new Set();
  let hasHeadButtons=false;
  const add=(btn,fromHead=false)=>{
   if(!btn||btn.tagName!=='BUTTON'||seen.has(btn))return;
   if(btn.closest('.sentence-audio,.collaborator-badge,.object-media-controls,.corpus-evidence-link,.studio-evidence-header')||btn.matches('[data-example-unlink],[data-morpheme-unlink]'))return;
   if(fromHead){hasHeadButtons=true;window.corporiumRememberHeadControl?.(section,btn);}
   seen.add(btn);
   candidates.push(btn);
  };
  if(entry){
   for(const head of entry.querySelectorAll('.entry-head')){
    if(head.closest('.example-group-member,.entry,.lex-example')!==entry)continue;
    for(const btn of head.querySelectorAll('button'))add(btn,true);
   }
  }
  for(const btn of commands.querySelectorAll(':scope > button'))add(btn);
  if(menuItems){
   for(const btn of menuItems.querySelectorAll('button'))add(btn);
  }
  if(!candidates.length&&!menu)return;

  const promoted=[];
  const overflow=[];
  for(const btn of candidates){
   const spec=classifySentenceAction(btn);
   if(spec)promoted.push({btn,spec});
   else overflow.push(btn);
  }
  promoted.sort((x,y)=>x.spec.index-y.spec.index);

  /* Fast idempotent exit: skip DOM writes completely if already normalized */
  const existingBtns=[...commands.querySelectorAll(':scope > button')].filter(b=>!b.closest('.sentence-audio,.collaborator-badge,.object-media-controls'));
  const menuSummary=menu?.querySelector(':scope > summary');
  const alreadyIcons=promoted.every(({btn})=>btn.classList.contains('studio-sentence-icon')&&btn.querySelector('svg[data-studio-svg]'))
   &&(!menuSummary||!overflow.length||(menuSummary.classList.contains('studio-sentence-icon')&&menuSummary.querySelector('svg[data-studio-svg]')));
  const samePromoted=existingBtns.length===promoted.length&&promoted.every(({btn},i)=>existingBtns[i]===btn);
  const sameOverflow=!overflow.length
   ?(!menu||menu.hidden)
   :(!!menu&&!menu.hidden&&menuItems&&menuItems.children.length===overflow.length&&overflow.every(b=>b.parentElement===menuItems)&&commands.lastElementChild===menu);
  if(!hasHeadButtons&&alreadyIcons&&samePromoted&&sameOverflow)return;

  /* Ensure overflow menu exists if there are secondary commands */
  if(overflow.length&&!menu){
   menu=document.createElement('details');
   menu.className='workbench-menu sentence-menu';
   menu.innerHTML='<summary></summary><div class="workbench-menu-items"></div>';
   menuItems=menu.lastElementChild;
  }

  /* Clear old separators before re-assembling in canonical order */
  for(const sep of commands.querySelectorAll(':scope > .studio-action-sep'))sep.remove();

  /* Append promoted icon buttons grouped: A (edit/gloss/layers) | B (reorder/transfer) | C (delete) + More */
  let lastGroup='';
  for(const {btn,spec} of promoted){
   if(lastGroup&&lastGroup!==spec.group){
    const sep=document.createElement('span');
    sep.className='studio-action-sep';
    sep.setAttribute('aria-hidden','true');
    commands.append(sep);
   }
   iconizeSentenceControl(btn,spec.icon,'',spec.cls);
   commands.append(btn);
   lastGroup=spec.group;
  }

  if(menu&&menuItems){
   for(const btn of overflow){
    if(btn.parentElement!==menuItems)menuItems.append(btn);
   }
   const summary=menu.querySelector(':scope > summary');
   if(summary){
    iconizeSentenceControl(summary,'more',ui('更多句子操作','More sentence commands'),'studio-icon-more');
   }
   menu.hidden=!menuItems.children.length;
   if(!menu.hidden){
    if(lastGroup&&lastGroup!=='c'){
     const sep=document.createElement('span');
     sep.className='studio-action-sep';
     sep.setAttribute('aria-hidden','true');
     commands.append(sep);
    }
    commands.append(menu);
   }
  }
 }

 let bodyObserver=null;
 function upgradeSentenceActions(scope=document,preparing=false){
  if(upgradingSentences)return;
  upgradingSentences=true;
  try{
   const sections=new Set();
   if(scope===document||scope===document.body){
    for(const s of document.querySelectorAll('.editable-example'))sections.add(s);
   }else if(scope&&scope.nodeType===1){
    if(scope.matches?.('.editable-example'))sections.add(scope);
    const parentSection=scope.closest?.('.editable-example');
    if(parentSection)sections.add(parentSection);
    const parentEntry=scope.closest?.('.example-group-member,.entry,.lex-example');
    if(parentEntry)for(const s of parentEntry.querySelectorAll('.editable-example'))sections.add(s);
    for(const s of scope.querySelectorAll?.('.editable-example')||[])sections.add(s);
   }
   for(const s of sections)upgradeSentenceCard(s,preparing);
  }finally{
   upgradingSentences=false;
  }
 }
 window.corporiumUpgradeSentenceCard=scope=>upgradeSentenceActions(scope);

 let pendingSentenceNodes=new Set(),sentenceQueueActive=false;
 function queueSentenceUpgrade(node){
  if(!node||node.nodeType!==1)return;
  pendingSentenceNodes.add(node.closest('.editable-example')||node);
  if(sentenceQueueActive)return;
  sentenceQueueActive=true;
  queueMicrotask(()=>{
   sentenceQueueActive=false;
   const batch=[...pendingSentenceNodes];
   pendingSentenceNodes.clear();
   for(const n of batch){if(!n.isConnected)continue;let parent=n.parentElement;while(parent&&!batch.includes(parent))parent=parent.parentElement;if(!parent)upgradeSentenceActions(n);}
  });
 }

 /* 7. Timeline Sidebar, Transport Bar, Volume Popover, Interval Rail & Floating Hover Tooltips */
 const TL_GRID_SPEC={
  'tl-set-in':{icon:'tlSetIn',shortcut:'I',cls:''},
  'tl-set-out':{icon:'tlSetOut',shortcut:'O',cls:''},
  'tl-split':{icon:'tlSplit',shortcut:'',cls:''},
  'tl-merge':{icon:'tlMerge',shortcut:'',cls:''},
  'tl-delete':{icon:'tlDelete',shortcut:'',cls:'studio-tl-danger'}
 };
 const TL_SIDE_SPEC=[
  ['tl-manage','tlManage',''],
  ['tl-new','tlImportMedia',''],
  ['tl-record','tlRecordMic','studio-tl-record-btn'],
  ['tl-replace','tlReplaceMedia',''],
  ['tl-commit','tlCommitCheck','studio-tl-commit-btn']
 ];
 function attachStudioTip(btn,shortcut=''){
  if(!btn)return;
  const label=(btn.getAttribute('title')||btn.getAttribute('aria-label')||btn.dataset.studioTip||'').trim();
  if(label&&btn.getAttribute('aria-label')!==label)btn.setAttribute('aria-label',label);
  const tip=shortcut&&label&&!label.includes('('+shortcut+')')?label+' ('+shortcut+')':label;
  if(tip&&btn.dataset.studioTip!==tip)btn.dataset.studioTip=tip;
  if(btn.hasAttribute('title'))btn.removeAttribute('title');
 }

 let tlVolPopover=null,tlVolBtn=null;
 function closeTimelineVolumePopover(restoreFocus=false){
  if(!tlVolPopover||tlVolPopover.hidden)return;
  tlVolPopover.hidden=true;
  tlVolBtn?.setAttribute('aria-expanded','false');
  if(restoreFocus)tlVolBtn?.focus({preventScroll:true});
 }
 function positionTimelineVolumePopover(){
  if(!tlVolPopover||tlVolPopover.hidden||!tlVolBtn?.isConnected||!tlVolBtn.getClientRects().length){
   closeTimelineVolumePopover();
   return;
  }
  const r=tlVolBtn.getBoundingClientRect(),p=tlVolPopover.getBoundingClientRect(),gap=6;
  const left=Math.max(8,Math.min(r.left+(r.width-p.width)/2,innerWidth-p.width-8));
  const bottomLimit=innerHeight-(byId('app-status')?.offsetHeight||0)-8;
  const top=r.bottom+gap+p.height<=bottomLimit?r.bottom+gap:Math.max(8,r.top-p.height-gap);
  tlVolPopover.style.left=Math.round(left)+'px';
  tlVolPopover.style.top=Math.round(top)+'px';
 }
 function setupTimelineVolumePopover(){
  const volumeRoot=document.querySelector('#timeline-workspace .tl-toolbar .tl-tool-group.playback-volume');
  if(!volumeRoot||volumeRoot.dataset.studioPopover)return;
  const controls=[...volumeRoot.children];
  if(controls.length<3)return;
  volumeRoot.dataset.studioPopover='true';
  volumeRoot.classList.add('studio-tl-volume-group');

  tlVolPopover=document.createElement('div');
  tlVolPopover.id='studio-tl-volume-popover';
  tlVolPopover.className='studio-volume-popover playback-volume';
  tlVolPopover.setAttribute('role','dialog');
  tlVolPopover.setAttribute('aria-label',ui('时间轴音量','Timeline volume'));
  tlVolPopover.hidden=true;
  for(const node of controls)tlVolPopover.append(node);
  document.body.append(tlVolPopover);

  tlVolBtn=document.createElement('button');
  tlVolBtn.type='button';
  tlVolBtn.id='studio-tl-volume-btn';
  tlVolBtn.className='studio-tl-tip studio-tl-volume-trigger';
  tlVolBtn.setAttribute('aria-haspopup','dialog');
  tlVolBtn.setAttribute('aria-expanded','false');
  tlVolBtn.setAttribute('aria-controls',tlVolPopover.id);
  tlVolBtn.innerHTML='<span class="studio-volume-icon" aria-hidden="true"></span><span class="studio-volume-pct"></span>';
  volumeRoot.append(tlVolBtn);

  const muteBtn=tlVolPopover.querySelector('button');
  const outEl=tlVolPopover.querySelector('.playback-volume-value');
  const sliderEl=tlVolPopover.querySelector('input[type=range]');
  const syncTlVol=()=>{
   if(!tlVolBtn)return;
   const pct=(outEl?.textContent||'100%').trim();
   const silent=muteBtn?.getAttribute('aria-pressed')==='true'||pct==='0%';
   const iconHost=tlVolBtn.querySelector('.studio-volume-icon');
   const pctHost=tlVolBtn.querySelector('.studio-volume-pct');
   if(iconHost&&muteBtn&&iconHost.innerHTML!==muteBtn.innerHTML)iconHost.innerHTML=muteBtn.innerHTML;
   if(pctHost&&pctHost.textContent!==pct)pctHost.textContent=pct;
   tlVolBtn.classList.toggle('is-muted',silent);
   const ctxLabel=(volumeRoot.getAttribute('aria-label')||ui('时间轴音量','Timeline volume')).trim();
   tlVolPopover.setAttribute('aria-label',ctxLabel);
   tlVolBtn.setAttribute('aria-label',ctxLabel+' · '+pct);
   tlVolBtn.dataset.studioTip=ctxLabel+' · '+pct;
   if(volumeRoot.hasAttribute('title'))volumeRoot.removeAttribute('title');
  };
  syncTlVol();
  new MutationObserver(syncTlVol).observe(tlVolPopover,{childList:true,characterData:true,subtree:true,attributes:true,attributeFilter:['aria-pressed']});
  new MutationObserver(syncTlVol).observe(volumeRoot,{attributes:true,attributeFilter:['aria-label','title']});

  tlVolBtn.onclick=e=>{
   e.stopPropagation();
   if(!tlVolPopover.hidden){closeTimelineVolumePopover();return;}
   tlVolPopover.hidden=false;
   tlVolBtn.setAttribute('aria-expanded','true');
   positionTimelineVolumePopover();
   if(e.detail===0)sliderEl?.focus({preventScroll:true});
  };
  document.addEventListener('pointerdown',e=>{
   if(!tlVolPopover.hidden&&!tlVolPopover.contains(e.target)&&!tlVolBtn.contains(e.target))closeTimelineVolumePopover();
  },true);
  document.addEventListener('keydown',e=>{
   if(e.key==='Escape'&&!tlVolPopover.hidden){e.preventDefault();e.stopPropagation();closeTimelineVolumePopover(true);}
  },true);
  window.addEventListener('resize',positionTimelineVolumePopover);
  window.addEventListener('scroll',positionTimelineVolumePopover,true);
 }

 let timelineChromeReady=false;
 function setupTimelineStudioChrome(){
  setupTimelineVolumePopover();
  const snapInput=byId('tl-snap');
  const snapLabel=snapInput?.closest('label');
  if(snapInput&&snapLabel&&!snapLabel.dataset.studioSnap){
   snapLabel.dataset.studioSnap='true';
   snapLabel.classList.add('studio-snap-toggle','studio-tl-tip');
   const tipText=(snapLabel.getAttribute('title')||ui('区间边界吸附；按住 Alt 临时关闭','Snap to interval edges; hold Alt to bypass')).trim();
   snapLabel.dataset.studioTip=tipText;
   if(snapLabel.hasAttribute('title'))snapLabel.removeAttribute('title');
   const iconHost=document.createElement('span');
   iconHost.className='studio-snap-icon';
   iconHost.setAttribute('aria-hidden','true');
   iconHost.innerHTML=ICONS.tlSnapMagnet;
   snapInput.after(iconHost);
   const syncSnap=()=>snapLabel.classList.toggle('is-active',Boolean(snapInput.checked));
   syncSnap();
   snapInput.addEventListener('change',syncSnap);
  }
  const newSentBtn=byId('tl-new-sentence');
  if(newSentBtn&&!newSentBtn.dataset.studioCreateBtn){
   const rawText=(newSentBtn.textContent||ui('新建待对齐句子','New unaligned sentence')).trim();
   const cleanText=rawText.replace(/^[+＋]\s*/,'').trim()||ui('新建待对齐句子','New unaligned sentence');
   newSentBtn.dataset.studioCreateBtn='true';
   newSentBtn.classList.add('studio-tl-create-btn');
   newSentBtn.innerHTML=ICONS.plus+'<span></span>';
   newSentBtn.querySelector('span').textContent=cleanText;
  }
  for(const [id,key,fallbackZh,fallbackEn] of [
   ['tl-prev','chevLeft','上一页','Previous page'],
   ['tl-next','chevRight','下一页','Next page'],
   ['tl-zoom-out','tlZoomOut','横向缩小（Ctrl＋滚轮）','Zoom out (Ctrl+wheel)'],
   ['tl-zoom-in','tlZoomIn','横向放大（Ctrl＋滚轮）','Zoom in (Ctrl+wheel)'],
   ['tl-wave-settings','tlGear','波形与缓存','Waveform & cache']
  ]){
   const btn=byId(id);
   if(!btn)continue;
   if(btn.dataset.studioTlIcon!==key||!btn.querySelector('svg[data-studio-svg]')){
    const rawLabel=(btn.getAttribute('aria-label')||btn.getAttribute('title')||btn.textContent||ui(fallbackZh,fallbackEn)).trim();
    btn.dataset.studioTlIcon=key;
    btn.innerHTML=ICONS[key];
    if(rawLabel){
     btn.setAttribute('aria-label',rawLabel);
     btn.dataset.studioTip=rawLabel;
    }
   }
   btn.classList.add('studio-tl-tip','studio-tl-ghost-btn');
   attachStudioTip(btn);
  }
  if(!timelineChromeReady){
   const sideTools=byId('tl-side-tools');
   if(sideTools){
    timelineChromeReady=true;
    new MutationObserver(()=>upgradeTimelineControls(sideTools)).observe(sideTools,{subtree:true,childList:true,attributes:true,attributeFilter:['title','aria-label','disabled']});
   }
  }
 }

 let upgradingTimeline=false;
 function upgradeTimelineControls(scope=document){
  if(upgradingTimeline)return;
  upgradingTimeline=true;
  try{
  setupTimelineStudioChrome();
  const rootEl=scope===document||scope===document.body?document:scope;
  const grids=[];
  if(rootEl.matches?.('.tl-icon-grid'))grids.push(rootEl);
  else if(rootEl.closest?.('.tl-icon-grid'))grids.push(rootEl.closest('.tl-icon-grid'));
  for(const g of rootEl.querySelectorAll?.('.tl-icon-grid')||[])if(!grids.includes(g))grids.push(g);
  for(const grid of grids){
   for(const btn of grid.querySelectorAll('button')){
    const action=btn.dataset.tlAction||'';
    const spec=TL_GRID_SPEC[btn.id]
     ||(action==='context'?{icon:'tlContext',shortcut:'',cls:''}:null)
     ||(action==='parent'?{icon:'tlParent',shortcut:'',cls:''}:null);
    if(!spec)continue;
    if(btn.dataset.studioTlIcon!==spec.icon||!btn.querySelector('svg[data-studio-svg]')){
     btn.dataset.studioTlIcon=spec.icon;
     btn.innerHTML=ICONS[spec.icon];
    }
    btn.classList.add('studio-tl-icon');
    if(spec.cls)btn.classList.add(spec.cls);
    attachStudioTip(btn,spec.shortcut);
   }
  }
  for(const [id,key,extraCls] of TL_SIDE_SPEC){
   const btn=byId(id);
   if(!btn)continue;
   if(btn.dataset.studioTlIcon!==key||!btn.querySelector('svg[data-studio-svg]')){
    btn.dataset.studioTlIcon=key;
    btn.innerHTML=ICONS[key];
   }
   btn.classList.add('studio-tl-side-btn','studio-tl-tip');
   if(extraCls)btn.classList.add(extraCls);
   attachStudioTip(btn);
  }
  for(const [id,key] of [['tl-window-back','tlBack'],['tl-window-next','tlForward']]){
   const btn=byId(id);
   if(btn&&(btn.dataset.studioTlIcon!==key||!btn.querySelector('svg[data-studio-svg]'))){
    btn.dataset.studioTlIcon=key;
    btn.innerHTML=ICONS[key];
   }
  }
  for(const btn of document.querySelectorAll('#timeline-workspace .tl-toolbar button.tl-transport-icon')){
   if(!btn.classList.contains('studio-tl-tip'))btn.classList.add('studio-tl-tip');
   attachStudioTip(btn);
  }
  for(const titleEl of document.querySelectorAll('#tl-tracks .tl-track-title')){
   if(!titleEl.hasAttribute('tabindex'))titleEl.tabIndex=0;
  }
  }finally{
   upgradingTimeline=false;
  }
 }

 /* 8. Lexicon Sidebar Controls, Quiet Checkboxes, Morpheme Header Consolidation & Evidence Link Chips */
 function setupDictionarySidebarStudio(){
  const sticky=document.querySelector('.dictionary-list-sticky');
  const controls=sticky?.querySelector('.dictionary-list-controls');
  if(!sticky||!controls||controls.dataset.studioDictReady)return;
  controls.dataset.studioDictReady='true';

  const pageSizeLabel=controls.querySelector(':scope > label');
  const sortBtn=byId('dictionary-sort-open');
  const batchBtn=byId('dictionary-batch-open');
  const pagePick=document.querySelector('#dictionary-page-bar > .dictionary-page-pick');
  const selectAllInput=byId('dictionary-select-page');
  const dictList=byId('dictionary-list');
  const semCount=byId('semantic-selection-count');
  const lexTab=byId('lexemes-tab');
  const morphTab=byId('morphemes-tab');

  if(pageSizeLabel)pageSizeLabel.classList.add('studio-page-size-label');

  let iconTools=controls.querySelector('.studio-dict-icon-tools');
  if(!iconTools){
   iconTools=document.createElement('span');
   iconTools.className='studio-dict-icon-tools';
   controls.append(iconTools);
  }
  if(sortBtn&&sortBtn.parentElement!==iconTools)iconTools.append(sortBtn);
  if(batchBtn&&batchBtn.parentElement!==iconTools)iconTools.append(batchBtn);

  if(pagePick){
   if(!pagePick.querySelector('.studio-select-page-label')){
    const cap=document.createElement('span');
    cap.className='studio-select-page-label';
    cap.textContent=ui('全选','All');
    pagePick.append(cap);
   }
   controls.append(pagePick);
  }

  const clearBtn=byId('dictionary-clear');
  if(clearBtn&&clearBtn.textContent.trim()==='清空条件'){
   clearBtn.textContent=ui('重置','Reset');
  }else if(clearBtn&&clearBtn.textContent.trim()==='Clear filters'){
   clearBtn.textContent=ui('重置','Reset');
  }

  const syncDictIcons=()=>{
   for(const [btn,key] of [[sortBtn,'sortArrows'],[batchBtn,'batchCheck']]){
    if(!btn)continue;
    if(btn.dataset.studioDictIcon!==key||!btn.querySelector('svg[data-studio-svg]')){
     btn.dataset.studioDictIcon=key;
     btn.innerHTML=ICONS[key];
    }
    btn.classList.add('studio-dict-icon-btn','studio-tl-tip');
    const tip=(btn.getAttribute('aria-label')||btn.getAttribute('title')||'').trim();
    if(tip){
     if(btn.getAttribute('aria-label')!==tip)btn.setAttribute('aria-label',tip);
     btn.dataset.studioTip=tip;
    }
    if(btn.hasAttribute('title'))btn.removeAttribute('title');
   }
  };

  const syncDictSelection=()=>{
   const isMorphemes=morphTab?.getAttribute('aria-selected')==='true';
   if(pagePick)pagePick.hidden=isMorphemes;
   const countMatch=(semCount?.textContent||'').match(/\d+/);
   const n=countMatch?Number(countMatch[0]):0;
   const hasSel=n>0||Boolean(selectAllInput?.checked||selectAllInput?.indeterminate);
   if(dictList)dictList.classList.toggle('studio-dict-has-selection',hasSel);
   const cap=pagePick?.querySelector('.studio-select-page-label');
   if(cap){
    const next=n>0?ui('已选 '+n,n+' selected'):ui('全选','All');
    if(cap.textContent!==next)cap.textContent=next;
   }
   pagePick?.classList.toggle('has-selection',hasSel);
   syncDictIcons();
  };

  if(semCount)new MutationObserver(syncDictSelection).observe(semCount,{childList:true,characterData:true,subtree:true});
  if(selectAllInput)new MutationObserver(syncDictSelection).observe(selectAllInput,{attributes:true,attributeFilter:['aria-checked','disabled']});
  if(morphTab)new MutationObserver(syncDictSelection).observe(morphTab,{attributes:true,attributeFilter:['aria-selected']});
  if(lexTab)new MutationObserver(syncDictSelection).observe(lexTab,{attributes:true,attributeFilter:['aria-selected']});
  if(sortBtn)new MutationObserver(syncDictIcons).observe(sortBtn,{attributes:true,attributeFilter:['title','aria-label']});
  selectAllInput?.addEventListener('change',()=>queueMicrotask(syncDictSelection));
  dictList?.addEventListener('change',e=>{if(e.target?.matches?.('[data-semantic-pick]'))queueMicrotask(syncDictSelection);});
  syncDictSelection();
 }

 let upgradingMorphemeDetail=false;
 function upgradeMorphemeDetail(){
  const detail=byId('morpheme-detail');
  if(!detail||upgradingMorphemeDetail)return;
  const head=detail.querySelector(':scope > .morpheme-detail-head');
  if(!head)return;
  upgradingMorphemeDetail=true;
  try{
   let topRow=head.querySelector(':scope > .studio-morpheme-head-top');
   let identityBox=head.querySelector('.studio-morpheme-identity');
   const h2=head.querySelector('h2');
   const actions=head.querySelector('.morpheme-actions');
   if(!topRow){
    topRow=document.createElement('div');
    topRow.className='studio-morpheme-head-top';
    identityBox=document.createElement('div');
    identityBox.className='studio-morpheme-identity';
    if(h2)identityBox.append(h2);
    topRow.append(identityBox);
    if(actions)topRow.append(actions);
    head.prepend(topRow);
   }
   const meta=detail.querySelector(':scope > .morpheme-meta');
   if(meta&&identityBox&&meta.parentElement!==identityBox){
    identityBox.append(meta);
   }
   const ipa=detail.querySelector(':scope > p.ipa');
   if(ipa&&ipa.parentElement!==head){
    head.append(ipa);
   }
   if(actions){
    const editBtn=actions.querySelector('#morpheme-edit');
    if(editBtn&&!editBtn.classList.contains('primary'))editBtn.classList.add('primary');
    let menu=actions.querySelector(':scope > .reading-more');
    if(!menu){
     menu=document.createElement('details');
     menu.className='workbench-menu reading-more';
     const moreLabel=ui('更多语素操作','More morpheme commands');
     menu.innerHTML='<summary aria-label="'+moreLabel+'" title="'+moreLabel+'">⋯</summary><div class="workbench-menu-items"></div>';
     menu.lastElementChild.addEventListener('click',e=>{if(e.target.closest('button'))menu.open=false;});
     actions.append(menu);
    }
    const items=menu.lastElementChild;
    for(const media of items.querySelectorAll('.object-media-controls'))menu.before(media);
    for(const btn of [...actions.querySelectorAll(':scope > button:not(#morpheme-edit)')]){
     if(btn.id==='morpheme-delete')btn.classList.add('danger');
     items.append(btn);
    }
    const del=byId('morpheme-delete');
    if(del&&del.parentElement===items){
     del.classList.add('danger');
     if(items.lastElementChild!==del)items.append(del);
    }
    menu.hidden=!items.children.length;
   }
  }finally{
   upgradingMorphemeDetail=false;
  }
 }

 let upgradingLexExamples=false;
 function upgradeLexExampleCard(article){
  if(!article||!article.matches?.('article.lex-example'))return;
  const links=[...article.querySelectorAll(':scope > .corpus-evidence-link, :scope > .studio-evidence-header .corpus-evidence-link')];
  if(!links.length)return;
  let header=article.querySelector(':scope > .studio-evidence-header');
  let chips=header?.querySelector(':scope > .studio-evidence-chips');
  if(!header){
   header=document.createElement('header');
   header.className='studio-evidence-header';
   chips=document.createElement('div');
   chips.className='studio-evidence-chips';
   header.append(chips);
   article.prepend(header);
  }
  const sourceP=[...article.children].find(el=>el.tagName==='P'&&!el.classList.contains('preserve-lines')&&!el.classList.contains('studio-evidence-source-title'));
  if(sourceP){
   sourceP.classList.add('studio-evidence-source-title');
   header.prepend(sourceP);
  }
  for(const link of links){
   link.classList.remove('entry-head');
   if(link.parentElement!==chips)chips.append(link);
   const hasExtra=Boolean(link.querySelector('.lex-example-classification, .dictionary-link-note'));
   link.classList.toggle('studio-chip-compact',!hasExtra);
   link.classList.toggle('studio-chip-detailed',hasExtra);
   const unlink=link.querySelector('button[data-example-unlink], button[data-morpheme-unlink]');
   if(unlink&&!unlink.dataset.studioChipUnlink){
    const label=(unlink.getAttribute('aria-label')||unlink.textContent||ui('解除关联','Unlink')).trim();
    unlink.dataset.studioChipUnlink='1';
    unlink.classList.add('studio-chip-unlink','studio-tl-tip');
    unlink.innerHTML=ICONS.chipClose;
    unlink.setAttribute('aria-label',label);
    unlink.dataset.studioTip=label;
    if(unlink.hasAttribute('title'))unlink.removeAttribute('title');
   }
  }
  if(article.isConnected&&article.querySelector('.editable-example'))queueSentenceUpgrade(article);
 }
 function upgradeLexExamples(scope=document){
  if(upgradingLexExamples)return;
  upgradingLexExamples=true;
  try{
   const rootEl=scope===document||scope===document.body?document:scope;
   if(rootEl.matches?.('article.lex-example'))upgradeLexExampleCard(rootEl);
   const parent=rootEl.closest?.('article.lex-example');
   if(parent)upgradeLexExampleCard(parent);
   for(const art of rootEl.querySelectorAll?.(':is(#dictionary-detail,#morpheme-detail) article.lex-example')||[]){
    upgradeLexExampleCard(art);
   }
  }finally{
   upgradingLexExamples=false;
  }
 }

 const morphemeDetailEl=byId('morpheme-detail');
 if(morphemeDetailEl){
  let morphemeQueue=false;
  new MutationObserver(()=>{
   if(morphemeQueue||upgradingMorphemeDetail)return;
   morphemeQueue=true;
   queueMicrotask(()=>{
    morphemeQueue=false;
    upgradeMorphemeDetail();
    upgradeLexExamples(morphemeDetailEl);
   });
  }).observe(morphemeDetailEl,{childList:true,subtree:true});
 }
 const dictionaryDetailEl=byId('dictionary-detail');
 if(dictionaryDetailEl){
  let dictExQueue=false;
  new MutationObserver(()=>{
   if(dictExQueue||upgradingLexExamples)return;
   dictExQueue=true;
   queueMicrotask(()=>{
    dictExQueue=false;
    upgradeLexExamples(dictionaryDetailEl);
   });
  }).observe(dictionaryDetailEl,{childList:true,subtree:true});
 }

 /* 9. Analysis Workspace (Counts & Query): Help Popovers, Left Records Sidebar, Single-Card Collapsible Config & KPI Bar */
 let helpPopover=null,helpAnchor=null;
 function closeStudioHelpPopover(restoreFocus=false){
  if(!helpPopover||helpPopover.hidden)return;
  helpPopover.hidden=true;
  helpAnchor?.setAttribute('aria-expanded','false');
  const prev=helpAnchor;
  helpAnchor=null;
  if(restoreFocus)prev?.focus({preventScroll:true});
 }
 function positionStudioHelpPopover(){
  if(!helpPopover||helpPopover.hidden||!helpAnchor?.isConnected||!helpAnchor.getClientRects().length){
   closeStudioHelpPopover();
   return;
  }
  const r=helpAnchor.getBoundingClientRect(),p=helpPopover.getBoundingClientRect(),gap=6;
  const left=Math.max(8,Math.min(r.left,innerWidth-p.width-8));
  const bottomLimit=innerHeight-(byId('app-status')?.offsetHeight||0)-8;
  const top=r.bottom+gap+p.height<=bottomLimit?r.bottom+gap:Math.max(8,r.top-p.height-gap);
  helpPopover.style.left=Math.round(left)+'px';
  helpPopover.style.top=Math.round(top)+'px';
 }
 function ensureHelpPopover(){
  if(helpPopover)return helpPopover;
  helpPopover=document.createElement('div');
  helpPopover.id='studio-help-popover';
  helpPopover.className='studio-help-popover';
  helpPopover.setAttribute('role','dialog');
  helpPopover.hidden=true;
  document.body.append(helpPopover);
  document.addEventListener('pointerdown',e=>{
   if(helpPopover&&!helpPopover.hidden&&!helpPopover.contains(e.target)&&!helpAnchor?.contains(e.target))closeStudioHelpPopover();
  },true);
  document.addEventListener('keydown',e=>{
   if(e.key==='Escape'&&helpPopover&&!helpPopover.hidden){e.preventDefault();e.stopPropagation();closeStudioHelpPopover(true);}
  },true);
  window.addEventListener('resize',positionStudioHelpPopover);
  window.addEventListener('scroll',positionStudioHelpPopover,true);
  return helpPopover;
 }
 function makeHelpButton(id,tipLabel,getTitle,getLines){
  const btn=document.createElement('button');
  btn.type='button';
  if(id)btn.id=id;
  btn.className='studio-help-btn studio-tl-tip';
  btn.innerHTML=ICONS.helpCircle;
  btn.setAttribute('aria-label',tipLabel);
  btn.dataset.studioTip=tipLabel;
  btn.setAttribute('aria-haspopup','dialog');
  btn.setAttribute('aria-expanded','false');
  btn.setAttribute('aria-controls','studio-help-popover');
  btn.onclick=e=>{
   e.stopPropagation();
   const pop=ensureHelpPopover();
   if(!pop.hidden&&helpAnchor===btn){closeStudioHelpPopover();return;}
   if(helpAnchor&&helpAnchor!==btn)helpAnchor.setAttribute('aria-expanded','false');
   const title=(typeof getTitle==='function'?getTitle():getTitle)||tipLabel;
   const lines=(typeof getLines==='function'?getLines():getLines).map(s=>String(s||'').trim()).filter(Boolean);
   pop.replaceChildren();
   const h=document.createElement('h4');
   h.className='studio-help-popover-title';
   h.textContent=title;
   pop.append(h);
   for(const line of lines){
    const p=document.createElement('p');
    p.className='studio-help-popover-line';
    p.textContent=line;
    pop.append(p);
   }
   pop.setAttribute('aria-label',title);
   helpAnchor=btn;
   btn.setAttribute('aria-expanded','true');
   pop.hidden=false;
   positionStudioHelpPopover();
  };
  return btn;
 }

 let upgradingAnalysisRecords=false;
 function upgradeAnalysisRecordItems(){
  const recordsEl=byId('analysis-records');
  if(!recordsEl||upgradingAnalysisRecords)return;
  upgradingAnalysisRecords=true;
  try{
   for(const rec of recordsEl.querySelectorAll('.analysis-record')){
    const mainBtn=rec.querySelector(':scope > button:first-child');
    if(mainBtn)mainBtn.classList.add('studio-record-main');
    const actionBtns=[...rec.querySelectorAll('[data-rename],[data-edit-group],[data-delete-recent],[data-delete-saved],[data-delete-group]')];
    if(actionBtns.length){
     let tray=rec.querySelector(':scope > .studio-record-actions');
     if(!tray){
      tray=document.createElement('span');
      tray.className='studio-record-actions';
      rec.append(tray);
     }
     for(const b of actionBtns){
      const isDel=b.matches('[data-delete-recent],[data-delete-saved],[data-delete-group]');
      const key=isDel?'trash':'edit';
      if(b.dataset.studioRecIcon!==key||!b.querySelector('svg[data-studio-svg]')){
       const rawLabel=(b.getAttribute('aria-label')||b.textContent||b.title||(isDel?ui('删除','Delete'):ui('编辑','Edit'))).trim();
       b.dataset.studioRecIcon=key;
       b.innerHTML=ICONS[key];
       b.setAttribute('aria-label',rawLabel);
       b.dataset.studioTip=rawLabel;
      }
      b.classList.remove('text-button');
      b.classList.add('studio-record-action-btn','studio-tl-tip');
      if(isDel)b.classList.add('studio-record-danger');
      if(b.hasAttribute('title'))b.removeAttribute('title');
      if(b.parentElement!==tray)tray.append(b);
     }
     for(const d of rec.querySelectorAll(':scope > div:empty'))d.remove();
    }
    if(!rec.dataset.studioCardBound){
     rec.dataset.studioCardBound='true';
     rec.addEventListener('click',e=>{
      if(e.target.closest('button'))return;
      rec.querySelector(':scope > button.studio-record-main')?.click();
     });
    }
   }
  }finally{
   upgradingAnalysisRecords=false;
  }
 }

 function setupAnalysisSidebarStudio(){
  const recordsEl=byId('analysis-records');
  if(!recordsEl||recordsEl.dataset.studioRecordsReady)return;
  recordsEl.dataset.studioRecordsReady='true';
  const heading=recordsEl.querySelector(':scope > .analysis-record-heading');
  const refreshBtn=byId('analysis-refresh-records');
  const helpP=recordsEl.querySelector(':scope > p.analysis-help');
  const newGroupBtn=byId('analysis-new-group');
  if(helpP)helpP.classList.add('studio-help-source');
  if(heading){
   let toolsWrap=heading.querySelector('.studio-analysis-head-tools');
   if(!toolsWrap){
    toolsWrap=document.createElement('span');
    toolsWrap.className='studio-analysis-head-tools';
    heading.append(toolsWrap);
   }
   const helpBtn=makeHelpButton(
    'studio-analysis-records-help',
    ui('记录保留说明','Record retention rules'),
    ()=>ui('分析记录说明','About analysis records'),
    ()=>[helpP?.textContent||ui('整个项目最多保留最近 30 次有效执行。过期记录及其结果自动清理；手动收藏、固定快照和研究分组独立保留。','Up to 30 recent runs are kept per project; starred queries, snapshots and study groups are kept independently.')]
   );
   toolsWrap.append(helpBtn);
   if(refreshBtn){
    const rawLabel=(refreshBtn.getAttribute('aria-label')||refreshBtn.textContent||ui('刷新记录','Refresh records')).trim();
    refreshBtn.innerHTML=ICONS.tlReplaceMedia;
    refreshBtn.classList.add('studio-analysis-icon-btn','studio-tl-tip');
    refreshBtn.setAttribute('aria-label',rawLabel);
    refreshBtn.dataset.studioTip=rawLabel;
    if(refreshBtn.hasAttribute('title'))refreshBtn.removeAttribute('title');
    toolsWrap.append(refreshBtn);
   }
  }
  const scrollWrap=document.createElement('div');
  scrollWrap.className='studio-analysis-records-scroll';
  for(const det of [...recordsEl.querySelectorAll(':scope > details')])scrollWrap.append(det);
  recordsEl.append(scrollWrap);

  if(newGroupBtn){
   const bottomBar=document.createElement('div');
   bottomBar.className='studio-analysis-bottom-bar';
   const raw=(newGroupBtn.textContent||ui('新建研究分组','New study group')).trim();
   const clean=raw.replace(/^[+＋]\s*/,'').trim()||ui('新建研究分组','New study group');
   newGroupBtn.classList.add('studio-analysis-create-btn');
   newGroupBtn.innerHTML=ICONS.plus+'<span></span>';
   newGroupBtn.querySelector('span').textContent=clean;
   bottomBar.append(newGroupBtn);
   recordsEl.append(bottomBar);
  }
  recordsEl.addEventListener('click',e=>{
   const btn=e.target.closest('.analysis-record > button.studio-record-main');
   if(!btn)return;
   for(const r of recordsEl.querySelectorAll('.analysis-record.is-active'))r.classList.remove('is-active');
   btn.closest('.analysis-record')?.classList.add('is-active');
  });
  for(const listId of ['analysis-recent-list','analysis-saved-list','analysis-group-list']){
   const listEl=byId(listId);
   if(listEl)new MutationObserver(upgradeAnalysisRecordItems).observe(listEl,{childList:true,subtree:true});
  }
  upgradeAnalysisRecordItems();
 }

 let countsObserver=null,syncingCountsForm=false;
 function syncCountsFormStudio(){
  const form=byId('analysis-counts-form');
  if(!form||syncingCountsForm)return;
  syncingCountsForm=true;
  try{
   const scopeRow=form.querySelector(':scope > .studio-counts-scope-row');
   const modeLabel=byId('analysis-counts-mode')?.closest('label');
   const caseLabel=byId('analysis-counts-case')?.closest('label');
   const mpwLabel=byId('analysis-mpw-clitics')?.closest('label');
   if(scopeRow){
    if(modeLabel&&modeLabel.parentElement!==scopeRow){modeLabel.classList.add('studio-counts-mode-field');scopeRow.append(modeLabel);}
    if(caseLabel&&caseLabel.parentElement!==scopeRow){caseLabel.classList.add('studio-counts-check-field');scopeRow.append(caseLabel);}
    if(mpwLabel&&mpwLabel.parentElement!==scopeRow){mpwLabel.classList.add('studio-counts-check-field');scopeRow.append(mpwLabel);}
   }
   for(const p of form.querySelectorAll(':scope > p.analysis-help, :scope > small.analysis-help')){
    if(!p.classList.contains('studio-help-source'))p.classList.add('studio-help-source');
   }
   const vocabStatus=byId('vocabulary-condition-status');
   if(vocabStatus){
    const txt=(vocabStatus.textContent||'').trim();
    const isStaticHelp=/条件只筛选条目|Conditions filter|only filter entry|只筛选条目自身资料/i.test(txt);
    if(vocabStatus.classList.contains('studio-help-source')!==isStaticHelp)vocabStatus.classList.toggle('studio-help-source',isStaticHelp);
   }
   const vocabCfg=byId('vocabulary-configuration');
   const footer=form.querySelector(':scope > .studio-counts-footer');
   if(vocabCfg&&footer&&vocabCfg.nextElementSibling!==footer)footer.before(vocabCfg);

   const summaryEl=form.querySelector('.studio-counts-summary-text');
   if(summaryEl){
    const modeSel=byId('analysis-counts-mode');
    const targetSel=byId('vocabulary-target');
    const groupSel=byId('vocabulary-group');
    const parts=[];
    if(modeSel?.selectedOptions?.[0])parts.push(modeSel.selectedOptions[0].textContent.trim());
    if(targetSel?.selectedOptions?.[0])parts.push(targetSel.selectedOptions[0].textContent.trim());
    if(groupSel?.selectedOptions?.[0])parts.push(groupSel.selectedOptions[0].textContent.trim());
    if(byId('analysis-counts-case')?.checked)parts.push(ui('区分大小写','Case-sensitive'));
    if(byId('analysis-mpw-clitics')?.checked)parts.push(ui('附着单独计词','Clitics as words'));
    const qVal=(byId('vocabulary-query')?.value||'').trim();
    if(qVal)parts.push(ui('含“'+qVal+'”','contains "'+qVal+'"'));
    const nextSummary=parts.join(' · ')||ui('词次、词形与语素统计','Token, type & morpheme statistics');
    if(summaryEl.textContent!==nextSummary)summaryEl.textContent=nextSummary;
   }
   const quickRun=form.querySelector('.studio-counts-quick-run');
   const realRun=byId('analysis-counts-run');
   if(quickRun&&realRun){
    if(quickRun.disabled!==realRun.disabled)quickRun.disabled=realRun.disabled;
    if(quickRun.textContent!==realRun.textContent)quickRun.textContent=realRun.textContent;
   }
  }finally{
   countsObserver?.takeRecords();
   syncingCountsForm=false;
  }
 }

 function setupAnalysisCountsStudio(){
  const form=byId('analysis-counts-form');
  if(!form||form.dataset.studioCountsReady)return;
  form.dataset.studioCountsReady='true';
  const runBtn=byId('analysis-counts-run');
  const selBox=byId('analysis-counts-selection');

  const barEl=document.createElement('div');
  barEl.className='studio-conditions-bar';
  barEl.innerHTML='<span class="studio-conditions-summary-text studio-counts-summary-text"></span><div class="studio-conditions-bar-actions"><button type="button" class="studio-conditions-toggle studio-counts-expand-btn"><span>'+ui('展开条件','Show criteria')+'</span>'+ICONS.chevron+'</button><button type="button" class="primary studio-counts-quick-run">'+ui('运行统计','Run statistics')+'</button></div>';

  const scopeRow=document.createElement('div');
  scopeRow.className='studio-counts-scope-row';

  const footer=document.createElement('div');
  footer.className='studio-counts-footer';
  const helpBtn=makeHelpButton(
   'studio-counts-help-btn',
   ui('统计与 MPW 计算口径','Counting & MPW calculation rules'),
   ()=>ui('统计与 MPW 计算口径','Counting & MPW calculation rules'),
   ()=>{
    const out=[];
    for(const el of form.querySelectorAll(':scope > p.analysis-help, :scope > small.analysis-help, #vocabulary-condition-status')){
     const t=(el.textContent||'').trim();
     if(t&&!out.includes(t))out.push(t);
    }
    return out;
   }
  );
  const collapseBtn=document.createElement('button');
  collapseBtn.type='button';
  collapseBtn.id='studio-counts-collapse-btn';
  collapseBtn.className='studio-conditions-toggle';
  collapseBtn.innerHTML='<span>'+ui('收起条件','Hide criteria')+'</span>'+ICONS.chevron;
  const setCollapsed=v=>{
   form.classList.toggle('studio-conditions-collapsed',v);
   collapseBtn.setAttribute('aria-expanded',String(!v));
   barEl.querySelector('.studio-counts-expand-btn')?.setAttribute('aria-expanded',String(!v));
   syncCountsFormStudio();
  };
  collapseBtn.onclick=()=>setCollapsed(true);
  barEl.querySelector('.studio-counts-expand-btn').onclick=()=>setCollapsed(false);
  barEl.querySelector('.studio-counts-quick-run').onclick=()=>runBtn?.click();

  footer.append(helpBtn,collapseBtn);
  if(runBtn)footer.append(runBtn);

  form.prepend(barEl,scopeRow);
  if(selBox)scopeRow.after(selBox);
  form.append(footer);

  form.addEventListener('change',syncCountsFormStudio);
  form.addEventListener('input',syncCountsFormStudio);
  let countsSyncQueued=false;
  countsObserver=new MutationObserver(()=>{
   if(countsSyncQueued||syncingCountsForm)return;
   countsSyncQueued=true;
   queueMicrotask(()=>{countsSyncQueued=false;syncCountsFormStudio();});
  });
  countsObserver.observe(form,{childList:true,subtree:true,characterData:true,attributes:true,attributeFilter:['disabled']});
  syncCountsFormStudio();
 }

 let queryObserver=null,syncingQueryForm=false;
 function syncQueryFormStudio(){
  const form=byId('analysis-query-form');
  if(!form||syncingQueryForm)return;
  syncingQueryForm=true;
  try{
   const smallHelp=form.querySelector(':scope > small');
   if(smallHelp&&!smallHelp.classList.contains('studio-help-source'))smallHelp.classList.add('studio-help-source');
   const summaryEl=form.querySelector('.studio-query-summary-text');
   if(summaryEl){
    const scopeTxt=(byId('analysis-scope-label')?.textContent||'').trim();
    const condRows=[...(byId('analysis-conditions')?.children||[])];
    const condParts=condRows.map(r=>{
     const fSel=r.querySelector('[data-key="field"]');
     const mSel=r.querySelector('[data-key="mode"]');
     const vIn=r.querySelector('[data-key="value"]');
     const fTxt=fSel?.selectedOptions?.[0]?.textContent?.trim()||'';
     const mTxt=mSel?.selectedOptions?.[0]?.textContent?.trim()||'';
     const val=(vIn&&!vIn.hidden?vIn.value.trim():'');
     return val?`${fTxt} ${mTxt} “${val}”`:`${fTxt}（${ui('全部','all')}）`;
    }).filter(Boolean);
    const parts=[scopeTxt,...condParts];
    if(byId('analysis-case')?.checked)parts.push(ui('区分大小写','Case-sensitive'));
    const nextSummary=parts.filter(Boolean).join(' · ')||ui('语料检索与分布','Corpus query & distribution');
    if(summaryEl.textContent!==nextSummary)summaryEl.textContent=nextSummary;
   }
   const quickRun=form.querySelector('.studio-query-quick-run');
   const realRun=byId('analysis-run');
   if(quickRun&&realRun){
    if(quickRun.disabled!==realRun.disabled)quickRun.disabled=realRun.disabled;
    if(quickRun.textContent!==realRun.textContent)quickRun.textContent=realRun.textContent;
   }
  }finally{
   queryObserver?.takeRecords();
   syncingQueryForm=false;
  }
 }

 function setupAnalysisQueryStudio(){
  const form=byId('analysis-query-form');
  if(!form||form.dataset.studioQueryReady)return;
  form.dataset.studioQueryReady='true';
  const footer=form.querySelector(':scope > .analysis-query-footer');
  const runBtn=byId('analysis-run');
  const smallHelp=form.querySelector(':scope > small');
  if(smallHelp)smallHelp.classList.add('studio-help-source');

  const barEl=document.createElement('div');
  barEl.className='studio-conditions-bar';
  barEl.innerHTML='<span class="studio-conditions-summary-text studio-query-summary-text"></span><div class="studio-conditions-bar-actions"><button type="button" class="studio-conditions-toggle studio-query-expand-btn"><span>'+ui('展开条件','Show criteria')+'</span>'+ICONS.chevron+'</button><button type="button" class="primary studio-query-quick-run">'+ui('运行分析','Run analysis')+'</button></div>';
  form.prepend(barEl);

  const helpBtn=makeHelpButton(
   'studio-query-help-btn',
   ui('检索与统计规则','Search & counting rules'),
   ()=>ui('检索与统计规则','Search & counting rules'),
   ()=>[smallHelp?.textContent||'']
  );
  const collapseBtn=document.createElement('button');
  collapseBtn.type='button';
  collapseBtn.id='studio-query-collapse-btn';
  collapseBtn.className='studio-conditions-toggle';
  collapseBtn.innerHTML='<span>'+ui('收起条件','Hide criteria')+'</span>'+ICONS.chevron;
  const setCollapsed=v=>{
   form.classList.toggle('studio-conditions-collapsed',v);
   collapseBtn.setAttribute('aria-expanded',String(!v));
   barEl.querySelector('.studio-query-expand-btn')?.setAttribute('aria-expanded',String(!v));
   syncQueryFormStudio();
  };
  collapseBtn.onclick=()=>setCollapsed(true);
  barEl.querySelector('.studio-query-expand-btn').onclick=()=>setCollapsed(false);
  barEl.querySelector('.studio-query-quick-run').onclick=()=>runBtn?.click();

  if(footer){
   if(runBtn){
    runBtn.before(helpBtn,collapseBtn);
   }else{
    footer.append(helpBtn,collapseBtn);
   }
  }
  form.addEventListener('change',syncQueryFormStudio);
  form.addEventListener('input',syncQueryFormStudio);
  let qSyncQueued=false;
  queryObserver=new MutationObserver(()=>{
   if(qSyncQueued||syncingQueryForm)return;
   qSyncQueued=true;
   queueMicrotask(()=>{qSyncQueued=false;syncQueryFormStudio();});
  });
  queryObserver.observe(form,{childList:true,subtree:true,characterData:true,attributes:true,attributeFilter:['disabled']});
  syncQueryFormStudio();
 }

 let upgradingAnalysisResults=false;
 let analysisResultObserver=null;
 function upgradeAnalysisResults(){
  const area=byId('analysis-result-area');
  if(!area||upgradingAnalysisResults)return;
  upgradingAnalysisResults=true;
  try{
   const summary=byId('analysis-summary');
   if(summary){
    const isKpi=Boolean(summary.querySelector('#vocabulary-types')||summary.querySelectorAll(':scope > strong').length>=3);
    summary.classList.toggle('studio-kpi-grid',isKpi);
    if(isKpi){
     const typeCard=summary.querySelector('#vocabulary-types')?.closest('strong');
     if(typeCard&&!typeCard.dataset.studioKpiLink){
      typeCard.dataset.studioKpiLink='true';
      typeCard.classList.add('studio-kpi-interactive');
      typeCard.addEventListener('click',e=>{
       if(e.target.closest('button'))return;
       typeCard.querySelector('#vocabulary-types')?.click();
      });
     }
    }
   }

   const topTools=area.querySelector(':scope > .analysis-result-tools');
   const resultsHost=byId('analysis-results');
   if(topTools){
    const queryGroup=topTools.querySelector(':scope > [role="group"]:not(.studio-vocab-view-tabs)');
    if(queryGroup){
     queryGroup.classList.add('studio-analysis-segmented');
     const kwic=byId('analysis-kwic'),freq=byId('analysis-frequency');
     queryGroup.hidden=Boolean(kwic?.hidden&&freq?.hidden);
    }
    const vocabNav=resultsHost?.querySelector(':scope > .analysis-result-tools[role="group"]');
    if(vocabNav){
     for(const old of topTools.querySelectorAll(':scope > .studio-vocab-view-tabs'))old.remove();
     vocabNav.classList.add('studio-analysis-segmented','studio-vocab-view-tabs');
     topTools.prepend(vocabNav);
    }else if(!resultsHost?.querySelector('.vocabulary-content')){
     for(const old of topTools.querySelectorAll(':scope > .studio-vocab-view-tabs'))old.remove();
    }

    let actionIcons=topTools.querySelector(':scope > .studio-analysis-action-icons');
    if(!actionIcons){
     actionIcons=document.createElement('span');
     actionIcons.className='studio-analysis-action-icons';
     topTools.append(actionIcons);
    }
    for(const [id,key,fallbackZh,fallbackEn] of [
     ['analysis-favorite','starOutline','收藏查询','Save query'],
     ['analysis-snapshot','snapshotBookmark','保存结果快照','Save snapshot'],
     ['analysis-export','downloadJson','导出 JSON','Export JSON'],
     ['analysis-rerun','tlReplaceMedia','按原条件重跑','Re-run query']
    ]){
     const btn=byId(id);
     if(!btn)continue;
     if(btn.dataset.studioAnIcon!==key||!btn.querySelector('svg[data-studio-svg]')){
      const raw=(btn.getAttribute('aria-label')||btn.textContent||ui(fallbackZh,fallbackEn)).replace(/^[☆★]\s*/,'').trim();
      btn.dataset.studioAnIcon=key;
      btn.innerHTML=ICONS[key];
      btn.setAttribute('aria-label',raw);
      btn.dataset.studioTip=raw;
     }
     btn.classList.add('studio-analysis-icon-btn','studio-tl-tip');
     if(btn.hasAttribute('title'))btn.removeAttribute('title');
     if(btn.parentElement!==actionIcons)actionIcons.append(btn);
    }
   }

   const countEl=byId('analysis-result-count');
   const pageEl=byId('analysis-pagination');
   if(countEl&&pageEl){
    let metaRow=area.querySelector(':scope > .studio-analysis-meta-row');
    if(!metaRow){
     metaRow=document.createElement('div');
     metaRow.className='studio-analysis-meta-row';
     countEl.before(metaRow);
    }
    if(countEl.parentElement!==metaRow)metaRow.append(countEl);
    if(pageEl.parentElement!==metaRow)metaRow.append(pageEl);
    metaRow.classList.toggle('has-pagination',pageEl.children.length>0);
   }

   const vocabContent=resultsHost?.querySelector(':scope > .vocabulary-content');
   if(vocabContent){
    const helpP=vocabContent.querySelector(':scope > p.analysis-help');
    const filterBar=vocabContent.querySelector(':scope > .analysis-result-tools');
    if(helpP&&filterBar){
     helpP.classList.add('studio-help-source');
     if(!filterBar.querySelector('.studio-vocab-help-btn')){
      const vHelp=makeHelpButton(
       '',
       ui('词频统计口径说明','Frequency calculation notes'),
       ()=>ui('词频统计口径说明','Frequency calculation notes'),
       ()=>[helpP.textContent||'']
      );
      vHelp.classList.add('studio-vocab-help-btn');
      filterBar.append(vHelp);
     }
    }
   }

   const statusEl=byId('analysis-status');
   if(statusEl){
    const txt=(statusEl.textContent||'').trim();
    const routineDone=!area.hidden&&/分析已完成|已完成，复用|Analysis complete|completed|reused/i.test(txt);
    statusEl.classList.toggle('studio-status-quiet',routineDone);
   }
  }finally{
   analysisResultObserver?.takeRecords();
   upgradingAnalysisResults=false;
  }
 }

 function setupAnalysisStudio(){
  setupAnalysisSidebarStudio();
  setupAnalysisCountsStudio();
  setupAnalysisQueryStudio();
  const area=byId('analysis-result-area');
  if(area&&!area.dataset.studioResObserved){
   area.dataset.studioResObserved='true';
   let resQueued=false;
   analysisResultObserver=new MutationObserver(()=>{
    if(resQueued||upgradingAnalysisResults)return;
    resQueued=true;
    queueMicrotask(()=>{resQueued=false;upgradeAnalysisResults();});
   });
   analysisResultObserver.observe(area,{childList:true,subtree:true,attributes:true,attributeFilter:['hidden']});
  }
  const statusEl=byId('analysis-status');
  if(statusEl&&!statusEl.dataset.studioObserved){
   statusEl.dataset.studioObserved='true';
   new MutationObserver(()=>{upgradeAnalysisResults();}).observe(statusEl,{childList:true,characterData:true,subtree:true});
  }
  upgradeAnalysisResults();
 }

 bodyObserver=new MutationObserver(records=>{
  // Sentence decoration has its own reentrancy guard; command artwork must
  // still follow later media-state and row-order updates in that delivery.
  for(const r of records){
   if(r.target?.nodeType===1&&r.target.matches(commandGlyphSelector))upgradeCommandGlyphs(r.target);
   for(const n of r.addedNodes)if(n.nodeType===1&&!window.CorporiumSentencePages?.isPrepared(n,'studio'))upgradeCommandGlyphs(n);
  }
  if(upgradingSentences)return;
  for(const r of records){
   const target=r.target;
   // Media, dictionary word links, translation and optical text wrappers do
   // not change the sentence command set. Revisit a card only when commands
   // themselves change; added/replaced cards are handled below.
   if(target&&target.nodeType===1&&target.closest?.('.entry-head,.sentence-actions,.inline-tools')&&
      !target.closest('.sentence-audio,.object-media-controls,.collaborator-badge')&&
      (target.closest('button,summary')||[...r.addedNodes,...r.removedNodes].some(n=>n.nodeType===1&&(n.matches('button,summary,.sentence-actions,.inline-tools')||n.querySelector('button,summary,.sentence-actions,.inline-tools'))))){
    queueSentenceUpgrade(target);
   }
   if(target&&target.nodeType===1&&target.closest?.('#tl-editor,.tl-icon-grid,#tl-side-tools,#tl-tracks')){
    upgradeTimelineControls(target);
   }
   for(const n of r.addedNodes){
    if(n.nodeType!==1)continue;
    if(window.CorporiumSentencePages?.isPrepared(n,'studio'))continue;
    if(n.matches?.('.slot-tools,#edit-lexeme,#morpheme-edit,#grammar-new,#survey-root')||n.querySelector?.('.slot-tools,#edit-lexeme,#morpheme-edit,#grammar-new,#survey-root')){
     enhanceContextualButtons(n);
    }
    if(n.matches?.('.editable-example,.entry,.lex-example,.example-group-member,.sentence-actions,.inline-tools,.entry-head')||n.querySelector?.('.editable-example,.sentence-actions,.inline-tools')){
     queueSentenceUpgrade(n);
    }
    if(n.matches?.('.tl-icon-grid,.tl-edit-layout,.tl-edit-rail,#tl-editor,.tl-track,.tl-track-title,#tl-navigation')||n.querySelector?.('.tl-icon-grid,.tl-track-title')){
     upgradeTimelineControls(n);
    }
   }
  }
 });
 bodyObserver.observe(document.body,{childList:true,subtree:true});
 window.CorporiumSentencePages?.register('studio',scope=>{
  upgradeCommandGlyphs(scope);upgradeLexExamples(scope);upgradeSentenceActions(scope,true);
 });

 document.addEventListener('keydown',e=>{
  if(e.key==='Escape'&&!capsule.hidden&&!root.classList.contains('formatted-copy-mode')){
   if(document.querySelector('dialog[open]'))return;
   if(document.activeElement&&capsule.contains(document.activeElement)){
    if(!corpusSlot.hidden)byId('clear-selection')?.click();
    else if(!librarySlot.hidden)byId('studio-library-done')?.click();
   }
  }
 });

 function boot(){
  upgradeCommandGlyphs(document);
  upgradeRail();
  upgradeToolbarIcons();
  syncIdentityPlacement();
  setupSidebarTextFilter();
  upgradeSidebarActions();
  syncCorpusHeader();
  setupTextVolumePopover();
  decorateFieldworkToggle();
  observeCopyControls();
  measureChrome();
  syncCapsule();
  enhanceContextualButtons();
  setupDictionarySidebarStudio();
  upgradeMorphemeDetail();
  upgradeLexExamples(document);
  upgradeSentenceActions(document);
  upgradeTimelineControls(document);
  setupAnalysisStudio();
 }
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',boot,{once:true});
 else boot();
 requestAnimationFrame(boot);
})();
