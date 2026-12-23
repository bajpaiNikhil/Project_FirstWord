"""Stage 4: teacher generation, per INTENT, via LM Studio structured output.
  python -m firstword.generate --tag pilot1 --intents pto_balance,bill_due,oil_change_when
  python -m firstword.generate --tag full1
  python -m firstword.generate --tag full1 --resume      # continue an existing tag
Output: work/gen/<tag>/{meta.json,calls.jsonl,jobs/<intent>__<n>.jsonl + .done}, RUN.done when finished.
A tag that already exists is refused unless --resume, so nothing is silently skipped."""
import argparse, hashlib, json, random, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from firstword.common import *
from firstword import prompts as P

STYLE_NAMES = list(P.STYLES)
PLANS = {"v1": ["short", "casual", "polite", "long", "command", "indian", "short", "casual", "short", "command", "indian", "polite"],
         # v2: shape of real requests is 4-10 words, lowercase (aggregate statistics only): 5 of 12 jobs are "spoken"
         "v2": ["spoken", "casual", "polite", "spoken", "command", "indian", "spoken", "spoken", "short", "indian", "spoken", "long"]}
PLAN = "v1"
Q_SCHEMA = {"type": "json_schema", "json_schema": {"name": "queries", "strict": True, "schema": {
    "type": "object", "properties": {"queries": {"type": "array", "items": {"type": "string"}}},
    "required": ["queries"], "additionalProperties": False}}}
S_SCHEMA = {"type": "json_schema", "json_schema": {"name": "subtopics", "strict": True, "schema": {
    "type": "object", "properties": {"subtopics": {"type": "array", "items": {"type": "string"}}},
    "required": ["subtopics"], "additionalProperties": False}}}
NEAR = {a: (b, f) for a, b, f in P.NEAR_MISS}

def chat(system, user, schema, max_tokens=1500, tries=4):
    """One structured call. Retries when the JSON is truncated/unparseable (seen: a runaway string hit max_tokens)."""
    last = None
    for attempt in range(tries):
        t = time.time()
        try:
            r = client().chat.completions.create(model=TEACHER, temperature=TEMPERATURE, max_tokens=max_tokens,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": user}], response_format=schema)
            dt = time.time() - t
            out = json.loads(message_text(r.choices[0].message))
            return out, dict(secs=round(dt, 2), tokens=r.usage.completion_tokens, prompt_tokens=r.usage.prompt_tokens,
                             finish=r.choices[0].finish_reason, attempts=attempt + 1)
        except (json.JSONDecodeError, Exception) as e:   # parse failure or transient server error
            last = e; time.sleep(1 + attempt)
    raise RuntimeError(f"chat failed after {tries} tries: {last!r}")

_LOCK = threading.Lock()
EXTRA_SUBTOPICS = {"oos": 24}   # out-of-scope needs a very wide spread of topics

def subtopics(intent, cache_path=Path("work/subtopics.json")):
    if intent in P.FIXED_SUBTOPICS: return P.FIXED_SUBTOPICS[intent]   # hand-written, not teacher-written
    with _LOCK:
        cache = json.loads(cache_path.read_text()) if cache_path.exists() else {}
    if intent not in cache:
        out, _ = chat(P.SYSTEM, P.SUBTOPIC_PROMPT.format(definition=P.SPECS[intent][0], n=EXTRA_SUBTOPICS.get(intent, 8)), S_SCHEMA, 700 if intent in EXTRA_SUBTOPICS else 400)
        with _LOCK:
            cache = json.loads(cache_path.read_text()) if cache_path.exists() else {}
            cache[intent] = [s.strip()[:80] for s in out["subtopics"] if s.strip()][:EXTRA_SUBTOPICS.get(intent, 8)]
            cache_path.write_text(json.dumps(cache, indent=1))
    return cache[intent]

def build_jobs(intent, n_jobs, per_job):  # style plan is chosen by the global PLAN
    """12-job plan: short x3 (the runtime sees many short messages), casual/command/indian x2, polite x2, long x1.
    Jobs 0 (short) and 7 (casual) are near-miss when the intent has a look-alike."""
    plan = PLANS[PLAN]
    jobs = []
    for j in range(n_jobs):
        style = plan[j % len(plan)]
        near = intent in NEAR and j in (0, 7)
        jobs.append(dict(intent=intent, job=j, style=style, n=per_job, near=near))
    return jobs

def user_prompt(job, sub):
    d, seeds = P.SPECS[job["intent"]]
    lines = [f"Intent: {d}", "Example messages (do not copy them):"] + [f'- "{s}"' for s in seeds]
    lines.append(f"Situation to focus on: {sub}")
    if job["near"]: lines.append("Important: " + NEAR[job["intent"]][1])
    lines.append(f"Style: {P.STYLES[job['style']]}")
    lines.append(f"Write {job['n']} different messages. Each must clearly be an instance of this intent, "
                 "must not mention the intent by name, and must be different from the others.")
    return "\n".join(lines)

def run_job(job, outdir, subs):
    stem = f"{job['intent']}__{job['job']:02d}"
    done = outdir / "jobs" / (stem + ".done")
    if done.exists(): return 0
    sub = subs[job["job"] % len(subs)]
    up = user_prompt(job, sub)
    try:
        out, meta = chat(P.SYSTEM, up, Q_SCHEMA)
    except RuntimeError as e:                      # log and carry on; a --resume run retries it
        with open(outdir / "failures.jsonl", "a") as f: f.write(json.dumps(dict(stem=stem, error=str(e))) + "\n")
        return 0
    rows = [dict(intent=job["intent"], text=q.strip(), style=job["style"], subtopic=sub,
                 job_type="near_miss" if job["near"] else "normal",
                 look_alike=NEAR[job["intent"]][0] if job["near"] else None, tag=outdir.name, job=job["job"])
            for q in out["queries"] if q.strip()]
    (outdir / "jobs" / (stem + ".jsonl")).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    with open(outdir / "calls.jsonl", "a") as f:
        f.write(json.dumps(dict(stem=stem, n_rows=len(rows), **meta)) + "\n")
    done.write_text("ok")
    return len(rows)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True)
    ap.add_argument("--intents", default="all")
    ap.add_argument("--jobs-per-intent", type=int, default=12)
    ap.add_argument("--per-job", type=int, default=5)
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--plan", default="v1", choices=list(PLANS))
    ap.add_argument("--extra-jobs", default="", help="intent=jobs,intent=jobs  overrides --jobs-per-intent for those intents")
    a = ap.parse_args()
    seed_all()
    global PLAN; PLAN = a.plan
    extra = {k: int(v) for k, v in (x.split("=") for x in a.extra_jobs.split(",") if x)}
    outdir = Path("work/gen") / a.tag
    if outdir.exists() and not a.resume:
        sys.exit(f"tag '{a.tag}' already exists ({outdir}). Use a new --tag, or --resume to continue it.")
    (outdir / "jobs").mkdir(parents=True, exist_ok=True)
    intents = list(P.SPECS) if a.intents == "all" else a.intents.split(",")
    for i in intents: assert i in P.SPECS, i
    prompt_hash = hashlib.sha1(json.dumps([P.SPECS, P.STYLES, P.SYSTEM, P.NEAR_MISS], sort_keys=True).encode()).hexdigest()[:10]
    (outdir / "meta.json").write_text(json.dumps(dict(tag=a.tag, model=TEACHER, temperature=TEMPERATURE, seed=SEED,
        note="LLM sampling is NOT seeded (random); job order shuffled with seed 13", intents=len(intents),
        jobs_per_intent=a.jobs_per_intent if hasattr(a, "jobs_per_intent") else a.jobs_per_intent,
        per_job=a.per_job, plan=a.plan, extra_jobs=extra, prompt_hash=prompt_hash, started=time.strftime("%F %T")), indent=1))
    with ThreadPoolExecutor(a.workers) as ex:
        subs = dict(zip(intents, ex.map(subtopics, intents)))
    jobs = [j for i in intents for j in build_jobs(i, extra.get(i, a.jobs_per_intent), a.per_job)]
    random.Random(SEED).shuffle(jobs)
    todo = [j for j in jobs if not (outdir / "jobs" / f"{j['intent']}__{j['job']:02d}.done").exists()]
    print(f"tag={a.tag}: {len(jobs)} jobs, {len(jobs)-len(todo)} already done, {len(todo)} to run, workers={a.workers}")
    t0 = time.time(); n = 0
    with ThreadPoolExecutor(a.workers) as ex:
        for k, r in enumerate(ex.map(lambda j: run_job(j, outdir, subs[j["intent"]]), todo), 1):
            n += r
            if k % 10 == 0 or k == len(todo):
                el = time.time() - t0
                print(f"  {k}/{len(todo)} jobs, {n} rows, {el:.0f}s elapsed, eta {el/k*(len(todo)-k):.0f}s", flush=True)
    (outdir / "RUN.done").write_text(f"{time.strftime('%F %T')} rows={n}")
    print(f"done: {n} rows in {time.time()-t0:.0f}s")

if __name__ == "__main__":
    main()
