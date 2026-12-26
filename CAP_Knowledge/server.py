"""Retrieval only. No clinical classification, no hosted inference."""
import os,re,json,sys,urllib.request,hashlib,unicodedata
from pathlib import Path
ROOT=Path(__file__).resolve().parent
os.environ.update(ANONYMIZED_TELEMETRY='False',HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',CHROMA_LOG_LEVEL='ERROR',HF_HOME=str(ROOT/'.cache'/'hf'))
import chromadb
from chromadb.config import Settings
from flask import Flask,request,abort,send_file
EMBED='bge-m3:latest'
def lines(p):return [x.split('|') for x in (ROOT/p).read_text('utf-8-sig').splitlines() if x.strip()]
sources={k:{'name':v,'url':u} for k,v,u in lines('sources.txt')}
cards={}
for k,cat,src,section,title,body,ask,tags in lines('cards.txt'):
 assert k not in cards and src in sources
 cards[k]=dict(id=k,category=cat,source=sources[src],section=section,title=title,body=body,ask=ask,tags=tags.split())
def text(c):return ' '.join([c['title'],c['body'],c['ask'],*c['tags']])
finger=hashlib.sha256((EMBED+json.dumps(cards,ensure_ascii=False)).encode()).hexdigest()
class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*args):raise ValueError('redirect')
net=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
def embed(items):
 data=json.dumps(dict(model=EMBED,input=items,truncate=False,keep_alive='20m')).encode()
 req=urllib.request.Request('http://127.0.0.1:11434/api/embed',data,{'Content-Type':'application/json'})
 with net.open(req,timeout=100) as r:v=json.load(r)['embeddings']
 if len(v)!=len(items) or any(len(x)!=1024 for x in v):raise ValueError('vector shape')
 return v
db=chromadb.PersistentClient(path=str(ROOT/'index'),settings=Settings(anonymized_telemetry=False))
col=db.get_or_create_collection('cap_'+finger[:16],embedding_function=None,metadata={'hnsw:space':'cosine'})
def build():
 keys=list(cards)
 for i in range(0,len(keys),8):
  ids=keys[i:i+8];docs=[text(cards[k]) for k in ids]
  col.upsert(ids=ids,documents=docs,embeddings=embed(docs),metadatas=[dict(category=cards[k]['category'],url=cards[k]['source']['url'],section=cards[k]['section']) for k in ids])
 assert set(col.get(include=[])['ids'])==set(keys)
 print('indexed',col.count(),finger)
def flat(q):
 return re.sub(r'[\W_]+','',unicodedata.normalize('NFKC',q).lower())
def search(q,n=4):
 s=flat(q)
 # These matches prioritise the safety cards, not a diagnosis or comprehensive triage.
 alerts=[k for k,rx in [('D01','喘不[上过]气|说不出话|呼吸不了|无法呼吸|透不过气|呼吸非常困难'),('D02','(嘴唇|舌头|口唇).{0,3}[青紫蓝]|意识混乱|突然糊涂|神志不清|意识模糊|发绀'),('D03','咳血|咯血|咳出血|痰中带血|痰里有血')] if re.search(rx,s)]
 if alerts and not re.search("没有|否认|从未|未出现|无咯血|无咳血",s):return dict(mode='urgent',items=[cards[k] for k in alerts])
 if re.search('开药|怎么吃药|剂量|处方|吃什么药|用什么药|几毫克|确诊我|儿童|婴儿|宝宝|小儿|儿科|新生儿',s) or len(s)<2:
  return dict(mode='out_of_scope',items=[])
 scores={};mode='hybrid'
 try:
  if col.count()!=len(cards):raise ValueError('index')
  result=col.query(query_embeddings=embed([q]),n_results=len(cards),include=['distances'])
  scores={k:1-d for k,d in zip(result['ids'][0],result['distances'][0])}
 except Exception:mode='keyword'
 ranking=[]
 for k,c in cards.items():
  if k in ('D01','D02','D03') and k not in alerts and not re.search('急救|急症|危险信号|紧急|警示|红旗',s):continue
  matches=[t for t in c['tags'] if flat(t) in s]
  semantic=scores.get(k,0)
  boost=sum(min(0.23,0.043*len(t)) for t in matches)
  if matches or semantic>=.51:
   ranking.append((semantic+min(.43,boost),k))
 ranking.sort(reverse=True)
 if ranking and mode=='hybrid':ranking=[(v,k) for v,k in ranking if v>=ranking[0][0]-.27 or v>=.69]
 return dict(mode=mode,items=[cards[k] for _,k in ranking[:n]])
app=Flask(__name__);app.config['MAX_CONTENT_LENGTH']=8192
@app.before_request
def guard():
 if request.host not in ['127.0.0.1:8766','localhost:8766','localhost']:abort(403)
 if request.method=='POST' and (not request.is_json or request.headers.get('Sec-Fetch-Site','same-origin')!='same-origin'):abort(403)
@app.after_request
def guard_response(r):
 r.headers.update({'Referrer-Policy':'no-referrer','Cache-Control':'no-store','Content-Security-Policy':"default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"})
 return r
@app.get('/')
def home():return send_file(ROOT/'index.html')
@app.get('/api/info')
def info():return dict(entries=len(cards),indexed=col.count(),sources=len(sources),model=EMBED,version=finger[:16],cards=list(cards.values()))
@app.post('/api/search')
def query():
 data=request.get_json()
 if not isinstance(data,dict):abort(400)
 q=data.get('query')
 if not isinstance(q,str) or not 1<=len(q.strip())<=400:abort(400)
 return search(q.strip())
if __name__=='__main__':
 if '--build' in sys.argv:build()
 else:
  if col.count()!=len(cards):build()
  app.run(host='127.0.0.1',port=8766,debug=False)

