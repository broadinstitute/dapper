# /// script
# dependencies = ["pymupdf", "pyyaml"]
# ///
"""Sentences, and the shorter spans claims are anchored to, searched in a PDF's text layer."""
import json, sys, re, unicodedata, collections, hashlib
import pymupdf, yaml
pdf_path, corpus_path, paper, minted = sys.argv[1:5]
def norm(s):
    s = unicodedata.normalize("NFKC", s).replace("­", "")
    s = re.sub(r"[‐-―−\-]", "", s)
    s = re.sub(r"[‘’“”'\"`]", "", s)
    return re.sub(r"\s+", "", s)
def layer(path):
    doc = pymupdf.open(path); out = []
    for page in doc:
        out.append("".join(norm(w[4]) for w in page.get_text("words")))
    return doc.page_count, "".join(out)
pages, text = layer(pdf_path)
again = layer(pdf_path)[1]
print(f"{paper}: {pages} pages, {len(text)} characters; extracted twice, same text: {hashlib.sha256(text.encode()).hexdigest() == hashlib.sha256(again.encode()).hexdigest()}")
def count(q):
    n, i = 0, text.find(q)
    while i >= 0 and n < 3:
        n += 1; i = text.find(q, i + 1)
    return n
rows = [r for r in map(json.loads, open(corpus_path)) if r["paper"] == paper]
found = once = total = 0
by = collections.Counter(); tot = collections.Counter()
for r in rows:
    for s in r["sentences"]:
        q = norm(s["text"])
        if len(q) < 8: continue
        n = count(q); total += 1; found += n > 0; once += n == 1
        where = "body" if r["kind"] in ("abstract", "main") else "methods" if r["kind"] == "methods" else "legend" if r["kind"].endswith("legend") else "back"
        tot[where] += 1; by[where] += n > 0
print(f"  sentences: found {found} of {total} ({found/total:.0%}), exactly once {once} ({once/total:.0%}); by place: " + ", ".join(f"{k} {by[k]}/{tot[k]}" for k in tot))
if minted != "-":
    doc = yaml.load(open(minted), Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader))
    spans = []
    for p in doc["paragraphs"]:
        t = p["text"]
        for c in p.get("citations") or []:
            spans.append((t, c["start"], c["end"]))
    f = o = oc = 0; lengths = []
    for t, a, b in spans:
        q = norm(t[a:b]); lengths.append(b - a)
        n = count(q); f += n > 0; o += n == 1
        ctx = norm(t[max(0, a - 32):a]) + q + norm(t[b:b + 32])   # the span with 32 characters of context each side
        oc += count(ctx) == 1 or n == 1
    lengths.sort()
    print(f"  claim and framing spans: {len(spans)}, median {lengths[len(lengths)//2]} characters; found {f} ({f/len(spans):.0%}), "
          f"exactly once {o} ({o/len(spans):.0%}), exactly once with 32 characters of context {oc} ({oc/len(spans):.0%})")
