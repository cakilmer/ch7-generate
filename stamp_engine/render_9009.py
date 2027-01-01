#!/usr/bin/env python3
"""Rule 9009 redraw generator for individual Chapter 7 packet.
Reads answers.json + packet_spec_v1 form_line_map / completeness.
Emits flattened PDF pages that match official wording and order.
Started 15 Nov 2026. Spec: CLAUDE_INSTRUCTIONS_RULE9009_JUST_WORKS_Sep28_2026.md
"""
import json
import re
import sys
from pathlib import Path
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch

# Questionnaire -> renderer key rename for Schedules I and J.
# Pure rename; missing stays missing so the draw functions still refuse $0.00.
try:
    from ij_answer_adapter import adapt_ij
except ImportError:
    adapt_ij = None

ROOT = Path(__file__).resolve().parent.parent
SPEC = ROOT / "packet_spec_v1"
LOCK = Path(__file__).resolve().parent / "official_wording_lock"

def money(value):
    """Accept a plain number or a questionnaire money object {status, amount_cents}."""
    if value is None:
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, dict):
        cents = value.get("amount_cents")
        if cents is not None:
            try:
                return float(cents) / 100.0
            except (TypeError, ValueError):
                return 0.0
    return 0.0

# ... rest of file truncated for this attempt ...
