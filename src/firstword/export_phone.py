"""Writes everything the Android app needs:  python -m firstword.export_phone
  main/assets         minilm.onnx, vocab.txt, catalog.json (groups, openers, cutoff)
  androidTest/assets  parity.jsonl: expected answers from the ORIGINAL PyTorch model, one message at a time on CPU
  benchmark/assets    minilm_int8.onnx, messages.json
Only the CLINC validation split is read."""
import hashlib, json, os, shutil
from pathlib import Path
import torch
from firstword.openers import GROUPS, GROUP_INDEX, OPENERS, URGENT, FALLBACK
from firstword.parity_cases import CASES
from firstword.text import simple_form

os.environ["ORT_DISABLE_TELEMETRY"] = "1"   # onnxruntime reports usage to Microsoft by default; must be set before it is imported
CUTOFF, MODEL_DIR = 0.77, Path("work/models/b_minilm__clinc")   # cutoff: results/test/preregistration.json
SRC = Path("android/app/src")
MAIN, BENCH = SRC / "main/assets", SRC / "benchmark/assets"
PARITY = SRC / "androidTest/assets/parity.jsonl"
LABELS = {"pay_docs": "Pay documents", "chitchat_fun": "Just for fun",
          "about_assistant": "About the assistant", FALLBACK: "Something else"}

def label_for(key: str) -> str:
    return LABELS.get(key) or key.replace("_", " ").capitalize()

def load_model():
    from transformers import AutoTokenizer
    from firstword.students.b_minilm import Clf, MAXLEN
    m = Clf(len(GROUPS)); m.load_state_dict(torch.load(MODEL_DIR / "model.pt")); m.eval()
    return m, AutoTokenizer.from_pretrained(MODEL_DIR), MAXLEN

def export_onnx(model, path):
    ids = torch.tensor([[101, 2054, 2003, 102]]); n = torch.export.Dim("length", min=2, max=64)
    torch.onnx.export(model, (ids, torch.ones_like(ids)), str(path), dynamo=True, external_data=False,
                      input_names=["input_ids", "attention_mask"], output_names=["logits"],
                      dynamic_shapes=({1: n}, {1: n}))

@torch.no_grad()
def expected(model, tok, maxlen, text):
    c = simple_form(text); e = tok(c, truncation=True, max_length=maxlen, return_tensors="pt")
    p = torch.softmax(model(e["input_ids"], e["attention_mask"]).double(), -1)[0]; g = int(p.argmax()); conf = float(p[g])
    return dict(text=text, cleaned=c, ids=e["input_ids"][0].tolist(), group=g, confidence=conf,
                specific=conf >= CUTOFF and g != GROUP_INDEX[FALLBACK])

def main():
    from onnxruntime.quantization import QuantType, quantize_dynamic
    for d in (MAIN, BENCH, PARITY.parent): d.mkdir(parents=True, exist_ok=True)
    model, tok, maxlen = load_model(); onnx = MAIN / "minilm.onnx"
    export_onnx(model, onnx)
    quantize_dynamic(str(onnx), str(BENCH / "minilm_int8.onnx"), weight_type=QuantType.QInt8)
    shutil.copy(MODEL_DIR / "vocab.txt", MAIN / "vocab.txt")
    catalog = dict(cutoff=CUTOFF, max_tokens=maxlen, fallback=GROUP_INDEX[FALLBACK], model_file=onnx.name,
                   model_id=hashlib.sha256(onnx.read_bytes()).hexdigest()[:12],
                   groups=[dict(key=g, label=label_for(g), urgent=g in URGENT, openers=OPENERS[g]) for g in GROUPS])
    (MAIN / "catalog.json").write_text(json.dumps(catalog, ensure_ascii=False, indent=1), encoding="utf-8")
    msgs = [json.loads(l)["text"] for l in open("data/clinc/val.jsonl", encoding="utf-8")]
    (BENCH / "messages.json").write_text(json.dumps(msgs, ensure_ascii=False), encoding="utf-8")
    with open(PARITY, "w", encoding="utf-8") as f:
        for t in msgs + CASES: f.write(json.dumps(expected(model, tok, maxlen, t), ensure_ascii=False) + "\n")
    for p in (onnx, BENCH / "minilm_int8.onnx"): print(p, f"{p.stat().st_size / 1e6:.1f} MB")
    print("parity rows", len(msgs) + len(CASES), "model_id", catalog["model_id"])

if __name__ == "__main__": main()
