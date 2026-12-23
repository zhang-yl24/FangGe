'use strict';
const THEMES=[[149,236,105],[255,255,255],[31,31,31]];
const same=(a,b)=>a.every((v,i)=>v===b[i]);
const dist=(a,b)=>Math.max(...a.map((v,i)=>Math.abs(v-b[i])));
function scanGrid(rgba,w,h){
 const img=new Uint32Array(rgba.buffer,rgba.byteOffset,w*h), spans=[];
 function gcd(a,b){while(b){const c=a%b;a=b;b=c}return a}
 function analyse(y){
  const cuts=[];let i=y*w;for(let x=1;x<w;x++)if(img[i+x]!==img[i+x-1])cuts.push(x);
  cuts.push(w);
  for(let l=0;l+3<cuts.length;l++){
   let p=cuts[l+1]-cuts[l];if(p<3||p>64)continue;
   let r=l+1;
   while(r+1<cuts.length){
    const d=cuts[r+1]-cuts[r];if(d<3||d>p*6)break;
    if(r===l+1&&d>p&&cuts[r+2]-cuts[r+1]===d)break;
    const z=gcd(p,d);if(z<3||z<p*.24)break;
    if(z<p&&r>l+4)break;
    p=z;r++;
   }
   if(r-l<3||cuts[r]-cuts[l]<Math.max(28,4*p)||p>56)continue;
   let uniq=new Set();for(let j=l;j<r;j++)uniq.add(img[i+cuts[j]]);
   if(uniq.size<3)continue;
   spans.push({x:cuts[l],end:cuts[r],y,y2:y+1,p,sig:Array.from(uniq).slice(0,5).join('_')});
   l=r-1;
  }
 }
 for(let y=0;y<h;y++){analyse(y);if(spans.length>30000)return []}
 const bands=[],tails=new Map();
 for(const v of spans){
  const key=v.x+' '+v.end+' '+v.p+' '+v.sig,m=tails.get(key);
  if(m&&m.y2===v.y)m.y2++;else {tails.set(key,v);bands.push(v)}
 }
 const merged=[];
 for (const v of bands){
  const p=v.p;if(v.y2-v.y<Math.max(2,p*.55)||v.y2-v.y>p*2.2)continue;
  let dst=null;
  for(let i=merged.length-1;i>=0;i--){
   const m=merged[i];if(m.p!==p||v.y>m.y2+Math.min(2,p*.4)||v.y2-m.y>Math.max(6*p,64))continue;
   if((m.x-v.x)%p)continue;
   if(Math.min(v.end,m.end)>Math.max(v.x,m.x)-p*2){dst=m;break}
  }
  if(dst){dst.y2=Math.max(dst.y2,v.y2);dst.x=Math.min(dst.x,v.x);dst.end=Math.max(dst.end,v.end);dst.stripes++;dst.nodes+=(v.end-v.x)/p}
  else merged.push({...v,stripes:1,nodes:(v.end-v.x)/p});
 }
 const hits=[];
 for(const m of merged){
  const p=m.p;if(m.stripes<2&&p<15)continue;
  if((m.end-m.x)<p*4||m.nodes<7)continue;
  const x=Math.max(0,m.x-Math.min(32,p*2)),x1=Math.min(w,m.end+Math.min(32,p*2)),y=Math.max(0,m.y-Math.min(20,p+4)),y1=Math.min(h,m.y2+Math.min(20,p+4));
  hits.push({x,y,w:x1-x,h:y1-y,p,area:m.nodes,stripes:m.stripes});
 }
 return hits.sort((a,b)=>b.area-a.area).slice(0,18).sort((a,b)=>a.y-b.y||a.x-b.x);
}
function gridInfo(a,w,h,opt={}){
 const buf=new Uint32Array(a.buffer,a.byteOffset,w*h);
 const color=i=>[a[i*4],a[i*4+1],a[i*4+2]];
 const hl=new Map(),vl=new Map(),counts=new Map();
 for(let y=0;y<h;y++)for(let x=0;x<w;x++){
  const i=y*w+x;
  if(x&&buf[i]!==buf[i-1])hl.set(x,(hl.get(x)||0)+1);
  if(y&&buf[i]!==buf[i-w])vl.set(y,(vl.get(y)||0)+1);
  if(y<3||y>=h-3||x<3||x>=w-3)counts.set(buf[i],(counts.get(buf[i])||0)+1);
 }
 if(hl.size<3||vl.size<1)return {fail:'没找到连续的方块边界。请框住一行文字，四周留一点纯色背景。'};
 let bg=color(buf.indexOf([...counts].sort((a,b)=>b[1]-a[1])[0][0]));
 let min=1e5,theme=0;for(let i=0;i<3;i++)if(dist(bg,THEMES[i])<min){min=dist(bg,THEMES[i]);theme=i}
 if(min<=10)bg=THEMES[theme];else theme=-1;
 const guide=+opt.pitch||0,xx=[...hl].filter(q=>q[1]>=3),yy=[...vl].filter(q=>q[1]>=3);
 function fit(axis,p){
  const v=new Float64Array(p);let sum=0;
  for(const [x,len] of axis){let d=Math.min(96,len);sum+=d;v[x%p]+=d}
  const top=Math.max(...v);return [top/Math.max(sum,1),v.indexOf(top)];
 }
 const spacing=new Uint32Array(57);
 const steps=xx.filter(z=>z[1]>=Math.min(8,Math.floor(h*.16))).map(z=>z[0]).sort((a,b)=>a-b);
 for(let i=1;i<steps.length;i++){const delta=steps[i]-steps[i-1];if(delta<=56)spacing[delta]++}
 let candidates=[];
 for(let p=guide||3;p<=(guide||56);p++){
  const [hx,dx]=fit(xx,p),[hy,dy]=fit(yy,p);
  const xc=xx.filter(t=>t[0]%p===dx).length;
  const score=hx*.72+hy*.28+Math.min(.035,p*.001)+Math.min(1,xc/6)*.06+.45*spacing[p]/Math.max(steps.length-1,1);
  if(xc>=3&&p<w/2)candidates.push({score,p,dx,dy,hx,hy});
 }
 const best=candidates.sort((a,b)=>b.score-a.score)[0];
 if(best?.p>=24&&best.hx>.42&&spacing[best.p]>=4)return {p:best.p,bg,fail:'检测到约 '+best.p+' 像素的大方块。普通字号往往只剩一两排颜色，无法可靠判断原文。'};
 if(!best||best.hx<.58||best.hy<.34)return {bg,fail:'没有稳定的方块网格。压缩、缩放、涂抹或附近的其他文字都会干扰识别。请用原图重框一行。'};
 const {p,dx,dy}=best;
 if(p>=24)return {p,bg,fail:'检测到约 '+p+' 像素的大方块。普通字号往往只剩一两排颜色，无法可靠判断原文。'};
 const W=Math.floor((w-dx)/p),H=Math.floor((h-dy)/p);
 if(W<3||H<1)return {p,bg,fail:'选区太窄，请包含完整的一行和上下留白。'};
 const grid=[],boundary=[];let broken=0;
 for(let y=0;y<H;y++)for(let x=0;x<W;x++){
  const i=(dy+y*p)*w+dx+x*p,c=buf[i],cell=color(i);
  let good=true;
  for(let j=0;j<p&&good;j++)for(let k=0;k<p;k++)if(buf[i+j*w+k]!==c){good=false;break}
  if(!good)broken++;
  grid.push(cell);
  if(y===0||y===H-1)boundary.push(dist(bg,cell))
 }
 if(broken>0)return {p,bg,fail:'选区内有非整块颜色。请保留完整的马赛克，避开气泡边框、头像和未打码文字，优先用无损原图。'};
 let autoD=Math.max(...boundary);
 if(autoD>10||boundary.filter(v=>v>0).length<boundary.length*.22)autoD=0;
 const noise=opt.noise==='auto'||opt.noise==null?autoD:+opt.noise;
 let x0=W,x1=-1,y0=H,y1=-1;
 for(let y=0;y<H;y++)for(let x=0;x<W;x++){
  const c=grid[y*W+x];if(dist(c,bg)<=noise)continue;
  x0=Math.min(x0,x);x1=Math.max(x1,x);y0=Math.min(y0,y);y1=Math.max(y1,y)
 }
 if(x1-x0<1||y1<0)return {p,bg,fail:'方块里没有足够的文字明暗变化。请确认选区包含文字。'};
 const left=dx+x0*p,top=dy+y0*p,right=w-(dx+(x1+1)*p),bottom=h-(dy+(y1+1)*p);
 for(let y=0;y<h;y++)for(let x=0;x<w;x++){
  if(x>=dx&&x<dx+W*p&&y>=dy&&y<dy+H*p)continue;
  if(dist(color(y*w+x),bg)>noise)return {p,bg,fail:'选框切到了有颜色的方块，或包含了其他内容。请向外留出约一个方块的纯色边距。'};
 }
 const gw=x1-x0+1,gh=y1-y0+1;
 const cell=(x,y)=>(x+x0>=0&&x+x0<W&&y+y0>=0&&y+y0<H)?grid[(y+y0)*W+x+x0]:bg;
 return {p,bg,gw,gh,left,top,right,bottom,cell,noise,theme,fit:best};
}
