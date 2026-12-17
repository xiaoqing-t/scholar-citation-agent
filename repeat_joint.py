from pathlib import Path
from collections import Counter
import csv,json,hashlib
from dual_review.joint import judge
from evaluate_joint import score,D
import os
for key in ['OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS']:
    os.environ[key]='1'
import numpy as np
from sklearn.preprocessing import StandardScaler
from sklearn.model_selection import StratifiedKFold
from sklearn.linear_model import LogisticRegression

def labels(y):
    return ''.join(k for k,v in zip('ABR',y) if v) or '-'


def strata(ix,y,seed):
    classes=[labels(row) for row in y[ix]]
    totals=Counter(classes)
    tags=[l if totals[l]>=5 else 'rare' for l in classes]
    if Counter(tags)['rare']<5:
        fallback='AB' if totals['AB']>=5 else 'A'
        tags=[fallback if tag=='rare' else tag for tag in tags]
    return [ix[b] for _,b in StratifiedKFold(5,shuffle=True,random_state=seed).split(ix,tags)]


def main():
    data=json.loads((D/'inputs.json').read_text(encoding='utf8'))
    features=np.load(D/'features.npz',allow_pickle=False)
    x=features['x']
    assert features['keys'].tolist()==[r['key'] for r in data]
    assert all(r['source']==('old' if i<112 else 'new') for i,r in enumerate(data))
    y=np.array([[int(k in r['reference']) for k in 'ABR'] for r in data])
    scores=[]; ix=np.arange(len(y))
    for seed in [42,17,73,1,2,3,4,5,6,7]:
        out=[];seen=set()
        old,new=strata(ix[:112],y,seed),strata(ix[112:],y,seed)[::-1]
        for fold,(a,b) in enumerate(zip(old,new),1):
            test=np.r_[a,b]
            assert not set(test)&seen
            seen.update(test)
            train=np.setdiff1d(ix,test)
            sc=StandardScaler().fit(x[train])
            z=sc.transform(x[train])
            prob=np.column_stack([LogisticRegression(C=.01,class_weight='balanced',max_iter=500)
                .fit(z,v).predict_proba(sc.transform(x[test]))[:,1] for v in y[train].T])
            for i,p in zip(test,prob):
                r=data[i]
                base=labels(p>=.5)
                if seed==42:assert fold==r['fold'] and base==r['baseline']
                args=(r['work'],base,r['quotes'])
                body=judge(*args,include_tables=False)['after']
                joint=judge(*args,pages=r['windows'] if r['sha'] else None)['after']
                out.append(dict(reference=r['reference'],baseline=base,body=body,after=joint))
        assert len(seen)==206
        for method in ['baseline','body','after']:
            scores.append(dict(seed=seed,method=method,**score(out,method)))
    with (D/'repeated.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=scores[0]);w.writeheader();w.writerows(scores)
    for k in ['baseline','body','after']:
        print(k,*[round(np.mean([s[m] for s in scores if s['method']==k]),5) for m in ['f1','precision','recall','exact']])
    print('wins',sum(a['f1']<b['f1'] for a,b in zip(scores[::3],scores[2::3])))

if __name__=='__main__':main()
