"""Is the model learning the pattern or copying its training messages? HF_HUB_OFFLINE=1 PYTHONPATH=src python -m firstword.v2.overfit MODEL_DIR..."""
import json, random, sys
from firstword.v2.data import norm
from firstword.v2.decode import load, predict
from firstword.v2.train import read, token_f1

FIELDS = ("category", "kind", "action")
def typo(t, rng):
    w = t.split(); i = max(range(len(w)), key=lambda i: (len(w[i]), rng.random())); x = w[i]
    if len(x) > 3: j = rng.randrange(1, len(x) - 2); w[i] = x[:j] + x[j + 1] + x[j] + x[j + 2:]
    return " ".join(w)
CHANGES = {"typo": typo, "hey": lambda t, r: "hey " + t, "please": lambda t, r: t.rstrip("?.! ") + " please", "lower case": lambda t, r: t.lower().rstrip("?.!")}

def main():
    train = read("train"); sets = [frozenset(norm(r["text"]).split()) for r in train]; rng = random.Random(5)
    seen = rng.sample([r for r in train if r["source"] == "human"], 500); check = [json.loads(l) for l in open("work/v2/human_check300.jsonl")]
    def like(t): w = frozenset(norm(t).split()); return max((len(w & s) / len(w | s) for s in sets if s), default=0)
    sim = [like(r["text"]) for r in check]; cut = sorted(sim)[len(sim) // 2]; dev = [r for r in read("dev") if r["source"] == "human"]
    acc = lambda R, P, k: sum(r[k] == p[k] for r, p in zip(R, P)) / max(1, len(R))
    for d in sys.argv[1:]:
        m, tok = load(d); run = lambda T: predict(m, tok, T); print(f"\n{d}")
        a, b, c = run([r["text"] for r in seen]), run([r["text"] for r in dev]), run([r["text"] for r in check])
        for k in FIELDS: print(f"  {k:9s} trained on {acc(seen, a, k):.1%} | unseen, same sources {acc(dev, b, k):.1%} (n={len(dev)}) | check set {acc(check, c, k):.1%}")
        far, near = ([(r, p) for r, p, s in zip(check, c, sim) if (s < cut) == lo] for lo in (True, False))
        print(f"  check set category: least like training {sum(r['category'] == p['category'] for r, p in far)}/{len(far)}, most like training {sum(r['category'] == p['category'] for r, p in near)}/{len(near)} (split at {cut:.2f} word overlap)")
        for n, f in CHANGES.items():
            q = random.Random(9); s2, c2 = run([f(r["text"], q) for r in seen]), run([f(r["text"], q) for r in check]); same = lambda x, y: sum(i["category"] == j["category"] for i, j in zip(x, y)) / len(x)
            print(f"  same category after '{n}': trained on {same(a, s2):.1%}, check set {same(c, c2):.1%} | check set right {acc(check, c, 'category'):.1%} -> {acc(check, c2, 'category'):.1%}")
if __name__ == "__main__": main()
