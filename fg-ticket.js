function frame(w,h){const c=document.createElement('canvas');c.width=w;c.height=h;return c}
function cinema(im){
 const c=frame(792,372),g=c.getContext('2d',{willReadFrequently:true});
 const ink='#201e1b',paper='#fffdf6',rust='#d93d20';
 const rect=(x,y,w,h,b=ink)=>{g.fillStyle=b;g.fillRect(x,y,w,h)};
 const text=(s,x,y,n,b=ink,w=500,f='"Microsoft YaHei", sans-serif')=>{
  g.font=w+' '+n+'px '+f;g.fillStyle=b;g.fillText(s,x,y)
 };
 const num=(v,x,y,n,b=ink)=>text(v,x,y,n,b,700,'Consolas, "Courier New", monospace');
 const dot=(x,y,r,col)=>{g.fillStyle=col;g.beginPath();g.arc(x,y,r,0,Math.PI*2);g.fill()};
 rect(0,0,792,372,paper);rect(602,0,190,372,rust);
 rect(0,0,7,372,rust);
 for(let i=0;i<372;i+=10)rect(600,i,2,5,ink);
 for(let i=0;i<7;i++)rect(34+i*5,37-8*Math.sin(i*.52),3,17+7*Math.sin(i*.52),rust);
 text('白 塔 影 社',81,54,23,ink,800);num('BAITA CINEMA',228,53,15);
 num('NO. 008617',464,52,16);
 rect(34,72,536,2);
 text('片名',35,114,16);num('FILM',36,135,13,'#7b776e');
 g.drawImage(im,95,86);
 rect(34,181,536,1);
 let row=(a,b,x)=>{text(a,x,218,16,'#6b6862');text(b,x,261,28,ink,700)};
 row('日期','08.17',34);row('开场','19:30',180);row('影厅','3 号厅',322);row('座位','6 排 08 座',443);
 rect(34,287,536,1);text('请于开场前十五分钟入场',35,332,16);num('2D   /   35 MM',434,332,16);
 text('入 场 券',654,51,21,paper,800);rect(633,72,128,2,paper);
 num('08',637,182,98,paper);text('六 排',670,219,18,paper,700);
 let z=1397;for(let x=634;x<758;){z=(z*16807)%2147483647;let line=1+(z%4);rect(x,253,line,51,paper);x+=line+2+(z%3===0?2:0)}
 num('SAMPLE  0817',641,333,16,paper);
 return c
}
