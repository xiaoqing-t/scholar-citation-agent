"""Replay frozen out-of-fold predictions. No training or evaluation labels enter the rules."""
import json,csv
from pathlib import Path
from dual_review.joint import judge
D=Path(__file__).resolve().parent/'joint_data'

def score(rows,key):
    def counts(k):
        tp=sum(k in r['reference'] and k in r[key] for r in rows)
        fp=sum(k not in r['reference'] and k in r[key] for r in rows)
        fn=sum(k in r['reference'] and k not in r[key] for r in rows)
        return tp,fp,fn
    def metrics(tp,fp,fn):
        return dict(f1=2*tp/max(1,2*tp+fp+fn),precision=tp/max(1,tp+fp),recall=tp/max(1,tp+fn))
    pairs=[counts(k) for k in 'ABR']
    return dict(n=len(rows),exact=sum(r[key]==r['reference'] for r in rows),
                **metrics(*map(sum,zip(*pairs))),**{k:metrics(*x)['f1'] for k,x in zip('ABR',pairs)})

def run():
    data=json.loads((D/'inputs.json').read_text(encoding='utf8'))
    assert len(data)==len(set(r['key'] for r in data))==206
    table_index={r['work']+':'+r['arxiv']:r['windows'] for r in data if r['arxiv'] and r['sha']}
    (D/'table_index.json').write_text(json.dumps(table_index,ensure_ascii=False),encoding='utf8')
    for r in data:
        args=r['work'],r['baseline'],r['quotes']
        windows=r.pop('windows')
        r['body']=judge(*args,include_tables=False)['after']
        r['joint']=j=judge(*args,pages=windows if r['sha'] else None)
        r['after']=j['after']
        if j['added']!='-': print(r['key'],r['baseline'],r['after'],r['reference'],j['tables'])
    out=[]
    for name,rs in [('all',data),('old',[r for r in data if r['source']=='old']),('new',[r for r in data if r['source']=='new']),('multi',[r for r in data if len(r['reference'])>1])]+[(f'fold{i}',[r for r in data if r['fold']==i]) for i in range(1,6)]:
        for k in ['baseline','body','after']:
            s=dict(subset=name,method=k,**score(rs,k));out.append(s)
            if name in ['all','new','multi']:print(name,k,s['exact'],*[round(s[m],4) for m in ('f1','precision','recall','A','B','R')])
    with (D/'metrics.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=out[0]);w.writeheader();w.writerows(out)
    (D/'review.json').write_text(json.dumps(dict(metrics=out,rows=data),ensure_ascii=False,indent=1),encoding='utf8')
if __name__=='__main__':run()
