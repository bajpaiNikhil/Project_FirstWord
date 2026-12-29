"""Synthetic data factory for Firstword v2.

Strategy: v2/make_data/SYNTHETIC_DATA_STRATEGY.md
Plan:     v2/make_data/SYNTHETIC_IMPLEMENTATION_PLAN.md
"""
from .client import ChatClient, ChatCompletionError
from .planner import PILOT_TOTAL, Slot, build_pilot_slots, slots_summary, validate_plan
from .pipeline import (
    accepted_counts,
    build_summary,
    load_exam_entries,
    parse_json_values,
    render_review,
    run_pilot,
    write_pilot_files,
)
from .rubric import RUBRIC_VERSION

__all__ = [
    "ChatClient",
    "ChatCompletionError",
    "PILOT_TOTAL",
    "RUBRIC_VERSION",
    "Slot",
    "accepted_counts",
    "build_pilot_slots",
    "build_summary",
    "load_exam_entries",
    "parse_json_values",
    "render_review",
    "run_pilot",
    "slots_summary",
    "validate_plan",
    "write_pilot_files",
]
