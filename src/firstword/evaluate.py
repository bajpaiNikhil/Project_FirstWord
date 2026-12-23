"""Metrics for all students on the same eval set. Reads work/preds/<split>/*.npz.
  python -m firstword.evaluate            # validation
  python -m firstword.evaluate --latency  # also CPU latency + size on disk (batch size 1)
Writes results/<split>/{sweep_all.csv, summary.csv, urgent_misses_*.csv, latency.csv}.
Outcome for a message at cutoff c: specific opener if conf>=c and the predicted group is not `fallback`, else generic fallback.
  right-specific: specific opener of the true group (good)   wrong-specific: specific opener of another group, or for an oos message (bad)
  generic fallback: fine (even if a specific opener would have been possible: it just costs coverage)
Coverage = share of in-scope messages that get a specific opener. Bad-opener rate = wrong-specific / ALL messages (incl. oos)."""
import argparse, glob, json, time
from pathlib import Path
import numpy as np, pandas as pd
from sklearn.metrics import f1_score
from firstword.openers import GROUPS, GROUP_INDEX, URGENT, FALLBACK
from firstword.students.common import eval_set

FB = GROUP_INDEX[FALLBACK]
URG = [GROUP_INDEX[g] for g in sorted(URGENT)]
GRID = [round(float(c), 2) for c in np.arange(0.0, 1.0001, 0.01)]   # rounded: no 0.30000000000000004
BAD_TARGET = 0.02

def outcomes(P, y, oos, c):
    pred, conf = P.argmax(1), P.max(1)
    spec = (conf >= c) & (pred != FB)
    right = spec & (pred == y); wrong = spec & (pred != y)
    ins = ~oos
    d = dict(cutoff=c, coverage=spec[ins].mean(), right_specific_inscope=right[ins].mean(),
             bad_rate=wrong.mean(), generic_rate=(~spec).mean(), oos_recall=(~spec)[oos].mean())
    for g in URG:
        t = y == g; got = spec & (pred == g); tp = (got & t).sum()
        d[f"recall_{GROUPS[g]}"] = tp / t.sum() if t.sum() else np.nan
        d[f"precision_{GROUPS[g]}"] = tp / got.sum() if got.sum() else np.nan
    tu = np.isin(y, URG); d["urgent_recall_any"] = (spec & (pred == y) & tu).sum() / tu.sum()
    d["urgent_casual_or_wrong"] = ((spec & (pred != y)) & tu).sum()
    d["urgent_generic"] = ((~spec) & tu).sum()
    return d

def pick_cutoff(sw):
    ok = sw[sw.bad_rate <= BAD_TARGET]
    return float(ok.cutoff.min()) if len(ok) else None

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--split", default="val"); ap.add_argument("--latency", action="store_true")
    a = ap.parse_args()
    X, y, intents = eval_set(a.split); oos = np.array([i == "oos" for i in intents])
    out = Path("results") / a.split; out.mkdir(parents=True, exist_ok=True)
    sweeps, summ = [], []
    for f in sorted(glob.glob(f"work/preds/{a.split}/*.npz")):
        student, arm = Path(f).stem.split("__")
        P = np.load(f)["probs"]
        sw = pd.DataFrame([outcomes(P, y, oos, c) for c in GRID]); sw.insert(0, "arm", arm); sw.insert(0, "student", student)
        sweeps.append(sw); c = pick_cutoff(sw)
        pred = P.argmax(1)
        row = dict(student=student, arm=arm, group_acc=(pred == y).mean(), macro_f1=f1_score(y, pred, average="macro"),
                   inscope_acc=(pred == y)[~oos].mean(), cutoff_for_2pct_bad=c)
        if c is not None:
            r = sw[sw.cutoff == c].iloc[0].to_dict(); row.update({k: r[k] for k in r if k not in ("student", "arm", "cutoff")})
            conf, spec = P.max(1), (P.max(1) >= c) & (pred != FB); tu = np.isin(y, URG)
            m = tu & ~(spec & (pred == y))
            miss = pd.DataFrame(dict(text=np.array(X)[m], true=[GROUPS[i] for i in y[m]], opener=[GROUPS[p] if s else "fallback(generic)" for p, s in zip(pred[m], spec[m])], conf=conf[m].round(3)))
            miss.insert(0, "kind", np.where(miss.opener == "fallback(generic)", "generic", "casual_or_wrong"))
            miss.sort_values(["kind", "conf"]).to_csv(out / f"urgent_misses_{student}__{arm}.csv", index=False)
        else: row["note"] = "no cutoff reaches <=2% bad-opener rate"
        summ.append(row)
    allsw = pd.concat(sweeps); allsw.round(4).to_csv(out / "sweep_all.csv", index=False)
    S = pd.DataFrame(summ); S.round(4).to_csv(out / "summary.csv", index=False)
    pd.set_option("display.width", 250); pd.set_option("display.max_columns", 30)
    print(S[["student", "arm", "group_acc", "macro_f1", "cutoff_for_2pct_bad", "coverage", "right_specific_inscope", "bad_rate", "oos_recall", "urgent_recall_any", "urgent_casual_or_wrong"]].round(3).to_string(index=False))
    if a.latency: latency(X, out)

def _du(p):
    p = Path(p); return sum(f.stat().st_size for f in p.rglob("*") if f.is_file()) if p.is_dir() else p.stat().st_size

def latency(X, out, n=300, warm=30):
    """Laptop CPU, batch size 1, after warm-up; includes tokenisation. Size = bytes needed to ship the model."""
    import pickle, torch, tempfile
    torch.set_num_threads(torch.get_num_threads())
    rows = []; msgs = (X * 2)[:n + warm]
    def run(name, fn, size):
        for m in msgs[:warm]: fn(m)
        ts = []
        for m in msgs[warm:]:
            t = time.perf_counter(); fn(m); ts.append((time.perf_counter() - t) * 1000)
        rows.append(dict(student=name, p50_ms=np.percentile(ts, 50), p95_ms=np.percentile(ts, 95), size_mb=size / 1e6, threads=torch.get_num_threads()))
        print(rows[-1])
    for arm in ["qwen9b_v1", "qwen9b_v2", "clinc", "mixed"]:
        p = Path(f"work/models/a2_tfidf__{arm}.pkl")
        if p.exists(): m = pickle.load(open(p, "rb")); run(f"a2_tfidf__{arm}", lambda t, m=m: m.predict_proba([t]), p.stat().st_size)
    from sentence_transformers import SentenceTransformer
    enc = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2", device="cpu")
    with tempfile.TemporaryDirectory() as td:
        enc.save(td); sz = _du(td)
    C = np.random.rand(len(GROUPS), 384).astype(np.float32)
    run("a1_centroid(any arm)", lambda t: (enc.encode([t], normalize_embeddings=True) @ C.T), sz + C.nbytes)
    from firstword.students.b_minilm import Clf, AutoTokenizer, BASE, MAXLEN
    for arm in ["qwen9b_v1", "qwen9b_v2", "clinc", "mixed"]:
        d = Path(f"work/models/b_minilm__{arm}")
        if (d / "model.pt").exists():
            tok = AutoTokenizer.from_pretrained(BASE); mdl = Clf(len(GROUPS)); mdl.load_state_dict(torch.load(d / "model.pt")); mdl.eval()
            def f(t, mdl=mdl):
                e = tok([t], truncation=True, max_length=MAXLEN, return_tensors="pt")
                with torch.no_grad(): return torch.softmax(mdl(e["input_ids"], e["attention_mask"]), -1)
            run(f"b_minilm__{arm}", f, _du(d))
    pd.DataFrame(rows).round(2).to_csv(out / "latency.csv", index=False)

if __name__ == "__main__": main()
