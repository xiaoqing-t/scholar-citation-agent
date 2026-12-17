"""Freeze only the inputs, not full PDFs or API keys. Run once with the local CV archive."""
import csv,json,hashlib,sys,re
from pathlib import Path
D=Path(__file__).resolve().parent
def prepare(cv):
    def rows(name):
        with (cv/name).open(encoding='utf-8-sig') as f:return {r['key']:r for r in csv.DictReader(f)}
    ev,pr=rows('evidence.csv'),rows('predictions.csv')
    records=[]
    for key,r in rows('dataset.csv').items():
        e,p=ev[key],pr[key]
        assert r['reference']==p['reference'] and r['work']==p['work']
        pages=[]; path=cv/'tmp/pdfs'/(r['arxiv']+'.pdf')
        if e['sha256']:
            assert hashlib.sha256(path.read_bytes()).hexdigest()==e['sha256']
            for i,t in enumerate(json.loads(path.with_suffix('.json').read_text(encoding='utf8'))[:int(e['refpage'])],1):
                if not re.search(r'F5[ -]?TTS|LGE[ -]?SQL|very deep convolutional neural networks',t,re.I):continue
                # Keep windows containing the work and scores. Include the headers and neighboring rows.
                spans=[]
                for m in re.finditer(r'F5[ -]?TTS|LGE[ -]?SQL|very deep convolutional neural networks',t,re.I):
                    if not re.search(r'\d+\.\d+.{0,24}\d+\.\d+',t[m.end():m.end()+140]):continue
                    a,b=max(0,m.start()-420),min(len(t),m.end()+560)
                    if spans and spans[-1][1]>=a:spans[-1][1]=b
                    else:spans.append([a,b])
                for a,b in spans:pages.append(dict(text=t[a:b],page=i))
        quotes=json.loads(e['excerpts'])
        nums=e['pages'].split('|') if e['pages'] else [None]*len(quotes)
        assert len(nums)==len(quotes)
        blocks=e['location'].split(' | ')
        records.append(dict(key=key,work=r['work'],source=r['source'],title=r['title'],url=r['url'],
            arxiv=r['arxiv'],doi=r['doi'],fold=int(p['fold']),baseline=p['expanded'],reference=p['reference'],
            refpage=e['refpage'],marker=e['marker'],ref=e['reference_text'],sha=e['sha256'],
            quotes=[dict(text=s,page=int(n) if n else None,section=None if n else blocks[i]) for i,(s,n) in enumerate(zip(quotes,nums))],
            windows=pages))
    (D/'joint_data/inputs.json').write_text(json.dumps(records,ensure_ascii=False),encoding='utf8')
if __name__=='__main__':prepare(Path(sys.argv[1]))
