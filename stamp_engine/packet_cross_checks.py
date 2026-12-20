#!/usr/bin/env python3
"""Packet assembly cross-checks.

Runs after individual form gates. Compares totals that must agree across forms.
Does not invent keys or amounts. Reads only keys the drawers document.

Documented keys used:
  d.claims[].amount_of_claim     Schedule D Column A (draw_form_106D, post-join)
  d.claims[].claim_amount        Schedule D questionnaire money object (pre-join)
  ef.priority_claims[].priority_amount (+ nonpriority_amount if present)
  ef.nonpriority_claims[].total_claim
  i.line_12                      Schedule I line 12 (read by 106Sum drawer)
  ab.line_55, ab.line_62, ab.line_63   flat A/B totals (when present)
  j.line_22c                     flat J total (when present; drawer computes otherwise)
  sum.line_1a, 1b, 1c, 2a, 3a, 3b, 4, 5

A/B lines 55/62/63 and J line 22c are computed inside their drawers and are
not stored under flat keys on a questionnaire export. When those flat keys
are absent the check reports "not checked" rather than inventing a total.
When a flat key is present, one-sided absence of its sum line is a hard failure.

Bad amounts (text, negative, non-finite, overflow, above the $10 billion ceiling,
or missing on a claim that is present) are hard failures, never silent zeros.
Accepts a plain number or a questionnaire money object {amount_cents}.
One-sided presence is a hard failure in both directions for I, E/F, and for A/B
when flat keys are present. For D, one-sided presence of claims without sum.line_2a
is a soft note (choice 2, 20 Dec 2026): an unfinished Summary does not block a 108
download. The zero-claims exception: an empty or absent claim list with a sum line of 0
counts as a match. A nonzero sum line with no list is a hard failure.
A claim key that is present but not a list is a hard failure.
A hard failure from unreadable input (a bad amount, a value that is not a list,
an item that is not an object, or a missing claim key) suppresses that section's
"not present" notes. A hard failure from a comparison (mismatch or formula) does not.
Sections with no hard failure return a note only when the source or sum line is absent or not checked.
"""

from __future__ import annotations

import math
from typing import Any


# Absolute ceiling. Anything larger is rejected before conversion.
# $10 billion in cents is far beyond any real schedule total.
_MAX_CENTS = 10_000_000_000_00   # 10 billion dollars


def _cents(v: Any, what: str) -> int:
    """Whole cents. Raises on missing, text, negative, non-finite, overflow,
    or above the ceiling. Never defaults to 0. Names the key in every message.
    Accepts a plain number or a questionnaire money object {amount_cents}.
    """
    if isinstance(v, dict):
        v = v.get("amount_cents")
        scale = 1
    else:
        scale = 100
    if v is None or isinstance(v, bool) or not isinstance(v, (int, float)):
        raise ValueError(f"Missing or bad amount: {what}")
    if isinstance(v, float) and not math.isfinite(v):
        raise ValueError(f"Non-finite amount: {what}")
    if v < 0:
        raise ValueError(f"Negative amount: {what}")
    # Reject before any conversion that could overflow.
    try:
        as_cents = v * scale
    except OverflowError:
        raise ValueError(f"Amount overflows: {what}") from None
    # Fractional cents are a hard failure. Check after scaling so ordinary
    # dollar amounts (10.29) pass. Tolerance grows with the magnitude so
    # large in-range amounts (up to the $10 billion ceiling) are not
    # wrongly rejected by normal floating-point error.
    if isinstance(as_cents, float):
        if not math.isfinite(as_cents) or abs(as_cents) > _MAX_CENTS:
            raise ValueError(f"Amount exceeds maximum: {what}")
        nearest = round(as_cents)
        # 1e-15 keeps the tolerance below half a cent even at the $10B ceiling,
        # while still covering normal float error on valid two-decimal amounts.
        tol = max(1e-6, abs(as_cents) * 1e-15)
        if abs(as_cents - nearest) > tol:
            raise ValueError(f"Fractional amount: {what}")
        return int(nearest)
    else:
        # int path: abs() is safe; no float conversion
        if abs(as_cents) > _MAX_CENTS:
            raise ValueError(f"Amount exceeds maximum: {what}")
        return int(as_cents)


def _money_key(answers: dict, key: str) -> int | None:
    """Return cents for a flat money key, or None if the key is absent.
    Raises if the key is present but the value is bad.
    """
    if key not in answers:
        return None
    return _cents(answers[key], key)


def check_packet_totals(answers: dict) -> list[str]:
    """Return problem strings. Empty means every present total matched.
    Hard problems do not start with 'note:'. Notes are informational.
    Bad amounts and one-sided presence are hard problems.
    """
    problems: list[str] = []

    def soft(msg: str) -> None:
        problems.append(f"note: {msg}")

    def hard(msg: str) -> None:
        problems.append(msg)

    # ---- A/B (flat keys only; drawer computes the real totals) ----
    ab_bad = False
    try:
        ab55 = _money_key(answers, "ab.line_55")
        ab62 = _money_key(answers, "ab.line_62")
        ab63 = _money_key(answers, "ab.line_63")
        s1a = _money_key(answers, "sum.line_1a")
        s1b = _money_key(answers, "sum.line_1b")
        s1c = _money_key(answers, "sum.line_1c")
    except ValueError as e:
        hard(str(e))
        ab_bad = True
        ab55 = ab62 = ab63 = s1a = s1b = s1c = None

    if not ab_bad and ab55 is None and ab62 is None and ab63 is None:
        soft("A/B totals not checked (drawer computes lines 55/62/63; no flat keys present)")
    elif not ab_bad:
        if ab55 is not None and s1a is not None and ab55 != s1a:
            hard(f"A/B line 55 ({ab55} cents) does not match sum.line_1a ({s1a} cents)")
        if ab62 is not None and s1b is not None and ab62 != s1b:
            hard(f"A/B line 62 ({ab62} cents) does not match sum.line_1b ({s1b} cents)")
        if ab63 is not None and s1c is not None and ab63 != s1c:
            hard(f"A/B line 63 ({ab63} cents) does not match sum.line_1c ({s1c} cents)")
        # one-sided for each pair
        if ab55 is not None and s1a is None:
            hard("ab.line_55 present but sum.line_1a absent")
        if ab62 is not None and s1b is None:
            hard("ab.line_62 present but sum.line_1b absent")
        if ab63 is not None and s1c is None:
            hard("ab.line_63 present but sum.line_1c absent")
        if s1a is not None and ab55 is None:
            hard("sum.line_1a present but ab.line_55 absent")
        if s1b is not None and ab62 is None:
            hard("sum.line_1b present but ab.line_62 absent")
        if s1c is not None and ab63 is None:
            hard("sum.line_1c present but ab.line_63 absent")
    if s1a is not None and s1b is not None and s1c is not None and (s1a + s1b) != s1c:
        hard(f"sum.line_1c ({s1c}) is not 1a+1b ({s1a + s1b})")

    # ---- D: accept amount_of_claim (post-join) or claim_amount (questionnaire money object) ----
    # Choice 3 (20 Dec 2026): the questionnaire writes claim_amount as a money object.
    # The join maps it to amount_of_claim later. The cross-check runs on raw answers,
    # so it must accept the pre-join shape. Unentered amounts are not zero.
    # Choice 2: the comparison against sum.line_2a runs only when that key is present.
    # An unfinished Summary does not block a 108 download.
    d_bad = False
    try:
        d_list = answers.get("d.claims")
        d_total = None
        if "d.claims" in answers and not isinstance(d_list, list):
            hard("d.claims is present but not a list")
            d_bad = True
        elif isinstance(d_list, list) and d_list:          # empty list is absent, not zero
            d_total = 0
            for i, e in enumerate(d_list, 1):
                if not isinstance(e, dict):
                    hard(f"d.claims item {i} is not an object")
                    d_bad = True
                    continue
                # Prefer the post-join key; fall back to the questionnaire key.
                # Gap 1: the "entered" check is by shape, not by key name.
                # Gap 2: both keys present and differing is a hard problem.
                # A plain number under claim_amount is rejected (questionnaire never writes that).
                has_aoc = "amount_of_claim" in e
                has_ca = "claim_amount" in e
                if not has_aoc and not has_ca:
                    hard(f"d.claims item {i} missing amount_of_claim or claim_amount")
                    d_bad = True
                    continue
                raw = None
                label = None
                if has_aoc:
                    raw = e["amount_of_claim"]
                    label = f"d.claims[{i}].amount_of_claim"
                if has_ca:
                    ca = e["claim_amount"]
                    if not isinstance(ca, dict):
                        hard(f"d.claims[{i}].claim_amount expected a money object, got {type(ca).__name__}")
                        d_bad = True
                        continue
                    if not has_aoc:
                        raw = ca
                        label = f"d.claims[{i}].claim_amount"
                    else:
                        # Both present: compare cents. Differing is a hard problem.
                        # After they agree, still check claim_amount status.
                        try:
                            aoc_cents = _cents(e["amount_of_claim"], f"d.claims[{i}].amount_of_claim")
                            ca_cents = _cents(ca, f"d.claims[{i}].claim_amount")
                        except ValueError as ex:
                            hard(str(ex))
                            d_bad = True
                            continue
                        if aoc_cents != ca_cents:
                            hard(f"d.claims item {i}: amount_of_claim ({aoc_cents} cents) and claim_amount ({ca_cents} cents) differ")
                            d_bad = True
                            continue
                        st = ca.get("status")
                        if st != "entered":
                            hard(f"d.claims[{i}].claim_amount is not entered (status={st!r})")
                            d_bad = True
                            continue
                        # They agree and claim_amount is entered; keep the amount_of_claim path.
                # Status check by shape for whichever value we are using.
                if isinstance(raw, dict):
                    st = raw.get("status")
                    if st != "entered":
                        hard(f"{label} is not entered (status={st!r})")
                        d_bad = True
                        continue
                d_total += _cents(raw, label)
        s2a = _money_key(answers, "sum.line_2a")
    except ValueError as e:
        hard(str(e))
        d_bad = True
        d_total = s2a = None

    if not d_bad:
        if d_total is not None and s2a is not None and d_total != s2a:
            hard(f"D total claims ({d_total} cents) does not match sum.line_2a ({s2a} cents)")
        if d_total is None and s2a is not None:
            if s2a == 0:
                soft("d.claims empty or absent and sum.line_2a is 0 (treated as match)")
            else:
                hard("sum.line_2a is nonzero but d.claims is absent or empty")
        if d_total is not None and s2a is None:
            # Choice 2: unfinished Summary does not block. Note only.
            soft("d.claims present but sum.line_2a absent (comparison skipped)")
        if d_total is None and s2a is None:
            soft("D claims and sum.line_2a not present")

    # ---- E/F ----
    ef_bad = False
    try:
        ef_p = None
        p_list = answers.get("ef.priority_claims")
        if "ef.priority_claims" in answers and not isinstance(p_list, list):
            hard("ef.priority_claims is present but not a list")
            ef_bad = True
        elif isinstance(p_list, list) and p_list:          # empty list is absent, not zero
            ef_p = 0
            for i, e in enumerate(p_list, 1):
                if not isinstance(e, dict):
                    hard(f"ef.priority_claims item {i} is not an object")
                    ef_bad = True
                    continue
                if "priority_amount" not in e:
                    hard(f"ef.priority_claims item {i} missing priority_amount")
                    ef_bad = True
                    continue
                ef_p += _cents(e["priority_amount"], f"ef.priority_claims[{i}].priority_amount")
                npa = e.get("nonpriority_amount")
                if npa not in (None, ""):
                    ef_p += _cents(npa, f"ef.priority_claims[{i}].nonpriority_amount")
                elif npa == "":
                    hard(f"ef.priority_claims[{i}].nonpriority_amount is empty string (use null or omit)")
                    ef_bad = True
        ef_n = None
        n_list = answers.get("ef.nonpriority_claims")
        if "ef.nonpriority_claims" in answers and not isinstance(n_list, list):
            hard("ef.nonpriority_claims is present but not a list")
            ef_bad = True
        elif isinstance(n_list, list) and n_list:          # empty list is absent, not zero
            ef_n = 0
            for i, e in enumerate(n_list, 1):
                if not isinstance(e, dict):
                    hard(f"ef.nonpriority_claims item {i} is not an object")
                    ef_bad = True
                    continue
                if "total_claim" not in e:
                    hard(f"ef.nonpriority_claims item {i} missing total_claim")
                    ef_bad = True
                    continue
                ef_n += _cents(e["total_claim"], f"ef.nonpriority_claims[{i}].total_claim")
        s3a = _money_key(answers, "sum.line_3a")
        s3b = _money_key(answers, "sum.line_3b")
    except ValueError as e:
        hard(str(e))
        ef_bad = True
        ef_p = ef_n = s3a = s3b = None

    if not ef_bad:
        if ef_p is not None and s3a is not None and ef_p != s3a:
            hard(f"E/F priority total ({ef_p} cents) does not match sum.line_3a ({s3a} cents)")
        if ef_n is not None and s3b is not None and ef_n != s3b:
            hard(f"E/F nonpriority total ({ef_n} cents) does not match sum.line_3b ({s3b} cents)")
        if ef_p is None and s3a is not None:
            if s3a == 0:
                soft("ef.priority_claims empty or absent and sum.line_3a is 0 (treated as match)")
            else:
                hard("sum.line_3a is nonzero but ef.priority_claims is absent or empty")
        if ef_n is None and s3b is not None:
            if s3b == 0:
                soft("ef.nonpriority_claims empty or absent and sum.line_3b is 0 (treated as match)")
            else:
                hard("sum.line_3b is nonzero but ef.nonpriority_claims is absent or empty")
        if ef_p is not None and s3a is None:
            hard("ef.priority_claims present but sum.line_3a absent")
        if ef_n is not None and s3b is None:
            hard("ef.nonpriority_claims present but sum.line_3b absent")
        if ef_p is None and s3a is None:
            soft("E/F priority claims and sum.line_3a not present")
        if ef_n is None and s3b is None:
            soft("E/F nonpriority claims and sum.line_3b not present")

    # ---- I ----
    i_bad = False
    try:
        i12 = _money_key(answers, "i.line_12")
        s4 = _money_key(answers, "sum.line_4")
    except ValueError as e:
        hard(str(e))
        i_bad = True
        i12 = s4 = None
    if not i_bad:
        if i12 is not None and s4 is not None and i12 != s4:
            hard(f"I line 12 ({i12} cents) does not match sum.line_4 ({s4} cents)")
        if i12 is None and s4 is not None:
            hard("sum.line_4 present but i.line_12 absent")
        if i12 is not None and s4 is None:
            hard("i.line_12 present but sum.line_4 absent")
        if i12 is None and s4 is None:
            soft("I line 12 and sum.line_4 not present")

    # ---- J (drawer computes 22c; flat key only if present) ----
    j_bad = False
    try:
        j22c = _money_key(answers, "j.line_22c")
        s5 = _money_key(answers, "sum.line_5")
    except ValueError as e:
        hard(str(e))
        j_bad = True
        j22c = s5 = None
    if not j_bad:
        if j22c is None:
            soft("J total not checked (drawer computes line 22c; no j.line_22c key present)")
        elif s5 is not None and j22c != s5:
            hard(f"J line 22c ({j22c} cents) does not match sum.line_5 ({s5} cents)")
        if j22c is not None and s5 is None:
            hard("j.line_22c present but sum.line_5 absent")
        # sum.line_5 present but j.line_22c absent is already covered by the "not checked" note above.

    return problems


if __name__ == "__main__":
    print(check_packet_totals({}))
