/* Explicit navigation stages. Guards finish before reads; only the latest
   selection may publish a view or run its decorators. */
class CorporiumViewFlow {
 invalidate(){this.sequence++;}
 constructor(identity=()=>null){this.identity=identity;this.sequence=0;this.stages={guard:new Map(),route:new Map(),after:new Map()};this.around=run=>run();}
 on(stage,name,run,order=0){if(!this.stages[stage])throw Error('Unknown view stage');if(this.stages[stage].has(name))throw Error('Duplicate view stage: '+name);this.stages[stage].set(name,{run,order});}
 async run(args,render){
  const sequence=++this.sequence;let owner, captured=false;
  const context={args,current:()=>sequence===this.sequence&&(!captured||owner===this.identity())};
  const execute=async()=>{
   for(const {run} of [...this.stages.guard.values()].sort((a,b)=>a.order-b.order)){
    if(!context.current()||await run(context)===false)return false;
   }
   owner=this.identity();captured=true;
   for(const {run} of [...this.stages.route.values()].sort((a,b)=>a.order-b.order)){
    if(!context.current()||await run(context)===false)return false;
   }
   if(!context.current())return false;
   const result=await render(...args,context);
   if(result===false||!context.current())return false;
   for(const {run} of [...this.stages.after.values()].sort((a,b)=>a.order-b.order)){
    if(!context.current())return false;
    await run(context);
   }
   return result;
  };
  return this.around(execute);
 }
}
if(typeof module!=='undefined')module.exports={CorporiumViewFlow};
if(typeof window!=='undefined'){
 const identity=()=>JSON.stringify([typeof desktopProjectStamp==='string'?desktopProjectStamp:'',activeLanguage]);
 window.CorporiumViewFlows={lexeme:new CorporiumViewFlow(identity),text:new CorporiumViewFlow(identity)};
}
