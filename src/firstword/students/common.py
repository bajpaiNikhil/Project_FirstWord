"""Shared by all students: data arms, validation set, prediction file format.
Every student writes work/preds/<split>/<student>__<arm>.npz with probs [N, n_groups] for the eval set
(in CLINC order, in-scope + oos), so evaluate.py treats all students the same."""
import json
from pathlib import Path
import numpy as np
from firstword.openers import GROUPS, GROUP_INDEX, INTENT_TO_GROUP
from firstword.text import simple_form

ARMS = ["qwen9b_v1", "qwen9b_v2", "clinc", "mixed"]   # small-teacher arm dropped by the user for now
GEN_TAG = {"qwen9b_v1": "full1", "qwen9b_v2": "full1+full2"}

def _read(p): return [json.loads(l) for l in open(p)]

def clinc(split):
    rows = _read(f"data/clinc/{split}.jsonl")
    return [simple_form(r["text"]) for r in rows], np.array([GROUP_INDEX[INTENT_TO_GROUP[r["intent"]]] for r in rows]), [r["intent"] for r in rows]

def arm_data(arm):
    """Training texts + group labels for an arm. Seeded shuffle is applied by the trainer."""
    def synth(tag):
        rows = _read(f"work/clean/{tag}/clean.jsonl")
        return [simple_form(r["text"]) for r in rows], [GROUP_INDEX[r["group"]] for r in rows]
    def real():
        t, y, _ = clinc("train"); return t, list(y)
    if arm in ("qwen9b_v1", "qwen9b_v2"): t, y = synth(GEN_TAG[arm])
    elif arm == "clinc": t, y = real()
    elif arm == "mixed":
        t1, y1 = synth(GEN_TAG["qwen9b_v2"]); t2, y2 = real(); t, y = t1 + t2, y1 + y2
    else: raise ValueError(arm)
    return t, np.array(y)

def eval_set(split="val"):
    assert split in ("val", "test")
    return clinc(split)

def save_preds(split, student, arm, probs, extra=None):
    d = Path("work/preds") / split; d.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(d / f"{student}__{arm}.npz", probs=probs.astype(np.float32), **(extra or {}))

def parse_args(desc):
    import argparse
    ap = argparse.ArgumentParser(description=desc)
    ap.add_argument("--arms", default=",".join(ARMS))
    ap.add_argument("--split", default="val", choices=["val", "test"], help="test only when the user says so")
    return ap.parse_args()
