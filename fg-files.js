const labels={black:'黑色实心',white:'白色实心',blue:'蓝色实心',pixel:'方块马赛克'};
function filter(ctx,m){
 const {x,y,w,h,style,p}=m;
 if(style!=='pixel'){ctx.fillStyle={black:'#000',white:'#fff',blue:'#254fd3'}[style];ctx.fillRect(x,y,w,h);return}
 const img=ctx.getImageData(x,y,w,h),a=img.data;
 for(let j=0;j<h;j+=p)for(let i=0;i<w;i+=p){
  const end=Math.min(w,i+p),bottom=Math.min(h,j+p);let r=0,g=0,b=0,q=(end-i)*(bottom-j);
  for(let u=j;u<bottom;u++)for(let v=i;v<end;v++){
   const z=(u*w+v)*4;r+=a[z];g+=a[z+1];b+=a[z+2]
  }
  r=Math.floor(r/q);g=Math.floor(g/q);b=Math.floor(b/q);
  for(let u=j;u<bottom;u++)for(let v=i;v<end;v++){
   const z=(u*w+v)*4;a[z]=r;a[z+1]=g;a[z+2]=b;a[z+3]=255
  }
 }
 ctx.putImageData(img,x,y)
}
function applyAll(clear=true){
 const list=activity(),n=list.length;
 if(source){
  if(n){
   if(pixels===source)pixels=frame(source.width,source.height);
   const c=pixels.getContext('2d',{willReadFrequently:true});c.clearRect(0,0,pixels.width,pixels.height);c.drawImage(source,0,0);
   for(const m of list)filter(c,m)
  }else pixels=source;
 }
 if(clear){if(busy)cancel();resetResult();regions=[];if(current)current.result=null}
 txt('maskCount','已遮盖 '+n+' 处');$('undo').disabled=!n;$('savePic').disabled=!n;$('verifyMask').disabled=!n;
 $('maskList').replaceChildren();
 list.forEach((r,i)=>{
  const line=document.createElement('div'),desc=document.createElement('span'),del=document.createElement('button');
  desc.textContent=(i+1)+'　'+labels[r.style]+(r.style==='pixel'?' '+r.p+' px':'')+'　'+r.w+' × '+r.h;
  del.append(icon('close'));del.title='删除第 '+(i+1)+' 处';del.setAttribute('aria-label',del.title);del.className='mini';del.style.marginLeft='auto';
  del.onclick=()=>{list.splice(i,1);applyAll()};
  line.append(desc,del);$('maskList').appendChild(line)
 });
 draw();updateBox()
}
function addMask(v,force){
 if(!current)return;
 const r={...v,style:force||$('maskType').value,p:+$('brushSize').value};
 if(r.style==='pixel'&&(r.w<r.p||r.h<r.p)){tell('选区比方块还小，请扩大范围或使用实色');return}
 current.masks.push(r);current.box=box=null;applyAll()
}
bind('useBox',()=>{if(box)addMask(box)});
bind('protect',()=>{if(!box)return;switchTab(true);$('maskType').value='black';show('pixelOpts',false);addMask(box,'black')});
bind('undo',()=>{if(activity().length){activity().pop();applyAll()}});
$('maskType').onchange=()=>show('pixelOpts',$('maskType').value==='pixel');
$('brushSize').oninput=()=>txt('brushValue',$('brushSize').value+' 像素');
bind('verifyMask',()=>{
 const mask=activity().at(-1);if(!mask)return;
 const {x,y,w,h}=mask;switchTab(false);pick({x,y,w,h});resetParams();run()
});
bind('savePic',()=>{
 if(!activity().length)return;
 const name=current.name.replace(/\.[a-zA-Z0-9]{1,6}$/,'')+'-已打码.png',weak=activity().some(m=>m.style==='pixel');
 const src=pixels;src.toBlob(blob=>{
  if(!blob){tell('尺寸过大，无法导出');return}
  const link=document.createElement('a'),u=URL.createObjectURL(blob);link.href=u;link.download=name;document.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(u),30000);
  tell(weak?'已导出。方块可能保留文字，请勿用来遮盖隐私。':'已导出处理后的原尺寸图片')
 },'image/png')
});
function showFiles(){
 $('queue').replaceChildren();show('queue',files.length>1&&index>=0);show('back',index<0&&files.length>0);
 files.forEach((f,j)=>{
  const b=document.createElement('button'),s=document.createElement('span');s.textContent=(j+1)+'　'+f.name+(f.masks.length?' •':'');
  b.title=f.name;b.className=j===index?'active':'';b.setAttribute('aria-pressed',j===index);b.append(s);b.onclick=()=>loadFile(j);$('queue').append(b)
 });
 const active=$('queue').querySelector('.active');if(active&&!$('queue').hidden){const q=$('queue');q.scrollLeft+=active.getBoundingClientRect().left-q.getBoundingClientRect().left+(active.offsetWidth-q.clientWidth)/2}
 for(const e of document.querySelectorAll('[data-demo]'))e.classList.toggle('active',current?.demo===+e.dataset.demo);
}
function present(c,item,pos){
 if(busy)cancel();pointer=null;rev++;current=item;index=pos;
 if(pos>=0)lastFile=pos;
 source=pixels=c;regions=[];box=item.box||null;
 txt('fname',item.name);$('fname').title=item.name;txt('dims',c.width+' × '+c.height+' px');
 changeTool('select');showFiles();resetParams();
 if(item.params){for(let k of opts)if(k in item.params)$(k).value=item.params[k];updateMode()}
 resetResult();applyAll(false);resize();fit();
 if(item.regions){regions=item.regions;updateBox()}
 if(item.result)renderResult(item.result);
 if(pos>=0&&!item.visited&&!edit){findRows(false);item.regions=regions}
 item.visited=true;show('clearAll',true)
}
function remember(){
 if(current){current.box=box;current.params=Object.fromEntries(opts.map(id=>[id,$(id).value]));current.regions=regions;current.result=last}
}
async function useDemo(i){
 const ticket=++loaded,def=demos[i],im=new Image();
 im.src=def.uri;await im.decode();if(loaded!==ticket)return;
 let c;if(i===0)c=cinema(im);else{c=frame(im.width,im.height);c.getContext('2d',{willReadFrequently:true}).drawImage(im,0,0)}
 remember();present(c,{demo:i,box:def.box?makeBox(def.box):null,name:def.name,masks:[],params:i===2?{mode:platform?'deep':'phone',count:6}:{}},-1);
 if(i===1)regions=[{x:62,y:78,w:950,h:72},{x:62,y:190,w:950,h:72},{x:62,y:302,w:950,h:72},{x:62,y:414,w:950,h:72}];
 updateBox()
}
async function loadFile(j){
 if(j<0||j>=files.length)return;
 const item=files[j],ticket=++loaded;
 try{
  const b=await createImageBitmap(item.file,{imageOrientation:'from-image'});
  if(ticket!==loaded){b.close();return}
  if(b.width>32700||b.height>32700||b.width*b.height>36000000){b.close();throw Error('图片过大。请先截取感兴趣的部分，保留原始像素。')}
  let c=frame(b.width,b.height);const ctx=c.getContext('2d',{willReadFrequently:true});
  ctx.fillStyle='#fff';ctx.fillRect(0,0,b.width,b.height);ctx.drawImage(b,0,0);b.close();
  remember();present(c,item,j);
  if(!edit&&regions.length>1)tell('发现 '+regions.length+' 个可疑区域，可在识别面板中切换')
 }catch(err){
  if(ticket!==loaded)return;
  tell(err.message?.startsWith('图片过大')?err.message:'无法打开图片，请使用 PNG、JPEG、WebP、AVIF 或 BMP。');
  if(!item.visited){
   files.splice(j,1);if(index>j)index--;if(lastFile>j)lastFile--;
   if(lastFile>=files.length)lastFile=Math.max(0,files.length-1);
   showFiles();
   if(j<files.length&&!files[j].visited)loadFile(j)
  }
 }
}
function addFiles(bag){
 const good=Array.from(bag).filter(f=>/^image\/(png|jpeg|webp|bmp|avif)$/i.test(f.type)||!f.type&&/\.(png|jpe?g|webp|bmp|avif)$/i.test(f.name));
 if(!good.length){tell('请选择支持的图片文件');return}
 const ix=files.length;
 if(ix>=32){tell('一次最多 32 张，清空后再添加');return}
 if(ix+good.length>32)tell('超出 32 张的部分未载入')
 files.push(...good.slice(0,32-ix).map((file,j)=>({file,name:file.name||'粘贴的图片 '+(ix+j+1),masks:[]})));
 loadFile(ix)
}
for(const id of ['open','emptyopen'])bind(id,()=>$('file').click());
$('file').onchange=e=>{addFiles(e.target.files);e.target.value=''};
for(const e of document.querySelectorAll('[data-demo]'))e.onclick=()=>useDemo(+e.dataset.demo);
bind('back',()=>loadFile(lastFile));bind('clearAll',()=>{
 if(files.some(f=>f.masks.length)&&!confirm('清空所有图片和本页打码记录？原文件不会改变。'))return;
 loaded++;rev++;cancel();files=[];source=pixels=current=box=null;pointer=null;lastFile=0;index=-1;regions=[];txt('fname','尚未载入图片');txt('dims','');show('clearAll',false);showFiles();applyAll()
});
window.addEventListener('paste',e=>{
 if(e.clipboardData?.files.length){e.preventDefault();addFiles(e.clipboardData.files)}
});
bind('paste',async()=>{
 try{
  let items=await navigator.clipboard.read(),images=[];
  for(const entry of items){const mime=entry.types.find(x=>/^image\/(png|jpeg|webp|bmp)$/.test(x));if(mime)images.push(await entry.getType(mime))}
  if(images.length)addFiles(images);else tell('剪贴板里没有图片')
 }catch{tell('浏览器限制了剪贴板访问，请直接按 Ctrl+V 粘贴')}
});
let drag=0;
window.ondragenter=e=>{e.preventDefault();drag++;show('drop',true)};
window.ondragover=e=>e.preventDefault();window.ondragleave=e=>{e.preventDefault();drag=Math.max(0,drag-1);if(!drag)show('drop',false)};
window.ondrop=e=>{e.preventDefault();drag=0;show('drop',false);if(e.dataTransfer.files.length)addFiles(e.dataTransfer.files)};
resize();useDemo(0).catch(()=>tell('示例加载失败，请打开本地图片。'))
