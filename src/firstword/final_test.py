"""The ONE test-split run. Reads results/test/preregistration.json (written from validation results before this ran).
Loads already-trained models from disk. Retrains nothing. Refuses to run twice (results/test/RUN.done).
  python -m firstword.final_test"""
import json, sys, time
from pathlib import Path
import numpy as np, pandas as pd
import torch
from sklearn.metrics import f1_score
from firstword.common import pick_device
from firstword.openers import GROUPS
from firstword.evaluate import outcomes, GRID, FB, URG
from firstword.students.common import eval_set, arm_data

OUT = Path("results/test")

def probs_b(arm, X):
    from transformers import AutoTokenizer
    from firstword.students.b_minilm import Clf, BASE, predict
    dev = pick_device(); tok = AutoTokenizer.from_pretrained(BASE)
    m = Clf(len(GROUPS)); m.load_state_dict(torch.load(f"work/models/b_minilm__{arm}/model.pt")); m.to(dev)
    return predict(m, tok, X, dev)

def probs_knn(arm, X):
    from sentence_transformers import SentenceTransformer
    enc = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2", device=pick_device())
    t, yt = arm_data(arm)
    ET = enc.encode(t, batch_size=128, normalize_embeddings=True, show_progress_bar=False)
    EX = enc.encode(X, batch_size=128, normalize_embeddings=True, show_progress_bar=False)
    k = 15; sim = EX @ ET.T; idx = np.argpartition(-sim, k, axis=1)[:, :k]
    P = np.zeros((len(X), len(GROUPS)))
    for i in range(len(X)): np.add.at(P[i], yt[idx[i]], np.exp(sim[i, idx[i]] / 0.05))
    return P / P.sum(1, keepdims=True)

def main():
    if (OUT / "RUN.done").exists(): sys.exit("The test split was already used once (results/test/RUN.done). Not running again.")
    pre = json.load(open(OUT / "preregistration.json"))
    (OUT / "RUN.done").write_text(time.strftime("%F %T"))          # lock first: even a crash counts as the one run
    X, y, intents = eval_set("test"); oos = np.array([i == "oos" for i in intents])
    rows, sweeps = [], []
    for r in pre["runs"]:
        P = probs_b(r["arm"], X) if r["student"] == "b_minilm" else probs_knn(r["arm"], X)
        pred = P.argmax(1); d = outcomes(P, y, oos, r["cutoff"])
        d.update(name=r["name"], student=r["student"], arm=r["arm"], group_acc=(pred == y).mean(), macro_f1=f1_score(y, pred, average="macro"),
                 n_test=len(y), n_inscope=int((~oos).sum()), n_oos=int(oos.sum()))
        rows.append(d)
        sw = pd.DataFrame([outcomes(P, y, oos, c) for c in GRID]); sw.insert(0, "arm", r["arm"]); sw.insert(0, "student", r["student"]); sweeps.append(sw)
        conf, spec = P.max(1), (P.max(1) >= r["cutoff"]) & (pred != FB); m = np.isin(y, URG) & ~(spec & (pred == y))
        pd.DataFrame(dict(text=np.array(X)[m], true=[GROUPS[i] for i in y[m]], opener=[GROUPS[p] if s else "fallback(generic)" for p, s in zip(pred[m], spec[m])],
                          conf=conf[m].round(3))).sort_values("conf").to_csv(OUT / f"urgent_misses_{r['student']}__{r['arm']}.csv", index=False)
    T = pd.DataFrame(rows); cols = ["name", "cutoff", "group_acc", "macro_f1", "coverage", "right_specific_inscope", "bad_rate", "generic_rate", "oos_recall",
                                    "urgent_recall_any", "urgent_casual_or_wrong", "urgent_generic"] + [c for c in T if c.startswith(("recall_", "precision_"))]
    T[cols].round(4).to_csv(OUT / "final_table.csv", index=False); pd.concat(sweeps).round(4).to_csv(OUT / "sweep_test.csv", index=False)
    pd.set_option("display.width", 250); pd.set_option("display.max_columns", 30)
    print(T[cols].round(3).T.to_string())

if __name__ == "__main__": main()
