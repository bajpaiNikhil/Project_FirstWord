"""Turns the raw v2 phone measurements into one table, next to version 1's.   python -m firstword.v2.bench_report [RAW_DIR]
Reads work/v2/bench/raw (written by v2/check100/phone_app/bench.sh) -> results/phone_v2/summary.csv
"while typing" = one run every 200 ms, each message read alone, on the same messages as version 1. "in a chat" = real pairs, with a second run when the model looks back."""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
from firstword.phone_report import heat_rows, memory_rows, percentiles, row, speed_rows
from firstword.v2.pair_exam import luck
from firstword.v2.train import token_f1

L = lambda f: [json.loads(l) for l in open(f)]

def right(P):
    """model answers by id -> which are right, for every measure"""
    E, F, S = L("v2/label/gold_test.jsonl"), L("v2/data/fresh.jsonl"), L("work/v2/sealed3.jsonl"); o = {}
    g = [(r, P[f"exam{i}"]) for i, r in enumerate(E) if f"exam{i}" in P]; o["main exam, category"] = [p["category"] in r["categories"] for r, p in g]
    for k in ("kind", "action"): o[f"main exam, {k}"] = [p[k] == r[k] for r, p in g]
    o["main exam, topic"] = [token_f1(r["topic_copied"], p["topic"]) >= .6 for r, p in g if r["kind"] == "topic"]
    g = [(r, P[f"fresh{i}"]) for i, r in enumerate(F) if f"fresh{i}" in P]
    for k in ("category", "kind", "action"): o[f"first sealed set, {k}"] = [p[k] == r[k] for r, p in g]
    g = [(r, P[f"pair{i}"]) for i, r in enumerate(S) if f"pair{i}" in P]; o["chat pairs, category in the chat"] = [p["chat_category"] == r["chat_category"] for r, p in g]
    o["chat pairs, follow-ups found"] = [p["kind"] == "follow_up" for r, p in g if r["kind"] == "follow_up"]; o["chat pairs, others left alone"] = [p["kind"] != "follow_up" for r, p in g if r["kind"] != "follow_up"]
    return {k: v for k, v in o.items() if v}

def main():
    raw = Path(sys.argv[1] if len(sys.argv) > 1 else "work/v2/bench/raw"); D = {f: pd.read_csv(raw / f"{f}.csv") for f in ("paced", "chat", "speed", "load", "memory", "control", "heat")}
    rows = speed_rows("while typing", D["paced"]); c = D["chat"]; rows += percentiles("in a chat, all", c.ms) + [row("in a chat, all", "looked back", c.looked.mean(), "share")]
    for n, g in (("in a chat, looked back", c[c.looked]), ("in a chat, did not look back", c[~c.looked]), ("in a chat, whole message typed", c[c.whole])): rows += percentiles(n, g.ms) if len(g) else []
    rows += speed_rows("back to back", D["speed"]) + [row("first launch, copies the model", "once", float((raw / "first_launch_ms.txt").read_text()), "ms")]
    rows += [row("model load in a fresh process", "median", D["load"].ms.median(), "ms"), row("model load in a fresh process", "slowest", D["load"].ms.max(), "ms")] + memory_rows(D["memory"]) + heat_rows(D["control"], D["heat"])
    X = L(raw / "precision.csv"); by = {m: {r["id"]: r for r in X if r["model"] == m} for m in ("full", "int8")}; R = {m: right(p) for m, p in by.items()}; both = {}
    for m in by:
        rows += [row(m, k, np.mean(v), "share") for k, v in R[m].items()] + percentiles(f"{m}, back to back, one run", [r["alone_ms"] for r in by[m].values()])
    same = lambda k: np.mean([by["int8"][i][k] == r[k] for i, r in by["full"].items()]); rows += [row("int8 gives the same answer as full", k, same(k), "share") for k in ("category", "kind", "action", "topic")]
    d = pd.DataFrame(rows).round(4); print(d.to_string(index=False)); print("\n8-bit against full:"); [print(f"  {k:36s} {sum(R['full'][k])} -> {sum(v)} of {len(v)}   ({luck(R['full'][k], v)})") for k, v in R["int8"].items()]
    if len(sys.argv) == 1: Path("results/phone_v2").mkdir(parents=True, exist_ok=True); d.to_csv("results/phone_v2/summary.csv", index=False)
if __name__ == "__main__": main()
