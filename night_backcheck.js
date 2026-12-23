'use strict';
const MAXT=10;let DITHER=1,deadline=0; // maximum absolute channel deviation on an otherwise intact grid
// Self-generated calibration panels only. A strict reader for one uncompressed line in a uniform trim.
// Unknown sizes, faces and placements inside declared ranges. Empty, conflicting and unmodelled strips
// decline recognition. A match only describes the visible span, never certifies the intended text length.
const themes=[[[149,236,105],20],[[255,255,255],20],[[31,31,31],235]];
function makeWidth(factory,ctx,letters,faces,N,RGB,foreground,indexBank,mode){
 const U=({24:21,28:24,36:31})[N],D=({24:4,28:5,36:6})[N];
 if(U===undefined)throw Error('unsupported size');
 const NX=N+2,NY=U+D+1,SX=NX+1;
 const DIR=Math.sign(RGB[1]-foreground);
 const BG='rgb('+RGB.join(',')+')',INK='rgb('+[foreground,foreground,foreground].join(',')+')';
function palette(create,letters,face){
 const K=letters.length;
 const W=1152,H=48*12,Q=288;
 const canvas=create(W,H),a=canvas.getContext('2d');
 a.font=N+'px "'+face+'"';
 const data=new Uint8Array(K*NX*NY),thresholds=new Uint16Array(K);
 let lo=99,hi=-99,upper=99,lower=-99;
 const start=(x,y)=>K*((y+U)*NX+x+1);
 for(let st=0;st<K;st+=Q){
  a.fillStyle=BG;a.fillRect(0,0,W,H);a.fillStyle=INK;
  const len=Math.min(Q,K-st);
  for(let j=0;j<len;j++)a.fillText(letters[st+j],48*(j%24)+6,48*Math.floor(j/24)+38);
  const raw=typeof canvas.data==='function'?canvas.data():a.getImageData(0,0,W,H).data;
  for(let j=0;j<len;j++){
   const xx=(j%24)*48+6,yy=Math.floor(j/24)*48+38;
   let l=98,r=-98,t=98,b=-98,sum=0;
   for(let y=-38;y<10;y++)for(let x=-6;x<42;x++){
    const base=((y+yy)*W+xx+x)*4,off=start(x,y);
    if(raw[base]===RGB[0]&&raw[base+1]===RGB[1]&&raw[base+2]===RGB[2])continue;
    l=Math.min(l,x);r=Math.max(r,x);t=Math.min(t,y);b=Math.max(b,y);
    if(x< -1||x>N||y< -U||y>D)throw Error('unexpected raster '+face+' '+letters[st+j]+' '+x+' '+y);
    sum+=data[off+st+j]=DIR*(RGB[1]-raw[base+1]);
   }
   lo=Math.min(lo,l);hi=Math.max(hi,r);upper=Math.min(upper,t);lower=Math.max(lower,b);
   // The worst loss of green signal from rounding is one unit per covered cell.
   const lim=Math.max(...[8,10,12].map(p=>Math.ceil((r-l+p)/p)*Math.ceil((b-t+p)/p)*p*p))*(2*MAXT+1)+1;
   if(sum===0)throw Error("blank");
   thresholds[st+j]=Math.min(lim,sum);
  }
 }
 canvas.width=1;
 return {face,lo,hi,upper,lower,data,thresholds};
}
// Leading and trailing coarse evidence. Each scalar has an explicit bounded quantization error.
const MW=12, MX=N-11;
const tile=factory(48,48),brush=tile.getContext('2d');
const pool=new Map(), MAXCACHE=12000;
let misses=0;
function glyphAt(f,i) {
 const idx=f.bank+i;
 let result=pool.get(idx);
 if(result)return result;
 if(pool.size>=MAXCACHE)pool.delete(pool.keys().next().value);
 misses++;
 brush.fillStyle=BG;brush.fillRect(0,0,48,48);
 brush.fillStyle=INK;brush.font=N+'px "'+f.face+'"';
 brush.fillText(letters[i],6,38);
 const a=typeof tile.data==='function'?tile.data():brush.getImageData(0,0,48,48).data;
 result=new Uint16Array(SX*(NY+1));
 for(let y=0;y<NY;y++){
  let b=((38+y-U)*48+5)*4+1,t=(y+1)*SX+1,z=0;
  for(let x=0;x<NX;x++,b+=4,t++){
   z+=DIR*(RGB[1]-a[b]);result[t]=result[t-SX]+z;
  }
 }
 if(RGB[0]!==RGB[1]){
  for(const ch of [0,2]){
   const tab=new Uint16Array(SX*(NY+1));
   for(let y=0;y<NY;y++){
    let b=((38+y-U)*48+5)*4+ch,t=(y+1)*SX+1,z=0;
    for(let x=0;x<NX;x++,b+=4,t++){
     z+=DIR*(RGB[ch]-a[b]);tab[t]=tab[t-SX]+z;
    }
   }
   if(ch===0)result.red=tab;else result.blue=tab;
  }
 }
 pool.set(idx,result);
 return result;
}
function indexInk(font,K){
 const cols=new Uint16Array(SX*K),middle=new Uint8Array((NY+1)*MW*K);
 const s=new Uint32Array(SX*(NY+1)),bounds=[0,0,0,0];
 for(let i=0;i<K;i++){
  for(let y=0;y<NY;y++){
   let total=0,k=(y+1)*SX+1,base=y*NX*K+i;
   for(let x=0;x<NX;x++,k++,base+=K){
    total+=font.data[base];s[k]=total+s[k-SX];
   }
   
  }
  for(let x=1;x<SX;x++)cols[x*K+i]=s[NY*SX+x];
  for(let y=1;y<=NY;y++)for(let x=0;x<MW;x++)middle[(y*MW+x)*K+i]=(s[y*SX+MX+x]+32)>>>6;
  const a=s[SX*NY+NX],lim=font.thresholds[i];
  let u=0,v=0,r=NX,b=NY;
  while(u<NX&&s[SX*NY+u+1]<lim)u++;
  while(v<NY&&s[SX*(v+1)+NX]<lim)v++;
  while(r>0&&a-s[SX*NY+r-1]<lim)r--;
  while(b>0&&a-s[SX*(b-1)+NX]<lim)b--;
  if(u===NX||v===NY||r===0||b===0)throw Error('glyph too light '+font.face+' '+i);
  bounds[0]=Math.max(bounds[0],u);bounds[1]=Math.max(bounds[1],v);
  bounds[2]=Math.max(bounds[2],NX-r);bounds[3]=Math.max(bounds[3],NY-b);
 }
 font.bounds=bounds; font.cols=cols;font.middle=middle;
 return cols.byteLength+middle.byteLength;
}
function features(ignore,left,top,right,bottom){const K=1;
 left=Math.max(0,left+1);right=Math.min(NX,right+1);top=Math.max(0,top+U);bottom=Math.min(NY,bottom+U);
 if(right<=left||bottom<=top)return null;
 return [(bottom*SX+right)*K,(bottom*SX+left)*K,(top*SX+right)*K,(top*SX+left)*K];
}
function amount(S,r,i=0){return r?(S[r[0]+i]-S[r[1]+i]-S[r[2]+i]+S[r[3]+i])&65535:0;}
function verifyMeans(create,W,H,face,word,x,y,grid,p){
 const ctx=create;
 ctx.fillStyle=BG;ctx.fillRect(0,0,W,H);ctx.fillStyle=INK;ctx.font=N+'px "'+face+'"';
 ctx.fillText(word,x,y);
 const im=ctx.getImageData(0,0,W,H).data;
 let options=15,A=p*p;
 for(const {l,t,rgb}of grid)for(let c=0;c<3;c++){
  let v=0,u=0;
  for(let j=t;j<t+p;j++){
   let s=0;
   const start=4*(j*W+l)+c;
   for(let k=0;k<p;k++)s+=im[start+k*4];
   v+=s;u+=Math.floor((s+p/2-(p===8?0:1))/p);
  }
  const d=rgb[c],z=2*(v-A*d);
  if(v<(d-DITHER)*A||v>=(d+1+DITHER)*A)options&=14;
  if(Math.abs(z)>(1+2*DITHER)*A||(Math.abs(z)===(1+2*DITHER)*A&&((d+DITHER)&1)))options&=13;
  if(z< -(1+2*DITHER)*A||z>=(1+2*DITHER)*A)options&=11;
  if(Math.abs(Math.floor((u+p/2-(p===8?0:1))/p)-d)>DITHER)options&=7;
  if(!options)return 0;
 }
 return options;
}
function avgCandidate(create,letters,fonts,image,W,H,opt,pitches=[8,10,12]){
 let L=0;
 const K=letters.length,cap=opt.maxTries||12000;
 let total=0,word=null,calls=0,pose=null,count=0,why=null,risk=false,after=false;
 const checked=pitches.map(p=>({p}));
 for(const {p} of checked){
  if(W%p||H%p)continue;
  const grid=[],A=p*p;
  for(let t=0;t<H;t+=p)for(let l=0;l<W;l+=p){
   const z=(t*W+l)*4,rgb=[image[z],image[z+1],image[z+2]];
   const d=DIR*(RGB[1]-rgb[1]);let lb=d,hb=d;
   if(RGB[0]===RGB[1]&&RGB[1]===RGB[2]){
    for(const k of [0,2]){const v=DIR*(RGB[k]-rgb[k]);lb=Math.max(lb,v);hb=Math.min(hb,v);}
   }
   grid.push({l,t,rgb,d,lb,hb});
  }
  const visible=grid.filter(t=>t.lb>DITHER);
  if(!visible.length)continue;
  const leftEdge=Math.min(...visible.map(r=>r.l)),rightEdge=Math.max(...visible.map(r=>r.l))+p-1;
  const upEdge=Math.min(...visible.map(r=>r.t)),downEdge=Math.max(...visible.map(r=>r.t))+p-1;
  for(const f of fonts){
   const {face,lo,hi,upper,lower}=f;
   // Necessary condition before any vertical alignment: integrate a whole column of cells.
   // Only bands that cannot touch another symbol are used. For each band there are
   // at most ceil((fontHeight-1)/p)+1 cells whose rounding error can be nonzero.
   const totals=new Int32Array(W/p);
   for(const cell of grid) totals[cell.l/p]+=cell.d*A;
   const bound=Math.min(32000,(Math.ceil((lower-upper+p)/p)+H/p*DITHER)*A);
   const columns=new Map();
   function byColumn(X,leading,trailing){
     const cacheKey=4*X+Number(leading)*2+Number(trailing);
     if(columns.has(cacheKey))return columns.get(cacheKey);
     const tests=[];
     for(let l=Math.max(0,Math.floor((X+lo)/p)*p);l<W&&l<=X+hi;l+=p){
       if(!leading && l<=X-N+hi)continue;
       if(!trailing && l+p>X+N+lo)continue;
       const t=l-X;
       const a=Math.max(t+1,0)*K,b=Math.min(NX,t+p+1)*K;
       const c=totals[l/p];
       tests.push({a,b,c});
     }
     if(!tests.length){columns.set(cacheKey,null);return null;}
     tests.sort((a,b)=>b.c-a.c);
     const result=[];
     loop:for(let i=0;i<K;i++){
       for(let j=0;j<tests.length;j++){
         const {a,b,c}=tests[j];
         if(((f.cols[b+i]-f.cols[a+i]-c+bound)&65535)>2*bound)continue loop;
       }
       result.push(i);
     }
     columns.set(cacheKey,result);return result;
   }
   let prior;
   function trial(x,y){
    const buckets=Array.from({length:L},()=>[]);
    for(const {l,t,d,lb,hb,rgb}of grid){
     const b=t-y,r=l-x;
     const first=Math.max(0,Math.ceil((r-hi)/N)),last=Math.min(L-1,Math.floor((r+p-1-lo)/N));
     if(first>last||b>lower||b+p<=upper){if(lb>DITHER||hb< -DITHER)return;continue;}
     if(last-first>1)throw Error('nonadjacent');
     const q=r-N*last;
     const here=features(K,q,b,q+p,b+p);
     const prev=last===first?null:features(K,q+N,b,q+N+p,b+p);
     // Overlap is possible at the one-pixel overhang of Microsoft YaHei.
     const o=last===first?null:features(K,Math.max(q+N,lo+N),b,Math.min(q+N+p,hi+1),b+p);
     const o2=o?features(K,Math.max(q,lo),b,Math.min(q+p,hi-(N-1)),b+p):null;
     buckets[last].push({here,prev,o,o2,d:d*A,lb:lb*A,hb:hb*A,q,b,rgb});
    }
    for(let j=0;j<L;j++)buckets[j].sort((a,b)=>b.d-a.d);
    const symbol=new Uint16Array(L);
    const cached=[];
    let work=0,prechecked=false;
    const dead=new Set();
    // Necessary condition for isolated cells at the far end.
    // No word tables or known source are consulted.
    function mayFitTail(j){
     const rows=buckets[j].filter(t=>!t.prev||(t.q+N)>hi);
     if(!rows.length)return true;
     const active=prior[j],num=active?active.length:K;
     loop:for(let u=0;u<num;u++){
      const i=active?active[u]:u,S=glyphAt(f,i);
      for(const t of rows){
       const g=amount(S,t.here);
       if(g<t.lb-(DITHER+1)*A||g>t.hb+(DITHER+1)*A)continue loop;
       if(S.red&&(Math.abs(amount(S.red,t.here)-A*DIR*(RGB[0]-t.rgb[0]))>(DITHER+1)*A||Math.abs(amount(S.blue,t.here)-A*DIR*(RGB[2]-t.rgb[2]))>(DITHER+1)*A))continue loop;
      }
      return true;
     }
     return false;
    }
    function step(j){
     const tests=buckets[j],prev=j>0?cached[j-1]:null;
     const low=[],high=[];
     for(const r of tests){
      const left=amount(prev,r.prev),occlusion=amount(prev,r.o);
      low.push(r.lb-(DITHER+1)*A-left);high.push(r.hb+(DITHER+1)*A-left+occlusion);
     }
     const active=prior[j],num=active?active.length:K;
     if((total+=num)>12000000||performance.now()>deadline){why="budget";return;}
     const origin=x+N*j;
     const marker=Math.ceil((origin+MX-1)/p)*p-origin;
     const off=marker+1-MX;
     const byY=new Map();
     for(let k=0;k<tests.length;k++){
       const t=tests[k];if(t.q>=marker)continue;
       const u=(Math.max(0,t.b+U)*MW+off)*K,v=(Math.min(NY,t.b+U+p)*MW+off)*K;
       const m=byY.get(u);
       if(m){m.low+=low[k];m.high+=high[k];}
       else byY.set(u,{u,v,low:low[k]-64,high:high[k]+64});
     }
     const stripes=Array.from(byY.values()).sort((a,b)=>b.low-a.low);
     next:for(let index=0;index<num;index++){
      const i=active?active[index]:index;
      for(let d=0;d<stripes.length;d++){
        const h=stripes[d];
        if((((f.middle[h.v+i]-f.middle[h.u+i])*64-h.low)&16383)>h.high-h.low)continue next;
      }
      const S=glyphAt(f,i);
      for(let k=0;k<tests.length;k++){
       const t=tests[k],cur=amount(S,t.here);
       if(cur<low[k]||cur>high[k])continue next;
       if(t.o2&&cur>t.hb+(DITHER+1)*A-amount(prev,t.prev)+amount(S,t.o2))continue next;
      }
      if(S.red){
       for(const t of tests)for(const c of [0,2]){
        const curr=c===0?S.red:S.blue;
        const priorColor=prev?(c===0?prev.red:prev.blue):null;
        const sum=amount(curr,t.here)+amount(priorColor,t.prev);
        const occ=t.o2? Math.min(amount(curr,t.o2),amount(priorColor,t.o)):0;
        const d=DIR*(RGB[c]-t.rgb[c]);
        if(sum<(d-DITHER-1)*A||sum>(d+DITHER+1)*A+occ)continue next;
       }
      }
      cached[j]=S;
      symbol[j]=i;
      if(++work>cap){why='budget';return;}
      if(j+1<L){
       if(!prechecked){prechecked=true;if(!mayFitTail(L-1))return;}
       const state=j*K+i;if(dead.has(state))continue;
       const old=calls;step(j+1);if(why)return;
       if(calls===old)dead.add(state);
       continue;
      }
      calls++;
      if(calls>cap){why='budget';return;}
      let candidate='';
      for(const q of symbol)candidate+=letters[q];
      const mask=verifyMeans(create,W,H,face,candidate,x,y,grid,p);
      if(!mask)continue;
      const start=x-opt.shift,tail=opt.original-start-N*L;
      if(tail>=N+4||tail<4)after=true;
      if(start>=N+4||start<4||after)risk=true;
      count++;
      if(word!==null&&word!==candidate){why='tie';return;}
      word=candidate;pose=[face,p,x,y,mask,N];
     }
    }
    step(0);
   }
   const [ml,mu,mr,md]=f.bounds;
   const minY=Math.max(U,downEdge-p+1-lower,upEdge+U-mu);
   const maxY=Math.min(H-D-1,upEdge+p-1-upper,downEdge-D+md);
   for(let x=Math.max(4,leftEdge+1-ml);x<=Math.min(W-3*N-4,leftEdge+p-1-lo);x++){
    const minL=Math.max(3,1+Math.ceil((rightEdge-p+1-x-hi)/N));
    const maxL=Math.min(16,Math.floor((rightEdge+mr-x)/N),Math.floor((W-x-4)/N));
    for(L=minL;L<=maxL;L++){
     prior=Array(L).fill(null);let match=true;
     for(let j=0;j<L;j++){
       const pos=j===0?0:(j===1?L-1:j-1);
       prior[pos]=byColumn(x+pos*N,pos===0,pos===L-1);
       if(prior[pos]&&prior[pos].length===0){match=false;break;}
     }
     if(!match)continue;
     for(let y=minY;y<=maxY;y++){
      trial(x,y);if(why)return {why,calls,text:null};
     }
    }
   }
  }
 }
 return {why:word?'exact':'none',calls,text:word,pose,count,risk,after};
}
// Re-anchor a complete, formerly integer grid after blank padding and lossless recropping.
// Skip truncation through non-blank content. The point-sampling route needs the original bounds.
function recoverAverage(create,alphabet,list,image,W,H,options){
 let x0=W,y0=H,x1=-1,y1=-1;
 const rows=new Set(),cols=new Set();
 for(let y=0;y<H;y++)for(let x=0;x<W;x++){
  let t=(y*W+x)*4;if(image[t+3]!==255)return {text:null,why:"alpha"};
  for(let c=0;c<3;c++,t++){
   if(DIR*(RGB[c]-image[t])< -DITHER||DIR*(image[t]-foreground)< -DITHER)return {text:null,why:'range',calls:0};
   if(Math.abs(image[t]-RGB[c])>DITHER){
    x0=Math.min(x,x0);x1=Math.max(x,x1);y0=Math.min(y,y0);y1=Math.max(y,y1);
   }
   if(y>0&&image[t]!==image[t-4*W])rows.add(y);
   if(x>0&&image[t]!==image[t-4])cols.add(x);
  }
 }
 if(x1-x0<40||y1-y0<5)return {text:null,why:'blank',calls:0};
 let result={text:null,why:'none',calls:0};
 for(let p of [8,10,12]){
  if([...cols].some(x=>(x-x0)%p)||[...rows].some(y=>(y-y0)%p))continue;
  const dx=(p-x0%p)%p,dy=(p-y0%p)%p;
  const width=Math.ceil((W+dx)/p)*p,ht=Math.ceil((H+dy)/p)*p;
  let normalized=image;
  if(dx||dy||width!==W||ht!==H){
   if(x0===0||y0===0||x1===W-1||y1===H-1)continue;
   normalized=new Uint8Array(width*ht*4);
   for(let idx=0;idx<normalized.length;idx+=4){
    normalized[idx]=RGB[0];normalized[idx+1]=RGB[1];normalized[idx+2]=RGB[2];normalized[idx+3]=255;
   }
   for(let y=0;y<H;y++)normalized.set(image.subarray(y*W*4,(y+1)*W*4),4*((y+dy)*width+dx));
  }
  const r=avgCandidate(create,alphabet,list,normalized,width,ht,{...options,shift:dx,original:W},[p]);
  if(r.why==='tie'||r.why==='budget')return r;
  if(!r.text)continue;
  if(result.text&&r.text!==result.text)return {text:null,why:'tie',calls:r.calls};
  r.pose[2]-=dx;r.pose[3]-=dy;r.risk=r.risk||!!result.risk;r.after=r.after||!!result.after;result=r;
 }
 return result;
}


 let size=0;
 const list=faces.map((face,ordinal)=>{
  const id=N+':'+ordinal+':'+face+':'+mode;
  if(indexBank&&indexBank.get){
   const saved=indexBank.get(id);
   if(saved){
    if(saved.face!==face||saved.bank!==ordinal*letters.length||saved.cols.length!==SX*letters.length||saved.middle.length!==MW*(NY+1)*letters.length)throw Error('cache mismatch');
    size+=saved.cols.byteLength+saved.middle.byteLength;return saved;
   }
  }
  const f=palette(factory,letters,face);
  f.bank=ordinal*letters.length;size+=indexInk(f,letters.length);
  delete f.data;delete f.thresholds;
  if(indexBank&&indexBank.put)indexBank.put(id,f);
  return f;
 });
 return {size:size+2*SX*(NY+1)*MAXCACHE,get missed(){return misses;},read:(image,width,height,opts)=>recoverAverage(ctx,letters,list,image,width,height,opts)};
}
function getReader(factory,letters,faces,sizes=[24,28,36],indexBank=null){
 if(!letters.length||letters.length>8000||new Set(letters).size!==letters.length||!faces.length)throw Error('invalid glyph set');
 const canvas=factory(728,200),ctx=canvas.getContext('2d');
 let models=[],theme=null,bytes=0,inits=0;
 function read(image,width,height,opts={}){
  if(width<80||width>700||height<45||height>164||image.length!==width*height*4)return {text:null,why:'size'};
  const matched=themes.find(t=>t[0].every((c,k)=>Math.abs(image[k]-c)<=MAXT));
  if(!matched)return {text:null,why:'color'};
  DITHER=0;for(let x=0;x<width;x++)for(const y of [0,height-1])for(let k=0;k<3;k++)DITHER=Math.max(DITHER,Math.abs(image[4*(x+width*y)+k]-matched[0][k]));if(DITHER>MAXT||DITHER<4)return {why:"boundary",text:null};
  const cold=theme!==matched;
  if(cold){
   models=[];theme=null;
   models=sizes.map(n=>makeWidth(factory,ctx,letters,faces,n,matched[0],matched[1],indexBank,themes.indexOf(matched)));
   bytes=models.reduce((n,m)=>n+m.size,0);theme=matched;inits++;
  }
  deadline=performance.now()+850;let out=null,calls=0;
  for(const m of models){
   const v=m.read(image,width,height,opts);calls+=v.calls||0;
   if(v.why==='tie'||v.why==='budget'||(v.text&&out&&out.text!==v.text))return {text:null,why:v.why==='budget'?'budget':'tie',cold};
   if(v.text){v.risk=v.risk||!!out?.risk;v.after=v.after||!!out?.after;out=v;}
  }
  if(!out)return {text:null,why:'none',cold,calls};
  const [font,p,x,y,mask,n]=out.pose;
  const margin=width-n*out.text.length;
  if((opts.maxMargin && margin>opts.maxMargin)||(opts.minMargin&&margin<opts.minMargin))return {text:null,why:'trim',cold,margin};
  return {text:out.text,why:'visible',font,p,x,y,n,cold,margin,calls,delta:DITHER,risk:out.risk,after:out.after};
 }
 return {read,get missed(){return models.reduce((s,v)=>s+v.missed,0);},get size(){return bytes;},get inits(){return inits;}};
}
module.exports={getReader};
