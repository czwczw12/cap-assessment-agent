"""Fit inside each training split. No cohort statistics at import."""
import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator,TransformerMixin
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.utils.validation import check_is_fitted

LOG=set('crp pct d_dimer bun creatinine bilirubin_sofa bilirubin_total bilirubin_direct alt ast ggt alp ldh nlr plr sii crp_albumin'.split())
def divide(a,b):
    return (a/b.where(b>0)).replace([np.inf,-np.inf],np.nan)

def ratios(frame):
    nlr=divide(frame.neutrophils,frame.lymphocytes)
    return pd.DataFrame(dict(nlr=nlr,plr=divide(frame.platelets,frame.lymphocytes),
                    sii=frame.platelets*nlr,crp_albumin=divide(frame.crp,frame.albumin)),index=frame.index)

class Prepare(TransformerMixin,BaseEstimator):
    def __init__(self,continuous):
        self.continuous=continuous

    def _clean(self,X):
        if list(X.columns)!=list(self.feature_names_in_):raise ValueError('特征名称或顺序不符')
        d=X.astype(float).copy()
        return d.where(np.isfinite(d)&(d>=0))

    def fit(self,X,y=None):
        self.feature_names_in_=np.array(X.columns,dtype=object)
        self.n_features_in_=X.shape[1]
        d=self._clean(X)
        self.median_=d.median()
        if self.median_.isna().any():raise ValueError('训练折中有整列缺失')
        cols=list(self.continuous)
        z=d.fillna(self.median_)[cols]
        self.lower_=z.quantile(.01);self.upper_=z.quantile(.99)
        return self

    def transform(self,X):
        check_is_fitted(self,'median_')
        d=self._clean(X)
        cols=list(self.continuous)
        if d.drop(columns=cols).isna().any().any():raise ValueError('SOFA 分项或总分缺失，请回查')
        d=d.fillna(self.median_)
        if cols:d[cols]=d[cols].clip(self.lower_,self.upper_,axis=1)
        for k in cols:
            if k in LOG:d[k]=np.log1p(d[k])
        return d

    def get_feature_names_out(self,input_features=None):
        return self.feature_names_in_

def pipeline(continuous):
    return Pipeline([('prepare',Prepare(tuple(continuous))),('scale',StandardScaler())])

