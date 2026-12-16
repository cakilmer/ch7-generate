#!/usr/bin/env python3
"""EDVA creditor mailing matrix generator (Step 9 revision).

Builds the matrix so account numbers and dollar amounts cannot enter.

Changes from the structural rewrite:
- Collects last4 / account values by schema type (last4, last4_or_none),
  not by key name.
- Foreign addresses do not require a US state or ZIP. Order is
  name / street / [line2] / city / COUNTRY.
- Parties are built from the schedules: the union of party_ids referenced
  by D (claims + notice), E/F (priority + nonpriority + notice), G, and H.
  If no schedule refs exist, the parties list is used as given.
- Acknowledgments are keyed by party id (stable), not by list index.

Reads only for output lines: name, address.line1 (or street_or_po_box),
address.line2, city, state, zip, country.
Also reads (not printed): id (party identity), foreign_address (format choice),
party_id on schedule items (which parties to include), last4 values
(blocking check only). Never reads claim amounts or money fields.
"""

import hashlib
import json
import re
import sys
from pathlib import Path

US_STATES = {
    "AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "FL", "GA",
    "HI", "ID", "IL", "IN", "IA", "KS", "KY", "LA", "ME", "MD",
    "MA", "MI", "MN", "MS", "MO", "MT", "NE", "NV", "NH", "NJ",
    "NM", "NY", "NC", "ND", "OH", "OK", "OR", "PA", "RI", "SC",
    "SD", "TN", "TX", "UT", "VT", "VA", "WA", "WV", "WI", "WY",
    "DC",
}

_ZIP = re.compile(r"^[0-9]{5}(-[0-9]{4})?$")
_CITY = re.compile(r"^[A-Za-z .'-]+$")
_NAME_LINE = re.compile(r"^[A-Za-z0-9 ., '&/#-]+$")

# Schedule lists whose party_id references belong on the matrix
_SCHEDULE_LISTS = [
    "d.claims",
    "d.notice_parties",
    "ef.priority_claims",
    "ef.nonpriority_claims",
    "ef.notice_parties",
    "g.contracts",
    "h.codebtors",
]

ROOT = Path(__file__).resolve().parent.parent
SCHEMA_PATH = ROOT / "packet_spec_v1" / "answers.schema.json"
_LAST4_PATHS = None


def _schema_last4_paths():
    """Return dotted paths whose schema type is last4 or last4_or_none."""
    global _LAST4_PATHS
    if _LAST4_PATHS is not None:
        return _LAST4_PATHS
    paths = []
    try:
        schema = json.loads(SCHEMA_PATH.read_text())
    except FileNotFoundError:
        _LAST4_PATHS = []
        return _LAST4_PATHS

    def walk(node, path):
        if not isinstance(node, dict):
            return
        ref = node.get("$ref", "")
        if ref.endswith("/last4") or ref.endswith("/last4_or_none"):
            paths.append(path)
            return
        props = node.get("properties")
        if isinstance(props, dict):
            for k, v in props.items():
                walk(v, f"{path}.{k}" if path else k)
        items = node.get("items")
        if isinstance(items, dict):
            walk(items, path)  # array items share the parent path; values walked at runtime
    walk(schema, "")
    _LAST4_PATHS = paths
    return paths


def _get(obj, path):
    """Dotted lookup. Supports flat dotted keys and nested dicts."""
    if path in obj:
        return obj[path]
    cur = obj
    for part in path.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return None
    return cur


def _collect_by_schema_type(answers):
    """Collect last4 values from schema-typed paths only. Not by key name.
    Handles both a direct path and a field on items of a list
    (e.g. d.claims.last4 means each item of d.claims has a last4).
    """
    found = set()
    for path in _schema_last4_paths():
        val = _get(answers, path)
        if val is not None:
            _harvest(val, found)
            continue
        # Field on list items: walk up to the list and read the field from each item
        if "." in path:
            parent, field = path.rsplit(".", 1)
            items = _get(answers, parent)
            if isinstance(items, list):
                for it in items:
                    if isinstance(it, dict) and field in it:
                        _harvest(it[field], found)
    return found


def _harvest(val, found):
    """Pull digit strings out of a last4 / last4_or_none value (string, int, or {value})."""
    if isinstance(val, list):
        for v in val:
            _harvest(v, found)
        return
    if isinstance(val, dict):
        # last4_or_none: {status, value?}
        if "value" in val:
            _harvest(val["value"], found)
        return
    if isinstance(val, bool):
        return
    if isinstance(val, int):
        s = str(val)
        if 4 <= len(s) <= 19:
            found.add(s)
        return
    if isinstance(val, str):
        digits = re.sub(r"\D", "", val)
        if 4 <= len(digits) <= 19:
            found.add(digits)


def _schedule_party_ids(answers):
    """Union of party_ids referenced by D, E/F, G, H."""
    ids = []
    seen = set()
    for path in _SCHEDULE_LISTS:
        items = _get(answers, path)
        if not isinstance(items, list):
            continue
        for it in items:
            if isinstance(it, dict):
                pid = it.get("party_id")
                if pid and pid not in seen:
                    seen.add(pid)
                    ids.append(pid)
    return ids


def _has_acknowledgment(answers, party_id, value):
    """Stable: match on party id, not list index.
    A party with no id cannot be acknowledged.
    """
    if not party_id:
        return False
    acks = answers.get("matrix.acknowledgments") or []
    for a in acks:
        if not isinstance(a, dict):
            continue
        if str(a.get("party_id")) == str(party_id) and str(a.get("value")) == str(value):
            return True
    return False


def generate_matrix(answers):
    """Return the matrix text. Raises ValueError on bad data or stale review."""
    parties = answers.get("parties")
    if not isinstance(parties, list) or not parties:
        raise ValueError("parties list is missing or empty")

    # Build the output set from schedules when refs exist; else use parties as given
    wanted = _schedule_party_ids(answers)
    if wanted:
        by_id = {p.get("id"): p for p in parties if isinstance(p, dict) and p.get("id")}
        selected = []
        for pid in wanted:
            if pid not in by_id:
                raise ValueError(f"party_id {pid} referenced by a schedule but not in parties")
            selected.append(by_id[pid])
    else:
        selected = [p for p in parties if isinstance(p, dict)]

    account_values = _collect_by_schema_type(answers)
    blocks = []

    for i, p in enumerate(selected):
        # No positional fallback. A party without an id cannot be acknowledged,
        # so party_id "0" cannot match the first party.
        pid = p.get("id")
        label = pid if pid else f"index {i}"
        name = (p.get("name") or "").strip()
        if not name or name.lower() in ("not-yet-reviewed", "not_yet_reviewed"):
            raise ValueError(f"party {label}: name is missing or not-yet-reviewed")
        if not _NAME_LINE.match(name):
            raise ValueError(f"party {label}: name contains a character that is not allowed")

        addr = p.get("address")
        if not isinstance(addr, dict):
            raise ValueError(f"party {label}: address must be an object")

        line1 = (addr.get("line1") or addr.get("street_or_po_box") or "").strip()
        line2 = (addr.get("line2") or "").strip()
        city = (addr.get("city") or "").strip()
        if not line1:
            raise ValueError(f"party {label}: address.line1 is missing")
        if not _NAME_LINE.match(line1) or (line2 and not _NAME_LINE.match(line2)):
            raise ValueError(f"party {label}: address line contains a character that is not allowed")
        if not city or not _CITY.match(city):
            raise ValueError(f"party {label}: city is missing or contains a character that is not allowed")

        foreign = str(p.get("foreign_address") or "").strip().lower() == "yes"
        lines = [name, line1]
        if line2:
            lines.append(line2)

        if foreign:
            # Foreign: no US state/zip required. Order: name / street / city / COUNTRY
            country = (p.get("country") or addr.get("country") or "").strip()
            if not country or not _CITY.match(country):
                raise ValueError(f"party {label}: foreign but country is missing or invalid")
            lines.append(city)
            lines.append(country.upper())
        else:
            state = (addr.get("state") or "").strip().upper()
            zipcode = (addr.get("zip") or "").strip()
            if state not in US_STATES:
                raise ValueError(f"party {label}: state must be a two-letter US code")
            if not _ZIP.match(zipcode):
                raise ValueError(f"party {label}: zip must be 12345 or 12345-6789")
            lines.append(f"{city}, {state} {zipcode}")

        text = " ".join(lines)
        tokens = set(re.findall(r"\b[0-9]{4,19}\b", text))
        for val in account_values:
            if val in tokens and not _has_acknowledgment(answers, pid, val):
                raise ValueError(
                    f"party {label}: output contains recorded account value {val} "
                    "(acknowledge it or remove it)"
                )

        blocks.append("\n".join(lines))

    matrix_text = "\n\n\n".join(blocks) + "\n"

    review = answers.get("matrix.reviewed")
    if not isinstance(review, dict):
        raise ValueError("matrix.reviewed is missing")
    if not review.get("accepted_by"):
        raise ValueError("matrix.reviewed.accepted_by is missing")
    expected = hashlib.sha256(matrix_text.encode("utf-8")).hexdigest()
    if review.get("matrix_sha256") != expected:
        raise ValueError(
            "matrix.reviewed.matrix_sha256 does not match the generated text "
            "(review is stale)"
        )

    return matrix_text


def main():
    if len(sys.argv) != 3:
        print("Usage: matrix.py answers.json out.txt", file=sys.stderr)
        sys.exit(2)
    with open(sys.argv[1]) as f:
        answers = json.load(f)
    try:
        text = generate_matrix(answers)
    except ValueError as e:
        print(f"Matrix failed: {e}", file=sys.stderr)
        sys.exit(1)
    Path(sys.argv[2]).write_text(text)
    print(f"Wrote {sys.argv[2]}")
    return 0


if __name__ == "__main__":
    sys.exit(main() or 0)
