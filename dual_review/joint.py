"""Evidence additions only. The classifier and its original decision stay intact."""
import re
from functools import lru_cache
from pathlib import Path
import json

ALIASES = {
    "F5-TTS": r"F5[\s-]?TTS",
    "LGESQL": r"LGE[\s-]?SQL",
    "very-deep-CNN": r"very deep convolutional neural networks? for noise[- ]robust speech recognition",
}
NUMBER = r"(?<![\w.])(?:\d{1,3}\.\d+|\.\d+)%?(?!\w)"
SCORES = re.compile(NUMBER + r"(?:\s+(?:±\s*)?" + NUMBER + r"){1,}")
METRICS = re.compile(r"(?:↑|↓|\b(?:WER|MOS|SIM|CER|MAE|FAD|BLEU|EM|EX|accuracy|score|evaluation|comparison|results|performance)\b)", re.I)
CAPTION = re.compile(r"\bTable\s+(?:\d+|[IVX]+)\s*[.:]", re.I)
NEG = re.compile(r"\b(?:not|never|excluding|without|neither|instead of|rather than|unlike|no longer|do not|didn't|don't|cannot|unable to)\b", re.I)
CUES = {
    "A": [
        r"\bwe (?:also |further )?(?:adopt|employ|use|choose|select|implement|integrate|instantiate|apply|fine-tune)\b.{0,90}@.{0,85}\b(?:backbone|base model|as (?:our|the|a) (?:tts|speech|acoustic)|to (?:produce|generate|synthesi[zs]e|extract))",
        r"\b(?:backbone|architecture|implementation|decoder) (?:is )?(?:based on|follows?|following|built (?:on|upon)) (?:the )?@",
        r"\b(?:synthesi[sz]ed|generated|produced) (?:with|using|by)\b.{0,115}@",
        r"\bwe (?:directly )?(?:fine[- ]?tune|extend|build (?:on|upon)) (?:the )?@",
        r"\bwe (?:select|choose) .{0,80}@.{0,80}(?:as our|as the) base models?",
    ],
    "R": [
        r"\b(?:we |to )?(?:start|initiali[zs]e|fine[- ]?tune|load|download|use|reuse|employ)\b.{0,65}@.{0,25}\b(?:checkpoint|weights|codebase|source code|released dataset)\b",
        r"\b(?:we (?:employ|use|take|adopt)|using)\b.{0,175}\b(?:subset \w|data|checkpoints?|weights|code|test set) (?:released |provided )?(?:by|from|of) (?:the )?@",
    ],
    "B": [
        r"\b(?:we compare|we benchmark|we evaluate|we test|our (?:model|method) outperforms)\b.{0,90}(?:against|with|baselines?|outperforms)\b.{0,120}@",
        r"\b(?:we|our method|our model) (?:also )?(?:outperform|surpass)s? @",
        r"\b(?:our|the) (?:strongest |comparison )?baselines? (?:include|is|are|were) .{0,100}@",
    ],
}

def compact(items):
    return ''.join(k for k in 'ABR' if k in items) or '-'


@lru_cache(maxsize=1)
def _index():
    # No evaluation labels or predictions are read by the live pipeline.
    path=Path(__file__).resolve().parent.parent/'joint_data'/'table_index.json'
    return json.loads(path.read_text(encoding='utf8')) if path.exists() else {}


def windows_for(row):
    if row.get("table_windows") is not None:
        return row["table_windows"]
    ref=row.get("citing_ref") or {}
    code=(ref.get('arxiv') or '').strip().lower()
    code=re.sub(r'v\d+$','',code.removeprefix('arxiv:'))
    return _index().get(row["work_key"]+":"+code) if code else None


def aligned_columns(before, row):
    """Only use unambiguous sequences of metric names carrying direction arrows."""
    header=re.search(r'((?:[\w@./-]+\s*[↑↓]\s*){2,})$',before)
    if not header:return []
    fields=re.findall(r'[\w@./-]+\s*[↑↓]',header[1])
    values=row.split()
    return list(zip(fields,values)) if len(fields)==len(values) else []


def table_matches(alias, source):
    """Require a named score row, a peer score row and an evaluation header/caption."""
    t = source['text']
    for hit in alias.finditer(t):
        tail = t[hit.end():hit.end()+125]
        row = SCORES.search(tail)
        if not row or row.start() > 58:
            continue
        prefix = tail[:row.start()]
        if re.search(r'[;:!?]|\.(?:\s|$)|\b(?:and|or|vs|using|is|was|we|our|with|achieves?|shows?|scores?|beats?|ours|baseline)\b', re.sub(r'et al\.', '', prefix), re.I):
            continue
        if not re.fullmatch(r'(?:\([^)]{1,44}\)|\[[\d, ]+\]|[+†‡*♣♦]|Base|Large|Small|ELECTRA(?:-Large)?|[-\s])*',prefix,re.I):
            continue
        begin, end = hit.start(),hit.end()+row.end()
        left, right = max(0,begin-360), min(len(t),end+420)
        window = t[left:right]
        if not METRICS.search(window) or (not CAPTION.search(window) and not re.search(r'↑|↓|\b(?:WER|CER|MOS|EM EX|FAD|SIM|Accuracy)\b',window,re.I)):
            continue
        if re.search(r'\b(?:ablation|hyperparameters?|model sizes?|training configuration)\b',window,re.I):
            continue
        peers=[]
        for match in SCORES.finditer(window):
            start=left+match.start()
            if begin<=start<end or abs(start-begin)>270:
                continue
            if start>end:
                pre=t[end:start]
            else:
                pre=t[max(0,start-62):start]
            if not pre.strip() or re.search(r'(?:Fig(?:ure)?|Table)\s+\d+[:.]',pre,re.I) and start>end:
                continue
            if re.search(r'[A-Za-z]{2,}',pre) and not re.search(r'\b(?:years?|version|figure|section)\s*$',pre,re.I):
                peers.append(match)
        if not peers:
            continue
        cap=CAPTION.search(window)
        yield dict(kind='table',label='B',page=source.get('page'),section=source.get('section'),
                   text=t[begin:end],context=window,columns=aligned_columns(t[left:begin],row.group()),caption=window[cap.start():cap.end()+96] if cap else '',
                   reason='目标模型行、同表对照数值和评测指标同时出现')


def judge(work, base, quotes, pages=None, located=True, include_tables=True):
    base=set(base or '') & set('ABR')
    result=dict(before=compact(base), after=compact(base), added='-', evidence=[], blocked=False,
                scope='pages' if pages is not None else 'excerpts', checked=len(quotes), tables=0, status='insufficient')
    if not located or not quotes or work not in ALIASES:
        return result
    target=r'(?<!\w)(?:'+ALIASES[work]+r')(?![A-Za-z])'
    alias=re.compile(target,re.I)
    events=result['evidence']
    texts=[]
    for q in quotes:
        text=' '.join((q.get('full_text') or q.get('text') or '').split())
        if text:
            texts.append(dict(text=text,page=q.get('page'),section=q.get('section') or q.get('block_id')))
    if not texts:
        return result
    seen=set()
    for q in texts:
        for s in re.split(r'(?<=[.!?])\s+(?=[A-Z])',q['text']):
            if not alias.search(s) or s in seen:continue
            seen.add(s)
            if NEG.search(s):
                if re.search('compar|baselin|employ|adopt|reus|use |includ|evaluat',s,re.I):
                    result['blocked']=True
                    events.append(dict(q,text=s,label='',kind='conflict',reason='存在否定或排除措辞，暂停自动补判'))
                continue
            for k,rules in CUES.items():
                if any(re.search(rule.replace('@',target),s,re.I) for rule in rules):
                    events.append(dict(q,text=s,label=k,kind='body',reason={'A':'目标方法参与实现或生成','B':'正文明确列出比较对象','R':'正文交代资源来源和用途'}[k]))
    # Avoid treating a generic abbreviation or bibliography entry as a matching score row.
    if include_tables and work!='very-deep-CNN':
        found=set()
        for q in (pages if pages is not None else texts):
            text=re.split(r'(?:^|\s)(?:References|REFERENCES|Bibliography)\s+(?=\[?\d|[A-Z])',q['text'],1)[0]
            for table in table_matches(alias,dict(q,text=text)):
                k=table['text'].lower()
                if k not in found:
                    found.add(k)
                    events.append(table)
        result['tables']=len(found)
    if not any(e['kind']=='body' for e in events) and not any(alias.search(t['text']) for t in texts):
        # A reference-only or unrelated excerpt cannot ratify a table match on its own.
        events[:]=[e for e in events if e['kind']!='table']
        result['tables']=0
    extra={e['label'] for e in events if e['label']}-base
    if result['blocked']:extra.clear()
    result.update(after=compact(base|extra),added=compact(extra),
                  status='conflict' if result['blocked'] else 'added' if extra else 'supported' if events else 'unchanged')
    return result
