#!/usr/bin/env python3
"""Check registry for the structured rules (Step 6).

Every name in rules_v2.json["checks"] must resolve here.
Local checks are implemented. Cross-form checks are registered stubs
(return empty = pass) so the load-time checker can resolve them.
Stubs are marked with .stub = True; later steps replace them.

Signature: fn(answers: dict, context: dict | None) -> list[str]
Empty list = pass. Non-empty = problem strings.
"""

from datetime import datetime, date
import re

CHECKS = {}


def register(name):
    def deco(fn):
        fn.check_name = name
        CHECKS[name] = fn
        return fn
    return deco


def resolve(name):
    if name not in CHECKS:
        raise KeyError(f"unknown check: {name}")
    return CHECKS[name]


def verify_against(declared):
    """Return (missing, extra) relative to the declared checks list."""
    declared = set(declared)
    registered = set(CHECKS)
    return sorted(declared - registered), sorted(registered - declared)


def _walk_strings(obj, path=""):
    """Yield (path, string) for every string value in a nested structure."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from _walk_strings(v, f"{path}.{k}" if path else k)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from _walk_strings(v, f"{path}[{i}]")
    elif isinstance(obj, str):
        yield path, obj


def _get(answers, path):
    """Dotted lookup. Returns (found, value)."""
    if not path:
        return False, None
    if path in answers:
        return True, answers[path]
    cur = answers
    for part in path.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return False, None
    return True, cur


def _yn(value):
    """Normalize a sworn_yn or {status, ...} object to a string or None."""
    if isinstance(value, dict):
        return value.get("status") or value.get("answer") or value.get("selected")
    if isinstance(value, str):
        return value
    return None


# ---------------------------------------------------------------------------
# Packet-level checks
# ---------------------------------------------------------------------------

@register("missing_not_default")
def missing_not_default(answers, context=None):
    """Missing != No. Missing != $0. Absent answer_id blocks.
    This is a gate invariant enforced by the walk; the check itself
    confirms no value was silently defaulted to No or 0 when absent.
    Stub: the walk owns this. Returns empty.
    """
    return []
missing_not_default.stub = True


@register("not_yet_reviewed_blocks")
def not_yet_reviewed_blocks(answers, context=None):
    """Any not-yet-reviewed status blocks the form."""
    problems = []
    not_yet = {"not-yet-reviewed", "not_yet_reviewed", "not yet reviewed"}
    for path, val in _walk_strings(answers):
        if val in not_yet:
            problems.append(f"not-yet-reviewed blocks: {path}")
    # Also catch status fields on objects
    def walk(obj, path=""):
        if isinstance(obj, dict):
            st = obj.get("status")
            if isinstance(st, str) and st in not_yet:
                problems.append(f"not-yet-reviewed blocks: {path}.status")
            for k, v in obj.items():
                walk(v, f"{path}.{k}" if path else k)
        elif isinstance(obj, list):
            for i, v in enumerate(obj):
                walk(v, f"{path}[{i}]")
    walk(answers)
    return problems


@register("judgments_accepted")
def judgments_accepted(answers, context=None):
    """Every judgment in scope must have status == accepted.
    Door B: accepted_by.role must be lawyer.
    """
    problems = []
    mode, _ = _get(answers, "meta.filing_mode")
    door_b = mode == "door_b_lawyer"

    def check_judgment(path, val):
        if not isinstance(val, dict):
            return
        status = val.get("status")
        if status and status != "accepted":
            problems.append(f"judgment not accepted: {path} (status={status})")
            return
        if status == "accepted":
            ab = val.get("accepted_by")
            if not ab:
                problems.append(f"judgment accepted but no accepted_by: {path}")
            elif door_b:
                role = ab.get("role") if isinstance(ab, dict) else None
                if role != "lawyer":
                    problems.append(f"Door B judgment not accepted by lawyer: {path}")

    # Top-level judgments object
    found, judgments = _get(answers, "judgments")
    if found and isinstance(judgments, dict):
        for k, v in judgments.items():
            if isinstance(v, dict) and "status" in v:
                check_judgment(f"judgments.{k}", v)
    return problems


@register("judgment_no_default")
def judgment_no_default(answers, context=None):
    """The tool never writes a default into a judgment.
    A judgment with no accepted_by is not-yet-reviewed.
    """
    problems = []
    found, judgments = _get(answers, "judgments")
    if found and isinstance(judgments, dict):
        for k, v in judgments.items():
            if isinstance(v, dict) and v.get("status") == "accepted" and not v.get("accepted_by"):
                problems.append(f"judgment has accepted status but no accepted_by: judgments.{k}")
    return problems


@register("yes_parent_requires_items")
def yes_parent_requires_items(answers, context=None):
    """A yes parent requires at least one list item.
    Real enforcement needs the list_rule table; stub for now.
    """
    return []
yes_parent_requires_items.stub = True


@register("no_parent_empty_list")
def no_parent_empty_list(answers, context=None):
    """A no parent requires the list to be empty.
    Real enforcement needs the list_rule table; stub for now.
    """
    return []
no_parent_empty_list.stub = True


@register("blocks_generate_if")
def blocks_generate_if(answers, context=None):
    """Any blocks_generate_if condition that is true blocks the packet.
    Real enforcement is in the generate path; stub for now.
    """
    return []
blocks_generate_if.stub = True


@register("no_full_ssn")
def no_full_ssn(answers, context=None):
    """No full SSN: any 9-digit SSN-shaped string blocks the packet.
    Allows last4 (exactly 4 digits) and ZIP+4 (5-4).
    Matches 123-45-6789, 123 45 6789, or bare 123456789.
    Does not match 12345-6789 (ZIP+4).
    """
    problems = []
    # SSN with separators in the 3-2-4 positions, or bare 9 digits
    ssn_re = re.compile(
        r"(?<!\d)(\d{3}-\d{2}-\d{4}|\d{3}\s\d{2}\s\d{4}|\d{9})(?!\d)"
    )
    zip4_re = re.compile(r"(?<!\d)\d{5}-\d{4}(?!\d)")
    for path, val in _walk_strings(answers):
        if path.endswith("last4") or path.endswith("account_last4"):
            continue
        # The SSN field is allowed to hold the full number. Form 121 needs it.
        if path in ("debtor.ssn", "debtor1.ssn"):
            continue
        # Strip ZIP+4 so it cannot be partially matched
        cleaned = zip4_re.sub("", val)
        if ssn_re.search(cleaned):
            problems.append(f"full SSN-shaped string: {path}")
    return problems


@register("no_pdf_on_failure")
def no_pdf_on_failure(answers, context=None):
    """A failed form produces no PDF and no zip.
    This is a generate-path invariant; stub for now.
    """
    return []
no_pdf_on_failure.stub = True


# ---------------------------------------------------------------------------
# Form-level checks
# ---------------------------------------------------------------------------

@register("counseling_within_180_days")
def counseling_within_180_days(answers, context=None):
    """Certificate date must be within 180 days of planned filing date."""
    problems = []
    _, cert = _get(answers, "counseling.certificate_date")
    _, planned = _get(answers, "meta.planned_filing_date")
    if not cert or not planned:
        problems.append("blocked: missing dates for 180-day check")
        return problems
    try:
        c = datetime.strptime(str(cert)[:10], "%Y-%m-%d").date()
        p = datetime.strptime(str(planned)[:10], "%Y-%m-%d").date()
    except ValueError:
        problems.append("blocked: unparseable date for 180-day check")
        return problems
    delta = (p - c).days
    if delta < 0:
        problems.append("blocked: certificate date is after planned filing date")
    elif delta > 180:
        problems.append("blocked: certificate older than 180 days")
    return problems


@register("form101_line_buckets")
def form101_line_buckets(answers, context=None):
    """Line 18/19/20 buckets and line 16 follow the one accepted judgments.debt_character.
    Cross-form; stub.
    """
    return []
form101_line_buckets.stub = True


@register("exemption_claims_reference_ab")
def exemption_claims_reference_ab(answers, context=None):
    """Every exemption claim references an existing A/B item.
    Cross-form; stub.
    """
    return []
exemption_claims_reference_ab.stub = True


@register("d_column_math")
def d_column_math(answers, context=None):
    """Column B == referenced A/B value; Column C == max(0, A - B).
    Cross-form; stub.
    """
    return []
d_column_math.stub = True


@register("duplicate_detector_pairs")
def duplicate_detector_pairs(answers, context=None):
    """Possible duplicates detected; judgment required.
    Needs a detector; stub.
    """
    return []
duplicate_detector_pairs.stub = True


@register("ef_claim_integrity")
def ef_claim_integrity(answers, context=None):
    """Priority split sums, alphabetical sort, Part 3 notices point to claims.
    Cross-form; stub.
    """
    return []
ef_claim_integrity.stub = True


@register("q3_cp_consistency")
def q3_cp_consistency(answers, context=None):
    """sofa.q3 and cp.* answers must be consistent."""
    problems = []
    _, q3 = _get(answers, "sofa.q3.answer")
    _, lived = _get(answers, "cp.lived_in_cp_state_8y")
    _, spouse = _get(answers, "cp.spouse_lived_with_you")
    q3s = _yn(q3)
    livs = _yn(lived)
    sps = _yn(spouse)
    if q3s == "yes":
        if livs != "yes" or sps != "yes":
            problems.append("q3_cp_consistency: sofa.q3 yes but cp flags not both yes")
    if sps == "yes" and q3s != "yes":
        problems.append("q3_cp_consistency: cp.spouse_lived_with_you yes but sofa.q3 not yes")
    return problems


@register("i_j_sum_equality")
def i_j_sum_equality(answers, context=None):
    """I line 12 == J 23a == 106Sum 4.
    Cross-form; stub.
    """
    return []
i_j_sum_equality.stub = True


@register("sum_rollups")
def sum_rollups(answers, context=None):
    """106Sum lines match A/B, D, E/F, I, J, 122A-1.
    Cross-form; stub.
    """
    return []
sum_rollups.stub = True


@register("q27_consistency")
def q27_consistency(answers, context=None):
    """answer == yes requires at least one box == yes;
    answer == no requires all five boxes == no.
    """
    problems = []
    _, ans = _get(answers, "sofa.q27.answer")
    _, conns = _get(answers, "sofa.q27.connections")
    anss = _yn(ans)
    if anss is None:
        return problems
    boxes = []
    if isinstance(conns, dict):
        boxes = [_yn(v) for v in conns.values()]
    elif isinstance(conns, list):
        boxes = [_yn(v) for v in conns]
    if anss == "yes" and not any(b == "yes" for b in boxes):
        problems.append("q27_consistency: answer yes but no connection box is yes")
    if anss == "no" and any(b == "yes" for b in boxes):
        problems.append("q27_consistency: answer no but a connection box is yes")
    return problems


@register("q6_q3_preparer")
def q6_q3_preparer(answers, context=None):
    """Q6 follows judgments.debt_character; Q3 follows cp.*; preparer matches.
    Cross-form; stub.
    """
    return []
q6_q3_preparer.stub = True


def _any_month_gt0(answers, path):
    """True if any month in a money_6_months array has amount_cents > 0."""
    found, val = _get(answers, path)
    if not found or not isinstance(val, list):
        return False
    for month in val:
        if isinstance(month, dict):
            cents = month.get("amount_cents")
            if type(cents) is int and cents > 0:
                return True
        elif type(month) is int and month > 0:
            return True
    return False


@register("unemployment_gt0_debtor")
def unemployment_gt0_debtor(answers, context=None):
    """If any cmi.debtor.unemployment month > 0, require unemployment_claimed_as_ssa."""
    if not _any_month_gt0(answers, "cmi.debtor.unemployment"):
        return []
    found, val = _get(answers, "cmi.debtor.unemployment_claimed_as_ssa")
    if not found or _yn(val) not in ("yes", "no"):
        return ["blocked: cmi.debtor.unemployment > 0 but unemployment_claimed_as_ssa missing"]
    return []


@register("unemployment_gt0_spouse")
def unemployment_gt0_spouse(answers, context=None):
    """If any cmi.spouse.unemployment month > 0, require unemployment_claimed_as_ssa."""
    if not _any_month_gt0(answers, "cmi.spouse.unemployment"):
        return []
    found, val = _get(answers, "cmi.spouse.unemployment_claimed_as_ssa")
    if not found or _yn(val) not in ("yes", "no"):
        return ["blocked: cmi.spouse.unemployment > 0 but unemployment_claimed_as_ssa missing"]
    return []


@register("means_test_line14")
def means_test_line14(answers, context=None):
    """If annualized CMI exceeds the state median, Form 122A-2 is required.
    v1 does not build 122A-2, so this blocks when the inputs show above-median.
    On empty answers (no median, no CMI) it stays silent.
    """
    found_med, median = _get(answers, "means_test.median_income")
    if not found_med:
        return []
    # median may be money or a number
    med_cents = None
    if isinstance(median, dict):
        med_cents = median.get("amount_cents")
    elif type(median) is int:
        med_cents = median
    if not (type(med_cents) is int and med_cents >= 0):
        return []
    # Sum debtor CMI wages as a proxy for 12b presence; real annualization is later.
    # Fail closed: if median is present and any debtor CMI money is entered, we cannot
    # yet prove below-median, so block (122A-2 not built in v1).
    found_w, wages = _get(answers, "cmi.debtor.wages")
    if found_w and isinstance(wages, list) and any(
        type(m) is dict and type(m.get("amount_cents")) is int and m["amount_cents"] > 0
        for m in wages
    ):
        return ["blocked: means test inputs present; Form 122A-2 not built in v1 (cannot confirm below median)"]
    return []


@register("asset_form_106Dec_blank")
def asset_form_106Dec_blank(answers, context=None):
    """No official 106Dec blank in hand until uploaded.
    Fails while the placeholder sha256 is present.
    """
    assets = (context or {}).get("assets") or {}
    asset = assets.get("form_106Dec_blank") or {}
    sha = asset.get("sha256", "")
    if not sha or sha == "0" * 64:
        return ["blocked: form_106Dec_blank not uploaded (placeholder sha256)"]
    return []


@register("cscredit_header")
def cscredit_header(answers, context=None):
    """In re name, chapter, case number, signature blank.
    Local EDVA form; stub.
    """
    return []
cscredit_header.stub = True


@register("c_exemption_claims_items")
def c_exemption_claims_items(answers, context=None):
    """Each c.exemption_claims item is itself the judgment.

    Schema: the list item carries status / selected / accepted_by
    (judgment_base) plus plain detail fields (ab_item_ref, amount_mode,
    statute; specific_amount only when amount_mode is
    specific_dollar_amount). Those detail fields are not judgment
    objects.

    Absent is not empty. An absent list is missing (Missing != No).
    An empty list is a valid no-claims answer.

    Door B: accepted_by.role must be lawyer, same rule as
    judgments_accepted on the top-level judgments section.
    """
    found, items = _get(answers, "c.exemption_claims")
    if not found or items is None:
        return ["missing required: c.exemption_claims"]
    if not isinstance(items, list):
        return ["c.exemption_claims must be a list"]
    found_mode, mode = _get(answers, "meta.filing_mode")
    door_b = mode == "door_b_lawyer"
    amount_modes = {
        "specific_dollar_amount",
        "100_percent_fmv_up_to_statutory_limit",
    }
    problems = []
    for i, item in enumerate(items):
        where = f"c.exemption_claims[{i}]"
        if not isinstance(item, dict):
            problems.append(f"{where} is not an object")
            continue
        if not item.get("id"):
            problems.append(f"{where} missing id")
        if item.get("status") != "accepted":
            problems.append(f"{where} is not an accepted judgment")
            continue
        ab = item.get("accepted_by")
        if not isinstance(ab, dict):
            problems.append(f"{where} accepted but no accepted_by")
        else:
            for field in ("role", "name", "date"):
                if not ab.get(field):
                    problems.append(f"{where} accepted_by missing {field}")
            if door_b and ab.get("role") != "lawyer":
                problems.append(f"Door B judgment not accepted by lawyer: {where}")
        if item.get("selected") != "claim_as_entered":
            problems.append(f"{where} selected must be claim_as_entered")
        for field in ("ab_item_ref", "statute"):
            if not item.get(field):
                problems.append(f"{where} missing {field}")
        mode_val = item.get("amount_mode")
        if mode_val not in amount_modes:
            problems.append(f"{where} amount_mode not an allowed value")
        if mode_val == "specific_dollar_amount":
            amt = item.get("specific_amount")
            if not isinstance(amt, dict) or amt.get("status") != "entered":
                problems.append(f"{where} specific_dollar_amount but no entered specific_amount")
            elif not (type(amt.get("amount_cents")) is int and amt["amount_cents"] >= 0):
                problems.append(f"{where} specific_amount entered but amount_cents is not a non-negative integer")
    return problems


@register("matrix_party_set_and_format")
def matrix_party_set_and_format(answers, context=None):
    """Party set == union of D/E/F/G/H; format; no account/dollars.
    Cross-form; stub. Real logic lives in matrix.py.
    """
    return []
matrix_party_set_and_format.stub = True
