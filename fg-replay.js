// Reuse the reference verifier with exact raster data from this machine's Skia bank.
let replayState=null;
async function backcheck(a,w,h,opt,g,progress){
 if(![8,10,12].includes(g.p)||g.noise<4||g.theme<0||w%g.p||h%g.p||w>700||h>164||w<80||h<45||opt.gap>0||
   !['auto','S',undefined].includes(opt.engine)||!catalog.S24_0)return null;
 const sizes=+opt.size?[+opt.size]:[24,28,36],faces=fontfiles.slice(0,3).filter(f=>!opt.font||opt.font==='auto'||opt.font===f);
 if(!faces.length||!sizes.every(n=>[24,28,36].includes(n))||!['auto',undefined,String(g.theme===2?235:20)].includes(opt.ink))return null;
 const tag=[sizes,faces,g.theme].join(':');
 if(tag!==replayState?.tag){
  progress('正在建立方块颜色索引…');
  replayState=null;
  const bank={},ordinal=new Map(Array.from(letters,(s,i)=>[s,i]));
  for(let n of sizes)for(let face of faces)bank[n+face]=await getSpec('S'+n+'_'+fontfiles.indexOf(face));
  const factory=(width,height)=>{
   const data=new Uint8ClampedArray(width*height*4);let bg,sign,theme=0;
   const ctx={
    fillRect(x,y,w,h){
     bg=this.fillStyle.match(/\d+/g).map(Number);sign=bg[1]>128?1:-1;theme=bg[1]===236?0:sign===1?1:2;
     new Uint32Array(data.buffer).fill((bg[0]|bg[1]<<8|bg[2]<<16|255<<24)>>>0)
    },
    fillText(str,x,y){
     const n=parseInt(this.font),d=bank[n+this.font.split('"')[1]];
     for(const c of str){
      let off=ordinal.get(c)*d.w*d.h;
      for(let j=0;j<d.h;j++)for(let i=0;i<d.w;i++){
       let l=x+d.l+i,t=y+d.t+j,o=d.pix[off++]*9+3*theme;
       if(l<0||l>=width||t<0||t>=height||!d.table[o+1]&&!d.table[o]&&!d.table[o+2])continue;
       let z=(t*width+l)*4;
       for(let k=0;k<3;k++){
        const v=d.table[o+k],den=Math.abs(bg[k]-(sign===1?20:235));
        data[z+k]-=sign*Math.round(v*(1-Math.abs(bg[k]-data[z+k])/den))
       }
      }
      x+=n
     }
    },
    getImageData(x,y,w,h){
     const d=new Uint8ClampedArray(w*h*4);
     for(let j=0;j<h;j++)d.set(data.subarray(((j+y)*width+x)*4,((j+y)*width+x+w)*4),j*w*4);
     return {data:d}
    }
   };
   return {getContext:()=>ctx,data:()=>data}
  };
  replayState={tag,reader:replayFactory(factory,letters,faces,sizes)}
 }
 progress('核对色差与重绘结果…');
 let r=replayState.reader.read(a,w,h);
 if(!r.text||r.p!==g.p||opt.count&&r.text.length!==+opt.count)return null;
 return {text:r.text,pitch:r.p,noise:r.delta,font:r.font,size:r.n,engine:'Skia 重绘',detail:'通过逐块重绘检查。色差可能掩盖笔画，首尾仍可能缺字。'}
}
