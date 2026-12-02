"""Can a paragraph, and a sentence inside it, be given as a byte range of the fetched XML file?"""
import json, sys, re
from xml.parsers import expat
xml_path, units_path, corpus_path, paper = sys.argv[1:5]
raw = open(xml_path, "rb").read()
paras, stack, cur = [], [], None
p = expat.ParserCreate()
def start(name, attrs):
    global cur
    stack.append(name)
    if name == "p" and cur is None:
        cur = {"start": p.CurrentByteIndex, "chunks": [], "depth": len(stack)}
def end(name):
    global cur
    if name == "p" and cur is not None and len(stack) == cur["depth"]:
        cur["end"] = raw.index(b">", p.CurrentByteIndex) + 1
        paras.append(cur); cur = None
    stack.pop()
def chars(data):
    if cur is not None:
        cur["chunks"].append((p.CurrentByteIndex, data))
p.StartElementHandler, p.EndElementHandler, p.CharacterDataHandler = start, end, chars
p.Parse(raw, True)
def build(par):
    """collapsed text, and for each collapsed char the (byte_start, byte_end) of its source in the file"""
    out_chars, spans, prev_space = [], [], True
    for idx, data in par["chunks"]:
        enc = data.encode("utf-8")
        literal = raw[idx:idx + len(enc)] == enc
        pos = idx
        for ch in data:
            if literal:
                b0, b1 = pos, pos + len(ch.encode("utf-8")); pos = b1
            else:  # an entity or character reference: the whole reference stands for the character(s)
                b0, b1 = idx, raw.index(b";", idx) + 1
            if ch.isspace():
                if not prev_space:
                    out_chars.append(" "); spans.append((b0, b1)); prev_space = True
            else:
                out_chars.append(ch); spans.append((b0, b1)); prev_space = False
    while out_chars and out_chars[-1] == " ":
        out_chars.pop(); spans.pop()
    return "".join(out_chars), spans
index = {}
for par in paras:
    text, spans = build(par)
    par["text"], par["spans"] = text, spans
    index.setdefault(text, []).append(par)
units = {u["id"]: u for u in json.load(open(units_path))}
corpus = [json.loads(l) for l in open(corpus_path) if json.loads(l)["paper"] == paper and not json.loads(l).get("added_from_xml")]
matched = clean = tagged = entity = total = para_total = 0
examples = []
for row in corpus:
    para_total += 1
    hits = index.get(row["text"]) or []
    if len(hits) != 1:
        continue
    matched += 1
    par = hits[0]
    for s in row["sentences"]:
        total += 1
        a, b = s["start"], s["end"]
        while b > a and row["text"][b - 1] == " ":
            b -= 1
        b0, b1 = par["spans"][a][0], par["spans"][b - 1][1]
        frag = raw[b0:b1].decode("utf-8")
        same = " ".join(frag.split()) == row["text"][a:b]
        clean += same
        tagged += "<" in frag
        entity += ("&" in frag) and "<" not in frag
        if not same and len(examples) < 3:
            examples.append((s["sid"], row["text"][a:b][:90], frag[:170]))
print(f"{paper}: {len(paras)} <p> elements in the XML; {matched} of {para_total} corpus paragraphs are exactly one <p> (a single byte range)")
print(f"  sentences in those paragraphs: {total}; byte range reads the same as the sentence: {clean} ({clean/total:.0%}); "
      f"contains markup: {tagged} ({tagged/total:.0%}); contains only character references: {entity}")
for e in examples: print("   e.g.", e)
