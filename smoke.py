from playwright.sync_api import sync_playwright
from pathlib import Path
import json,time,sys,base64,io
from PIL import Image
def run():
 url=Path(sys.argv[1] if len(sys.argv)>1 else 'FangGe.html').resolve().as_uri()
 with sync_playwright()as q:
  b=q.chromium.launch(executable_path=r'C:\Program Files\Google\Chrome\Application\chrome.exe',headless=True,args=['--disable-background-networking','--disable-extensions','--no-first-run'])
  page=b.new_page(viewport={'width':1432,'height':855},accept_downloads=True)
  page.on("pageerror",lambda e:print('error',str(e)[:350],flush=True))
  page.on("console",lambda m:print('console',m.type,m.text[:230],flush=True)if m.type in ('error','warning')else None)
  external=[]
  page.on('request',lambda r:external.append(r.url) if r.url.startswith('http') else None)
  page.context.set_offline(True)
  t0=time.perf_counter()
  def wait(s,timeout=7000):
   until=time.monotonic()+timeout/1000
   while not page.evaluate(s):
    if time.monotonic()>until:raise RuntimeError((s,page.evaluate('[busy,last,document.getElementById("status").textContent]')))
    page.wait_for_timeout(100)
  page.goto(url,timeout=50000);wait("!!source && document.getElementById('fname').textContent.length>0",timeout=8000)
  print('initial',time.perf_counter()-t0,flush=True)
  def check(k,cmd=True):
   if cmd:page.locator('#run').click()
   wait('!busy && !!last',timeout=50000)
   r=page.evaluate('last')
   print(k,str(r)[:360],flush=True)
   return r
  r=check('film')
  assert r.get('text')=='穿过雨季的那班列车'

  page.locator("#answer").click()
  page.locator('#maskTab').click();page.locator('#useBox').click()
  with page.expect_download(timeout=7000)as dl:page.locator('#savePic').click()
  out=Image.open(dl.value.path());print("PNG",out.size)
  assert out.size==(792,372) and out.crop((95,86,535,166)).getextrema()[:3]==((0,0),)*3

  page.locator('#verifyMask').click();check('redacted',False)
  page.locator('[data-demo="1"]').click();wait('current.demo===1')
  for i in range(4):
   page.locator('#regionBox button').nth(i).click()
   assert check(i).get('pitch')==40
  page.locator('[data-demo="0"]').click();wait('current.demo===0')
  for w,h in [(1280,720),(390,844),(360,750)]:
   page.set_viewport_size({'width':w,'height':h});assert page.evaluate('document.body.scrollWidth')==w
  assert not external
  b.close()
if __name__=='__main__':run()
