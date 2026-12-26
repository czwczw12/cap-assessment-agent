import numpy as np
from functools import lru_cache
@lru_cache(None)
def quad(d):
 t,w=np.polynomial.legendre.leggauss((d+1)//2)
 return ((t+1)/2)[:,None,None],(w/2)[:,None,None]
def tree_phi(tree,z):
 t=tree.tree_;weight=t.weighted_n_node_samples
 prob=t.value[:,0,1]/t.value[:,0].sum(axis=1)
 phi=np.zeros(z.shape)
 def walk(i,path):
  k=t.feature[i]
  if k<0:
   if not path or prob[i]==0:return
   cols=list(path);frac=np.array([path[c][0] for c in cols])[:,None]
   route=np.stack([path[c][1] for c in cols])
   diff=route-frac
   u,w=quad(len(cols))
   v=frac+u*diff
   # Prefix/suffix products avoid division by small probabilities.
   pre=np.ones_like(v);post=np.ones_like(v)
   pre[:,1:]=np.cumprod(v[:,:-1],axis=1)
   post[:,:-1]=np.cumprod(v[:,1:][:,::-1],axis=1)[:,::-1]
   phi[:,cols]+=(prob[i]*diff*np.sum(w*pre*post,axis=0)).T
   return
  left=z[:,k].astype(float)<=t.threshold[i]
  a,b=path.get(k,(1.,True))
  for j,match in ((t.children_left[i],left),(t.children_right[i],~left)):
   q=path.copy();q[k]=(a*weight[j]/weight[i],b&match)
   walk(j,q)
 walk(0,{})
 np.testing.assert_allclose(phi.sum(1)+prob[0],tree.predict_proba(z)[:,1],atol=1e-10,rtol=0)
 return prob[0],phi
