"""Files for the v2 phone benchmark: the 8-bit model, version 1's messages, and the scored messages. Run export_v2.py first.
PYTHONPATH=src python v2/check100/bench_assets.py [PHONE_APP_FOLDER]      then ./bench.sh in that folder, and python -m firstword.v2.bench_report"""
import json, os, shutil, sys
from pathlib import Path
os.environ["ORT_DISABLE_TELEMETRY"] = "1"
from onnxruntime.quantization import QuantType, quantize_dynamic
H = Path(sys.argv[1] if len(sys.argv) > 1 else "v2/check100/phone_app") / "app/src"; B = H / "benchmark/assets"; B.mkdir(parents=True, exist_ok=True); L = lambda f: [json.loads(l) for l in open(f)]
quantize_dynamic(str(H / "main/assets/v2.onnx"), str(B / "v2_int8.onnx"), weight_type=QuantType.QInt8); shutil.copy("android/app/src/benchmark/assets/messages.json", B)
R = [dict(id=f"{n}{i}", text=r["text"], before=r.get("before", "") if n == "pair" else "") for n, f in (("exam", "v2/label/gold_test.jsonl"), ("fresh", "v2/data/fresh.jsonl"), ("pair", "work/v2/sealed3.jsonl")) for i, r in enumerate(L(f))]
(B / "exam.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in R)); print(len(R), "scored messages")
