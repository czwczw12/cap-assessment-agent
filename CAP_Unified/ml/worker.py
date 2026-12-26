import sys,json,hashlib,os
from pathlib import Path
os.environ['OMP_NUM_THREADS']='1'
import numpy as np,pandas as pd,joblib
from tree import tree_phi
root=Path(__file__).resolve().parent
path=root/'M4_RF_0.joblib'
if hashlib.sha256(path.read_bytes()).hexdigest()!='3fa5e081b26815d04a2b6aedcb12dd45156de8b8853df5248965e7e26a7525ac':
    raise RuntimeError('model hash')
pipe=joblib.load(path)
names=list(pipe[0][0].feature_names_in_)
if len(names)!=30 or list(pipe.classes_)!=[0,1]:raise RuntimeError('invalid model')
def predict(obj):
    if set(obj)!=set(names):raise ValueError()
    x=pd.DataFrame([obj],columns=names,dtype=float)
    z=np.ascontiguousarray(pipe[0].transform(x),dtype=np.float32)
    prob=float(pipe.predict_proba(x)[0,1])
    rf=pipe[-1]
    base=0.;phi=np.zeros((1,len(names)))
    for tree in rf.estimators_:
        a,b=tree_phi(tree,z)
        base+=a/len(rf.estimators_);phi+=b/len(rf.estimators_)
    if not np.isfinite(z).all() or abs(base+phi.sum()-prob)>1e-10:raise ValueError()
    pre=pipe[0][0];rows=[]
    for k,v in zip(names,phi[0]):
        missing=obj[k] is None
        val=float(pre.median_[k]) if missing else obj[k]
        used=float(np.clip(val,pre.lower_[k],pre.upper_[k])) if k in pre.continuous else val
        rows.append(dict(key=k,raw=obj[k],used=used,missing=missing,clipped=used!=val,shap=float(v)))
    return dict(prob=prob,base=base,rows=sorted(rows,key=lambda r:-abs(r['shap'])))
if __name__=='__main__':
    print(json.dumps(names),flush=True)
    for line in sys.stdin:
        try:print(json.dumps(predict(json.loads(line)),allow_nan=False),flush=True)
        except Exception:print('{}',flush=True)

