import numpy as np, pandas as pd, pytest
from firstword.phone_report import FILES, heat_rows, load_rows, memory_rows, precision_rows, read_raw, speed_rows

def values(rows): return {(r["what"], r["measure"]): r["value"] for r in rows}

def test_load_is_the_median_of_the_starts():
    d = pd.DataFrame(dict(start=range(10), ms=[100, 110, 120, 130, 140, 160, 170, 180, 190, 900]))
    assert values(load_rows(d))[("model load in a fresh process", "median")] == 150

def test_load_needs_ten_starts():
    with pytest.raises(ValueError, match="10"): load_rows(pd.DataFrame(dict(start=[0], ms=[1.0])))

def test_speed_percentiles_per_thread_count():
    d = pd.DataFrame(dict(threads=[1] * 101 + [4] * 101, ms=list(range(101)) + [2 * x for x in range(101)]))
    v = values(speed_rows("while typing", d))
    assert (v[("while typing, 1 threads", "p50")], v[("while typing, 1 threads", "p95")], v[("while typing, 1 threads", "p99")]) == (50, 95, 99)
    assert v[("while typing, 4 threads", "p95")] == 190

def test_precision_uses_the_right_cutoff():
    # 4 messages, last is out of scope. One confident right, one unsure right, one confident wrong.
    y, oos = np.array([3, 3, 7, 23]), np.array([False, False, False, True])
    d = pd.DataFrame(dict(model="full", row=range(4), group=[3, 3, 3, 23], confidence=[.9, .5, .8, .9], ms=[1.0] * 4))
    v = values(precision_rows(d, y, oos))
    assert v[("full", "group accuracy")] == 0.75
    assert v[("full", "coverage at 0.77")] == pytest.approx(2 / 3)
    assert v[("full", "bad openers at 0.77")] == 0.25
    assert v[("full", "own 2% cutoff")] == 0.81

def test_a_missing_file_is_named(tmp_path):
    with pytest.raises(FileNotFoundError, match="heat.csv"):
        for f in FILES[:-1]: (tmp_path / f"{f}.csv").write_text("a\n1\n")
        read_raw(tmp_path)

def test_memory_reports_what_the_model_adds():
    d = pd.DataFrame(dict(moment=["before load", "after load", "after 1000 runs"], pss_mb=[40.0, 200.0, 160.0]))
    v = values(memory_rows(d))
    assert v[("memory, bare process", "after load")] == 200 and v[("memory, bare process", "added by the model after 1000 runs")] == 120

def test_heat_compares_with_the_same_screen_and_cable_without_the_model():
    t = np.arange(0, 600, 10.0)
    control = pd.DataFrame(dict(t_s=t, battery_c=np.linspace(30, 33, 60), thermal_status=0))
    heat = pd.DataFrame(dict(t_s=t, ms=np.where(t < 60, 5.0, np.where(t >= 540, 8.0, 6.0)), battery_c=np.linspace(33, 34, 60), thermal_status=0))
    v = values(heat_rows(control, heat))
    assert v[("10 min idle", "battery change")] == 3 and v[("10 min typing", "battery change")] == 1
    assert v[("10 min typing", "p50 first minute")] == 5 and v[("10 min typing", "p50 last minute")] == 8
