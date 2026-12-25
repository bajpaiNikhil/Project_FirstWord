"""Train the four-output model. python -m firstword.v2.train [--init article1|base] [--epochs 6] [--human 1] [--smooth 0] [--vary 0] [--out work/v2/model]
article1 = your fine-tuned Article 1 weights. base = the original MiniLM (downloads from Hugging Face)."""
import argparse, collections, json, math, random, re, time
from pathlib import Path
import torch, torch.nn.functional as F
from transformers import AutoConfig, AutoModel, AutoTokenizer
from firstword.v2.decode import MAXLEN, MODEL_DIR, predict
from firstword.v2.labels import ACTIONS, CATEGORIES, INDEX, KINDS
from firstword.v2.model import FirstwordV2

A1, BASE, SEED = Path("work/models/b_minilm__clinc"), "sentence-transformers/all-MiniLM-L6-v2", 13
read = lambda n: [json.loads(l) for l in open(f"v2/data/{n}.jsonl")]

def token_f1(a, b):
    a, b = a.lower().split(), b.lower().split(); c = sum((collections.Counter(a) & collections.Counter(b)).values())
    return 2 * c / (len(a) + len(b)) if a and b else float(a == b)

def score(rows, preds):
    t = [(r, p) for r, p in zip(rows, preds) if r.get("topic")]
    part = lambda k: sum(r[k] == p[k] for r, p in zip(rows, preds) if r.get(k)) / max(1, sum(bool(r.get(k)) for r in rows))
    return dict(n=len(rows), kind=part("kind"), action=part("action"), category=sum(r["category"] == p["category"] for r, p in zip(rows, preds)) / len(rows),
                topic_good=sum(token_f1(r["topic"], p["topic"]) >= .6 for r, p in t) / max(1, len(t)), topic_n=len(t))

KEYS = {a: b for row in ("qwertyuiop", "asdfghjkl", "zxcvbnm") for a, b in zip(row, row[1:] + row[-2])}
POINTERS = re.compile(r"\b(it|its|this|that|these|those|them|they|one|ones|above|same|more|again|the|his|her)\b", re.I)      # small words that point back at something
try: WORDS = {l.strip().lower() for l in open("/usr/share/dict/words") if len(l.strip()) > 2}      # a slip must not make another real word, like it -> git
except OSError: WORDS = set()
REAL = {"git", "api", "ios", "tho", "thx", "i", "a", "is", "in", "if", "at", "to", "on", "or", "he", "she", "me", "we", "us", "so", "no", "not", "its", "it", "his", "hits", "sit", "bit", "fit", "hat", "tat", "than", "then", "they", "them", "there", "here", "her", "hers", "this", "that", "these", "those", "one", "ones", "done", "gone", "on", "ore", "ne", "same", "some", "more", "mare", "again", "gain", "the", "he", "above"}
WORDS |= REAL
def slip(w):
    """A short word typed wrongly: tit, ti, itt, thsi."""
    for _ in range(20):
        i = random.randrange(len(w)); c = w[i].lower(); near = KEYS.get(c, c)
        x = random.choice([w[:i] + near + w[i:], w[:i] + c + w[i:], w[:i] + w[i + 1:], w[:i] + near + w[i + 1:], w[:i] + w[i + 1:i + 2] + w[i] + w[i + 2:], random.choice("rtyghuio") + w])
        if len(x) > 1 and x.lower() not in WORDS: return x
    return w
def slip_pointer(t, a, b):
    """Mistype one pointing word outside the topic. Returns the text and where the topic is now."""
    m = [x for x in POINTERS.finditer(t) if a < 0 or x.end() <= a or x.start() >= b]
    if not m: return None
    x = random.choice(m); w = slip(x[0]); d = len(w) - len(x[0]); moved = a >= 0 and x.end() <= a; return t[:x.start()] + w + t[x.end():], a + d * moved, b + d * moved

def vary(r, p, short=0.0):
    """A slightly different copy of a message (typo, small word in front, lower case), so the same text is not seen again and again. The topic moves with it."""
    if random.random() >= p: return r
    t = r["text"]; a = t.find(r["topic"]) if r["topic"] else -1; b = a + len(r["topic"] or ""); how = random.random()
    slipped = slip_pointer(t, a, b) if short and random.random() < short else None
    if slipped: t, a, b = slipped
    elif how < .5:                                                # a typo keeps the length, so the topic stays at the same place
        i = [i for i in range(1, len(t) - 2) if t[i - 1:i + 3].isalpha()]
        if i:
            i = random.choice(i); t = t[:i] + (t[i + 1] + t[i] + t[i + 2:] if random.random() < .5 else KEYS.get(t[i], t[i]) + t[i + 1:])
    elif how < .7 and r["kind"] != "greeting": f = random.choice(["hey ", "hi, ", "ok ", "please ", "so "]); t = f + t; a, b = (a + len(f), b + len(f)) if a >= 0 else (a, b)
    if how >= .7 or random.random() < .3: l = t.lower(); t = l if len(l) == len(t) else t
    if how >= .85: e = t.rstrip("?.! "); t = e if len(e) >= max(b, 1) else t
    return {**r, "text": t, "topic": t[a:b] if a >= 0 else r["topic"]}

def encode(tok, rows, dev):
    e = tok([r["text"] for r in rows], padding=True, truncation=True, max_length=MAXLEN, return_tensors="pt", return_offsets_mapping=True)
    cat = torch.tensor([INDEX[r["category"]] for r in rows]); kind = torch.tensor([KINDS.index(r["kind"]) if r["kind"] else -100 for r in rows]); act = torch.tensor([ACTIONS.index(r["action"]) if r.get("action") else -100 for r in rows]); s, z = [], []
    for r, off in zip(rows, e["offset_mapping"].tolist()):
        if r["topic"] is None: s.append(-100); z.append(-100); continue
        a = r["text"].find(r["topic"]) if r["topic"] else -1; b = a + len(r["topic"])
        p = [i for i, (x, y) in enumerate(off) if y > x and x < b and y > a] if a >= 0 else []
        s.append(p[0] if p else 0); z.append(p[-1] if p else 0)
    return e["input_ids"].to(dev), e["attention_mask"].to(dev), cat.to(dev), kind.to(dev), act.to(dev), torch.tensor(s).to(dev), torch.tensor(z).to(dev)

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--init", default="article1", choices=["article1", "base"]); ap.add_argument("--epochs", type=int, default=6); ap.add_argument("--human", type=int, default=1, help="count each human-written message this many times"); ap.add_argument("--smooth", type=float, default=0.0, help="label smoothing: stops the model from becoming too sure of the training labels"); ap.add_argument("--vary", type=float, default=0.0, help="how often a training message is changed a little"); ap.add_argument("--seed", type=int, default=SEED); ap.add_argument("--out", type=Path, default=MODEL_DIR); a = ap.parse_args()
    random.seed(a.seed); torch.manual_seed(a.seed); dev = "cuda" if torch.cuda.is_available() else "mps" if torch.backends.mps.is_available() else "cpu"
    if a.init == "base": enc, tok = AutoModel.from_pretrained(BASE), AutoTokenizer.from_pretrained(BASE)
    else:
        enc, tok = AutoModel.from_config(AutoConfig.from_pretrained(A1)), AutoTokenizer.from_pretrained(A1)
        w = torch.load(A1 / "model.pt", map_location="cpu", weights_only=True); enc.load_state_dict({k[4:]: v for k, v in w.items() if k.startswith("enc.")})
    model = FirstwordV2(enc, len(CATEGORIES), len(KINDS), len(ACTIONS)).to(dev); tr, dv = read("train"), read("dev"); seen = random.sample([r for r in tr if r["source"] == "human"], 400); dh = [r for r in dv if r["source"] == "human"]; tr += [r for r in tr if r["source"] == "human"] * (a.human - 1); BS = 32; steps = a.epochs * (math.ceil(len(tr) / BS) + 1)
    opt = torch.optim.AdamW(model.parameters(), lr=5e-5, weight_decay=.01); sched = torch.optim.lr_scheduler.OneCycleLR(opt, 5e-5, total_steps=steps, pct_start=.1, anneal_strategy="linear"); best = -1
    n = collections.Counter(r["category"] for r in tr); wt = torch.tensor([min(3.0, (200 / max(1, n[c])) ** .5) for c in CATEGORIES]).to(dev)   # small categories count a little more
    ce = lambda p, y: F.cross_entropy(p, y, ignore_index=-100) if (y != -100).any() else p.sum() * 0
    for ep in range(a.epochs):
        model.train(); random.shuffle(tr); t0, tot = time.time(), 0
        chunks = [sorted(tr[i:i + BS * 20], key=lambda r: len(r["text"])) for i in range(0, len(tr), BS * 20)]      # similar lengths together: less padding
        order = [c[j:j + BS] for c in chunks for j in range(0, len(c), BS)]; random.shuffle(order)
        for batch in order:
            ids, mask, c, k, x, s, z = encode(tok, [vary(r, a.vary) for r in batch], dev); pc, pk, px, ps, pz = model(ids, mask)
            loss = F.cross_entropy(pc, c, weight=wt, label_smoothing=a.smooth) + ce(pk, k) + ce(px, x) + (ce(ps, s) + ce(pz, z)) / 2
            opt.zero_grad(); loss.backward(); torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0); opt.step(); sched.step(); tot += loss.item()
        d = score(dv, predict(model, tok, [r["text"] for r in dv])); m = d["category"] + d["topic_good"] + (d["kind"] + d["action"]) / 2
        print(f"epoch {ep + 1}/{a.epochs} loss {tot * BS / len(tr):.3f} dev category {d['category']:.3f} topic {d['topic_good']:.3f} kind {d['kind']:.3f} action {d['action']:.3f} | human messages: trained on {score(seen, predict(model, tok, [r['text'] for r in seen]))['category']:.3f}, unseen {score(dh, predict(model, tok, [r['text'] for r in dh]))['category']:.3f} ({time.time() - t0:.0f}s)", flush=True)
        if m > best: best = m; a.out.mkdir(parents=True, exist_ok=True); torch.save({k: v.cpu() for k, v in model.state_dict().items()}, a.out / "model.pt"); tok.save_pretrained(a.out); model.enc.config.save_pretrained(a.out)

if __name__ == "__main__": main()
