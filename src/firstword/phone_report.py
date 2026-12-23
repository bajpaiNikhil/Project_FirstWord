"""Turns the raw phone measurements into one table.   python -m firstword.phone_report
Reads results/phone/raw/*.csv (written by android/bench.sh) -> results/phone/summary.csv
"while typing" = one run every 200 ms, as in the app. "back to back" = no gaps, which keeps the processor fast and flatters the model.
Accuracy and coverage are on the validation split. The 2% cutoff is chosen and measured on validation, so it is a little optimistic."""
from pathlib import Path
import numpy as np, pandas as pd
from firstword.evaluate import GRID, outcomes, pick_cutoff
from firstword.export_phone import BENCH, CUTOFF, MAIN
from firstword.openers import GROUPS

OUT = Path("results/phone")
FILES = ["load", "speed", "paced", "precision", "memory", "control", "heat"]

def row(what, measure, value, unit): return dict(what=what, measure=measure, value=float(value), unit=unit)

def read_raw(folder):
    for f in FILES:
        if not (folder / f"{f}.csv").exists(): raise FileNotFoundError(f"{folder / f}.csv is missing: run android/bench.sh")
    return {f: pd.read_csv(folder / f"{f}.csv") for f in FILES}

def percentiles(what, ms): return [row(what, f"p{q}", np.percentile(ms, q), "ms") for q in (50, 95, 99)]

def load_rows(d):
    if len(d) != 10: raise ValueError(f"expected 10 app starts, found {len(d)}")
    return [row("model load in a fresh process", "median", d.ms.median(), "ms"), row("model load in a fresh process", "slowest", d.ms.max(), "ms")]

def speed_rows(how, d): return [r for t, g in d.groupby("threads") for r in percentiles(f"{how}, {t} threads", g.ms)]

def memory_rows(d):
    m = dict(zip(d.moment, d.pss_mb)); what = "memory, bare process"
    return [row(what, k, v, "MB") for k, v in m.items()] + [
        row(what, f"added by the model {k}", m[k] - m["before load"], "MB") for k in ("after load", "after 1000 runs")]

def precision_rows(d, y, oos):
    out = []
    for name, g in d.groupby("model"):
        g = g.sort_values("row"); P = np.zeros((len(g), len(GROUPS))); P[np.arange(len(g)), g.group] = g.confidence
        out.append(row(name, "group accuracy", (g.group.values == y).mean(), "share"))
        sweep = pd.DataFrame([outcomes(P, y, oos, c) for c in GRID]); own = pick_cutoff(sweep)
        for label, c in ((f"{CUTOFF}", CUTOFF), ("own cutoff", own)):
            o = outcomes(P, y, oos, c)
            out += [row(name, f"coverage at {label}", o["coverage"], "share"), row(name, f"bad openers at {label}", o["bad_rate"], "share")]
        out += [row(name, "own 2% cutoff", own, "confidence")] + percentiles(name, g.ms)
    return out

def heat_rows(control, heat):
    """The idle run comes first with the same screen and cable, so the typing run starts from an already settled temperature."""
    out = []
    for what, d in (("10 min idle", control), ("10 min typing", heat)):
        out += [row(what, "battery at start", d.battery_c.iloc[0], "°C"), row(what, "battery change", d.battery_c.iloc[-1] - d.battery_c.iloc[0], "°C"),
                row(what, "battery peak", d.battery_c.max(), "°C"), row(what, "worst thermal status (0 = none)", d.thermal_status.max(), "level")]
    what, first, last = "10 min typing", heat[heat.t_s < 60], heat[heat.t_s >= heat.t_s.max() - 60]
    return out + [row(what, "messages scored", len(heat), "runs"), row(what, "p50 first minute", first.ms.median(), "ms"),
                  row(what, "p50 last minute", last.ms.median(), "ms"), row(what, "p95 whole run", np.percentile(heat.ms, 95), "ms")]

def main():
    from firstword.students.common import eval_set
    raw = read_raw(OUT / "raw"); _, y, intents = eval_set("val"); oos = np.array([i == "oos" for i in intents])
    rows = speed_rows("while typing", raw["paced"]) + speed_rows("back to back", raw["speed"]) + load_rows(raw["load"])
    rows += precision_rows(raw["precision"], y, oos) + memory_rows(raw["memory"]) + heat_rows(raw["control"], raw["heat"])
    rows += [row(n, "file size", p.stat().st_size / 1e6, "MB") for n, p in (("full", MAIN / "minilm.onnx"), ("int8", BENCH / "minilm_int8.onnx"))]
    d = pd.DataFrame(rows).round(4); d.to_csv(OUT / "summary.csv", index=False); print(d.to_string(index=False))

if __name__ == "__main__": main()
