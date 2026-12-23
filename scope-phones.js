/* Offline, limited-scope, one-line point-grid matcher. Runs in a worker.
   Integer glyph placement with fractional advances. This is a hypothesis,
   never an authenticated transcript. No network, filesystem or image retention. */
async function readMobile(rgba,w,h,options={}) { return mobileSampleEngine(rgba,w,h,options||{}); }
const mobileSampleEngine = (() => {
  const features=/*INSERT_PACK*/{};
  const clamp=(v,l=0,h=255)=>Math.min(h,Math.max(l,v));
  const K=features.s.length, tables=new Map(); let pairs;
  async function inflate(s) {
    const data=Uint8Array.from(atob(s),c=>c.charCodeAt(0));
    const stream=new Blob([data]).stream().pipeThrough(new DecompressionStream('deflate'));
    return new Uint8Array(await new Response(stream).arrayBuffer());
  }
  async function setup(m){
    if(!pairs) {
      pairs=[];
      for(const [small,big,val] of features.seq){
        const lo=new Uint32Array((await inflate(small)).buffer);
        const hi=new Uint16Array((await inflate(big)).buffer);
        const q=await inflate(val),index=new Map();
        let key=0;
        for(let i=0;i<q.length;i++){key+=lo[i]+hi[i]*4294967296;index.set(key,q[i]/19)}
        pairs.push(index)
      }
    }
    const {n,up,lo,p}=m;
    if(tables.has(n))return tables.get(n);
    const raw=await inflate(m.code);const D=n*(up+lo+1);
    if(raw.length!==D*K)throw Error('手机特征表长度异常');
    const col=new Uint8Array((D+1)*K);
    for(let i=0;i<K;i++){
      let j=i*D;
      for(let t=i;t<D*K;t+=K)col[t]=raw[j++];
    }
    const out={col,D,chroma:new Map()};
    tables.set(n,out);return out;
  }
  function getGrid(pix,w,h){
    const X=new Float64Array(w),Y=new Float64Array(h);
    for(let y=0;y<h;y++)for(let x=0;x<w;x++) {
      const i=(y*w+x)*4,j=pix[i+1];if(pix[i+3]<242)return null;
      if(x){const a=Math.abs(j-pix[i-3]);if(a>=15)X[x]+=Math.sqrt(a);}
      if(y){const b=Math.abs(j-pix[i-4*w+1]);if(b>=15)Y[y]+=Math.sqrt(b);}
    }
    function vote(A,p){
      const q=new Float64Array(p);let total=0;
      for(let i=1;i<A.length;i++){q[i%p]+=A[i];total+=A[i];}
      const peak=Math.max(...q);
      return [q.indexOf(peak),peak/(total||1)];
    }
    let best={v:0};
    for(let p=5;p<=48;p++){
      const [x,rx]=vote(X,p),[y,ry]=vote(Y,p);
      const v=rx+ry-2/p;
      if(v>best.v)best={v,p,x,y,rx,ry};
    }
    return best.v>1.10&&best.rx>.5&&best.ry>.5?best:null;
  }
  function measure(pix,w,h,g){
    const {p}=g,margin=Math.floor(p*.23);
    const x0=g.x>p*.45?g.x-p:g.x,y0=g.y>p*.45?g.y-p:g.y;
    const nx=Math.floor((w-x0+p*.55)/p),ny=Math.floor((h-y0+p*.55)/p);
    const cells=[],bars=[[],[],[]];
    for(let iy=0;iy<ny;iy++)for(let ix=0;ix<nx;ix++){
      const x=ix*p+x0,y=iy*p+y0;
      const a=[[],[],[]];
      for(let v=Math.max(0,y+margin);v<Math.min(h,y+p-margin);v+=2)
        for(let u=Math.max(0,x+margin);u<Math.min(w,x+p-margin);u+=2){
          const k=4*(v*w+u);
          for(let c=0;c<3;c++)a[c].push(pix[k+c]);
        }
      const rgb=a.map((q,c)=>{q.sort((r,s)=>r-s);const v=q[q.length>>1];bars[c].push(v);return v;});
      cells.push({ix,iy,x,y,rgb});
    }
    const bg=bars.map(q=>q.sort((r,s)=>r-s)[Math.floor(q.length*.65)]),green=bg[1]-bg[0]>40&&bg[1]-bg[2]>62;
    const lum=u=>.299*u[0]+.587*u[1]+.114*u[2],lbg=green?194:lum(bg);
    const fg=green?20:20;
    if(!Number.isFinite(lbg)||lbg<150||green&&(Math.abs(bg[0]-149)>18||Math.abs(bg[1]-236)>18||Math.abs(bg[2]-105)>18))return null;
    let v=0,v2=0,count=0;const mask=[];
    for(const o of cells){
      const c=o.rgb,y=lum(c),cb=(c[2]-y)*.564+128,cr=(c[0]-y)*.713+128;
      o.Y=clamp(Math.round(255*(lbg-y)/(lbg-fg)));o.C=clamp(Math.round(255*(y<34?(cr-95.25)/29:(cb+cr-173.8)/72.8)));
      if(o.Y>20){v+=Math.abs(o.Y-o.C);count++;}
      v2+=(o.Y-o.C)**2;
      if(o.Y>32)mask.push(o);
    }
    if(mask.length<4||Math.max(...mask.map(o=>o.Y))<166||mask.length>cells.length*.7)return null;
    if(y0<0&&mask.some(c=>c.iy>=3)&&mask.every(c=>c.iy<=3)){for(let j=mask.length-1;j>=0;j--)if(mask[j].iy===0)mask.splice(j,1);}
    if(mask.length<4)return null;
    const bounds=['x','y'].flatMap(k=>[Math.min(...mask.map(o=>o[k])),Math.max(...mask.map(o=>o[k]))]);
    if(bounds[3]-bounds[2]>2*p||bounds[3]===bounds[2]||bounds[1]-bounds[0]<2*p)return null;
    const diff=v/(count||1),colored=green&&(diff>17||Math.sqrt(v2/cells.length)>9);
    return {cells,nx,ny,x0,y0,bounds,green,colored,diff};
  }
  function lookup(s,kind){
    const t=new Float32Array(256*32);
    for(let z=0;z<256;z++){
      const obs=z/255;
      for(let j=0;j<32;j++){
        const u=j/31,sd=s*(kind?.88+.24*u+Math.min(.35,Math.max(u-.65,0)*1.1): .55+.45*Math.min(1,Math.min(u,1-u)*5));
        let r=obs-j/31;
        if(kind&&obs<.025&&r<0)r=Math.min(r+.029,0);
        const a=-.5*(r/sd)**2;
        t[z*32+j]=-(kind?.76:1)*Math.log(.947*Math.exp(a)+.046*Math.exp(a/9)+.007*Math.exp(a/49)+.000001);
      }
    }
    return t;
  }
  function run(m,F,g,v,w,h,options){
    const {p,n,up,lo}=m,{col,D,chroma}=F;
    const {colored,green,cells,nx,ny,x0,y0,bounds,diff}=v;
    const [left,right,top,bottom]=bounds;
    const given=Number(options.count)||0;
    const TY=lookup(colored?.039:.023,false),TC=lookup(diff<45?.067:.085,true);
    const pos=(x,y)=>x<0||x>=n||y< -up||y>lo?D:(y+up)*n+x;
    const prior=features.lp;
    function getC(x,y,ax,ay){
      const sig=(x+64)*1024+(y+64)*4+(ax<<1)+ay;
      if(chroma.has(sig))return chroma.get(sig);
      const weights=[1,1,3,3],dots=new Float32Array(K),ret=new Uint8Array(K);
      const lut=new Float32Array(32);for(let t=0;t<32;t++)lut[t]=31*(t/31)**1.13;
      for(let i=0;i<4;i++)for(let j=0;j<4;j++){
        const k=K*pos(x+(i-2)*(1-2*ax),y+(j-2)*(1-2*ay));
        if(k===D*K)continue;
        const weight=weights[i]*weights[j];
        for(let t=0;t<K;t++)dots[t]+=weight*lut[col[k+t]];
      }
      for(let t=0;t<K;t++)ret[t]=Math.round(dots[t]/64);
      if(chroma.size>13000)chroma.clear();
      chroma.set(sig,ret);return ret;
    }
    let costs=new Float32Array(K);
    const M=560;
    let pmass=0;for(let i=0;i<M;i++)pmass+=Math.exp(-prior[i]);
    const mass=Math.log(pmass);
    const cheapMap=new Map(),fullMap=new Map();
    const getKey=(x,y,end)=>((y+128)*4096+x+128)*256+end;
    function score(x,y,end,full=false,parity=0){
      const cache=full?fullMap:cheapMap;
      const key=getKey(x,y,end)*4+parity;
      if(cache.has(key))return cache.get(key);
      const k=full?K:M;
      costs.fill(0,0,k);let base=0,touched=0;
      for(let i=Math.max(0,Math.ceil((x-x0)/p));i<Math.min(nx,end);i++)
        for(let j=Math.max(0,Math.ceil((y-up-y0)/p));j<=Math.min(ny-1,Math.floor((y+lo-y0)/p));j++){
          const c=cells[j*nx+i],a=c.x-x,b=c.y-y;
          const s=pos(a,b)*K,r=c.Y*32,z=c.C*32;
          base+=TY[r];
          if(colored){
            const CC=getC(a,b,(i*p+(parity&1))&1,(j*p+(parity>>1))&1);
            base+=TC[z];
            for(let t=0;t<k;t++)costs[t]+=TY[r+col[s+t]]+TC[z+CC[t]];
          }else for(let t=0;t<k;t++)costs[t]+=TY[r+col[s+t]];
          touched++;
        }
      let min=1e9,best=1e9,sum=0;
      for(let i=0;i<k;i++){const a=costs[i]+prior[i];if(a<min)min=a;if(costs[i]<best)best=costs[i];}
      for(let i=0;i<k;i++){const z=min-costs[i]-prior[i];if(z> -18)sum+=Math.exp(z);}
      let value=min-Math.log(sum)-base+(full?0:mass);
      if(touched<3)value+=14;
      if(!full){cache.set(key,value);return value;}
      const candidates=[];
      for(let i=0;i<K;i++)if(costs[i]+prior[i]<min+12)candidates.push({i,v:costs[i]+prior[i],err:costs[i]});
      candidates.sort((a,b)=>a.v-b.v);
      const item={value,best,base,k:touched,choices:candidates.slice(0,28),gap:candidates[1]?candidates[1].v-candidates[0].v:12};
      cache.set(key,item);return item;
    }
    const minL=given||Math.max(3,Math.floor((right-left)/(n+1))+1);
    const maxL=given||Math.min(20,Math.ceil((right-left)/(n-3))+2);
    const patterns=new Map();
    const steps=new Set([m.advance,n,n+1.1,n-.7]);
    for(let i=-13;i<=13;i++)steps.add(m.advance+i/10);
    for(const step of steps)for(const frac of [0,.14,.29,.5,.69,.85]){
      const starts=Array.from({length:maxL+1},(_,j)=>Math.floor(j*step+frac+1e-5));
      const id=starts.join();
      const pen=.80*Math.abs(step-m.advance)+.1*Math.abs(frac-.14);
      if(!patterns.has(id)||pen<patterns.get(id).pen)patterns.set(id,{starts,step,frac,pen});
    }
    const possible=[],levels=[0];
    if(colored&&p===19)levels.push(1,2,3);
    const minY=Math.max(bottom-lo,-1),maxY=Math.min(top+up,h+up/2);
    const minX=Math.max(left-2*n+1,x0-p+1),maxX=left;
    const trim=()=>{possible.sort((a,b)=>a.v-b.v);possible.length=Math.min(possible.length,280);};
    let cutoff=1e9;
    for(let y=minY;y<=maxY;y++){
      for(let x=minX;x<=maxX;x++){
        for(const shape of patterns.values()){
          const s=shape.starts;
          if(x+s[maxL]<=right||x+s[minL-1]>right+n+1)continue;
          let val=shape.pen;
          for(let j=0;j<maxL;j++){
            const end=Math.ceil((x+s[j+1]-x0)/p);
            val+=score(x+s[j],y,end);
            if(x+s[j+1]<=right)continue;
            if(x+s[j+1]>(w+p*.45))break;
            if(j+1>=minL&&val<cutoff){
              possible.push({x,y,shape,L:j+1,v:val});
              if(possible.length>2400){trim();cutoff=possible[possible.length-1].v;}
            }
            if(x+s[j+1]>right+n+1)break;
          }
        }
      }
    }
    if(!possible.length)return null;
    trim();
    const poses=[],seen=new Set();
    for(const row of possible){
      const {x,y,shape,L}=row,s=shape.starts,end=Math.ceil((x+s[L]-x0)/p);
      const key=x+'|'+y+'|'+s.slice(0,L).join()+'|'+end;
      if(seen.has(key))continue;
      seen.add(key);
      for(const parity of levels){
        const chars=[];
        let val=shape.pen;
        for(let j=0;j<L;j++){
          const item=score(x+s[j],y,Math.ceil((x+s[j+1]-x0)/p),true,parity);
          chars.push(item);val+=item.value;
        }
        poses.push({chars,L,x,y,shape,parity,score:val});
      }
      if(seen.size>=90)break;
    }
    poses.sort((a,b)=>a.score-b.score);
    if(!poses.length)return null;
    function decode(item){
      let seq=[{ids:[],v:0}];
      for(const c of item.chars){
        let row=[];
        for(const old of seq){
          const start=old.ids[old.ids.length-1];
          for(const choice of c.choices){
            const l=old.ids.length,bi=start*4096+choice.i,tri=old.ids[l-2]*16777216+bi;
            let reward=l?(pairs[0].get(bi)||0):0;
            if(l>=2){
              let v=pairs[1].get(tri);
              if(v)reward=Math.max(reward*.93,.20*reward+.80*v+.42)
            }
            if(l>=3){
              let v=pairs[2].get(old.ids[l-3]*68719476736+tri);
              if(v)reward=Math.max(reward,.15*reward+.85*v+.78)
            }
            row.push({v:old.v+choice.v-.94*reward,ids:old.ids.concat(choice.i)});
          }
        }
        row.sort((a,b)=>a.v-b.v);seq=row.slice(0,48);
      }
      const [best]=seq;
      const arr=item.chars.map((c,j)=>c.choices.find(q=>q.i===best.ids[j]));
      const v=best.v+item.shape.pen-item.chars.reduce((s,c)=>s+c.base,0);
      return {item,seq,arr,ids:best.ids,v};
    }
    const stack=poses.slice(0,20).map(decode).sort((a,b)=>a.v-b.v);
    const cur=stack[0],it=cur.item;
    let sum=0,total=0;
    for(const c of cur.arr)sum+=c.err;
    for(const c of it.chars)total+=c.k;
    const err=sum/Math.max(1,total),fit=-cur.v/it.L;
    const dbg={x:it.x,y:it.y,advance:it.shape.step,parity:it.parity,count:it.L,
      fit,err,grid:g.v,raw:cur.ids.map(i=>features.s[i]).join(''),gap:it.chars.map(c=>+c.gap.toFixed(2)),colored};
    const all=stack.flatMap(row=>row.seq.map(s=>({ids:s.ids,v:s.v-row.seq[0].v+row.v-cur.v,offset:Math.round((it.x-row.item.x)/m.advance)})));
    const parts=[];
    for(let j=0;j<it.L;j++){
      const c=it.chars[j],choice=cur.arr[j],id=choice.i;
      const alt=all.reduce((v,u)=>u.ids[j+u.offset]!==id?Math.min(v,u.v):v,1e5);
      const noInk=c.base<5;
      const agree=choice.v<=c.choices[0].v+.6&&choice.err<=c.best+1.9;
      const near=c.choices.some(k=>k.i!==id&&k.err<=choice.err+.42);const ok=!noInk&&((agree&&alt>=2.28&&(!near||alt>=5.2)&&(c.gap>=3.0||alt>=4.8))||(alt>=3.9&&choice.err<=c.best+1.25))&&choice.err<=Math.max(8,c.k*(colored?2.1:1.25));
      parts.push(ok?features.s[id]:'□');
    }
    const partial=parts.join(''),retained=parts.filter(c=>c!=='□').length;
    const limit=colored?(retained<.8*it.L?.63:1.02):.65;
    const good=err<=limit&&fit>(colored?11:7)&&retained>=Math.max(2,it.L*.3);
    return {good,partial:good?partial:'',retained,dbg};
  }
  return async function readMobile(rgba,w,h,options={}){
    const fail=(detail,extra={})=>({text:'',partial:'',detail,...extra});
    if(w<80||h<30||w>2100||h>310||rgba.length!==w*h*4)return fail('采点模式需要原尺寸的一行文字。');
    const grid=getGrid(rgba,w,h);
    if(!grid||![16,19].includes(grid.p))return fail('没有识别到 16 或 19 像素的固定采点网格。');
    const m=grid.p===16?features.mi:features.op;
    const named=String(options.font||'auto').toLowerCase();
    if((+options.pitch&&+options.pitch!==m.p)||(+options.size&&+options.size!==m.n)||
       (named!=='auto'&&!named.includes(m.name.toLowerCase())))
      return fail('网格与所选的手机字形参数不一致。');
    if(+options.count&&(!Number.isInteger(+options.count)||+options.count<3||+options.count>20))return fail('采点模式支持 3 到 20 个字。');
    const v=measure(rgba,w,h,grid);
    if(!v)return fail('采样点太少或混入多行，请只框一行，保留完整色块。');
    if(typeof DecompressionStream==='undefined')return fail('需要支持本地解压的新版浏览器。');
    options.onProgress?.('正在匹配 '+m.name+' 单行采样特征');
    const F=await setup(m);
    const r=run(m,F,grid,v,w,h,options);
    const meta={font:m.name,size:m.n,pitch:m.p,count:r?.dbg.count||0};
    
    if(!r?.good)return fail('该行和手机采样特征不够吻合，未给出文字。',meta);
    const leftRisk=!+options.count&&r.dbg.x>=.96*m.n,rightRisk=!+options.count&&w-r.dbg.x-r.dbg.advance*r.dbg.count>=1.1*m.n;
    const full=!r.partial.includes('□')&&!leftRisk&&!rightRisk;
    return {...meta,guess:r.partial.includes('□')?r.dbg.raw:'',text:full?r.partial:'',partial:full?'':r.partial,detail:'手机采点推测 · '+m.name+' '+m.n+' 像素。'+(full?'需对照原图核实。':(r.partial.includes('□')?'□ 表示读法不确定，首尾可能漏字。':'仅推测可见片段，首尾可能漏字。'))};
  };
})();
