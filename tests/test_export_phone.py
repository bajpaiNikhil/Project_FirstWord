import json
from pathlib import Path
import numpy as np
import pytest
from firstword.export_phone import MAIN, PARITY, BENCH, label_for
from firstword.openers import GROUPS, OPENERS, URGENT
from firstword.parity_cases import CASES

def rows(): return [json.loads(l) for l in open(PARITY, encoding="utf-8")]

def test_cases_are_many_and_unique():
    assert len(CASES) >= 40 and len(set(CASES)) == len(CASES)

def test_catalog():
    c = json.load(open(MAIN / "catalog.json", encoding="utf-8"))
    assert [g["key"] for g in c["groups"]] == GROUPS and len(GROUPS) == 24
    assert all(g["openers"] == OPENERS[g["key"]] for g in c["groups"])
    assert {g["key"] for g in c["groups"] if g["urgent"]} == set(URGENT) and len(URGENT) == 2
    assert c["cutoff"] == 0.77 and c["fallback"] == 23 and c["max_tokens"] == 64
    assert (MAIN / c["model_file"]).exists() and len(c["model_id"]) == 12

def test_labels():
    assert label_for("urgent_security") == "Urgent security"
    assert label_for("pay_docs") == "Pay documents"
    assert label_for("chitchat_fun") == "Just for fun"
    assert label_for("about_assistant") == "About the assistant"
    assert label_for("fallback") == "Something else"

def test_parity_file():
    r = rows(); assert len(r) == 3100 + len(CASES)
    assert [x["text"] for x in r[3100:]] == CASES
    for x in r: assert x["ids"][0] == 101 and x["ids"][-1] == 102 and len(x["ids"]) <= 64

def test_bench_messages_are_the_validation_texts():
    assert json.load(open(BENCH / "messages.json", encoding="utf-8")) == [x["text"] for x in rows()[:3100]]

@pytest.mark.slow
def test_onnx_matches_torch():
    import onnxruntime as ort
    s = ort.InferenceSession(str(MAIN / "minilm.onnx")); worst = 0.0; bad = []
    for x in rows():
        if not x["cleaned"]: continue
        ids = np.array([x["ids"]], dtype=np.int64)
        z = s.run(["logits"], {"input_ids": ids, "attention_mask": np.ones_like(ids)})[0][0].astype(np.float64)
        p = np.exp(z - z.max()); p /= p.sum(); g = int(p.argmax()); c = float(p[g])
        worst = max(worst, abs(c - x["confidence"]))
        if g != x["group"] or (c >= 0.77 and g != 23) != x["specific"]: bad.append(x["text"][:60])
    print("largest confidence difference", worst)
    assert not bad and worst < 0.001
