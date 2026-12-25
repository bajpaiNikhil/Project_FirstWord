"""Score the saved model on the held-out topics and on the first-look questions. python -m firstword.v2.check"""
from firstword.v2.decode import load, predict
from firstword.v2.train import read, score

def main():
    m, tok = load(); h = read("heldout"); s = score(h, predict(m, tok, [r["text"] for r in h]))
    print(f"held-out topics: {s['n']} messages, category {s['category']:.3f}, topic {s['topic_good']:.3f} of {s['topic_n']}")
    rows = [dict(zip(("text", "category", "topic"), l.rstrip("\n").split("\t"))) for l in open("v2/data/first_look.tsv")]
    known = " ".join(r["text"].lower() for r in read("train")); new = [r for r in rows if r["topic"] and r["topic"] not in known]
    s = score(new, predict(m, tok, [r["text"] for r in new])); print(f"first-look questions whose topic never appears in training: {s['n']}, category {s['category']:.3f}, topic {s['topic_good']:.3f}")
    P = predict(m, tok, [r["text"] for r in rows]); s = score(rows, P)
    print(f"first-look questions: {s['n']}, category {s['category']:.3f}, topic {s['topic_good']:.3f} of {s['topic_n']}\n")
    for r, p in zip(rows, P): print(f"{'ok ' if r['category'] == p['category'] else 'NO '} {r['text'][:52]:52s} {p['category']:18s} {p['confidence']:.2f} {p['kind']:8s} {p['topic'][:28]:28s} -> {p['line']}")

if __name__ == "__main__": main()
