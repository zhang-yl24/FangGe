"""Build a small original film-title example. No reference images are needed."""
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
import numpy as np,base64,json,io,sys
path=sys.argv[1] if len(sys.argv)>1 else 'C:/Windows/Fonts/NotoSansSC-VF.ttf'
font=ImageFont.truetype(path,36)
font.set_variation_by_name('Regular')
a=Image.new('RGB',(440,80),'white')
name='穿过雨季的那班列车'
ImageDraw.Draw(a).text((30,54),name,font=font,fill=(20,20,20),anchor='ls')
v=np.asarray(a).reshape(10,8,55,8,3).mean((1,3)).astype('uint8').repeat(8,axis=0).repeat(8,axis=1)
s=io.BytesIO()
Image.fromarray(v).save(s,format='PNG')
d=json.loads(Path('fg-samples.json').read_text('utf8'))
d[0]=dict(name='电影票.png',ans=name,uri='data:image/png;base64,'+base64.b64encode(s.getvalue()).decode(),box=[95,86,440,80])
Path('fg-samples.json').write_text(json.dumps(d,ensure_ascii=False),encoding='utf8')
