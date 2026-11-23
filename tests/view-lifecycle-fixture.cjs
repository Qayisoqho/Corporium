const {CorporiumViewFlow}=require('../web/view-lifecycle.js');
module.exports=function install(context,{wrap=false}={}){
 context.window??={};
 context.window.CorporiumViewFlows={lexeme:new CorporiumViewFlow(()=>context.activeLanguage),text:new CorporiumViewFlow(()=>context.activeLanguage)};
 if(wrap)for(const [name,flow] of [['showLexeme','lexeme'],['selectText','text']]){
  const render=context[name];if(render)context[name]=(...args)=>context.window.CorporiumViewFlows[flow].run(args,render);
 }
 return context;
};
