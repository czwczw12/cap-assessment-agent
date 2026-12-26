from pathlib import Path
import sys,threading,webbrowser,subprocess,time
from flask import Flask,request,abort,send_file
from report import reports
from agent import run,SLOTS,call,KB,OLLAMA,MODEL,LABELS
ROOT=Path(__file__).resolve().parent
app=Flask(__name__)
app.register_blueprint(reports)
app.json.sort_keys=False
app.config['MAX_CONTENT_LENGTH']=48000

@app.before_request
def local():
    if request.host not in ('127.0.0.1:8767','localhost:8767','localhost'):abort(403)
    if request.method=='POST' and (not request.is_json or request.headers.get('Sec-Fetch-Site','same-origin')!='same-origin'):abort(403)
@app.after_request
def privacy(resp):
    resp.headers.update({'Cache-Control':'no-store','Referrer-Policy':'no-referrer','X-Frame-Options':'DENY','Content-Security-Policy':"default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'; form-action 'none'"})
    return resp
@app.get('/')
def home():return send_file(ROOT/'interview.html')
def knowledge_ok():
    try:
        info=call(KB+'info')
        return info['entries'] if info['entries']==info['indexed'] else 0
    except Exception:return 0
@app.get('/status')
def status():
    try:online=any(m['name']==MODEL for m in call(OLLAMA+'tags')['models'])
    except Exception:online=False
    return dict(online=online,kb=knowledge_ok(),fields=LABELS,examples={k:v[4] for k,v in SLOTS.items()},question=SLOTS['chief'][1])
@app.post('/turn')
def turn():
    d=request.get_json()
    if not isinstance(d,dict):abort(400)
    active=d.get('active','chief');records=d.get('records',{});asked=d.get('asked',[])
    h=d.get('history',[]);s=d.get('text','');skip=d.get('skip',False)
    if not isinstance(active,str) or active not in (*SLOTS,''):abort(400)
    if not isinstance(records,dict) or any(k not in SLOTS or not isinstance(v,str) or not 0<len(v)<=600 for k,v in records.items()):abort(400)
    if not isinstance(asked,list) or len(asked)>len(SLOTS) or any(not isinstance(k,str) or k not in SLOTS for k in asked):abort(400)
    if not isinstance(h,list) or len(h)>3 or any(not isinstance(x,str) or len(x)>240 for x in h):abort(400)
    if type(skip)!=bool or not isinstance(s,str) or len(s)>500 or not (skip or s.strip()):abort(400)
    return run(s.strip(),active,records,asked,h,skip)

def start_kb():
    if knowledge_ok():return
    folder=ROOT.parent/'CAP_Knowledge'
    py=Path(sys.executable)
    if py.exists() and (folder/'server.py').exists():
        subprocess.Popen([str(py),'-B','server.py'],cwd=folder,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        for _ in range(15):
            time.sleep(.4)
            if knowledge_ok():break
if __name__=='__main__':
    if '--open' in sys.argv:
        start_kb()
        try:
            if 'fields' in call('http://127.0.0.1:8767/status'):
                webbrowser.open('http://127.0.0.1:8767/')
                sys.exit(0)
        except OSError:pass
        threading.Timer(1,lambda:webbrowser.open('http://127.0.0.1:8767')).start()
    app.run(host='127.0.0.1',port=8767,debug=False)

