"""Evidence-first coauthor verification. Cache only source-derived facts, not verdicts."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlsplit

from bs4 import BeautifulSoup

ISCA = "https://www.isca-speech.org/ISCA-Fellow-Program"
CAM = "https://www.emma.cam.ac.uk"
HAI = "https://hai.stanford.edu"
DIRECTORIES = [ISCA, CAM + "/people", HAI + "/sitemap.xml"]
DEFAULT_CACHE = Path(__file__).resolve().parents[1] / "identity_cache"
COMPARISON = re.compile(r"\b(?:compar\w*.{0,55}?(?:against|with|to)|baselines?|rather than|outperform\w*)\b", re.I)
USE = re.compile(r"\b(?:we (?:also )?(?:use|adopt|employ|extend|choose|train|incorporate|fine-tune)|our chosen|as (?:our |the |a )?(?:raw dataset|base model)|built on)\b", re.I)
ARXIV = re.compile(r"\d{4}\.\d{4,5}(?:v\d+)?")

def load(path, default=None):
    return json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else default

def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)

def norm(s):
    return re.sub("[^a-z0-9]", "", unicodedata.normalize("NFKD", s).casefold())

def pair(s):
    words = s.strip().split()
    return (norm(words[0]), norm(words[-1])) if len(words) >= 2 else ("", "")

def compatible(alias, name):
    a, b = pair(alias)
    c, d = pair(name)
    return bool(a and b and c and b == d and (a == c or (len(a) == 1 and c.startswith(a))))

def clean(s):
    return " ".join(s.split())

def parse(url, raw):
    if url.startswith("https://arxiv.org/pdf/"):
        import pymupdf
        with pymupdf.open(stream=raw, filetype="pdf") as pdf:
            header = re.split(r"\babstract\b", pdf[0].get_text(), flags=re.I)[0]
            return {"header": clean(re.sub(r"\S+@\S+", "", header[:1400]))}
    if url == DIRECTORIES[2]:
        # Read only the path. A sitemap may contain a staging hostname.
        return [{"name": slug.replace("-", " ").title(), "url": HAI+"/people/"+slug,
                 "institution": "Stanford University"}
                for slug in sorted(set(re.findall(r"/people/([a-z0-9-]+)</loc>",raw.decode("utf8","replace"))))]
    if url == DIRECTORIES[1]:
        text = raw.decode("utf8","replace").replace('\\"','"')
        return [{"name": name, "url": CAM+"/people/"+slug, "institution": "University of Cambridge"}
                for slug,name in sorted(set(re.findall(r'"slug":"([a-z0-9-]+)","name":"([^"]+)"',text)))]
    soup = BeautifulSoup(raw,"html.parser")
    if url == ISCA:
        people = []
        for tr in soup.select("tr"):
            t = [clean(c.get_text(" ",strip=True)) for c in tr.find_all("td",recursive=False)]
            t=[v for v in t if v]
            if len(t)==4 and re.fullmatch(r"(19|20)\d\d",t[2]) and len(t[0]+t[1])<95:
                people.append({"name":t[1]+" "+t[0],"honor":"ISCA Fellow","year":int(t[2]),"url":ISCA})
        return people
    if url.startswith("https://arxiv.org/abs/"):
        authors = []
        for m in soup.select('meta[name="citation_author"]'):
            parts = m.get("content","").split(",",1)
            authors.append(clean(" ".join(reversed(parts))))
        return {"authors": authors}
    if url.startswith("https://arxiv.org/html/"):
        aff = {}
        for node in soup.select(".ltx_authors .ltx_creator"):
            name = node.select_one(".ltx_personname")
            if not name:
                continue
            for note in name.select(".ltx_note,sup"):
                note.decompose()
            aff[clean(name.get_text(" ",strip=True))] = [clean(x.get_text(" ",strip=True))
                for x in node.select(".ltx_role_affiliation")]
        refs = {}
        bibs={v["id"]:v for v in soup.select("[id^='bib.']")}
        for p in soup.select("p.ltx_p"):
            for link in p.select('a[href^="#bib."]'):
                key=link["href"][1:]
                bib=bibs.get(key)
                if bib:
                    item=refs.setdefault(key,{"bib":clean(bib.get_text(" ",strip=True))[:750],"contexts":[]})
                    item["contexts"].append(clean(p.get_text(" ",strip=True)))
        return {"aff":aff, "references":refs}
    heading = soup.select_one("h1")
    name = re.sub(r"^(?:Professor|Prof\.|Dr\.?)\s+", "", heading.get_text(" ",strip=True) if heading else "")
    honors=[]
    for p in soup.select("p"):
        text=clean(p.get_text(" ",strip=True))
        if re.search(r"\b(?:is|was) (?:a )?Fellow of (?:both )?the Institute of Electrical and Electronics Engineers",text):
            honors.append("IEEE Fellow")
            if "International Speech Communication Association" in text:
                honors.append("ISCA Fellow")
        if re.search(r"\b(?:is|was) a MacArthur Fellow\b",text):
            honors.append("MacArthur Fellow")
    return {"name":name,"honors":sorted(set(honors))}

class Sources:
    def __init__(self, cache, offline, budget):
        self.cache=Path(cache)
        self.offline=offline
        self.budget=budget
        self.calls=0
        self.records={}
        self.trace={}
        self.used=set()

    def get(self,url):
        self.used.add(url)
        if url in self.records:
            return self.records[url]
        path=self.cache/(hashlib.sha256(url.encode()).hexdigest()+".json")
        self.records[url]=None
        try:
            if path.exists():
                rec=load(path)
                if rec["url"]!=url:
                    raise ValueError("缓存地址不符")
                mode="cache"
            else:
                if self.offline or self.calls>=self.budget:
                    self.trace[url]={"status":"offline_miss" if self.offline else "budget_stop"}
                    return None
                self.calls+=1
                with urlopen(url, timeout=12) as response:
                    if urlsplit(response.url).hostname!=urlsplit(url).hostname:
                        raise ValueError("跨站重定向，需人工核查")
                    raw=response.read(12_000_001)
                if len(raw)>12_000_000:
                    raise ValueError("超过单个来源读取上限")
                rec={"url":url,"sha256":hashlib.sha256(raw).hexdigest(),
                     "retrieved":datetime.now(timezone.utc).isoformat(),"facts":parse(url,raw)}
                if not rec["facts"] or not any(rec["facts"].values() if isinstance(rec["facts"],dict) else rec["facts"]):
                    raise ValueError("未解析到有效资料")
                save(path,rec)
                mode="fetched"
            self.trace[url]={k:v for k,v in rec.items() if k!="facts"} | {"status":mode}
            self.records[url]=rec["facts"]
        except Exception as exc:
            self.trace[url]={"status":"unavailable","reason":str(exc)[:160]}
        return self.records[url]


def affiliation(src, paper, article, full, inst, log):
    records=[a for n,a in article.get("aff",{}).items() if compatible(full,n)]
    if len(records)==1 and records[0]:
        log.append("核对署名绑定的机构 · "+" / ".join(records[0]))
        return inst in " ".join(records[0])
    log.append("HTML 未能绑定个人机构，回读 PDF 首页，仅接受单一机构署名")
    header=(src.get("https://arxiv.org/pdf/"+paper) or {}).get("header","")
    # Require a single university with a joint author block, not mere co-occurrence.
    if norm(full) not in norm(header) or inst not in header:
        return False
    if len(re.findall(r"\b(?:university|universität|université|college)\b",header,re.I))!=1:
        return False
    if re.search(r"[2-9]\s*[A-Za-z]|[∇♠♡♣△]|;\s*\w+",header):
        return False
    log.append("PDF 首页 · "+header[:300])
    return True

def check(row, work, directory, src, audit, old, target):
    ref = row["citing_ref"]
    paper=str(ref.get("arxiv") or "").strip()
    log=[]
    item={"id":row["evidence_id"],"work":row["work_key"],"title":ref["title"],
          "arxiv":paper,"steps":log,"matches":[],"status":"stop"}
    def stop(reason):
        log.append(reason)
        return item
    if row.get("source_set")!="finding":
        return stop("覆盖样本不并入发现层")
    if row.get("polarity")!="positive" or row.get("text_status")!="fulltext_located":
        return stop("没有同时满足正向与正文定位，保留原记录")
    q=next((q for q in row.get("quotes",[]) if q.get("is_primary")), {})
    quote=q.get("text","")
    if COMPARISON.search(quote) and not USE.search(quote):
        return stop("含比较或对照表达，未见明确采用动作，转人工复查")
    if row.get("primary_impact_type") not in {"method_adoption","method_extension","dataset_or_resource_reuse"}:
        return stop("原始影响类型不属于方法采用、扩展或资源复用")
    if audit and (audit.get("status")!="confirmed" or audit.get("gold_polarity")!="positive"):
        return stop("已有复核降级或存疑，禁止自动升级")
    if row.get("needs_review") or not q.get("anchor") or not quote or not USE.search(quote):
        return stop("缺少清晰的采用或复用语句、主锚点，或原判待复核")
    if not ARXIV.fullmatch(paper):
        return stop("当前补查只支持可核对的 arXiv 编号")
    if any(norm(a)==norm(target) for a in ref.get("authors",[]) if target):
        return stop("出现目标作者同名署名，独立性待核")
    candidates=[(a,p) for a in ref.get("authors",[]) for p in directory if compatible(a,p["name"])]
    item["status"]="unresolved"
    if not candidates:
        return stop("补充目录未匹配或来源不可用，身份待查")
    url="https://arxiv.org/html/"+paper
    item.update(url=url,section=q.get("section"),quote=quote,impact=row.get("primary_impact_type"))
    log.append("正文已有采用或复用线索，逐一检查所有署名，名单仅作候选")
    people=(src.get("https://arxiv.org/abs/"+paper) or {}).get("authors",[])
    found=[]
    logged=set()
    for alias,person in candidates:
        names=[n for n in people if compatible(alias,n)]
        if len(names)!=1 or not compatible(person["name"],names[0]):
            log.append(alias+" · 全名缺失、同名或与候选不符，停止该候选")
            continue
        full=names[0]
        if norm(full)==norm(target):
            continue
        prev=old.get((item["id"],alias))
        if alias not in logged:
            if prev:
                log.append(alias+" · 原核查记录："+prev)
            log.append("核对 arXiv 署名 · "+alias+" → "+full)
            logged.add(alias)
        found.append((alias,full,person))
    if not found:
        return stop("没有唯一可核实的署名")
    article=src.get(url) or {}
    key=str(row.get("target_ref_id") or "")
    entry=article.get("references",{}).get(key,{})
    bib=entry.get("bib","")
    title=norm(work.get("title",""))
    arxiv=work.get("arxiv")
    if not ((len(title)>18 and title in norm(bib)) or (arxiv and arxiv in bib)):
        return stop("参考条目与目标论文无法核对，停止升级")
    if not any(norm(quote) in norm(t) for t in entry.get("contexts",[])) or len(norm(quote))<28:
        return stop("原句与该引用链接的段落未能对齐，停止升级")
    item.update(bib=bib,marker=key)
    log.append("原文段落与参考条目 "+key+" 均匹配目标论文")
    for alias,full,person in found:
        inst=person.get("institution")
        if not inst:
            log.append("查到学会名单 · "+person["name"]+" / "+person["honor"]+" "+str(person["year"])+"，继续核对机构")
            continue
        if not affiliation(src,paper,article,full,inst,log):
            log.append(full+" · 机构不符或无法确认，停止该候选")
            continue
        profile=src.get(person["url"]) or {}
        if not compatible(full,profile.get("name","")) or not profile.get("honors"):
            log.append("机构主页未同时确认姓名与荣誉，保留待查")
            continue
        citations=[p for _,n,p in found if n==full and p.get("honor") in profile["honors"]]
        log.append("机构主页确认 · "+full+" / "+", ".join(profile["honors"]))
        item["matches"].append({"alias":alias,"author":full,"institution":inst,"profile":person["url"],
            "honors":profile["honors"],"society":citations})
    if not item["matches"]:
        return stop("未形成完整身份依据，仅保留原始引用判断")
    item["steps"]=list(dict.fromkeys(log))
    log=item["steps"]
    item["status"]="verified_team"
    return stop("共同署名团队证据成立，仅说明论文层面的使用，不推断个人评价或独立增益")

def verify(out, src, audit_rows=None, use_roster=True):
    src.used.clear()
    config=load(out/"config_auto.json")
    works={w["work_key"]:w for w in config["seed_works"]}
    directory=[p for url in DIRECTORIES for p in (src.get(url) or [])]
    previous=load(out/"roster"/"roster_candidates.json",{}) if use_roster else {}
    old={(m["evidence_id"],p["name"]):"；".join(p.get("identity_reasons",[]))
         for p in previous.get("candidates",[]) for m in p.get("matched_citing_papers",[]) if m.get("evidence_id")}
    rows=[r for kind in ["finding","estimation"]
          for r in load(out/f"evidence_{kind}.json")["evidence_rows"]]
    results=[check(r,works.get(r["work_key"],{}),directory,src,(audit_rows or {}).get(r["evidence_id"]),
                   old,config["scholar"].get("name_en","")) for r in rows]
    verified=[r for r in results if r["status"]=="verified_team"]
    result={"scholar":config["scholar"]["name"],"scope":"补查来源限 ISCA 名录、剑桥 Emmanuel 与 Stanford HAI 人员目录。荣誉按主页当前信息，不推断论文发表时的身份。",
            "directory_size":len(directory),"verified_papers":len({r["arxiv"].split("v")[0] for r in verified}),
            "audit_gate":bool(audit_rows),"sources":{u:src.trace[u] for u in sorted(src.used)},"results":results}
    save(out/"coauthor_review.json",result)
    with (out/"coauthor_decisions.jsonl").open("w",encoding="utf8") as f:
        for r in results:
            f.write(json.dumps({k:r[k] for k in ["id","status","steps"]},ensure_ascii=False)+"\n")
    print(out.name, "checked",len(rows),"team",[(r["id"],[m["author"] for m in r["matches"]]) for r in verified])
    return result

def main():
    parser=argparse.ArgumentParser(description="从已有证据重新核对共同作者，保留原始判定")
    parser.add_argument("--root",type=Path,default=Path("out/phaseF"))
    parser.add_argument("--cache",type=Path,default=DEFAULT_CACHE)
    parser.add_argument("--audit",type=Path,default=None,
                        help="可选的复核标签文件；默认读取 <root>/audit/positive_labels.json")
    parser.add_argument("--offline",action="store_true")
    parser.add_argument("--budget",type=int,default=24)
    args=parser.parse_args()
    src=Sources(args.cache,args.offline,args.budget)
    folders=sorted(p.parent for p in args.root.glob("*/config_auto.json"))
    if not folders:
        parser.error("目录中缺少对应结果文件")
    audit_path=args.audit or (args.root/"audit"/"positive_labels.json")
    audits=load(audit_path,{}).get("rows",[])
    for out in folders:
        verify(out,src,{x["evidence_id"]:x for x in audits if x["scholar"]==out.name})
    print("requests",src.calls, "sources",[(k,v["status"]) for k,v in src.trace.items()])

if __name__=="__main__":
    main()

