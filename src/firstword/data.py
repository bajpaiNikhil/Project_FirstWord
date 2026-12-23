"""Stage 1: download CLINC150 (HF `clinc/clinc_oos`, config `plus`), save JSONL, print stats.
Run: python -m firstword.data"""
import json, collections
from pathlib import Path
from firstword.common import seed_all

OUT = Path("data/clinc")
HF_ID, CONFIG = "clinc/clinc_oos", "plus"   # bare "clinc_oos" no longer resolves

def main():
    from datasets import load_dataset
    seed_all()
    d = load_dataset(HF_ID, CONFIG)
    names = d["train"].features["intent"].names
    OUT.mkdir(parents=True, exist_ok=True)
    stats = {}
    for split in ["train", "validation", "test"]:
        rows = [{"text": r["text"], "intent": names[r["intent"]]} for r in d[split]]
        with open(OUT / f"{'val' if split=='validation' else split}.jsonl", "w") as f:
            for r in rows: f.write(json.dumps(r, ensure_ascii=False) + "\n")
        stats[split] = collections.Counter(r["intent"] for r in rows)
    (OUT / "intents.json").write_text(json.dumps([n for n in names], indent=1))
    for s, c in stats.items():
        ins = {k: v for k, v in c.items() if k != "oos"}
        print(f"{s:10s} total={sum(c.values()):6d} in-scope={sum(ins.values()):6d} oos={c.get('oos',0):5d} "
              f"intents={len(ins)} per-intent min/max={min(ins.values())}/{max(ins.values())}")
    print("\nper-intent counts (train/val/test):")
    for n in sorted(names):
        print(f"  {n:28s} {stats['train'][n]:4d} {stats['validation'][n]:4d} {stats['test'][n]:4d}")

if __name__ == "__main__":
    main()
