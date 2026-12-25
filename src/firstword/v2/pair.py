"""Experiment: the same model, with the previous message as an optional second input.
  [CLS] message [SEP] previous [SEP]     the outputs are read from the message part only; without a previous message it is the ordinary model
Train: python -m firstword.v2.pair --init work/v2/model --out work/v2/try/p1 [--epochs 3] [--lr 3e-5]"""
import argparse, json, math, random, time
from pathlib import Path
import torch, torch.nn.functional as F
from firstword.v2 import decode as D
from firstword.v2.labels import ACTIONS, CATEGORIES, INDEX, KINDS
from firstword.v2.model import FirstwordV2
from firstword.v2.train import read, vary

PREV = 48                                             # pieces kept from the previous message
L = lambda f: [json.loads(l) for l in open(f)]

class PairModel(FirstwordV2):
    def forward(self, ids, mask, seg):                # seg: 0 = the message, 1 = the previous message
        h = self.enc(input_ids=ids, attention_mask=mask, token_type_ids=seg).last_hidden_state
        own = mask * (1 - seg); m = own.unsqueeze(-1).float(); pooled = self.drop((h * m).sum(1) / m.sum(1).clamp(min=1))
        span = self.span(self.drop(h)).masked_fill(own.unsqueeze(-1) == 0, -1e4)
        return self.category(pooled), self.kind(pooled), self.action(pooled), span[..., 0], span[..., 1]

def load(d):
    from transformers import AutoConfig, AutoModel, AutoTokenizer
    m = PairModel(AutoModel.from_config(AutoConfig.from_pretrained(d)), len(CATEGORIES), len(KINDS), len(ACTIONS))
    m.load_state_dict(torch.load(Path(d) / "model.pt", map_location="cpu", weights_only=True)); return m.eval(), AutoTokenizer.from_pretrained(d)

def batch(tok, texts, prevs):
    a = tok(texts, truncation=True, max_length=D.MAXLEN, return_offsets_mapping=True); b = tok([p or "" for p in prevs], truncation=True, max_length=PREV + 1)["input_ids"]
    ids = [x + (y[1:] if p else []) for x, y, p in zip(a["input_ids"], b, prevs)]; n = max(map(len, ids)); pad = lambda x, v: x + [v] * (n - len(x))
    return (torch.tensor([pad(i, tok.pad_token_id) for i in ids]), torch.tensor([pad([1] * len(i), 0) for i in ids]),
            torch.tensor([pad([0] * len(x) + [1] * (len(i) - len(x)), 0) for x, i in zip(a["input_ids"], ids)]), a["offset_mapping"])

@torch.no_grad()
def predict(m, tok, texts, prevs=None, bs=64, cutoff=None):
    out, dev = [], next(m.parameters()).device; m.eval(); prevs = prevs or [None] * len(texts)
    for b in range(0, len(texts), bs):
        T = texts[b:b + bs]; ids, mask, seg, off = batch(tok, T, prevs[b:b + bs]); c, k, a, s, z = [x.softmax(-1).cpu() for x in m(ids.to(dev), mask.to(dev), seg.to(dev))]
        for r, t in enumerate(T):
            n = len(off[r]); p = D.decide(c[r], k[r], a[r], s[r][:n], z[r][:n], off[r], t, cutoff); p["kind_p"] = {x: float(v) for x, v in zip(KINDS, k[r])}; out.append(p)
    return out

SETTLED, LOOK_BACK_CUTOFF = 0.95, 0.60               # set on the practice pairs, 2026-12-25

def look(m, tok, text, previous):
    """Read the message alone. Look back at the previous one only when it is not clear that the message stands on its own. Returns (alone, answer, looked back)."""
    alone = predict(m, tok, [text])[0]; p = alone["kind_p"]
    if not previous or max(p["topic"], p["greeting"]) >= SETTLED: return alone, alone, False
    return alone, predict(m, tok, [text], [previous], cutoff=LOOK_BACK_CUTOFF)[0], True

def send(m, tok, memory, text, now):
    """One message in a chat, start to finish. The app must follow the same steps."""
    memory.expire(now); alone, a, looked = look(m, tok, text, memory.previous); return {**memory.apply(a, now, text, looked), "alone": alone, "looked": looked}

def pairs(split):
    """Real pairs, on the same side of train/dev as in v2/data."""
    side = {r["text"] for r in read(split)}
    out = [dict(text=r["text"], prev=r["before"], category=r["chat_category"], kind=r["kind"], action=r["action"], topic=r["topic"], source="pair") for r in L("work/v2/human_replies.jsonl") if r["text"] in side]
    if split == "dev": return out
    before = {r["text"]: r["before"] for f in ("wildchat_pool", "wildchat_pool2") for r in L(f"work/v2/{f}.jsonl") if r["turn"] == 2}       # labelled without the previous message, so the category of a follow-up is left open
    return out + [dict(r, prev=before[r["text"]], category=None if r["kind"] == "follow_up" else r["category"], source="pair") for r in read(split) if r["source"] in ("human", "agreed") and r["text"] in before]

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--init", default="work/v2/model"); ap.add_argument("--out", type=Path, required=True); ap.add_argument("--epochs", type=int, default=3); ap.add_argument("--lr", type=float, default=3e-5); ap.add_argument("--times", type=int, default=3); ap.add_argument("--stranger", type=float, default=.2); ap.add_argument("--short", type=float, default=0.0, help="how often a small pointing word (it, this, that) is mistyped"); ap.add_argument("--seed", type=int, default=13); a = ap.parse_args()
    random.seed(a.seed); torch.manual_seed(a.seed); dev = "mps" if torch.backends.mps.is_available() else "cpu"; m, tok = load(a.init); m.to(dev)
    single, P, dv = read("train"), pairs("train"), pairs("dev"); real = [r for r in single if r["source"] in ("human", "agreed")]; prevs = [r["prev"] for r in P] + [r["text"] for r in real if len(r["text"].split()) > 3]
    print(f"single {len(single)}, pairs {len(P)}, dev pairs {len(dv)}", flush=True); BS = 32; rows = single + [r for r in real if r["source"] == "human"] + P * a.times; steps = a.epochs * (math.ceil(len(rows) / BS) + 1)
    opt = torch.optim.AdamW(m.parameters(), lr=a.lr, weight_decay=.01); sched = torch.optim.lr_scheduler.OneCycleLR(opt, a.lr, total_steps=steps, pct_start=.1, anneal_strategy="linear")
    ce = lambda p, y, s=0.0: F.cross_entropy(p, y, ignore_index=-100, label_smoothing=s) if (y != -100).any() else p.sum() * 0
    for ep in range(a.epochs):
        m.train(); t0, tot = time.time(), 0
        E = [vary(dict(r, prev=random.choice(prevs)) if "prev" not in r and r["source"] in ("human", "agreed") and r["kind"] != "follow_up" and random.random() < a.stranger else r, .6, a.short) for r in rows]       # an unrelated previous message changes nothing
        random.shuffle(E); E = [r for i in range(0, len(E), BS * 20) for r in sorted(E[i:i + BS * 20], key=lambda r: len(r["text"]) + len(r.get("prev") or ""))]; B = [E[i:i + BS] for i in range(0, len(E), BS)]; random.shuffle(B)
        for X in B:
            ids, mask, seg, off = batch(tok, [r["text"] for r in X], [r.get("prev") for r in X]); y = lambda f, ix: torch.tensor([ix(r[f]) if r.get(f) else -100 for r in X]).to(dev); s, z = [], []
            for r, o in zip(X, off):
                if r["topic"] is None: s.append(-100); z.append(-100); continue
                i = r["text"].find(r["topic"]) if r["topic"] else -1; j = i + len(r["topic"]); p = [n for n, (u, v) in enumerate(o) if v > u and u < j and v > i] if i >= 0 else []; s.append(p[0] if p else 0); z.append(p[-1] if p else 0)
            pc, pk, pa, ps, pz = m(ids.to(dev), mask.to(dev), seg.to(dev)); s, z = torch.tensor(s).to(dev), torch.tensor(z).to(dev)
            loss = ce(pc, y("category", INDEX.get), .1) + ce(pk, y("kind", KINDS.index)) + ce(pa, y("action", ACTIONS.index)) + (ce(ps, s) + ce(pz, z)) / 2
            opt.zero_grad(); loss.backward(); torch.nn.utils.clip_grad_norm_(m.parameters(), 1.0); opt.step(); sched.step(); tot += loss.item()
        Q = predict(m, tok, [r["text"] for r in dv], [r["prev"] for r in dv]); f = [r["kind"] == "follow_up" for r in dv]; g = [q["kind"] == "follow_up" for q in Q]
        print(f"epoch {ep + 1}/{a.epochs} loss {tot / len(B):.3f} dev pairs: category {sum(r['category'] == q['category'] for r, q in zip(dv, Q))} follow-ups {sum(x and y for x, y in zip(f, g))}/{sum(f)} false {sum(y and not x for x, y in zip(f, g))} ({time.time() - t0:.0f}s)", flush=True)
    a.out.mkdir(parents=True, exist_ok=True); torch.save({k: v.cpu() for k, v in m.state_dict().items()}, a.out / "model.pt"); tok.save_pretrained(a.out); m.enc.config.save_pretrained(a.out)
if __name__ == "__main__": main()
