"""Small, explainable BM25 retrieval index; no remote embeddings required."""
import math
import re
from collections import Counter

STOP = set("a an the of and or to for is are was were be been what which how who whose where when can could should would must do does did we i me my our you your it its that this these those in on at as by with from before after about please tell explain list give need required require required requirements".split())

def tokens(text):
    return [t for t in re.findall(r"[^\W_]+", text.lower(), flags=re.UNICODE) if t not in STOP and len(t)>1]

def search(question, chunks, limit=6):
    query = set(tokens(question))
    if not query or not chunks:
        return []
    docs = [Counter(tokens(c["text"]+" "+c["title"])) for c in chunks]
    total = len(docs)
    avg = max(1,sum(sum(d.values()) for d in docs)/total)
    df = Counter(t for d in docs for t in d)
    scored=[]
    for c, counts in zip(chunks,docs):
        matches = query.intersection(counts)
        if not matches:
            continue
        dl = sum(counts.values())
        score = 0
        for t in matches:
            idf = math.log(1+(total-df[t]+.5)/(df[t]+.5))
            f=counts[t]
            score += idf*f*2.2/(f+1.2*(.25+.75*dl/avg))
        scored.append({**c,"score":round(score,3),"matched_terms":sorted(matches)})
    scored.sort(key=lambda x:(-x["score"],-len(x["matched_terms"]),x["id"]))
    if not scored:
        return []
    # Avoid isolated common-word hits in longer queries.
    best=scored[0]
    if len(query)>=3 and len(best["matched_terms"])<2:
        return []
    return [x for x in scored if x["score"]>=max(.65,best["score"]*.18)][:limit]
