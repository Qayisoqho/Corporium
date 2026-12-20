/* Expand advisory spellings on demand; explicit user searches keep their text. */
(()=>{
 const button=document.createElement('button');button.type='button';button.id='link-more-similar';button.hidden=true;
 button.textContent=globalThis.CorporiumI18n?.ui('更多相似形式','More similar forms')??'更多相似形式';
 $('link-query').closest('.search-row').append(button);
 button.onclick=linkSafe(()=>searchLinkLexemes(undefined,{auto:true,similar:true}));
})();
