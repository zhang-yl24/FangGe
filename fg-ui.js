'use strict';
const platform=globalThis.fanggeLocal||null,fastPhone=@@FAST@@;
const $=id=>document.getElementById(id),demos=@@DEMOS@@,pic=$('view'),view=pic.getContext('2d');
const ico={
 scan:'M3 8V4a1 1 0 0 1 1-1h4M16 3h4a1 1 0 0 1 1 1v4M21 16v4a1 1 0 0 1-1 1h-4M8 21H4a1 1 0 0 1-1-1v-4M7 12h10M12 7v10',
 mask:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
 shield:'M12 2l8 3v7c-.4 5-4 8-8 10-4-2-7.6-5-8-10V5zM8.7 12l2.3 2.3 4.7-5',
 help:'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0M9 9a3 3 0 1 1 5 2.2c-1.3 1-2 1-2 3M12 17h.01',
 open:'M3 16v3a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-3M12 16V3M7 8l5-5 5 5',
 paste:'M8 4H5a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V6a2 2 0 0 0-2-2h-3M8 2h8v5H8zM8 12h8M8 16h5',
 box:'M3 3h5v5H3zM16 3h5v5h-5zM3 16h5v5H3zM16 16h5v5h-5zM8 5.5h8M8 18.5h8M5.5 8v8M18.5 8v8',
 move:'M12 2v20M2 12h20M9 5l3-3 3 3M9 19l3 3 3-3M5 9l-3 3 3 3M19 9l3 3-3 3',
 minus:'M5 12h14',plus:'M5 12h14M12 5v14',fit:'M8 3H3v5M16 3h5v5M3 16v5h5M21 16v5h-5M7 8h10v8H7z',
 trash:'M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7M14 10v7',back:'M20 12H4M10 6l-6 6 6 6',
 settings:'M3 6h4M11 6h10M7 4h4v4H7zM3 17h10M17 17h4M13 15h4v4h-4z',
 down:'M6 9l6 6 6-6',type:'M4 7V4h16v3M12 4v16M8 20h8',copy:'M8 8h12v13H8zM4 16H3V3h12v1',
 info:'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0M12 11v6M12 7h.01',
 undo:'M3 9h12a6 6 0 0 1 0 12h-4M9 3L3 9l6 6',download:'M12 3v13M7 11l5 5 5-5M3 16v5h18v-5',
 close:'M5 5l14 14M5 19L19 5',stop:'M5 5h14v14H5z',eye:'M2 12Q12 -4 22 12Q12 28 2 12M15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0'
};
function icon(s){const e=document.createElementNS('http://www.w3.org/2000/svg','svg');e.setAttribute('viewBox','0 0 24 24');e.setAttribute('class','ic');e.setAttribute('aria-hidden','true');const p=document.createElementNS(e.namespaceURI,'path');p.setAttribute('d',ico[s]);e.appendChild(p);return e}
document.querySelectorAll('[data-i]').forEach(el=>el.prepend(icon(el.dataset.i)));
const txt=(id,v)=>$(id).textContent=v,show=(id,b)=>$(id).hidden=!b,bind=(id,f)=>$(id).onclick=f;
let notification;function tell(s){txt('toast',s);show('toast',true);clearTimeout(notification);notification=setTimeout(()=>show('toast',false),3500)}
const clamp=(x,l,r)=>Math.min(Math.max(x,l),r);
const opts=['mode','count','size','pitch','font','noise','engine','ink','gap'];
let files=[],index=-1,lastFile=0,current=null,source=null,pixels=null,box=null,regions=[],edit=false,busy=false,tool='select',scale=1,dx=0,dy=0,vw=1,vh=1,pointer=null,press=false,last=null,worker=null,rev=0,job=0,loaded=0;
const makeBox=v=>({x:v[0],y:v[1],w:v[2],h:v[3]});
const activity=()=>current?.masks||[];
const rect=()=>box||{x:0,y:0,w:source.width,h:source.height};
const compare=(a,b)=>a&&b&&['x','y','w','h'].every(s=>a[s]===b[s]);
const action=(el,i,s)=>el.replaceChildren(icon(i),document.createTextNode(s));
function draw(){
 let d=window.devicePixelRatio||1;view.setTransform(d,0,0,d,0,0);view.clearRect(0,0,vw,vh);
 if(!source)return;
 let w=source.width*scale,h=source.height*scale;
 view.save();view.shadowBlur=16;view.shadowColor='#00000065';view.shadowOffsetY=4;view.fillStyle='#fff';view.fillRect(dx,dy,w,h);view.restore();
 view.imageSmoothingEnabled=scale<1||(current?.demo===0&&scale<1.5);view.imageSmoothingQuality='high';
 view.drawImage(pixels,dx,dy,w,h);
 const area=pointer?.box||box;
 if(area&&(!edit||pointer?.box||(!activity().length&&box))){
  const x=dx+area.x*scale,y=dy+area.y*scale,m=area.w*scale,n=area.h*scale;
  view.save();view.strokeStyle='#ed4c21';view.lineWidth=2;view.strokeRect(x,y,m,n);
  if(edit&&pointer?.box){view.fillStyle='rgba(13,30,63,.4)';view.fillRect(x,y,m,n)}
  for(const a of [x,x+m])for(const b of [y,y+n]){
   view.fillStyle='white';view.fillRect(a-4,b-4,8,8);view.strokeRect(a-4,b-4,8,8)
  }
  view.restore();
 }
 txt('zoom',Math.round(scale*100)+'%')
}
function fit(){
 if(!source)return;
 scale=Math.min((vw-(vw<500?32:74))/source.width,(vh-(vw<500?64:94))/source.height,current.demo===0?1.2:current.demo===2?1.65:2.1);
 scale=Math.max(.012,scale);dx=(vw-source.width*scale)/2;dy=(vh-source.height*scale)/2-6;draw()
}
function resize(){
 const v=pic.getBoundingClientRect(),d=window.devicePixelRatio||1;
 if(vw===v.width&&vh===v.height)return;
 vw=v.width;vh=v.height;pic.width=Math.round(vw*d);pic.height=Math.round(vh*d);fit()
}
new ResizeObserver(resize).observe($('stage'));
function narrowPan(){
 if(!source)return;
 dx=clamp(dx,42-scale*source.width,vw-42);dy=clamp(dy,42-scale*source.height,vh-42)
}
function zoomAt(f,x=vw/2,y=vh/2){
 if(!source)return;
 const r=clamp(scale*f,.01,18)/scale;scale*=r;dx=x-(x-dx)*r;dy=y-(y-dy)*r;narrowPan();draw()
}
function changeTool(id){
 tool=id;pic.classList.toggle('move',id==='move'||press);for(let s of ['move','select'])$(s).classList.toggle('active',s===id)
}
bind('move',()=>changeTool('move'));bind('select',()=>changeTool('select'));
bind('plus',()=>zoomAt(1.25));bind('minus',()=>zoomAt(.8));bind('fit',fit);
pic.onwheel=e=>{if(!source)return;e.preventDefault();zoomAt(Math.exp(-Math.sign(e.deltaY)*.17),e.offsetX,e.offsetY)};
function point(e){
 const b=pic.getBoundingClientRect(),x=e.clientX-b.left,y=e.clientY-b.top;
 return {x,y,u:clamp(Math.round((x-dx)/scale),0,source.width),v:clamp(Math.round((y-dy)/scale),0,source.height)}
}
function corner(s){
 if(!box||edit)return null;
 for(let x of [box.x,box.x+box.w])for(let y of [box.y,box.y+box.h]){
  if(Math.abs(dx+x*scale-s.x)<10&&Math.abs(dy+y*scale-s.y)<10)return {u:x===box.x?box.x+box.w:box.x,v:y===box.y?box.y+box.h:box.y}
 }
 return null
}
pic.onpointerdown=e=>{
 if(!source||pointer||e.button>1)return;e.preventDefault();pic.focus({preventScroll:true});
 const z=point(e),pan=tool==='move'||press||e.button===1;
 pointer={id:e.pointerId,start:pan?z:corner(z)||z,ox:dx,oy:dy,pan};
 pic.setPointerCapture(e.pointerId);if(pan)pic.classList.add('pan')
};
pic.onpointermove=e=>{
 if(!source)return;const q=point(e);
 if(!pointer){pic.style.cursor=press||tool==='move'?'grab':corner(q)?'nwse-resize':'crosshair';return}
 if(pointer.id!==e.pointerId)return;
 const s=pointer.start;
 if(pointer.pan){dx=pointer.ox+q.x-s.x;dy=pointer.oy+q.y-s.y;narrowPan()}
 else{pointer.box={x:Math.min(q.u,s.u),y:Math.min(q.v,s.v),w:Math.abs(q.u-s.u),h:Math.abs(q.v-s.v)}}
 draw()
};
function endPointer(e){
 if(!pointer||pointer.id!==e.pointerId)return;
 const q=pointer;pointer=null;pic.classList.remove('pan');
 if(pic.hasPointerCapture(e.pointerId))pic.releasePointerCapture(e.pointerId);
 if(e.type==='pointerup'&&q.box&&q.box.w>=3&&q.box.h>=3){
  if(edit)addMask(q.box);else pick(q.box)
 }
 draw()
}
pic.onpointerup=pic.onpointercancel=pic.onlostpointercapture=endPointer;
window.addEventListener('keydown',e=>{
 if($('guide').open||/INPUT|SELECT|TEXTAREA/.test(e.target.tagName))return;
 if(e.key===' '&&e.target.tagName!=='BUTTON'){press=true;changeTool(tool);e.preventDefault()}
 if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='z'&&edit){e.preventDefault();$('undo').click()}
 if(e.key==='Escape'){if(busy)cancel();else if(!edit)pick(null)}
 if(e.key==='Enter'&&!busy&&!edit&&source&&e.target.tagName!=='BUTTON')run()
});
window.addEventListener('keyup',e=>{if(e.key===' '){press=false;changeTool(tool)}});
window.addEventListener('blur',()=>{press=false;changeTool(tool)});
function resetResult(){
 last=null;show('guess',false);show('uncertain',false);txt('guessText','');show('truth',false);show('answer',false);show('copy',false);show('protect',false);show('meta',false);show('readText',false);show('placeholder',true);$('output').className='idle';txt('readText','');txt('meta','');txt('truth','');
 txt('status',!source?'请先打开图片':current.demo===0?'点击「开始识别」读出片名':current.demo!=null?'点击「开始识别」测试所选区域':box?'选区已就绪，可以开始识别':'请框选一行，或直接识别单行图')
}
function updateBox(){
 const ok=!!box,ex=!!source;show('empty',!ex);show('selectionLabel',ex);show('previewPane',ex);show('clearBox',ok);
 txt('position',box?'选区 '+box.w+' × '+box.h:'');$('useBox').disabled=!ok;$('run').disabled=!ex;$('autoPick').disabled=!ex;
 if(!ex){show('regionBox',false);$('regionBox').replaceChildren();txt('zoom','—');$('preview').getContext('2d').clearRect(0,0,500,110);return}
 const preview=$('preview'),pc=preview.getContext('2d'),b=rect(),r=Math.min(500/b.w,110/b.h);
 pc.fillStyle='#f5f5f2';pc.fillRect(0,0,500,110);pc.imageSmoothingEnabled=r<1;pc.drawImage(pixels,b.x,b.y,b.w,b.h,(500-b.w*r)/2,(110-b.h*r)/2,b.w*r,b.h*r);
 txt('selectionLabel',edit?'拖动框选，添加一处遮盖':box?'拖动四角调整范围 · 重新框选可换行':current.demo==null?'框选一行，也可以直接识别单行图':'拖动框选一行，或直接识别');
 $('regionBox').replaceChildren();show('regionBox',regions.length>1);
 if(regions.length>1)regions.forEach((r,i)=>{let bn=document.createElement('button');bn.textContent='区域 '+(i+1);bn.className=compare(box,r)?'chosen':'';bn.onclick=()=>pick(r);$('regionBox').append(bn)})
}
function pick(v,keep=false){
 if(!source)return;
 if(busy)cancel();box=v;current.box=v;
 if(!keep){resetResult();current.result=null}
 updateBox();draw()
}
function switchTab(m){
 if(busy)cancel();edit=m;show('maskPane',m);show('readPane',!m);
 for(const id of ['readTab','maskTab']){
  const on=(id==='maskTab')===m;$(id).classList.toggle('active',on);$(id).setAttribute('aria-pressed',on)
 }
 changeTool('select');updateBox();draw()
}
bind('readTab',()=>switchTab(false));bind('maskTab',()=>switchTab(true));
bind('help',()=>$('guide').showModal());bind('closeHelp',()=>$('guide').close());
bind('guess',()=>{show('uncertain',$('uncertain').hidden);txt('guess',$('uncertain').hidden?'查看推测':'收起推测')});
bind('clearBox',()=>pick(null));bind('answer',()=>{show('truth',$('truth').hidden);txt('answer',$('truth').hidden?'对照原文':'收起原文')});
function finishBusy(){
 busy=false;action($('run'),'scan','开始识别');$('run').classList.remove('busy')
}
let controller=null;
function cancel(){
 if(controller){controller.abort();controller=null}
 job++;if(worker){worker.terminate();worker=null}
 finishBusy();resetResult()
}
function newWorker(){
 if(worker)return;
 const url=URL.createObjectURL(new Blob([$('engineSource').textContent],{type:'text/javascript'}));
 worker=new Worker(url);URL.revokeObjectURL(url);
 worker.onerror=()=>{cancel();tell('本地识别组件未启动，请用最新版 Chrome 或 Edge 打开。')};
 worker.onmessage=({data:v})=>{
  if(v.id!==job)return;
  if(v.need){worker.postMessage({id:job,key:v.need,value:$('db'+v.need).textContent});return}
  if(v.progress){txt('status',v.progress);return}
  finishBusy();renderResult(v.result)
 }
}
function renderResult(r){
 if(!current)return;
 last=r;current.result=r;const val=r.text||r.partial;
 show('placeholder',false);show('readText',val);txt('readText',val||(r.guess?'仅有低把握候选':'暂未识别'));show('readText',true);
 $('output').className=val&&!r.partial&&!r.mobile?'good':'warn';
 txt('status',r.detail||'请重新框选打码的一行。');show('copy',!!val);
 const desc=[r.engine,r.font,r.size?r.size+' 像素字':'',r.pitch?r.pitch+' 像素方块':'',r.noise?'色差 ±'+r.noise:'',r.ms!=null?(r.ms/1000).toFixed(1)+' 秒':''].filter(Boolean);
 show('meta',desc.length);txt('meta',desc.join(' · '));
 show('protect',box&&!!current&&!current.masks.length);
 show('guess',!!r.guess);txt('guess','查看推测');show('uncertain',false);$('guessText').replaceChildren();
 if(r.guess){Array.from(r.guess).forEach((s,i)=>{const el=document.createElement((!r.partial||r.partial?.[i]==='□')?'mark':'span');el.textContent=s;$('guessText').append(el)})}
 const truth=(!activity().length&&current.demo!=null)?demos[current.demo].ans:'';
 show('answer',!!truth);txt('answer','对照原文');show('truth',false);txt('truth',truth?'原文　'+truth:'')
}
function inputs(){
 const o=Object.fromEntries(opts.map(s=>[s,$(s).value]));
 for(const k of ['size','count','pitch'])if(!$(k).checkValidity()){$(k).reportValidity();return}
 for(const k of ['size','count','pitch','gap'])o[k]=+o[k];
 return o
}
async function enhanced(u,w,h,count){
 const token=++job;
 controller=new AbortController();
 txt('status','正在本机比对字形和压缩结果…');
 const t=performance.now();
 const interval=setInterval(()=>{if(job===token)txt('status','精细复核中，已用 '+Math.floor((performance.now()-t)/1000)+' 秒。可随时停止。')},1000);
 try{
  const response=await fetch('/line',{method:'POST',headers:{'Content-Type':'application/octet-stream','X-FangGe':platform.key,'X-Region':[w,h,count].join(',')},body:u,signal:controller.signal});
  const r=await response.json();if(token!==job)return;
  finishBusy();renderResult({...r,mobile:true,engine:'本机精细复核',ms:performance.now()-t})
 }catch(e){
  if(token!==job)return;finishBusy();renderResult({detail:'未连接到本机计算程序。请确认启动窗口仍然打开。'})
 }finally{clearInterval(interval);if(job===token)controller=null}
}
function run(){
 if(busy){cancel();return}if(!source)return;
 const opt=inputs();if(!opt)return;
 if(!box&&(source.width>2100||source.height>220)){findRows(false);if(!box){tell('整图内容较多，请先框选一行');return}}
 const b=rect();
 if(b.h>620||b.w>4400){tell('请缩小范围，只保留一行');return}
 if(b.w<38||b.h<8){tell('选区太小，请多框几个字');return}
 const u=pixels.getContext('2d').getImageData(b.x,b.y,b.w,b.h).data;
 resetResult();busy=true;current.result=null;show('placeholder',true);
 txt('status','正在本机分析方块和颜色…');action($('run'),'stop','停止识别');$('run').classList.add('busy');
 if(opt.mode==='deep'&&platform){enhanced(u,b.w,b.h,opt.count);return}
 try{newWorker();worker.postMessage({id:++job,a:u,w:b.w,h:b.h,opt},[u.buffer])}catch(err){cancel();tell('当前浏览器不支持本地识别，请用 Chrome 或 Edge。')}
}
bind('run',run);
bind('copy',async()=>{if(!last)return;let s=last.text||last.partial;if(!s)return;
 try{await navigator.clipboard.writeText(s);tell('已复制识别文字')}
 catch{const r=document.createRange();r.selectNodeContents($('readText'));const sel=getSelection();sel.removeAllRanges();sel.addRange(r);let ok=document.execCommand('copy');if(ok)sel.removeAllRanges();tell(ok?'已复制识别文字':'已选中文字，请按 Ctrl+C 复制')}
});
function resetParams(){
 for(let id of opts){if($(id).tagName==='SELECT')$(id).selectedIndex=0;else $(id).value=''}
 updateMode()
}
function updateMode(){
 const deep=$('mode').value==='deep',phone=$('mode').value==='phone';
 show('deepTip',deep);
 document.querySelectorAll('.regular').forEach(e=>e.hidden=phone||deep);
 for(let id of ['size','pitch','font'])$(id).closest('label').hidden=deep||phone;
 $('count').min=deep?5:phone?3:2;$('count').max=deep?9:phone?20:80
}
for(const id of opts)$(id).onchange=()=>{if(busy)cancel();resetResult();if(current)current.result=null;updateMode()};
bind('resetParams',()=>{if(busy)cancel();resetParams();resetResult();if(current)current.result=null});
function findRows(explicit){
 if(!source)return;if(busy)cancel();if(source.width*source.height>18000000){if(explicit)tell('图片较长，请手动框选一行');return}
 const data=pixels.getContext('2d').getImageData(0,0,source.width,source.height).data;
 let q=scanGrid(data,source.width,source.height);
 if(source.height<=164&&source.width<=2100)q=[];
 regions=q;
 if(q.length){pick(q[0]);if(explicit)tell('发现 '+q.length+' 个可能的区域，请检查选框')}
 else if(source.height<=210&&source.width<=2100){pick(null);if(explicit)tell('已按单行图片处理')}
 else{updateBox();if(explicit)tell('未发现规则行，请手动框选')}
}
bind('autoPick',()=>findRows(true));
show("deep",!!platform);show("point",fastPhone);
document.querySelector('[data-demo="2"]').hidden=!platform&&!fastPhone;
txt('local',platform?'已连接本机':'本机离线');
txt('edition',platform?'本机版只把所选区域交给本机计算程序，不会发送到互联网。':'单文件版使用 Noto Sans SC 与本机浏览器字形。更多字形和手机精细复核请用完整本机版。');
