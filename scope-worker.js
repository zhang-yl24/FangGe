let runID=0,resolvePart=null;
function need(key){return new Promise(resolve=>{resolvePart=resolve;postMessage({id:runID,need:key})})}
onmessage=async({data:m})=>{
 if(m.key&&resolvePart){const fn=resolvePart;resolvePart=null;fn(m.value);return}
 runID=m.id;let t=performance.now();
 try{
  let r=await recognise(m.a,m.w,m.h,m.opt,progress=>postMessage({id:m.id,progress}));
  r.ms=performance.now()-t;postMessage({id:m.id,result:r})
 }catch(e){console.error(e);postMessage({id:m.id,result:{detail:'无法完成这次计算。请用新版 Chrome 或 Edge 打开，尝试更小的单行选区。'}})}
}
