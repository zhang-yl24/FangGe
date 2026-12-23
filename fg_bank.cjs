// Skia atlas compiler. Invoked by fg_bank.py, writes one header and raw indices.
'use strict';
const {createCanvas}=require('@napi-rs/canvas');
const chars=require('fs').readFileSync(0,'utf8');
const faces=['Microsoft YaHei','SimHei','DengXian'];
const themes=[[149,236,105,20],[255,255,255,20],[31,31,31,235]];
const f=Number(process.argv[2]),n=Number(process.argv[3]);
{
 const l=-1,t=-({24:21,28:24,36:31})[n],w=n+2,h=-t+({24:5,28:6,36:7})[n],table=[],lookup=new Map();
 const out=new Uint16Array(w*h*chars.length);
 for(let start=0;start<chars.length;start+=24*12){
  const end=Math.min(start+24*12,chars.length),ims=themes.map(([r,g,b,a])=>{
    const c=createCanvas(1152,576),ctx=c.getContext('2d');ctx.font=n+'px "'+faces[f]+'"';
    ctx.fillStyle='rgb('+[r,g,b].join(',')+')';ctx.fillRect(0,0,c.width,c.height);
    ctx.fillStyle='rgb('+[a,a,a].join(',')+')';
    for(let j=0;j<end-start;j++)ctx.fillText(chars[start+j],48*(j%24)+6,48*Math.floor(j/24)+38);
    const u=ctx.getImageData(0,0,c.width,c.height).data;c.width=1;return u;
  });
  for(let i=0;i<end-start;i++)for(let y=0;y<h;y++)for(let x=0;x<w;x++){
    const p=(((i/24|0)*48+y+t+38)*1152+(i%24)*48+x+l+6)*4;
    const key=ims[0][p]+ims[0][p+1]*256+ims[0][p+2]*65536+ims[1][p+1]*16777216+ims[2][p+1]*4294967296;
    let code=lookup.get(key);
    if(code===undefined){code=lookup.size;lookup.set(key,code);for(let j=0;j<3;j++)for(let k=0;k<3;k++)table.push(Math.abs(themes[j][k]-ims[j][p+k]));}
    out[((i+start)*h+y)*w+x]=code;
  }
 }
 let a=lookup.size<=256?Uint8Array.from(out):out;
 process.stdout.write(JSON.stringify({n,f,w,h,l,t,k:chars.length,b:a.BYTES_PER_ELEMENT,table})+'\n');
 process.stdout.write(Buffer.from(a.buffer));
}
