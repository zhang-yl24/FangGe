'use strict';
async function recognise(a,w,h,opt={},progress=()=>{}){
 const fail=(detail,v={})=>({text:'',partial:'',detail,...v});
 if(w<38||h<8||h>620||w>4400)return fail('请只框住一行打码文字，左右各留一个方块的边距。');
 const g=gridInfo(a,w,h,opt);
 const phone=async()=>{
  const r=await readMobile(a,w,h,{...opt,font:['MiSans','OPPO'].includes(opt.font)?opt.font:'auto',onProgress:progress});
  return {...r,mobile:true,engine:'手机采点',pitch:r.pitch||g.p}
 };
 if(opt.mode==='phone'&&typeof readMobile==='function')return phone();
 if(g.p>=24)return fail(g.fail,{pitch:g.p});
 if(g.fail&&[16,19].includes(g.p)&&typeof readMobile==='undefined')return fail('这类手机方块需要本机版的精细复核。请打开本机程序后选择「手机采点」。',{pitch:g.p});
 if(g.fail){
  if(opt.mode!=='mean'&&(!g.p||[16,19].includes(g.p))&&typeof readMobile==='function'){
   let r=await phone();if(r.text||r.partial)return r;
  }
  return fail(g.fail,{pitch:g.p})
 }
 const p=g.p;
 if(g.gh>16||g.gw>520||g.gh*g.gw>5500)return fail('格子太多，请缩小选区，只保留一行打码文字。',{pitch:p});
 if(opt.mode!=='mean'&&[16,19].includes(p)&&typeof readMobile==='function'&&g.gh>=2){
  let m=await phone();if(m.text||m.partial)return m
 }
 if(typeof backcheck==='function'&&g.noise>=4){
  const found=await backcheck(a,w,h,opt,g,progress);
  if(found)return found
 }
 const data={pitch:p,noise:g.noise,rows:g.gh};
 if(g.gh<2&&p>=14)return fail('笔画只占一排大方块，同一排颜色可能对应很多句子。',{...data});
 const t0=performance.now();
 let keys=Object.keys(catalog).filter(key=>{
  const {n,e,f,h}=catalog[key];
  return (!+opt.size||n===+opt.size)&&(!opt.font||opt.font==='auto'||opt.font===fontfiles[f])&&
    (!opt.engine||opt.engine==='auto'||e===opt.engine)&&
    (g.theme>=0||e==='P')&&(opt.ink==null||opt.ink==='auto'||+opt.ink===(g.bg[1]>128?20:235)||e==='P')&&
    p<=n-2&&h+2*(p-1)>=g.gh*p
 });
 const rank=key=>{
  const {n,f,e}=catalog[key];
  return Math.abs(n-(g.gh-1)*p)*.5+f*1.3+({W:1,S:g.noise?-2:.8,P:0})[e]
 };
 keys.sort((a,b)=>rank(a)-rank(b));
 const ink=g.bg[1]>128?20:235;
 const inks=opt.ink!==undefined&&opt.ink!=='auto'?[+opt.ink]:[ink,ink===20?0:255];
 const result={count:0,aborted:0};
 const stage=async(fg,forceWeb)=>{
  let total=0;
  if(!forceWeb){
   for(let key of keys){
    let desc=catalog[key];
    if(fg!==ink&&desc.e!=='P')continue;
    if((++total%3)===1)progress('比对'+names[desc.f]+' '+desc.n+' 像素 · '+total+' / '+keys.length);
    let f=await getSpec(key);
    solveOne(f,g,opt,result,letters,fg);
    if(performance.now()-t0>26000){result.limit=true;return}
   }
  }else if(typeof OffscreenCanvas!=='undefined'){
   let sizes=+opt.size?[+opt.size]:[24,28,36,20,16,18,22,32,26].sort((a,b)=>Math.abs(a-(g.gh-1)*p)-Math.abs(b-(g.gh-1)*p));
   for(let n of sizes){
    if(n<=p+1||n+8+2*(p-1)<g.gh*p)continue;
    for(let f=0;f<4;f++){
     if(opt.font&&opt.font!=='auto'&&opt.font!==fontfiles[f]||(!opt.font||opt.font==='auto')&&f>0&&![24,28,36].includes(n))continue;
     progress('核对本机字形 · '+names[f]+' '+n+' 像素');
     for(const cpu of [true,false]){
      let q=webSpec(n,f,g.bg,fg,letters.slice(0,3755),cpu);
      solveOne(q,g,opt,result,letters,fg);
     }
     if(performance.now()-t0>26000){result.limit=true;return}
    }
   }
  }
 };
 for(let fg of inks){
  if(opt.engine!=='B')await stage(fg,false);
  if(result.first||result.limit)break;
  if((!opt.engine||opt.engine==='auto'||opt.engine==='B')&&(!g.noise||opt.engine==='B'||g.theme<0)){
    await stage(fg,true);
  }
  if(result.first||result.limit)break;
 }
 if(!result.first)return fail(result.limit||result.aborted?'在计算限额内没有找到可靠结果。可指定字号、字体或字数后再试。':'未匹配到支持的字形。请保留原尺寸和整行文字，并检查字体、打码方式或压缩痕迹。',data);
 const meta={...data,font:result.font,engine:result.engine,size:result.size,ink:result.ink,count:result.common.length,x:result.x,y:result.y,pos:result.pos,variants:result.count};
 if(result.incomplete||result.limit)return fail('仍有排版没有核验完。请缩短选区或指定字号再试。',meta);
 if(result.multiple){
  let partial=result.common.replaceAll('□','')?result.common:'';
  return {text:'',partial,...meta,detail:partial?'不同候选的相同字已列出，□ 表示无法确定。':'有多种读法，无法确定文字。'}
 }
 return {...meta,text:result.first,partial:'',detail:result.aborted?'已找到匹配，但部分字形未能查完。请核对原文，或指定字号再试。':g.noise?'在估计色差内匹配，仅供对照。可能漏掉边缘文字。':'在当前字库内通过方块比对。请核对原图，留意首尾缺字。'}
}
