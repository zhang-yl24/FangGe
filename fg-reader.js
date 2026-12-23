'use strict';
const names=['微软雅黑','黑体','等线','宋体','Noto Sans SC'],fontfiles=['Microsoft YaHei','SimHei','DengXian','SimSun','Noto Sans SC'];
const identify={P:'Pillow',W:'Windows',S:'Skia',B:'浏览器'};
const historyCache=new Map();
let cacheTotal=0;
async function inflate(b64){
 const u=Uint8Array.fromBase64?Uint8Array.fromBase64(b64):(()=>{let t=atob(b64),v=new Uint8Array(t.length);for(let j=0;j<t.length;j++)v[j]=t.charCodeAt(j);return v})();
 return new Uint8Array(await new Response(new Blob([u]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer());
}
async function getSpec(key){
 let val=historyCache.get(key);
 if(val){historyCache.delete(key);historyCache.set(key,val);return val}
 const spec=catalog[key];
 if(!spec)return null;
 const u=await inflate(await need(key));let pix=spec.b===1?u:new Uint16Array(u.buffer);
 if(pix.length!==spec.k*spec.h*spec.w)throw Error('模板数据不完整');
 val={...spec,pix};
 while(cacheTotal+u.length>183000000&&historyCache.size){
  const id=historyCache.keys().next().value;cacheTotal-=historyCache.get(id).pix.byteLength;historyCache.delete(id)
 }
 cacheTotal+=u.length;historyCache.set(key,val);return val
}
function webSpec(n,f,bg,fg,charset,cpu=true){
 const k=charset.length,m=n+10,w=n+2,h=n+8,l=-1,t=-Math.ceil(.95*n),side=24;
 const canvas=new OffscreenCanvas(m*side,m*side),ctx=canvas.getContext('2d',{willReadFrequently:cpu});
 ctx.font=n+'px "'+fontfiles[f]+'", sans-serif';ctx.textBaseline='alphabetic';
 const pix=new Uint16Array(w*h*k),idMap=new Map(),table=[];
 for(let start=0;start<k;start+=side*side){
  ctx.fillStyle='rgb('+bg.join(',')+')';ctx.fillRect(0,0,m*side,m*side);ctx.fillStyle='rgb('+[fg,fg,fg].join(',')+')';
  const end=Math.min(k-start,side*side);
  for(let j=0;j<end;j++)ctx.fillText(charset[start+j],j%side*m+4,Math.floor(j/side)*m+1-t);
  const im=ctx.getImageData(0,0,canvas.width,canvas.height).data;
  for(let j=0;j<end;j++)for(let y=0;y<h;y++){
   let o=((Math.floor(j/side)*m+1+y)*canvas.width+(j%side)*m+3)*4,idx=((j+start)*h+y)*w;
   for(let x=0;x<w;x++,o+=4){
    let v=im[o]+256*im[o+1]+65536*im[o+2],ix=idMap.get(v);
    if(ix===undefined){
     ix=idMap.size;idMap.set(v,ix);
     for(let c=0;c<3;c++)table.push(Math.abs(im[o+c]-bg[c]));
    }
    pix[idx+x]=ix
   }
  }
 }
 return {n,f,w,h,l,t,k,e:'B',pix,table}
}
function lookups(spec,g,fg){
 const {e,table}=spec;
 if(e==='P'){
  return [0,1,2].map(c=>Uint8Array.from({length:256},(_,i)=>Math.floor((Math.abs(g.bg[c]-fg)*i+127)/255)))
 }
 const step=e==='B'?3:9,off=e==='B'?0:g.theme*3;
 return [0,1,2].map(c=>Uint8Array.from({length:table.length/step},(_,i)=>table[i*step+off+c]));
}
function buildGreen(spec,g,fg){
 const {w,h,k,pix,n}=spec,SX=w+1,len=SX*(h+1),m=lookups(spec,g,fg),green=m[1];
 const a=new Int32Array(len*k);let lx=0,ty=0,rx=0,by=0;
 const margin=Math.ceil((w+g.p-1)/g.p)*Math.ceil((h+g.p-1)/g.p)*g.p*g.p*(1+2*g.noise);
 let at=0;
 for(let i=0;i<k;i++){
  const b=i*len;
  for(let y=0;y<h;y++){
   let t=b+(y+1)*SX+1,s=0;
   for(let x=0;x<w;x++,t++){s+=green[pix[at++]];a[t]=a[t-SX]+s}
  }
  const br=b+len-1,v=a[br];if(!v)continue;
  const lim=Math.min(margin,v-1);
  while(lx<w-1&&a[br-w+lx+1]<=lim)lx++;
  while(rx<w-1&&v-a[br-rx-1]<=lim)rx++;
  while(ty<h-1&&a[br-(h-ty-1)*SX]<=lim)ty++;
  while(by<h-1&&v-a[br-(by+1)*SX]<=lim)by++;
 }
 return {a,m,lx,rx,ty,by,SX,len}
}
// Integer lattice constraints, shared cells carried between consecutive glyphs.
// Each complete path must use one common rounding rule for every block and every channel.
function solveOne(spec,g,opt,result,charset,fg){
 const {p,bg,gw,gh,noise:D}=g,{n,w,h,l,t,k,pix,e,f}=spec;
 if(p>n-2||gh*p>h+2*(p-1)||g.gw*p+2*(n-1)<2*n||g.gh<2&&p>=16)return;
 const A=p*p,sign=bg[1]>fg?1:-1;
 const maxgap=opt.gap>=0?Math.min(14,opt.gap):D?0:e==='P'?12:2;
 const count=+opt.count||0, G=gw*p;
 if(count&&((count-1)*(n+maxgap)+w+2*p<G||(count-1)*n-w>G))return;
 const {a,m,lx,rx,ty,by,SX,len}=buildGreen(spec,g,fg);
 const coeff=Math.round(4194304/p);
 const order=[1,0,2],charIds=[],xs=[];
 const endtime=performance.now()+(D?2200:720);
 let work=0,nodes=0,partial=false;
 const y1=Math.max(-ty,(gh-1)*p-h+1),y2=Math.min(p-1,gh*p-h+by);
 const x1=-lx,x2=p-1,extent=Math.min(100,Math.floor((G+2*w)/n)+1);
 const budget=D?41000000:25000000;
 for(let y=y1;y<=y2&& !partial;y++){
  const lowrow=Math.floor(y/p),endrow=Math.ceil((y+h)/p);
  const dead=new Set();
  function rect(aa,b,c,d){
   return [d*SX+c,d*SX+aa,b*SX+c,b*SX+aa];
  }
  function sum(base,u){return a[base+u[0]]-a[base+u[1]]-a[base+u[2]]+a[base+u[3]]}
  function step(depth,x,start,modes){
   if(++nodes>36000||depth>=extent||work>budget||((nodes&31)===1&&performance.now()>endtime)){partial=true;return}
   if(count&&depth>=count)return;
   const prev=depth>0?xs[depth-1]:-1e8,pid=depth?charIds[depth-1]:0,pi=pid*len;
   const edge=Math.floor((x+n)/p);
   if(edge<=start)return;
   const later=x+n<G&&(!count||depth+1<count);
   const near=x+w>(gw-1)*p&&x+w-rx<=G;
   const finish=depth+1>=(count||2)&&(!count||depth+1===count)&&near;
   if(!later&&!finish)return;
   const end=Math.max(edge,Math.ceil((x+w)/p));
   const core=[],tail=[];
   for(let i=start;i<end;i++){
    const X=i*p,t0=Math.max(0,X-x),t1=Math.min(w,X+p-x),b0=Math.max(0,X-prev),b1=Math.min(w,X+p-prev);
    for(let j=lowrow;j<endrow;j++){
     let y0=Math.max(0,j*p-y),ye=Math.min(h,j*p-y+p);
     const cell=g.cell(i,j),ii=t0<t1?rect(t0,y0,t1,ye):null;
     const ps=b0<b1?sum(pi,rect(b0,y0,b1,ye)):0;
     const residual=sign*(bg[1]-cell[1])*A-ps;
     const ov=ps&&prev+w>x?Math.min(ps,Math.max(0,Math.min(prev+w,X+p)-Math.max(x,X))*(ye-y0)*255):0;
     let lo=residual-(D+1)*A,hi=residual+(D+1)*A+ov;
     if(i<edge&&(hi<0||((!ii||lo>255*(t1-t0)*(ye-y0))&&lo>0)))return;
     let obj={cell,ii,ps,t0,t1,b0,b1,y0,ye,lo,hi,score:lo,ov,X};
     (i<edge?core:tail).push(obj)
    }
   }
   const tests=core.filter(u=>u.ii).sort((u,v)=>v.score-u.score);if(!tests.length)return;
   const maskVal=(rows,id,mask)=>{
    const ci=id*w*h,bi=pid*w*h;
    for(const u of rows){
     for(const c of order){
      const val=u.cell[c],colors=m[c];
      let ink=0,twice=(p-u.ye+u.y0)*bg[c];
      const A0=bg[c]*p;
      for(let b=u.y0;b<u.ye;b++){
       const base=ci+b*w,old=bi+b*w;
       let inkrow=0;
       for(let q=u.t0;q<u.t1;q++)inkrow+=colors[pix[base+q]];
       if(u.b0<u.b1){
        for(let q=u.b0;q<u.b1;q++){
         const oldink=colors[pix[old+q]];
         inkrow+=oldink;
         if(oldink&&q+prev>=x){
          const over=colors[pix[base+q+prev-x]];
          if(over)inkrow-=Math.round(oldink*over/Math.max(1,Math.abs(bg[c]-fg)))
         }
        }
       }
       ink+=inkrow;
       if(mask&8)twice+=Math.floor(((A0-sign*inkrow)*coeff+2097152)/4194304)
      }
      const dif=(bg[c]-val)*A-sign*ink;
      if(dif< -D*A||dif>=(D+1)*A)mask&=14;
      if(Math.abs(2*dif)>(2*D+1)*A||Math.abs(2*dif)===(2*D+1)*A&&((val+D)&1))mask&=13;
      if(2*dif< -(2*D+1)*A||2*dif>=(2*D+1)*A)mask&=11;
      if((mask&8)&&Math.abs(Math.floor((twice*coeff+2097152)/4194304)-val)>D)mask&=7;
      if(!mask)return 0;
     }
    }
    return mask;
   };
   const first=tests[0],u=first.ii;let base=0;work+=k;
   next:for(let id=0;id<k;id++,base+=len){
    const z=sum(base,u);
    if(z<first.lo||z>first.hi)continue;
    for(let q=1;q<tests.length;q++){
     const r=tests[q],v=sum(base,r.ii);
     if(v<r.lo||v>r.hi)continue next;
    }
    const mask=maskVal(core,id,modes);
    if(!mask)continue;
    charIds[depth]=id;xs[depth]=x;
    if(finish&&maskVal(tail,id,mask)){
     let msg='';
     for(let j=0;j<=depth;j++)msg+=charset[charIds[j]];
     result.count++;
     if(!result.first){
      result.first=msg;result.common=msg;result.size=n;result.font=names[f];result.engine=identify[e];
      result.ink=fg;result.x=g.left+xs[0]-l;result.y=g.top+y-t;result.pos=xs.slice(0,depth+1).map(v=>g.left+v-l);
     }else if(result.first!==msg){
      result.multiple=true;
      if(result.common.length!==msg.length)result.common='';
      else result.common=Array.from(msg,(c,j)=>c===result.common[j]?c:'□').join('');
     }
     if(result.count>1024){partial=true;return}
    }
    if(later){
     let k0=(((x+2048)*128+depth)*8192+id)*16+mask;
     if(dead.has(k0))continue;
     let old=result.count;
     for(let shift=0;shift<=maxgap&&x+n+shift<G;shift++){
      step(depth+1,x+n+shift,edge,mask);if(partial)return
     }
     if(result.count===old)dead.add(k0);
    }
   }
  }
  for(let x=x1;x<=x2&&!partial;x++)step(0,x,Math.floor(x/p),15);
 }
 if(partial){result.aborted++;if(result.count)result.incomplete=true}
}
