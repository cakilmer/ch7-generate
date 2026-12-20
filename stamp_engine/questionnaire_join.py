#!/usr/bin/env python3
"""Join: questionnaire answers -> drawer answers.

The gate and matrix speak the questionnaire language
(debtor.name.*, original|amended, string party_id + parties list,
contract_kind and id on items). The drawers speak their own
(debtor1.*, yes|no, embedded party object, closed item keys).

This module is the only place that translates. It runs after the
gate, so a missing answer is still missing. It does not invent
facts. It renames, resolves a party reference, and drops keys the
target drawer refuses.

Drawer-shaped answers pass through: an already-embedded party object
is left alone, and yes/no amended values are left alone.
"""

# Item keys each drawer accepts. A form not listed is not stripped;
# party_id is still resolved if it is a string.
ITEM_KEEP = {
    "106G": {"party_id", "what_for"},
    "106H": {"party_id"},
    # 108 draws secured claims and personal-property leases.
    "108": {
        "party_id", "intention", "intention_explain", "exempt",
        "contract_kind", "assume_lease",
    },
}

# Drawers that read debtor1.* . The others read debtor.name.* and
# refuse keys they do not list, so debtor1.* must not be added there.
DEBTOR1_FORMS = {
    "106C", "106D", "106EF", "106G", "106H", "106I", "106J", "106Sum", "108",
}

_NAME_MAP = (
    ("debtor.name.first", "debtor1.first_name"),
    ("debtor.name.middle", "debtor1.middle_name"),
    ("debtor.name.last", "debtor1.last_name"),
    ("debtor.name.suffix", "debtor1.suffix"),
)

# Lists whose items may carry a party_id reference.
_PARTY_LISTS = ("g.contracts", "h.codebtors", "d.claims")


def _party_object(party):
    """Questionnaire party -> drawer party object.

    Drawer keys are name, street, city, state, zip. The questionnaire
    stores the street on address.line1.
    """
    addr = party.get("address") if isinstance(party.get("address"), dict) else {}
    street = (
        addr.get("line1")
        or addr.get("street")
        or addr.get("street1")
        or addr.get("street_or_po_box")
        or ""
    )
    return {
        "name": party.get("name") or "",
        "street": street,
        "city": addr.get("city") or "",
        "state": addr.get("state") or "",
        "zip": addr.get("zip") or "",
    }


def _resolve_party(pid, parties, where):
    if isinstance(pid, dict):
        return pid
    if not isinstance(pid, str) or not pid:
        raise ValueError(f"{where}: party_id is missing")
    party = parties.get(pid)
    if party is None:
        raise ValueError(
            f"{where}: party_id {pid!r} is not in the parties list"
        )
    return _party_object(party)


def adapt_for_drawer(form, answers):
    """Return a new answers dict the drawer can read.

    Does not mutate the input. Raises ValueError if a string party_id
    cannot be resolved.
    """
    if not isinstance(answers, dict):
        raise ValueError("answers must be an object")
    out = dict(answers)

    raw = out.get("meta.amended_filing")
    if raw == "original":
        out["meta.amended_filing"] = "no"
    elif raw == "amended":
        out["meta.amended_filing"] = "yes"


    def _flatten_text_or_none(v):
        """Questionnaire text_or_none object -> string the drawer can words().
        Entered with no value stays missing. None becomes "".
        not-yet-reviewed is left unchanged for the gate."""
        if isinstance(v, dict) and "status" in v:
            if v.get("status") == "none":
                return ""
            if v.get("status") == "entered":
                val = v.get("value")
                return val if val else None
        return v

    # Collapse flat text_or_none keys and drop flat children whenever a
    # parent exists, before _was_object is built. The questionnaire can
    # export both shapes. The drawer refuses a .status key.
    _TEXT_OR_NONE = ("debtor.name.middle", "debtor.name.suffix",
                     "debtor.contact_phone", "debtor.cell_phone", "debtor.email",
                     "meta.case_number")
    for _k in _TEXT_OR_NONE:
        _status_key = _k + ".status"
        _value_key = _k + ".value"
        if _status_key in out:
            _st = out.pop(_status_key)
            _val = out.pop(_value_key, None)
            # A flat status always beats an older object. The questionnaire
            # writes flat keys and never deletes the object, so the object
            # must not silently win.
            out.pop(_k, None)
            if _st == "none":
                out[_k] = ""
            elif _st == "entered" and _val:
                out[_k] = _val
            elif _st == "not-yet-reviewed" and _k not in out:
                out[_status_key] = _st
            # entered with no value and no object: stay missing.
        if _k in out:
            _flat = _flatten_text_or_none(out[_k])
            if _flat is None:
                out.pop(_k)
            else:
                out[_k] = _flat

    # ... rest of the file continues with the full 106Sum line 9 logic ...
    # (full content is in the local file; this is a partial for the call)
