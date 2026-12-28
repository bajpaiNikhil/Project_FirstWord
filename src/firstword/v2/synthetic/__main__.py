"""CLI: python -m firstword.v2.synthetic [options]

Endpoint credentials are read from the environment (never stored in artifacts):
  SYNTHETIC_BASE_URL / SYNTHETIC_API_KEY
  or BIFROST_BASE_URL / BIFROST_API_KEY
  or OPENAI_BASE_URL / OPENAI_API_KEY
"""
from __future__ import annotations

import argparse
import json
import os
import sys

from .client import ChatClient
from .planner import PILOT_TOTAL, build_pilot_slots, slots_summary
from .pipeline import run_pilot


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Generate the 100-row Firstword v2 synthetic pilot")
    ap.add_argument("--base-url", default="", help="OpenAI-compatible endpoint, e.g. http://host:8080/v1 (default: env)")
    ap.add_argument("--model", default=os.environ.get("SYNTHETIC_MODEL", "openai/DeepSeek-V4.1-Flash-1214"))
    ap.add_argument("--out-dir", default="v2/make_data/pilot")
    ap.add_argument("--limit", type=int, default=PILOT_TOTAL, help="pilot planner builds exactly 100 slots")
    ap.add_argument("--batch-writer", type=int, default=50)
    ap.add_argument("--batch-label", type=int, default=50)
    ap.add_argument("--workers", type=int, default=1, help="concurrent teacher calls (default 1 for a local model; capped at 3)")
    ap.add_argument("--votes", type=int, default=2, help="blind labeller passes per row")
    ap.add_argument("--max-rounds", type=int, default=6)
    ap.add_argument("--seed", type=int, default=13)
    ap.add_argument("--temperature", type=float, default=0.9)
    ap.add_argument("--reasoning-effort", default=os.environ.get("SYNTHETIC_REASONING_EFFORT", "low"), help="teacher reasoning effort (low/high/max; empty = server default)")
    ap.add_argument("--timeout", type=int, default=int(os.environ.get("SYNTHETIC_TIMEOUT", "1200")), help="per-request timeout in seconds (default 1200)")
    ap.add_argument("--dry-run", action="store_true", help="print the slot plan without calling the teacher")
    a = ap.parse_args(argv)

    if a.limit != PILOT_TOTAL:
        ap.error(f"--limit must be {PILOT_TOTAL} for the pilot planner")
    if a.dry_run:
        slots = build_pilot_slots(a.seed)
        print(json.dumps({"slots": len(slots), "summary": slots_summary(slots)}, indent=2))
        return 0

    base_url = a.base_url or os.environ.get("SYNTHETIC_BASE_URL") or os.environ.get("BIFROST_BASE_URL") or os.environ.get("OPENAI_BASE_URL")
    api_key = os.environ.get("SYNTHETIC_API_KEY") or os.environ.get("BIFROST_API_KEY") or os.environ.get("OPENAI_API_KEY")
    if not base_url:
        ap.error("set --base-url or SYNTHETIC_BASE_URL/BIFROST_BASE_URL/OPENAI_BASE_URL")
    if not api_key:
        ap.error("set SYNTHETIC_API_KEY/BIFROST_API_KEY/OPENAI_API_KEY")
    client = ChatClient(base_url=base_url, api_key=api_key, model=a.model, timeout=a.timeout, reasoning_effort=a.reasoning_effort or None)

    summary = run_pilot(
        client,
        out_dir=a.out_dir,
        seed=a.seed,
        limit=a.limit,
        batch_writer=a.batch_writer,
        batch_label=a.batch_label,
        workers=a.workers,
        votes=a.votes,
        max_rounds=a.max_rounds,
        writer_temperature=a.temperature,
    )
    print(json.dumps({
        "accepted": summary["accepted"],
        "rejected_attempts": summary["rejected"],
        "rounds": summary["rounds"],
        "accepted_counts": summary["accepted_counts"],
        "files": summary.get("files", {}),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
