"""Optional loopback host for the full mobile reader. No general file server."""
import argparse, json, os, secrets, socket, subprocess, sys, threading, time, webbrowser
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
ROOT=Path(__file__).resolve().parent
GATE=threading.Lock()

def one(w,h,count):
    import numpy as np
    from fg_native import infer
    data=sys.stdin.buffer.read(w*h*4)
    rgb=np.frombuffer(data,np.uint8).reshape(h,w,4)[:,:,:3].copy()
    answer=infer(rgb,count)
    print(json.dumps(answer,ensure_ascii=True,default=int),flush=True)

def calculate(request,w,h,count,raw):
    if not GATE.acquire(blocking=False):
        return dict(detail='还有一行正在计算，请稍后再试。')
    proc=None
    try:
        proc=subprocess.Popen([sys.executable,'-B',str(ROOT/'serve.py'),'--one',str(w),str(h),str(count)],
              cwd=ROOT,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
              env={**os.environ,'PYGAME_HIDE_SUPPORT_PROMPT':'1','OPENBLAS_NUM_THREADS':'1','OMP_NUM_THREADS':'1','MKL_NUM_THREADS':'1'})
        start=time.monotonic()
        while time.monotonic()-start<300:
            try:
                out,err=proc.communicate(raw,timeout=.4)
                if proc.returncode:
                    if b'ModuleNotFoundError' in err:return dict(detail='请先安装 requirements.txt 中的本机依赖。')
                    return dict(detail='本机模块启动失败。请确认计算库、字体和字频数据齐全。')
                return json.loads(out.splitlines()[-1])
            except subprocess.TimeoutExpired:
                raw=None
                if not _connected(request.connection):return None
        return dict(detail='已超过五分钟。请缩小选区后重试。')
    finally:
        if proc is not None and proc.poll() is None:
            proc.kill();proc.communicate()
        GATE.release()

def _connected(conn):
    import select
    try:
        if select.select([conn],[],[],0)[0]:return bool(conn.recv(1,socket.MSG_PEEK))
        return True
    except OSError:return False

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def setup(self):
        super().setup()
        self.connection.settimeout(15)
    def send_data(self,status,body,ctype='text/plain'):
        self.send_response(status)
        for k,v in {'Content-Type':ctype,'Content-Length':str(len(body)),'Cache-Control':'no-store',
          'X-Content-Type-Options':'nosniff','X-Frame-Options':'DENY','Referrer-Policy':'no-referrer',
          'Content-Security-Policy':"frame-ancestors 'none'; object-src 'none'; base-uri 'none'"}.items():self.send_header(k,v)
        self.end_headers()
        try:self.wfile.write(body)
        except OSError:pass
    def valid(self,path):
        return self.path==path and self.headers.get('Host')==self.server.authority
    def do_GET(self):
        if not self.valid('/'):return self.send_data(404,b'')
        self.send_data(200,self.server.html,'text/html; charset=utf-8')
    def do_POST(self):
        if (not self.valid('/line') or self.headers.get('Origin')!='http://'+self.server.authority or
            self.headers.get('X-FangGe')!=self.server.key or self.headers.get('Content-Type')!='application/octet-stream'):
            return self.send_data(403,b'')
        try:
            w,h,n=map(int,self.headers['X-Region'].split(','))
            if not (1<=w<=1600 and 1<=h<=360 and n in (0,5,6,7,8,9) and int(self.headers['Content-Length'])==w*h*4):raise ValueError
            raw=self.rfile.read(w*h*4)
            if len(raw)!=w*h*4:raise ValueError
        except (ValueError,AttributeError,TypeError,TimeoutError):
            return self.send_data(400,json.dumps(dict(detail='请只框选一行 5 至 9 字的短句。')).encode(),'application/json')
        result=calculate(self,w,h,n,raw)
        if result is not None:self.send_data(200,json.dumps(result).encode(),'application/json')

def create():
    site=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    site.authority='127.0.0.1:'+str(site.server_port)
    site.key=secrets.token_urlsafe(28)
    src=ROOT/'FangGe.local.html'
    if not src.exists():src=ROOT/'FangGe.html'
    if src.exists():data=src.read_bytes()
    else:
        from build import build
        data=build(True)
    data=data.replace(b"connect-src 'none'",b"connect-src 'self'",1)
    site.html=data.replace(b'<body>',b'<body><script>window.fanggeLocal='+json.dumps(dict(key=site.key)).encode()+b';</script>',1)
    return site

if __name__=='__main__':
    os.chdir(ROOT)
    args=argparse.ArgumentParser(description=__doc__)
    args.add_argument('--one',type=int,nargs=3,help=argparse.SUPPRESS)
    args.add_argument('--no-browser',action='store_true')
    opt=args.parse_args()
    if opt.one:one(*opt.one)
    else:
        with create() as httpd:
            url='http://'+httpd.authority+'/'
            print('FangGe   '+url+'   [Ctrl+C to stop]',flush=True)
            if not opt.no_browser:webbrowser.open(url)
            try:httpd.serve_forever()
            except KeyboardInterrupt:pass
