"""ROUGE-1 comparison. Usage: python evaluate.py document.txt human_summary.txt"""
import sys
from collections import Counter
from app import nlp

def rouge1(system, reference):
    s, r = Counter(map(nlp.stem, nlp.words(system))), Counter(map(nlp.stem, nlp.words(reference)))
    hit = sum((s & r).values())
    p, rc = hit / max(sum(s.values()), 1), hit / max(sum(r.values()), 1)
    return p, rc, 2 * p * rc / max(p + rc, 1e-9)

doc, ref = (open(f, encoding="utf-8").read() for f in sys.argv[1:3])
for name, out in {"Lead-6 baseline": nlp.sentences(doc)[:6], "TextRank": nlp.summarize(doc, 6)}.items():
    print("%-16s P=%.3f R=%.3f F1=%.3f" % (name, *rouge1(" ".join(out), ref)))
