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

import sys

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

    if form in DEBTOR1_FORMS:
        for src, dst in _NAME_MAP:
            if src in out and dst not in out and isinstance(out[src], str) and out[src]:
                out[dst] = out[src]

    cn = out.get("meta.case_number")
    # Remember which keys were objects, so their flat .status/.value
    # children can be dropped after the object is flattened to a string.
    _was_object = {k for k, v in out.items() if isinstance(v, dict)}
    if isinstance(cn, dict):
        status = cn.get("status")
        if status == "none":
            out["meta.case_number"] = ""
        elif status == "entered":
            out["meta.case_number"] = cn.get("value") or ""

    # Flat children of an object key (meta.case_number.status) are store
    # artifacts, not answers. Drop only when the parent was an object,
    # so a real key named sofa.q5.answer.value is not lost.
    for _k in list(out):
        if _k.endswith(".status") or _k.endswith(".value"):
            _parent = _k.rsplit(".", 1)[0]
            if _parent in _was_object:
                out.pop(_k)

    parties = {}
    for p in out.get("parties") or []:
        if isinstance(p, dict) and p.get("id"):
            parties[p["id"]] = p

    keep = ITEM_KEEP.get(form)
    for key in _PARTY_LISTS:
        items = out.get(key)
        if not isinstance(items, list):
            continue
        new_items = []
        for i, item in enumerate(items, 1):
            if not isinstance(item, dict):
                new_items.append(item)
                continue
            item = dict(item)
            if "party_id" in item:
                item["party_id"] = _resolve_party(
                    item["party_id"], parties, f"{key} item {i}"
                )
            if keep is not None:
                item = {k: v for k, v in item.items() if k in keep}
            new_items.append(item)
        out[key] = new_items

    # --- Form-specific translations for the six drawer refusals (20 Nov 2026) ---
    # These run after the shared translations. They rename questionnaire keys to
    # the drawer keys, flatten text_or_none objects the drawers treat as strings,
    # and drop keys the target drawer refuses. They do not invent values.

    # Shell-only flags. No drawer uses them. The browser store keeps them.
    # Name each one exactly; never drop by prefix. Do not invent.
    # dec.paid_non_attorney exists in older fixtures, so a prefix drop
    # is not safe.
    SHELL_FLAGS = {"dec.reviewed"}
    for _k in SHELL_FLAGS:
        out.pop(_k, None)

    # Shared money helpers (lifted from 106EF so later forms can reuse the
    # 15-digit guard). Whole non-negative cents only, up to 15 digits
    # ($9.99 trillion). Plain numbers are dollars, same ceiling. Anything
    # bigger, non-ASCII, non-int, or incomplete stays missing. Do not invent.
    def _cents_to_dollars(c):
        """Dollars, or None. Whole non-negative cents only, up to 15
        digits ($9.99 trillion). A bigger int or string stays missing.
        No OverflowError, no ValueError. Do not invent."""
        if type(c) is int and 0 <= c < 10 ** 15:
            return c / 100.0
        if isinstance(c, str):
            s = c.strip()
            if s.isascii() and s.isdigit() and len(s) <= 15:
                return int(s) / 100.0
        return None

    def _money_to_number(v):
        """Dollars, or None. A money object reads amount_cents as cents
        (int or ASCII digit string, up to 15 digits). A plain number is
        dollars (drawer convention), also up to 15 digits. Bare string
        stays missing. Infinity, NaN, and anything over 15 digits stay
        missing. Do not invent."""
        if isinstance(v, dict):
            return _cents_to_dollars(v.get("amount_cents"))
        # Plain number is dollars. Cap at 15 digits so a huge JSON
        # number stays missing instead of raising OverflowError.
        # Same ceiling as the cents path: $9.99 trillion.
        if type(v) is int and 0 <= v < 10 ** 13:
            return float(v)
        if type(v) is float and 0 <= v < 10 ** 13 and v == v and v != float("inf"):
            return float(v)
        return None

    if form == "106EF":
        # Questionnaire uses ef.priority.answer / ef.nonpriority.answer;
        # the drawer uses ef.line_1 / ef.line_3.
        if "ef.priority.answer" in out:
            out["ef.line_1"] = out.pop("ef.priority.answer")
        if "ef.nonpriority.answer" in out:
            out["ef.line_3"] = out.pop("ef.nonpriority.answer")

        def _flatten_last4(v):
            if isinstance(v, dict) and "status" in v:
                if v.get("status") == "none":
                    return ""
                if v.get("status") == "entered":
                    return v.get("value") or ""
            return v if isinstance(v, str) else ""

        def _split_amount(item, which):
            """Priority or nonpriority dollars from a claim. Sources, in
            order, never inventing:
              1. item.priority_amount / nonpriority_amount (direct)
              2. item.priority_split.priority_amount / nonpriority_amount
                 (schema judgment money object)
              3. item.priority_split.priority_cents / nonpriority_cents
                 (HTML shape: int or ASCII digit string)
            A missing source stays missing."""
            direct = item.get(f"{which}_amount")
            num = _money_to_number(direct)
            if num is not None:
                return num
            split = item.get("priority_split")
            if not isinstance(split, dict):
                return None
            nested = split.get(f"{which}_amount")
            num = _money_to_number(nested)
            if num is not None:
                return num
            return _cents_to_dollars(split.get(f"{which}_cents"))

        def _flags_to_status(item):
            out_s = []
            flags = item.get("flags") if isinstance(item.get("flags"), dict) else {}
            for name in ("contingent", "unliquidated", "disputed"):
                v = flags.get(name)
                if v is None:
                    v = item.get(f"flags.{name}")
                if v in ("yes", True):
                    out_s.append(name)
            return out_s

        _P_TYPE = {
            "domestic_support_obligations": "domestic_support",
            "taxes_and_certain_government_debts": "taxes",
            "death_or_injury_while_intoxicated": "death_injury",
            "other": "other",
        }
        _N_TYPE = {
            "student_loans": "student_loans",
            "separation_or_divorce_obligations_not_priority": "separation",
            "pension_or_profit_sharing_debts": "pension",
            "other": "other",
        }
        _WHO = {
            "debtor_1_only": "debtor1",
            "debtor1": "debtor1",
            "at_least_one_debtor_and_another": "another",
            "another": "another",
        }

        def _translate_claim(item, priority):
            if not isinstance(item, dict):
                return item
            row = {}
            # Resolve party_id the same way the shared resolver does.
            # Text id: look up or raise "not in the parties list".
            # Dict: embedded address, left as-is.
            # Present but not text and not a dict (null, number, empty):
            # raise "party_id is missing", same as _resolve_party.
            # Absent: claim may already be drawer-shaped; copy address fields.
            if "party_id" in item:
                pid = item.get("party_id")
                if isinstance(pid, dict):
                    row["creditor_name"] = pid.get("name") or ""
                    row["street"] = pid.get("street") or ""
                    row["city"] = pid.get("city") or ""
                    row["state"] = pid.get("state") or ""
                    row["zip"] = pid.get("zip") or ""
                elif not isinstance(pid, str) or not pid:
                    raise ValueError("ef claim: party_id is missing")
                elif pid not in parties:
                    raise ValueError(
                        f"ef claim: party_id {pid!r} is not in the parties list"
                    )
                else:
                    pobj = _party_object(parties[pid])
                    row["creditor_name"] = pobj["name"]
                    row["street"] = pobj["street"]
                    row["city"] = pobj["city"]
                    row["state"] = pobj["state"]
                    row["zip"] = pobj["zip"]
            else:
                for src, dst in (("creditor_name", "creditor_name"),
                                 ("street", "street"), ("city", "city"),
                                 ("state", "state"), ("zip", "zip")):
                    if src in item:
                        row[dst] = item[src]
            who = item.get("who_incurred")
            if who in _WHO:
                row["who_incurred"] = _WHO[who]
            elif isinstance(who, str):
                row["who_incurred"] = who
            cd = item.get("community_debt")
            if cd in ("yes", "no"):
                row["community_debt"] = cd
            elif cd is True:
                row["community_debt"] = "yes"
            elif cd is False:
                row["community_debt"] = "no"
            if "when_incurred" in item:
                row["date_incurred"] = item["when_incurred"]
            elif "date_incurred" in item:
                row["date_incurred"] = item["date_incurred"]
            off = item.get("offset")
            if off in ("yes", "no"):
                row["offset"] = off
            elif off is True:
                row["offset"] = "yes"
            elif off is False:
                row["offset"] = "no"
            row["status"] = _flags_to_status(item)
            if priority:
                pt = item.get("priority_type")
                if pt in _P_TYPE:
                    row["claim_type"] = _P_TYPE[pt]
                elif "claim_type" in item:
                    row["claim_type"] = item["claim_type"]
                other = item.get("priority_type_other_text") or item.get("claim_type_other")
                if other:
                    row["claim_type_other"] = other
                # Do not invent amounts. A missing priority_amount stays missing;
                # the drawer refuses the claim. Never fall back to total_claim.
                # Accept direct, schema judgment money, or HTML cents.
                pa = _split_amount(item, "priority")
                if pa is not None:
                    row["priority_amount"] = pa
                npa = _split_amount(item, "nonpriority")
                if npa is not None:
                    row["nonpriority_amount"] = npa
                # When both halves and the entered total are present, they
                # must add up. The form says so. Fail closed; do not invent
                # a correction. A missing half stays missing (drawer refuses).
                if pa is not None and npa is not None:
                    tc = _money_to_number(item.get("total_claim"))
                    if tc is not None and abs((pa + npa) - tc) > 0.005:
                        raise ValueError(
                            "ef priority claim: priority + nonpriority "
                            f"({pa + npa}) does not equal total_claim ({tc})"
                        )
            else:
                nt = item.get("nonpriority_type")
                if nt in _N_TYPE:
                    row["claim_type"] = _N_TYPE[nt]
                elif "claim_type" in item:
                    row["claim_type"] = item["claim_type"]
                other = item.get("nonpriority_type_other_text") or item.get("claim_type_other")
                if other:
                    row["claim_type_other"] = other
                tc = _money_to_number(item.get("total_claim"))
                if tc is not None:
                    row["total_claim"] = tc
            l4 = _flatten_last4(item.get("last4"))
            if l4:
                row["last4"] = l4
            return row

        # Capture claim ids before translation strips them.
        _p_ids = [it.get("id") if isinstance(it, dict) else None
                  for it in (out.get("ef.priority_claims") or [])]
        _n_ids = [it.get("id") if isinstance(it, dict) else None
                  for it in (out.get("ef.nonpriority_claims") or [])]
        if "ef.priority_claims" in out:
            out["ef.priority_claims"] = [
                _translate_claim(it, True) for it in (out["ef.priority_claims"] or [])
            ]
        if "ef.nonpriority_claims" in out:
            out["ef.nonpriority_claims"] = [
                _translate_claim(it, False) for it in (out["ef.nonpriority_claims"] or [])
            ]

        # Notice parties (Part 3). Questionnaire: party_id, for_claim_id, last4.
        # Drawer: part ("1" or "2"), entry ("2.1" / "4.1" ...), name, street,
        # city, state, zip, last4. Empty list is allowed (optional).
        # Do not invent: a for_claim_id that matches no claim raises.
        if "ef.notice_parties" in out and out["ef.notice_parties"]:
            _claim_loc = {}
            for _part, _prefix, _ids in (("1", "2", _p_ids), ("2", "4", _n_ids)):
                for i, cid in enumerate(_ids, 1):
                    if cid is None or cid == "":
                        continue  # keeps list-order numbering; nothing can point to it
                    if not isinstance(cid, str):
                        raise ValueError(
                            f"ef claim id must be text, got {type(cid).__name__}"
                        )
                    if cid in _claim_loc:
                        raise ValueError(f"ef claims have duplicate id {cid!r}")
                    _claim_loc[cid] = (_part, f"{_prefix}.{i}")
            notices = []
            for idx, item in enumerate(out["ef.notice_parties"], 1):
                if not isinstance(item, dict):
                    raise ValueError(f"ef.notice_parties item {idx} is not an object")
                row = {}
                pid = item.get("party_id")
                if isinstance(pid, dict):
                    pobj = pid
                elif isinstance(pid, str) and pid:
                    pobj = _resolve_party(pid, parties, "ef.notice_parties")
                else:
                    raise ValueError(f"ef.notice_parties item {idx}: party_id is missing")
                row["name"] = pobj.get("name") or ""
                row["street"] = pobj.get("street") or ""
                row["city"] = pobj.get("city") or ""
                row["state"] = pobj.get("state") or ""
                row["zip"] = pobj.get("zip") or ""
                cid = item.get("for_claim_id")
                if cid is not None and cid != "" and not isinstance(cid, str):
                    raise ValueError(
                        f"ef.notice_parties item {idx}: for_claim_id must be text, "
                        f"got {type(cid).__name__}"
                    )
                if not isinstance(cid, str) or not cid:
                    raise ValueError(f"ef.notice_parties item {idx}: for_claim_id is missing")
                if cid not in _claim_loc:
                    raise ValueError(
                        f"ef.notice_parties item {idx}: for_claim_id {cid!r} "
                        f"does not match any claim id"
                    )
                row["part"], row["entry"] = _claim_loc[cid]
                l4 = _flatten_last4(item.get("last4"))
                if l4:
                    row["last4"] = l4
                notices.append(row)
            out["ef.notice_parties"] = notices

        # Drawer reads meta.amended, not meta.amended_filing.
        if "meta.amended" not in out:
            _am = out.get("meta.amended_filing")
            if _am in ("yes", "no"):
                out["meta.amended"] = _am
        _EF_KNOWN = {"ef.line_1", "ef.priority_claims", "ef.line_3",
                     "ef.nonpriority_claims", "ef.notice_parties"}
        for _k in list(out):
            if _k.startswith("ef.") and _k not in _EF_KNOWN:
                out.pop(_k)

    elif form == "106AB":
        # Drop only keys that belong to another form. An unrecognized key
        # (a typo) is left so the drawer refuses it. Do not invent.
        _OTHER = ("c.", "d.", "ef.", "g.", "h.", "i.", "j.", "sum.",
                  "sched_", "cmi.", "means_test.", "sofa.", "cp.",
                  "judgments.", "header.", "household.", "counseling.",
                  "venue.", "fee.", "prior_cases.", "related_cases.",
                  "residence.", "sole_prop.", "hazard.", "preparer.",
                  "representation.", "attorney.", "pro_se.", "parties")
        # Known other-form exact keys in shared namespaces. A typo of an
        # A/B key (debtor.name.frist, meta.case_numbr) is left for the drawer.
        _OTHER_EXACT = {
            "debtor.home_address", "debtor.mailing_address",
            "debtor.mailing_address_different", "debtor.contact_phone",
            "debtor.cell_phone", "debtor.email", "debtor.ssn_or_itin_kind",
            "debtor.ssn_or_itin_last4", "debtor.other_names.answer",
            "debtor.other_names.items", "debtor.business_names.answer",
            "debtor.business_names.items", "debtor.eins.answer",
            "debtor.eins.items", "meta.chapter", "meta.division",
            "meta.district", "meta.filing_mode", "meta.planned_filing_date",
        }
        for _k in list(out):
            if _k.startswith(_OTHER) or _k == "parties" or _k in _OTHER_EXACT:
                out.pop(_k)
        # Drop only known signature/date keys the drawer refuses by name.
        for _k in list(out):
            if _k in ("counseling.certificate_date",):
                out.pop(_k)

        # Drop summary totals written by the 106Sum questionnaire into the
        # shared store (ab.line_55 real-property total, ab.line_62 personal
        # property total, ab.line_63 combined). The A/B drawer does not use
        # them and refuses any ab. key not in its KNOWN set. Drop them here
        # so a download of Schedule A/B succeeds when those keys are present.
        # Also drop the alternate spellings the 106Sum join looks for
        # (ab.line55, ab.line62, ab.line2_total, ab.line62_total). A later
        # path that wrote one of those would still be refused. Do not invent;
        # only remove known summary keys.
        for _k in ("ab.line_55", "ab.line_62", "ab.line_63",
                   "ab.line55", "ab.line62", "ab.line2_total", "ab.line62_total"):
            out.pop(_k, None)

        # Item translation. Drawer accepts only current_value, never the
        # questionnaire's value / value_portion_owned / value_entire.
        # Do not invent: if the source value field is absent, current_value
        # stays absent and the drawer refuses. Never fall back to value_entire.
        _PORTION = {"ab.vehicles.items", "ab.other_vehicles.items",
                    "ab.real_property.items"}
        _KEEP = {
            "ab.vehicles.items": {"make", "model", "year", "current_value"},
            "ab.other_vehicles.items": {"make", "model", "year", "current_value"},
            "ab.real_property.items": {"address", "property_type", "current_value"},
        }
        _DEFAULT_KEEP = {"description", "current_value"}

        def _ab_money(v):
            """Dollars, or None. Accept a whole number of cents (int, not bool)
            or a clean digit string (HTML export shape). Plain number (not bool)
            is already dollars. Anything else stays missing. Do not invent."""
            if isinstance(v, dict):
                cents = v.get("amount_cents")
                if type(cents) is int:
                    return cents / 100.0
                # HTML collect() stores input values as strings.
                if isinstance(cents, str) and cents.strip().isdigit():
                    return int(cents.strip()) / 100.0
                return None
            if type(v) is int or type(v) is float:
                return float(v)
            return None

        def _translate_ab_item(item, items_key):
            if not isinstance(item, dict):
                return item
            row = dict(item)
            # Rename the portion/value field to current_value. Do not invent.
            if "current_value" not in row:
                src = "value_portion_owned" if items_key in _PORTION else "value"
                if src in row:
                    row["current_value"] = row.pop(src)
            # Flatten money object. Leave unrecognized formats absent.
            if "current_value" in row:
                num = _ab_money(row["current_value"])
                if num is None:
                    row.pop("current_value")
                else:
                    row["current_value"] = num
            keep = _KEEP.get(items_key, _DEFAULT_KEEP)
            return {k: v for k, v in row.items() if k in keep}

        for _k in list(out):
            if _k.endswith(".items") and isinstance(out[_k], list):
                out[_k] = [_translate_ab_item(it, _k) for it in out[_k]]

        # cash is an amount, not an items list. Drop a leftover items key.
        out.pop("ab.cash.items", None)
        # Flatten the same way as item values. Leave unrecognized absent.
        if "ab.cash.amount" in out:
            _num = _ab_money(out["ab.cash.amount"])
            if _num is None:
                out.pop("ab.cash.amount")
            else:
                out["ab.cash.amount"] = _num

        # Business and farm sub-lines. Questionnaire uses semantic names.
        # Drawer requires line-number keys when the parent is Yes, and
        # refuses any semantic key. Translate on Yes; drop on No so a
        # stale Yes-then-No does not leave unknown keys.
        # Line numbers from 106AB_sequence.json (official form).
        _BIZ = {
            "accounts_receivable": 38,
            "office_equipment": 39,
            "business_machinery_tools": 40,
            "inventory": 41,
            "partnerships": 42,
            "customer_lists": 43,
            "other_business_property": 44,
        }
        _FARM = {
            "farm_animals": 47,
            "crops": 48,
            "farm_equipment": 49,
            "farm_supplies": 50,
            "other_farm_property": 51,
        }

        def _yn(key):
            v = out.get(key)
            if isinstance(v, str):
                return v.strip().lower()
            return ""

        def _map_subs(parent, mapping):
            # Translate only on an explicit text "yes". Drop only on an
            # explicit text "no" (including stale Yes-then-No). Any other
            # parent shape (True, None, object, missing) is left alone so
            # the drawer can refuse it with its own message. Do not invent.
            parent_yn = _yn(f"ab.{parent}.answer")
            for semantic, n in mapping.items():
                for suffix in (".answer", ".items"):
                    src = f"ab.{semantic}{suffix}"
                    if src not in out:
                        continue
                    if parent_yn == "yes":
                        dest = f"ab.{parent}.line{n}{suffix}"
                        out[dest] = out.pop(src)
                    elif parent_yn == "no":
                        out.pop(src)
                # Drop other fields under the semantic key only when we
                # translated or dropped the answer/items. On any other
                # parent shape leave them so the drawer sees the unknown
                # keys and refuses. Do not invent drawer keys.
                if parent_yn in ("yes", "no"):
                    prefix = f"ab.{semantic}."
                    for k in list(out):
                        if k.startswith(prefix):
                            out.pop(k)

        _map_subs("business_property", _BIZ)
        _map_subs("farm_property", _FARM)

    elif form == "106C":
        # Map judgments.exemption_system -> c.line_1.
        # Object shape: selected field. HTML SAMPLE shape: the selected
        # string itself. Unrecognized stays unset; the drawer refuses.
        _sys = out.get("judgments.exemption_system")
        _sel = ""
        if isinstance(_sys, dict):
            _sel = _sys.get("selected") or ""
        elif isinstance(_sys, str):
            _sel = _sys
        # A list or object selected is unhashable and would crash the
        # lookup. Anything that is not a string stays unset; the drawer refuses.
        if not isinstance(_sel, str):
            _sel = ""
        # Exact lookup. "state_and_federal_nonbankruptcy_522b3" contains
        # the word federal; a substring match would stamp it as federal.
        # Unrecognized stays unset; the drawer refuses.
        _SYS = {
            "federal_522b2": "federal",
            "state_and_federal_nonbankruptcy_522b3": "state",
        }
        if _sel in _SYS:
            out["c.line_1"] = _SYS[_sel]
        # Map c.homestead_over_limit -> c.line_3
        if "c.homestead_over_limit" in out:
            out["c.line_3"] = out.pop("c.homestead_over_limit")
        # Map c.homestead_acquired_recently -> c.line_3a only when line 3 is yes.
        # On No, drop it so a stale Yes-then-No does not leave line_3a for the
        # drawer to refuse. Other parent shapes leave the key for the drawer.
        _l3 = out.get("c.line_3")
        _l3_yn = _l3.strip().lower() if isinstance(_l3, str) else ""
        if "c.homestead_acquired_recently" in out:
            if _l3_yn == "yes":
                out["c.line_3a"] = out.pop("c.homestead_acquired_recently")
            elif _l3_yn == "no":
                out.pop("c.homestead_acquired_recently")

        # Portion categories store value_portion_owned (never value_entire).
        # Every other category stores value. Copy only from the source field.
        _PORTION_LISTS = {
            "ab.vehicles.items", "ab.other_vehicles.items",
            "ab.real_property.items",
        }

        def _c_money(v):
            """Dollars, or None. Whole cents only (int, not bool) or a
            clean digit string (HTML export shape). Anything else stays
            missing. Do not invent."""
            if isinstance(v, dict):
                cents = v.get("amount_cents")
                # Whole non-negative cents only. Not bool (bool is int).
                # Negative int stays missing (gate already blocks it).
                if type(cents) is int and cents >= 0:
                    return cents / 100.0
                # ASCII digits only. str.isdigit() accepts superscript and
                # Arabic-Indic digits; those must stay missing, not crash
                # or become a dollar amount.
                if isinstance(cents, str):
                    s = cents.strip()
                    if s.isascii() and s.isdigit():
                        return int(s) / 100.0
                return None
            return None

        # Map the claims list and translate each item to a drawer row.
        # Questionnaire item: id, status, selected, ab_item_ref, amount_mode,
        # specific_amount (money), statute, accepted_by.
        # Drawer row: description, schedule_ab_line, current_value, amount_box,
        # amount (when dollar), law.
        if "c.exemption_claims" in out:
            _items = out.pop("c.exemption_claims") or []
            _rows = []
            for _it in _items:
                if not isinstance(_it, dict):
                    continue
                _mode = _it.get("amount_mode")
                _box = "dollar" if _mode == "specific_dollar_amount" else (
                    "fmv" if _mode == "100_percent_fmv_up_to_statutory_limit" else None
                )
                _row = {}
                # description: only if the claim or the referenced A/B item supplies one
                _desc = _it.get("description")
                _ref = _it.get("ab_item_ref")
                _ab_item = None
                _list_key = None
                if isinstance(_ref, str) and "#" in _ref:
                    _list_key, _item_id = _ref.split("#", 1)
                    _listed = out.get(_list_key)
                    if isinstance(_listed, list):
                        for _cand in _listed:
                            if isinstance(_cand, dict) and _cand.get("id") == _item_id:
                                _ab_item = _cand
                                break
                if not _desc and isinstance(_ab_item, dict):
                    _parts = [str(_ab_item.get(k) or "") for k in ("year", "make", "model")]
                    _desc = " ".join(p for p in _parts if p).strip() or None
                    # Non-vehicle items store a description field, not year/make/model.
                    if not _desc:
                        _ab_desc = _ab_item.get("description")
                        if isinstance(_ab_desc, str) and _ab_desc.strip():
                            _desc = _ab_desc.strip()
                if not _desc:
                    _desc = _it.get("description_copy")
                if _desc:
                    _row["description"] = _desc
                # schedule_ab_line: official A/B line from the list key + item index.
                # Not the item id. Omitted if the category is not in the map.
                # Official Schedule A/B line for each category. Translation
                # of form structure, not an invented fact. Omitted if unknown.
                _LINE = {
                    "ab.real_property.items": "1",
                    "ab.vehicles.items": "3",
                    "ab.other_vehicles.items": "4",
                    "ab.household_goods.items": "6",
                    "ab.electronics.items": "7",
                    "ab.collectibles.items": "8",
                    "ab.sports_hobby_equipment.items": "9",
                    "ab.firearms.items": "10",
                    "ab.clothes.items": "11",
                    "ab.jewelry.items": "12",
                    "ab.non_farm_animals.items": "13",
                    "ab.other_personal_household.items": "14",
                    "ab.cash.items": "16",
                    "ab.deposits.items": "17",
                    "ab.bonds_funds_stocks.items": "18",
                    "ab.business_interests.items": "19",
                    "ab.instruments.items": "20",
                    "ab.retirement.items": "21",
                    "ab.security_deposits.items": "22",
                    "ab.annuities.items": "23",
                    "ab.education_accounts.items": "24",
                    "ab.trusts_future_interests.items": "25",
                    "ab.intellectual_property.items": "26",
                    "ab.licenses_intangibles.items": "27",
                    "ab.tax_refunds.items": "28",
                    "ab.family_support.items": "29",
                    "ab.other_amounts_owed.items": "30",
                    "ab.insurance.items": "31",
                    "ab.due_from_decedent.items": "32",
                    "ab.claims_against_others.items": "33",
                    "ab.contingent_claims.items": "34",
                    "ab.other_financial_assets.items": "35",
                    "ab.other_property.items": "53",
                }
                if isinstance(_ref, str) and "#" in _ref:
                    _list_key2, _item_id2 = _ref.split("#", 1)
                    _prefix = _LINE.get(_list_key2)
                    _listed2 = out.get(_list_key2)
                    if _prefix and isinstance(_listed2, list):
                        for _i, _cand in enumerate(_listed2, 1):
                            if isinstance(_cand, dict) and _cand.get("id") == _item_id2:
                                _row["schedule_ab_line"] = f"{_prefix}.{_i}"
                                break
                # current_value: from the A/B item's source field only.
                # Portion categories: value_portion_owned (never value_entire).
                # Other categories: value. String or int cents both accepted.
                # A missing source stays missing. Never invent.
                if isinstance(_ab_item, dict):
                    _src = ("value_portion_owned"
                            if _list_key in _PORTION_LISTS else "value")
                    _num = _c_money(_ab_item.get(_src))
                    if _num is not None:
                        _row["current_value"] = _num
                if _box:
                    _row["amount_box"] = _box
                if _box == "dollar":
                    _amt = _c_money(_it.get("specific_amount"))
                    if _amt is not None:
                        _row["amount"] = _amt
                _law = _it.get("statute")
                if _law:
                    _row["law"] = _law
                # Emit the row as translated. Missing fields stay missing;
                # the drawer refuses an incomplete row. Empty rows are kept
                # so the refusal is visible, not silent.
                _rows.append(_row)
            out["c.exemptions"] = _rows
        # ab.* was used only to resolve ab_item_ref. Drop it; the drawer does not read it.
        for _k in list(out):
            if _k.startswith("ab."):
                out.pop(_k)
        # Drop judgment objects and other keys the drawer does not list
        for _k in list(out):
            if _k.startswith("judgments.") or (
                _k.startswith("meta.") and _k not in
                ("meta.case_number", "meta.amended_filing", "meta.amended")
            ):
                out.pop(_k)

    elif form == "106Sum":
        # Drawer keys (closed set). Lines 1c, total_liabilities, and 9g are
        # computed by the drawer; a stored total is never read.
        _SUM_AMOUNT = (
            "sum.line_1a", "sum.line_1b", "sum.line_2a", "sum.line_3a",
            "sum.line_3b", "sum.line_4", "sum.line_5",
            "sum.line_8", "sum.line_9a", "sum.line_9b", "sum.line_9c",
            "sum.line_9d", "sum.line_9e", "sum.line_9f",
        )
        _SUM_KEEP = set(_SUM_AMOUNT) | {
            "sum.line_6", "sum.line_7",
            "meta.amended", "meta.chapter", "meta.case_number",
            "debtor1.first_name", "debtor1.middle_name",
            "debtor1.last_name", "debtor1.suffix",
            "i.line_12",
        }

        # Rename questionnaire no-underscore keys to the drawer's form.
        # sum.line1a -> sum.line_1a; sum.line6 -> sum.line_6; etc.
        # Do this before money flattening so both shapes are handled.
        _RENAME = {}
        for _k in list(out):
            if _k.startswith("sum.line") and "_" not in _k[len("sum.line"):]:
                _rest = _k[len("sum.line"):]
                _RENAME[_k] = "sum.line_" + _rest
        for _src, _dst in _RENAME.items():
            if _dst not in out:
                out[_dst] = out.pop(_src)
            else:
                out.pop(_src)  # drawer form already present; drop the alias

        # Flatten money on the amount lines with the shared 15-digit helper.
        # Missing or over-limit stays missing. Never fall back from one money field to another.
        # Do not invent. Remember a present-but-unreadable line so the copy
        # step refuses it instead of quietly filling from a schedule.
        _SUM_BAD = set()
        for _k in _SUM_AMOUNT:
            if _k in out:
                _num = _money_to_number(out[_k])
                if _num is None:
                    _SUM_BAD.add(_k)
                    out.pop(_k)  # True, text, bad dict, over-limit: leave missing
                else:
                    out[_k] = _num

        # i.line_12 is kept for the drawer's line_4 cross-check.
        # Convert it the same way as the sum lines so the drawer sees
        # a number or absence, never a cents dict.
        if "i.line_12" in out:
            _num = _money_to_number(out["i.line_12"])
            if _num is None:
                out.pop("i.line_12")
            else:
                out["i.line_12"] = _num

        # sum.line_6 must be exactly 'yes' or 'no' for the drawer.
        _l6 = out.get("sum.line_6")
        if _l6 is True:
            out["sum.line_6"] = "yes"
        elif _l6 is False:
            out["sum.line_6"] = "no"
        elif _l6 not in ("yes", "no", None):
            # Unrecognized format: leave missing so the drawer refuses.
            out.pop("sum.line_6", None)

        # Copy from earlier schedules when those answers are present.
        # Absent source: leave the sum line as entered (sum-only stamps still work).
        # Source present and sum line absent: copy. Do not invent a source.
        # Both present and disagree: raise. Never overwrite a disagreement.
        # A present-but-unreadable sum line (junk) raises if a source exists.
        # Two source spellings that disagree with each other raise.
        # Lines 1c, total liabilities, and 9g stay computed by the drawer.
        #
        # Lines 9a-9f: computed here from the E/F claims, using the same
        # Part 4 rules the E/F drawer uses. The questionnaire does not
        # write ef.line6a etc. The E/F drawer computes them at draw time
        # and never reads a stored total. Do not invent a total.
        # A "can't compute" error is raised only after line 7 is settled
        # to consumer. When line 7 is not_consumer, lines 9a-9f are not
        # on the form and must not block the download.
        _P_CAT = {
            "domestic_support_obligations": "6a",
            "domestic_support": "6a",
            "taxes_and_certain_government_debts": "6b",
            "taxes": "6b",
            "death_or_injury_while_intoxicated": "6c",
            "death_injury": "6c",
            "other": "6d",
        }
        _N_CAT = {
            "student_loans": "6f",
            "separation_or_divorce_obligations_not_priority": "6g",
            "separation": "6g",
            "pension_or_profit_sharing_debts": "6h",
            "pension": "6h",
            "other": "6i",
        }
        _P_LINES = ("6a", "6b", "6c", "6d")
        _N_LINES = ("6f", "6g", "6h", "6i")

        def _yn_answer(key1, key2):
            """'yes', 'no', or None. Both spellings present and disagree
            raises. Not-yet-reviewed and unrecognized stay None."""
            def _norm(v):
                if v in ("yes", "no"):
                    return v
                if v is True:
                    return "yes"
                if v is False:
                    return "no"
                if isinstance(v, dict):
                    s = v.get("selected") or v.get("status")
                    if s in ("yes", "no"):
                        return s
                return None
            a = _norm(out.get(key1))
            b = _norm(out.get(key2))
            if a is not None and b is not None and a != b:
                raise ValueError(
                    f"{key1} is {a!r} but {key2} is {b!r}. "
                    "Refusing to generate."
                )
            return a if a is not None else b

        def _claim_priority_total(item, idx):
            """Priority claim total in dollars, or (None, reason).
            Amount is priority half + nonpriority half, same as the
            E/F drawer. Do not use total_claim alone."""
            what = f"ef.priority_claims item {idx}"
            # priority half: direct, then split, then cents
            def _half(which):
                direct = item.get(f"{which}_amount")
                num = _money_to_number(direct)
                if num is not None:
                    return num
                split = item.get("priority_split")
                if not isinstance(split, dict):
                    return None
                nested = split.get(f"{which}_amount")
                num = _money_to_number(nested)
                if num is not None:
                    return num
                return _cents_to_dollars(split.get(f"{which}_cents"))
            pa = _half("priority")
            npa = _half("nonpriority")
            tc = _money_to_number(item.get("total_claim"))
            if pa is None:
                return None, f"{what}: priority amount is missing or unreadable"
            # A missing nonpriority half must not become $0 unless we can
            # confirm it against total_claim. If total_claim is also
            # unreadable, refuse. The user may not have finished the claim.
            if npa is None and tc is None:
                return None, (
                    f"{what}: nonpriority amount is missing and "
                    "total_claim cannot be read. Refusing to generate."
                )
            if npa is not None and tc is not None and abs((pa + npa) - tc) > 0.005:
                return None, (
                    f"{what}: priority + nonpriority ({pa + npa}) "
                    f"does not equal total_claim ({tc})"
                )
            if npa is None and tc is not None and abs(tc - pa) > 0.005:
                return None, (
                    f"{what}: nonpriority amount is missing and "
                    f"total_claim ({tc}) does not equal the priority "
                    f"amount ({pa})"
                )
            # Add in whole cents, then convert once.
            pa_cents = round(pa * 100)
            npa_cents = round(npa * 100) if npa is not None else 0
            return (pa_cents + npa_cents) / 100.0, None

        def _claim_nonpriority_total(item, idx):
            what = f"ef.nonpriority_claims item {idx}"
            tc = _money_to_number(item.get("total_claim"))
            if tc is None:
                return None, f"{what}: total_claim is missing or unreadable"
            return tc, None

        def _part_sums(answer, claims, cat_map, lines, part_name):
            """Return (dict of line->dollars, error) for one Part.
            error is None on success. 'missing' means leave missing
            (answer not settled and list absent)."""
            if claims is not None and not isinstance(claims, list):
                return None, f"{part_name} claims is not a list"
            n = len(claims) if isinstance(claims, list) else None
            if answer == "no":
                if n and n > 0:
                    return None, (
                        f"{part_name} answer is no but the list has "
                        f"{n} entries. Refusing to generate."
                    )
                return {k: 0.0 for k in lines}, None
            if answer == "yes":
                if not n:
                    return None, (
                        f"{part_name} answer is yes but the list is "
                        "empty. A Yes answer needs at least one claim. "
                        "Refusing to generate."
                    )
            elif answer is None:
                if claims is None:
                    return "missing", None
                if n == 0:
                    return {k: 0.0 for k in lines}, None
                return None, (
                    f"{part_name} has entries but the yes/no answer "
                    "is not settled. Refusing to generate."
                )
            totals = {k: 0 for k in lines}  # whole cents
            for i, item in enumerate(claims, 1):
                if not isinstance(item, dict):
                    return None, f"{part_name} item {i} is not an object"
                # type: questionnaire enum or drawer claim_type
                ctype = item.get(
                    "priority_type" if part_name == "priority" else "nonpriority_type"
                )
                if ctype is None:
                    ctype = item.get("claim_type")
                if not isinstance(ctype, str) or ctype not in cat_map:
                    return None, (
                        f"{part_name} item {i}: type is missing or "
                        f"not a known choice, got {ctype!r}"
                    )
                if part_name == "priority":
                    amt, err = _claim_priority_total(item, i)
                else:
                    amt, err = _claim_nonpriority_total(item, i)
                if err:
                    return None, err
                cents = round(amt * 100)
                totals[cat_map[ctype]] += cents
            return {k: totals[k] / 100.0 for k in lines}, None

        _part4_status = "ok"
        _part4_error = None
        _part4_values = None
        try:
            _p_ans = _yn_answer("ef.priority.answer", "ef.line_1")
            _n_ans = _yn_answer("ef.nonpriority.answer", "ef.line_3")
            _p_claims = out.get("ef.priority_claims")
            _n_claims = out.get("ef.nonpriority_claims")
            _p_vals, _p_err = _part_sums(
                _p_ans, _p_claims, _P_CAT, _P_LINES, "priority"
            )
            _n_vals, _n_err = _part_sums(
                _n_ans, _n_claims, _N_CAT, _N_LINES, "nonpriority"
            )
            if _p_err or _n_err:
                _part4_status = "error"
                _part4_error = _p_err or _n_err
            elif _p_vals == "missing" or _n_vals == "missing":
                _part4_status = "missing"
                _part4_error = (
                    "Schedule E/F is not finished. "
                    "Cannot compute line 9 amounts."
                )
            else:
                _part4_values = dict(_p_vals)
                _part4_values["6e"] = sum(_p_vals[k] for k in _P_LINES)
                _part4_values.update(_n_vals)
                _part4_values["6j"] = sum(_n_vals[k] for k in _N_LINES)
        except ValueError as _e:
            _part4_status = "error"
            _part4_error = str(_e)

        # Cross-check computed 6e/6j against stored totals. Do not overwrite.
        if _part4_values is not None:
            for _line, _keys in (
                ("6e", ("ef.line6e", "ef.line_6e")),
                ("6j", ("ef.line6j", "ef.line_6j")),
            ):
                _found = []
                for _k in _keys:
                    if _k in out:
                        _n = _money_to_number(out[_k])
                        if _n is not None:
                            _found.append((_n, _k))
                if not _found:
                    continue
                _cents = {round(n * 100) for n, _k in _found}
                if len(_cents) > 1:
                    _detail = ", ".join(f"{k}={n}" for n, k in _found)
                    raise ValueError(
                        f"ef.line{_line} sources disagree ({_detail}). "
                        "Refusing to generate."
                    )
                _src_val, _src_key = _found[0]
                _comp = _part4_values[_line]
                if round(_comp * 100) != round(_src_val * 100):
                    raise ValueError(
                        f"computed ef.line{_line} ({_comp}) does not "
                        f"match {_src_key} ({_src_val}). "
                        "Refusing to generate."
                    )

        # Do not inject computed totals into the general copy loop.
        # Line 9 is copied only after line 7 is settled to consumer,
        # so a disagreement on a line that is not on the form cannot
        # block a not_consumer download. Stored ef.line6a etc. are
        # still checked by the general loop below.

        _COPY = (
            ("sum.line_1a", ("ab.line2_total", "ab.line_55", "ab.line55")),
            ("sum.line_1b", ("ab.line62_total", "ab.line_62", "ab.line62")),
            ("sum.line_2a", ("d.totals",)),
            ("sum.line_3a", ("ef.line6e", "ef.line_6e")),
            ("sum.line_3b", ("ef.line6j", "ef.line_6j")),
            ("sum.line_4", ("sched_i.line12", "i.line_12", "i.line12")),
            ("sum.line_5", ("j.line22c", "j.line_22c")),
            ("sum.line_8", ("cmi.line11", "cmi.line_11")),
            ("sum.line_9a", ("ef.line6a", "ef.line_6a")),
            ("sum.line_9b", ("ef.line6b", "ef.line_6b")),
            ("sum.line_9c", ("ef.line6c", "ef.line_6c")),
            ("sum.line_9d", ("ef.line6f", "ef.line_6f")),
            ("sum.line_9e", ("ef.line6g", "ef.line_6g")),
            ("sum.line_9f", ("ef.line6h", "ef.line_6h")),
        )

        def _all_dollars(keys):
            found = []
            for k in keys:
                if k in out:
                    n = _money_to_number(out[k])
                    if n is not None:
                        found.append((n, k))
            return found

        # Lines 8 and 9a-9f are only on the form when line 7 is consumer.
        # Line 7 is not set yet, so work it out the same way the later
        # code does: debt character maps to consumer/not_consumer; 16c
        # or missing keeps a typed sum.line_7. Skip the compare for
        # those lines when the filer is not_consumer, so a mismatch on
        # a line that will never be printed cannot block the download.
        _dc_early = out.get("judgments.debt_character")
        _sel_early = (
            _dc_early.get("selected") if isinstance(_dc_early, dict)
            else (_dc_early if isinstance(_dc_early, str) else None)
        )
        _L7_EARLY = {
            "16a_primarily_consumer": "consumer",
            "16b_primarily_business": "not_consumer",
        }
        _l7_early = _L7_EARLY.get(_sel_early, out.get("sum.line_7"))
        _skip_line89 = _l7_early == "not_consumer"
        _LINE89 = {
            "sum.line_8", "sum.line_9a", "sum.line_9b", "sum.line_9c",
            "sum.line_9d", "sum.line_9e", "sum.line_9f",
        }

        for _dst, _srcs in _COPY:
            if _skip_line89 and _dst in _LINE89:
                continue
            _found = _all_dollars(_srcs)
            if not _found:
                continue
            _cents = {round(n * 100) for n, _k in _found}
            if len(_cents) > 1:
                _detail = ", ".join(f"{k}={n}" for n, k in _found)
                raise ValueError(
                    f"{_dst} sources disagree ({_detail}). "
                    "Refusing to generate."
                )
            _src_val, _src_key = _found[0]
            if _dst in _SUM_BAD:
                raise ValueError(
                    f"{_dst} is present but not a readable amount, and "
                    f"{_src_key} is { _src_val }. Refusing to generate."
                )
            if _dst not in out:
                out[_dst] = _src_val
                continue
            _own = _money_to_number(out[_dst])
            if _own is None:
                raise ValueError(
                    f"{_dst} is present but not a readable amount. "
                    "Refusing to generate."
                )
            if round(_own * 100) != round(_src_val * 100):
                raise ValueError(
                    f"{_dst} ({_own}) does not match {_src_key} ({_src_val}). "
                    "Refusing to generate."
                )

        # Line 6 from chapter when chapter is present. Drawer already
        # refuses a mismatch; raise here so the copy is the source.
        _ch = out.get("meta.chapter")
        if _ch is not None:
            _ch_yes = str(_ch) in ("7", "11", "13")
            _expected = "yes" if _ch_yes else "no"
            _cur = out.get("sum.line_6")
            if _cur is None:
                out["sum.line_6"] = _expected
            elif _cur != _expected:
                raise ValueError(
                    f"sum.line_6 is {_cur!r} but meta.chapter is {_ch!r}. "
                    "Refusing to generate."
                )

        # Line 7 from the accepted debt character. 16c has no Sum box;
        # do not invent. Leave an entered line 7 alone in that case.
        _dc = out.get("judgments.debt_character")
        _selected = _dc.get("selected") if isinstance(_dc, dict) else (
            _dc if isinstance(_dc, str) else None
        )
        _L7 = {
            "16a_primarily_consumer": "consumer",
            "16b_primarily_business": "not_consumer",
        }
        if _selected in _L7:
            _expected = _L7[_selected]
            _cur = out.get("sum.line_7")
            if _cur is None:
                out["sum.line_7"] = _expected
            elif _cur != _expected:
                raise ValueError(
                    f"sum.line_7 is {_cur!r} but judgments.debt_character "
                    f"is {_selected!r}. Refusing to generate."
                )

        # Line 9 amounts are required only when line 7 is consumer.
        # A stored 6e/6j that cannot be verified blocks line 3a for
        # every filer, whether the Part 4 status is "error" or "missing".
        # When line 7 is not_consumer, or not yet settled, do not block
        # on line 9 itself. The drawer raises its own line 7 error when
        # missing.
        if _part4_status != "ok":
            _stored_totals = [
                k for k in ("ef.line6e", "ef.line_6e", "ef.line6j", "ef.line_6j")
                if k in out
            ]
            if _stored_totals:
                # Use the "verify totals" message whenever line 7 is not
                # consumer. That covers not_consumer and also an unsettled
                # line 7 (16c who never typed it, or no debt character).
                # Line 9 may not be on the form in those cases, so a
                # message about line 9 would be misleading. Only a
                # confirmed consumer filer gets the line 9 message.
                # An actual error (unreadable claim, bad type) keeps its
                # specific message.
                if (_part4_status == "missing"
                        and out.get("sum.line_7") != "consumer"):
                    raise ValueError(
                        "Cannot verify Schedule E/F totals. "
                        "Refusing to generate."
                    )
                raise ValueError(
                    _part4_error or "Cannot verify Schedule E/F totals. "
                    "Refusing to generate."
                )
        if out.get("sum.line_7") == "consumer":
            if _part4_status != "ok":
                raise ValueError(
                    _part4_error or "Cannot compute line 9 amounts. "
                    "Refusing to generate."
                )
            # Copy computed category totals. Plain wording; no internal keys.
            _LINE9 = (
                ("sum.line_9a", "6a"),
                ("sum.line_9b", "6b"),
                ("sum.line_9c", "6c"),
                ("sum.line_9d", "6f"),
                ("sum.line_9e", "6g"),
                ("sum.line_9f", "6h"),
            )
            for _dst, _line in _LINE9:
                _comp = _part4_values[_line]
                if _dst in _SUM_BAD:
                    raise ValueError(
                        f"{_dst} is present but not a readable amount, and "
                        f"the amount computed from Schedule E/F claims is "
                        f"{_comp}. Refusing to generate."
                    )
                if _dst not in out:
                    out[_dst] = _comp
                    continue
                _own = _money_to_number(out[_dst])
                if _own is None:
                    raise ValueError(
                        f"{_dst} is present but not a readable amount. "
                        "Refusing to generate."
                    )
                if round(_own * 100) != round(_comp * 100):
                    raise ValueError(
                        f"{_dst} ({_own}) does not match the amount "
                        f"computed from Schedule E/F claims ({_comp}). "
                        "Refusing to generate."
                    )
        elif out.get("sum.line_7") == "not_consumer":
            # Lines 8 and 9a-9f are only on the form when line 7 is
            # consumer. The drawer already leaves them blank. Drop any
            # copied or typed values so the answers match the form.
            for _k in ("sum.line_8", "sum.line_9a", "sum.line_9b",
                       "sum.line_9c", "sum.line_9d", "sum.line_9e",
                       "sum.line_9f"):
                out.pop(_k, None)

        # Drawer reads meta.amended ('yes'/'no'). Shared code already
        # translated meta.amended_filing original|amended -> no|yes.
        if "meta.amended" not in out:
            _af = out.get("meta.amended_filing")
            if _af in ("yes", "no"):
                out["meta.amended"] = _af

        # Drop keys the drawer does not list. judgments.* already
        # covered. sum.total_liabilities and sum.line9g are computed
        # by the drawer; do not pass a stored total.
        for _k in list(out):
            if _k not in _SUM_KEEP:
                out.pop(_k)


    elif form == "107":
        # 107 does not use the Form 101 judgment keys. Drop them.
        # Also drop meta keys the drawer does not list (meta.division).
        # Drop only known other-form meta keys. A typo such as
        # meta.case_numbr is left so the drawer refuses it.
        _OTHER_META = {"meta.division", "meta.district", "meta.filing_mode",
                       "meta.planned_filing_date"}
        for _k in list(out):
            if _k.startswith("judgments."):
                out.pop(_k)
            elif _k in _OTHER_META:
                out.pop(_k)
            elif _k in ("counseling.certificate_date",):
                out.pop(_k, None)
        # Questionnaire marital_status is not_married / married;
        # the drawer expects "Not married" / "Married".
        _ms = out.get("household.marital_status")
        if _ms == "not_married":
            out["household.marital_status"] = "Not married"
        elif _ms == "married":
            out["household.marital_status"] = "Married"
        # Questionnaire stores sofa.q27.connections as an object of sworn_yn.
        # The drawer expects a list of the five official box texts
        # (empty when No). Map the questionnaire keys to those texts.
        _CONN_TEXT = {
            "sole_proprietor_or_self_employed":
                "A sole proprietor or self-employed in a trade, profession, "
                "or other activity, either full-time or part-time",
            "member_of_llc_or_llp":
                "A member of a limited liability company (LLC) or limited "
                "liability partnership (LLP)",
            "partner_in_partnership": "A partner in a partnership",
            "officer_director_or_managing_executive_of_corporation":
                "An officer, director, or managing executive of a corporation",
            "owner_5pct_or_more_of_corporation":
                "An owner of at least 5% of the voting or equity securities "
                "of a corporation",
        }
        _conn = out.get("sofa.q27.connections")
        if isinstance(_conn, dict):
            _yes = [k for k, v in _conn.items() if v == "yes"]
            _unknown = [k for k in _yes if k not in _CONN_TEXT]
            if _unknown:
                raise ValueError(
                    f"sofa.q27.connections has unrecognized yes key(s) "
                    f"{_unknown}. Refusing to drop them."
                )
            out["sofa.q27.connections"] = [_CONN_TEXT[k] for k in _yes]
        elif isinstance(_conn, list):
            out["sofa.q27.connections"] = [
                _CONN_TEXT.get(t, t) for t in _conn
            ]

        def _addr_parts(addr):
            """Address object -> (street, 'city, state zip'). Missing stays ''.
            Accepts line1/street/street1 and line2/street2 so both the
            questionnaire export (street1/street2) and other shapes land.
            line2/street2 (Apt/Unit) is kept on the street so it is not lost."""
            if not isinstance(addr, dict):
                return (str(addr) if addr else "", "")
            street = (addr.get("line1") or addr.get("street")
                      or addr.get("street1") or addr.get("street_or_po_box")
                      or "")
            line2 = addr.get("line2") or addr.get("street2") or ""
            if line2:
                street = f"{street} {line2}".strip() if street else line2
            city = addr.get("city") or ""
            state = addr.get("state") or ""
            z = addr.get("zip") or ""
            csz = ", ".join(p for p in (city, state) if p)
            if z:
                csz = f"{csz} {z}".strip()
            return (street, csz)

        # prior_addresses: questionnaire objects -> drawer arrays
        # [street, city_state_zip, from, to]
        _pa = out.get("sofa.prior_addresses.items")
        if isinstance(_pa, list):
            _rows = []
            for _item in _pa:
                if isinstance(_item, list):
                    _rows.append(_item)
                    continue
                if not isinstance(_item, dict):
                    _rows.append(_item)
                    continue
                _st, _csz = _addr_parts(_item.get("address"))
                _rows.append([_st, _csz, _item.get("from") or "",
                              _item.get("to") or ""])
            out["sofa.prior_addresses.items"] = _rows

        # q27: questionnaire uses sofa.q27.businesses; drawer wants
        # sofa.q27.items as arrays [name, street, csz, nature, accountant,
        # ein, from, to]. If both are present, refuse rather than drop one.
        _biz = out.pop("sofa.q27.businesses", None)
        if _biz is not None and "sofa.q27.items" in out:
            raise ValueError(
                "sofa.q27.businesses and sofa.q27.items are both present. "
                "Refusing to drop one."
            )
        if _biz is not None:
            if isinstance(_biz, list):
                _rows = []
                for _item in _biz:
                    if isinstance(_item, list):
                        _rows.append(_item)
                        continue
                    if not isinstance(_item, dict):
                        _rows.append(_item)
                        continue
                    _st, _csz = _addr_parts(_item.get("address"))
                    _rows.append([
                        _item.get("name") or "", _st, _csz,
                        _item.get("nature") or "",
                        _item.get("accountant") or "",
                        _item.get("ein") or "",
                        _item.get("from") or "", _item.get("to") or "",
                    ])
                out["sofa.q27.items"] = _rows
            else:
                out["sofa.q27.items"] = _biz
        # Remaining lists: questionnaire objects -> drawer arrays in the
        # sequence's Debtor-1 field order. Already-array entries pass through.
        # party_id resolves to address parts (raises if unresolvable).
        # Money passes through (drawer accepts a number or an int-cents dict).
        # Choice values map from questionnaire enums to official box texts.

        def _party_addr(pid, where):
            """Resolve a party_id to (name, street, csz). Raises if bad.
            Pass the address straight to _addr_parts so street1/street2
            and line2 are kept, same as other addresses."""
            if isinstance(pid, dict):
                return (pid.get("name") or "",) + _addr_parts(pid)
            if not isinstance(pid, str) or not pid:
                raise ValueError(f"{where}: party_id is missing")
            party = parties.get(pid)
            if party is None:
                raise ValueError(
                    f"{where}: party_id {pid!r} is not in the parties list"
                )
            addr = party.get("address") if isinstance(
                party.get("address"), dict) else {}
            return (party.get("name") or "",) + _addr_parts(addr)

        def _money(v):
            """Pass a number through. Flatten an int-cents dict. Else leave."""
            if isinstance(v, dict):
                cents = v.get("amount_cents")
                if type(cents) is int:
                    return cents / 100.0
                return v
            return v

        _PURPOSE = {
            "mortgage": "Mortgage", "car": "Car",
            "credit_card": "Credit card",
            "loan_repayment": "Loan repayment",
            "suppliers_or_vendors": "Suppliers or vendors",
            "other": "Other",
        }
        _STATUS = {
            "pending": "Pending", "on_appeal": "On appeal",
            "concluded": "Concluded",
        }
        _WHAT = {
            "repossessed": "Property was repossessed.",
            "foreclosed": "Property was foreclosed.",
            "garnished": "Property was garnished.",
            "attached_seized_or_levied":
                "Property was attached, seized, or levied.",
        }
        _ACCT = {
            "checking": "Checking", "savings": "Savings",
            "money_market": "Money market", "brokerage": "Brokerage",
            "other": "Other",
        }

        def _choice_one(v, table):
            if isinstance(v, str) and v in table:
                return table[v]
            return v

        def _choice_any(v, table):
            if isinstance(v, str):
                v = [v]
            if not isinstance(v, list):
                return v
            return [table.get(x, x) for x in v]

        def _translate_list(items, builder):
            if not isinstance(items, list):
                return items
            out_rows = []
            for i, item in enumerate(items, 1):
                if isinstance(item, list):
                    out_rows.append(item)
                    continue
                if not isinstance(item, dict):
                    out_rows.append(item)
                    continue
                out_rows.append(builder(item, i))
            return out_rows

        # q6 payments: [name, street, csz, dates, total_paid, still_owed,
        #               purpose_list, other_text]
        def _q6(item, n):
            name, st, csz = _party_addr(
                item.get("party_id"), f"sofa.q6.payments entry {n}")
            return [name, st, csz, item.get("dates") or "",
                    _money(item.get("total_paid")),
                    _money(item.get("still_owed")),
                    _choice_any(item.get("purpose"), _PURPOSE),
                    item.get("purpose_other_text") or ""]
        if isinstance(out.get("sofa.q6.payments"), list):
            out["sofa.q6.payments"] = _translate_list(
                out["sofa.q6.payments"], _q6)

        # q7 / q8: [name, street, csz, dates, total_paid, still_owed, reason]
        def _q78(item, n):
            st, csz = _addr_parts(item.get("insider_address"))
            return [item.get("insider_name") or "", st, csz,
                    item.get("dates") or "",
                    _money(item.get("total_paid")),
                    _money(item.get("still_owed")),
                    item.get("reason") or ""]
        for _qk in ("sofa.q7.items", "sofa.q8.items"):
            if isinstance(out.get(_qk), list):
                out[_qk] = _translate_list(out[_qk], _q78)

        # q9 / q26: [case_title, case_number, nature, court_name, street,
        #            csz, status]
        def _q9(item, n):
            st, csz = _addr_parts(item.get("court_address"))
            return [item.get("case_title") or "",
                    item.get("case_number") or "",
                    item.get("nature") or "",
                    item.get("court_name") or "",
                    st, csz,
                    _choice_one(item.get("status"), _STATUS)]
        for _qk in ("sofa.q9.items", "sofa.q26.items"):
            if isinstance(out.get(_qk), list):
                out[_qk] = _translate_list(out[_qk], _q9)

        # q10: [name, street, csz, property, date, value, what_list]
        def _q10(item, n):
            name, st, csz = _party_addr(
                item.get("party_id"), f"sofa.q10.items entry {n}")
            return [name, st, csz, item.get("property") or "",
                    item.get("date") or "",
                    _money(item.get("value")),
                    _choice_any(item.get("what_happened"), _WHAT)]
        if isinstance(out.get("sofa.q10.items"), list):
            out["sofa.q10.items"] = _translate_list(
                out["sofa.q10.items"], _q10)

        # q11: [name, street, csz, last4, action, date, amount]
        def _q11(item, n):
            name, st, csz = _party_addr(
                item.get("party_id"), f"sofa.q11.items entry {n}")
            return [name, st, csz, item.get("last4") or "",
                    item.get("action") or "",
                    item.get("date") or "",
                    _money(item.get("amount"))]
        if isinstance(out.get("sofa.q11.items"), list):
            out["sofa.q11.items"] = _translate_list(
                out["sofa.q11.items"], _q11)

        # Gate-only lists. Check the original rows, before they become arrays.
        # Drop only when empty, or when every row already has the field.
        # If the list has data and a row does not, refuse so a real answer
        # is not printed blank.
        def _drop_gate_list(list_key, row_key, field):
            separate = out.get(list_key)
            if separate is None:
                return
            if not isinstance(separate, list) or len(separate) == 0:
                out.pop(list_key, None)
                return
            rows = out.get(row_key)
            if not isinstance(rows, list) or len(rows) == 0:
                raise ValueError(
                    f"{list_key} has items but {row_key} has no rows. "
                    "Refusing to drop the list."
                )
            for row in rows:
                _val = row.get(field) if isinstance(row, dict) else None
                def _blank_field(v):
                    if v is None or v == "":
                        return True
                    if isinstance(v, str) and not v.strip():
                        return True
                    if isinstance(v, dict) and len(v) == 0:
                        return True
                    if isinstance(v, list):
                        def _real(x):
                            if isinstance(x, str):
                                return bool(x.strip())
                            if isinstance(x, dict):
                                return len(x) > 0
                            return False
                        return not any(_real(x) for x in v)
                    return False
                _blank = (not isinstance(row, dict) or field not in row
                          or _blank_field(_val))
                if _blank:
                    raise ValueError(
                        f"{list_key} has items but a {row_key} row has no {field}. "
                        "Refusing to drop the list."
                    )
            out.pop(list_key, None)
        _drop_gate_list("sofa.q13.recipients.gifts", "sofa.q13.recipients", "gifts")
        _drop_gate_list("sofa.q14.charities.contributions", "sofa.q14.charities", "contributions")

        # q13: [name, street, csz, relationship, gifts, date, value]
        def _text_list(value, what):
            """Join non-blank strings. A rules-shaped entry is a dict with
            description. Blank, None, the word None, and nested lists refuse
            so a gift line cannot print blank or the word None."""
            if isinstance(value, str):
                text = value.strip()
                if not text or text.lower() == "none":
                    raise ValueError(f"{what} is blank. Refusing to print.")
                return text
            if not isinstance(value, list):
                raise ValueError(f"{what} is not text. Refusing to print.")
            parts = []
            for entry in value:
                if isinstance(entry, str) and entry.strip() and entry.strip().lower() != "none":
                    parts.append(entry.strip())
                elif isinstance(entry, str) and entry.strip().lower() == "none":
                    raise ValueError(f"{what} is the word None. Refusing to print.")
                elif isinstance(entry, dict):
                    desc = entry.get("description")
                    if isinstance(desc, str) and desc.strip().lower() == "none":
                        raise ValueError(f"{what} is the word None. Refusing to print.")
                    if isinstance(desc, str) and desc.strip():
                        parts.append(desc.strip())
                    else:
                        raise ValueError(
                            f"{what} has an entry with no description. Refusing to print.")
                elif entry is None or entry == "" or (isinstance(entry, str) and not entry.strip()):
                    continue  # blank entry, dropped before joining
                else:
                    raise ValueError(f"{what} has an entry that is not text. Refusing to print.")
            if not parts:
                raise ValueError(f"{what} is blank. Refusing to print.")
            return "; ".join(parts)

        def _own_or_fallback(item, primary, fallback):
            # A present field wins, even when blank. The blank check then
            # refuses it. Fall back only when the field is absent.
            if primary in item:
                return item[primary]
            return item.get(fallback)

        def _gift_value(v, what):
            """A gift value is a real non-negative number. True, False,
            a negative amount, not-a-number, and infinity refuse.
            Do not invent."""
            if type(v) is bool:
                raise ValueError(f"{what} value is true or false. Refusing to print.")
            num = _money(v)
            if type(num) is bool or not isinstance(num, (int, float)):
                raise ValueError(f"{what} has an entry with no value. Refusing to print.")
            if num != num or num == float("inf") or num == float("-inf") or num >= 10 ** 13:
                raise ValueError(f"{what} value is not a number. Refusing to print.")
            if num < 0:
                raise ValueError(f"{what} value is negative. Refusing to print.")
            return num

        def _real_date(d, what):
            if not isinstance(d, str) or not d.strip() or d.strip().lower() == "none":
                raise ValueError(f"{what} has an entry with no date. Refusing to print.")
            return d.strip()

        def _gift_parts(item, primary, fallback, what):
            """Description, date, value. A list of dicts (the rules shape)
            carries its own date and value. Row-level fields are used only
            for a plain-text gift."""
            raw = _own_or_fallback(item, primary, fallback)
            if isinstance(raw, list) and raw and all(isinstance(x, dict) for x in raw):
                text = _text_list(raw, what)
                dates = []
                total = 0.0
                for entry in raw:
                    dates.append(_real_date(entry.get("date"), what))
                    total += _gift_value(entry.get("value"), what)
                return text, "; ".join(dates), total
            text = _text_list(raw or "", what)
            return text, _real_date(item.get("date"), what), _gift_value(item.get("value"), what)

        def _not_none(text, what):
            if not isinstance(text, str) or not text.strip() or text.strip().lower() == "none":
                raise ValueError(f"{what} is blank or the word None. Refusing to print.")
            return text.strip()

        def _q13(item, n):
            st, csz = _addr_parts(item.get("address"))
            gifts, date, value = _gift_parts(
                item, "gifts", "description",
                f"sofa.q13.recipients entry {n} gifts")
            return [_not_none(item.get("name"), f"sofa.q13.recipients entry {n} name"),
                    st, csz,
                    _not_none(item.get("relationship"), f"sofa.q13.recipients entry {n} relationship"),
                    gifts, date, value]
        if isinstance(out.get("sofa.q13.recipients"), list):
            out["sofa.q13.recipients"] = _translate_list(
                out["sofa.q13.recipients"], _q13)

        # q14: [name, street, csz, describe, date, value]
        # contributions first. A present field wins even when blank.
        def _q14(item, n):
            st, csz = _addr_parts(item.get("address"))
            desc, date, value = _gift_parts(
                item, "contributions", "description",
                f"sofa.q14.charities entry {n} contributions")
            return [_not_none(item.get("name"), f"sofa.q14.charities entry {n} name"),
                    st, csz, desc, date, value]
        if isinstance(out.get("sofa.q14.charities"), list):
            out["sofa.q14.charities"] = _translate_list(
                out["sofa.q14.charities"], _q14)

        # q15: [description, insurance, date, value]
        def _q15(item, n):
            return [item.get("description") or "",
                    item.get("insurance") or "",
                    item.get("date") or "",
                    _money(item.get("value"))]
        if isinstance(out.get("sofa.q15.items"), list):
            out["sofa.q15.items"] = _translate_list(
                out["sofa.q15.items"], _q15)

        # q16: [payee_name, street, csz, email, payer, description, date, amount]
        def _q16(item, n):
            st, csz = _addr_parts(item.get("payee_address"))
            return [item.get("payee_name") or "", st, csz,
                    item.get("payee_email_or_website") or "",
                    item.get("payer_if_not_you") or "",
                    item.get("description") or "",
                    item.get("date") or "",
                    _money(item.get("amount"))]
        if isinstance(out.get("sofa.q16.items"), list):
            out["sofa.q16.items"] = _translate_list(
                out["sofa.q16.items"], _q16)

        # q17: [payee_name, street, csz, description, date, amount]
        def _q17(item, n):
            st, csz = _addr_parts(item.get("payee_address"))
            return [item.get("payee_name") or "", st, csz,
                    item.get("description") or "",
                    item.get("date") or "", _money(item.get("amount"))]
        if isinstance(out.get("sofa.q17.items"), list):
            out["sofa.q17.items"] = _translate_list(
                out["sofa.q17.items"], _q17)

        # q18: [name, street, csz, relationship, description, exchange, date]
        def _q18(item, n):
            st, csz = _addr_parts(item.get("recipient_address"))
            return [item.get("recipient_name") or "", st, csz,
                    item.get("relationship") or "",
                    item.get("description_value") or "",
                    item.get("received_in_exchange") or "",
                    item.get("date") or ""]
        if isinstance(out.get("sofa.q18.items"), list):
            out["sofa.q18.items"] = _translate_list(
                out["sofa.q18.items"], _q18)

        # q19: [trust_name, description, date]
        def _q19(item, n):
            return [item.get("trust_name") or "",
                    item.get("description_value") or "",
                    item.get("date") or ""]
        if isinstance(out.get("sofa.q19.items"), list):
            out["sofa.q19.items"] = _translate_list(
                out["sofa.q19.items"], _q19)

        # q20: [name, street, csz, last4, type, other, date, balance]
        def _q20(item, n):
            st, csz = _addr_parts(item.get("institution_address"))
            return [item.get("institution_name") or "", st, csz,
                    item.get("last4") or "",
                    _choice_one(item.get("account_type"), _ACCT),
                    item.get("account_type_other_text") or "",
                    item.get("date") or "",
                    _money(item.get("last_balance"))]
        if isinstance(out.get("sofa.q20.items"), list):
            out["sofa.q20.items"] = _translate_list(
                out["sofa.q20.items"], _q20)

        # q21 / q22: [name, street, csz, other_name, other_street,
        #             other_csz, contents, still_have]
        def _q21(item, n):
            st, csz = _addr_parts(item.get("facility_address"))
            other = item.get("others_with_access") or ""
            oname, ost, ocsz = "", "", ""
            if isinstance(other, dict) and "status" in other:
                other = (other.get("value") or ""
                         if other.get("status") == "entered" else "")
            if isinstance(other, dict):
                oname = other.get("name") or ""
                ost, ocsz = _addr_parts(other.get("address") or other)
            elif isinstance(other, str):
                oname = other
            return [item.get("facility_name") or "", st, csz,
                    oname, ost, ocsz, item.get("contents") or "",
                    _choice_one(item.get("still_have"),
                                {"yes": "Yes", "no": "No"})]
        for _qk in ("sofa.q21.items", "sofa.q22.items"):
            if isinstance(out.get(_qk), list):
                out[_qk] = _translate_list(out[_qk], _q21)

        # q23: [owner_name, owner_street, owner_csz, loc_street, loc_csz,
        #       desc, value]
        def _q23(item, n):
            ost, ocsz = _addr_parts(item.get("owner_address"))
            lst, lcsz = _addr_parts(item.get("location"))
            return [item.get("owner_name") or "", ost, ocsz, lst, lcsz,
                    item.get("description") or "",
                    _money(item.get("value"))]
        if isinstance(out.get("sofa.q23.items"), list):
            out["sofa.q23.items"] = _translate_list(
                out["sofa.q23.items"], _q23)

        # q24 / q25: [site_name, site_street, site_csz, gov_unit,
        #             gov_street, gov_csz, law, date]
        def _q24(item, n):
            sst, scsz = _addr_parts(item.get("site_address"))
            gst, gcsz = _addr_parts(item.get("gov_unit_address"))
            return [item.get("site_name") or "", sst, scsz,
                    item.get("gov_unit") or "",
                    gst, gcsz, item.get("law") or "",
                    item.get("date") or ""]
        for _qk in ("sofa.q24.items", "sofa.q25.items"):
            if isinstance(out.get(_qk), list):
                out[_qk] = _translate_list(out[_qk], _q24)

        # q28: [name, street, csz, date]
        def _q28(item, n):
            st, csz = _addr_parts(item.get("recipient_address"))
            return [item.get("recipient_name") or "", st, csz,
                    item.get("date_issued") or ""]
        if isinstance(out.get("sofa.q28.items"), list):
            out["sofa.q28.items"] = _translate_list(
                out["sofa.q28.items"], _q28)

        # parties was used only to resolve party_id. The drawer refuses it.
        out.pop("parties", None)

        # HTML SAMPLE emits empty lists even when the control is No.
        # The drawer refuses any list (even empty) when the control is No.
        # Drop empty lists when the answer is No so the HTML shape stamps.
        # Non-empty lists on No stay so the drawer still refuses them.
        _NO_DROP = [
            ("sofa.prior_addresses.answer", "sofa.prior_addresses.items"),
            ("sofa.q6.paid_600_or_more", "sofa.q6.payments"),
            ("sofa.q7.answer", "sofa.q7.items"),
            ("sofa.q8.answer", "sofa.q8.items"),
            ("sofa.q9.answer", "sofa.q9.items"),
            ("sofa.q10.answer", "sofa.q10.items"),
            ("sofa.q11.answer", "sofa.q11.items"),
            ("sofa.q13.answer", "sofa.q13.recipients"),
            ("sofa.q14.answer", "sofa.q14.charities"),
            ("sofa.q15.answer", "sofa.q15.items"),
            ("sofa.q16.answer", "sofa.q16.items"),
            ("sofa.q17.answer", "sofa.q17.items"),
            ("sofa.q18.answer", "sofa.q18.items"),
            ("sofa.q19.answer", "sofa.q19.items"),
            ("sofa.q20.answer", "sofa.q20.items"),
            ("sofa.q21.answer", "sofa.q21.items"),
            ("sofa.q22.answer", "sofa.q22.items"),
            ("sofa.q23.answer", "sofa.q23.items"),
            ("sofa.q24.answer", "sofa.q24.items"),
            ("sofa.q25.answer", "sofa.q25.items"),
            ("sofa.q26.answer", "sofa.q26.items"),
            ("sofa.q27.answer", "sofa.q27.items"),
            ("sofa.q28.answer", "sofa.q28.items"),
        ]
        for _ctrl, _listk in _NO_DROP:
            if out.get(_ctrl) == "no" and isinstance(out.get(_listk), list) and len(out[_listk]) == 0:
                out.pop(_listk, None)

        # Drop only keys that belong to another form. An unrecognized key
        # is left so the drawer refuses it. Do not invent.
        _OTHER = ("ab.", "c.", "d.", "ef.", "g.", "h.", "i.", "j.", "sum.",
                  "sched_", "cmi.", "means_test.", "judgments.", "header.",
                  "parties", "counseling.", "fee.", "venue.", "prior_cases.",
                  "related_cases.", "residence.", "sole_prop.", "hazard.",
                  "representation.", "attorney.", "pro_se.")
        # Known other-form exact keys. A typo of a 107 key
        # (debtor.nme.first, household.marital_stauts) is left for the drawer.
        _OTHER_EXACT = {
            "debtor.home_address", "debtor.mailing_address",
            "debtor.mailing_address_different", "debtor.contact_phone",
            "debtor.cell_phone", "debtor.email", "debtor.ssn_or_itin_kind",
            "debtor.ssn_or_itin_last4", "debtor.other_names.answer",
            "debtor.other_names.items", "debtor.business_names.answer",
            "debtor.business_names.items", "debtor.eins.answer",
            "debtor.eins.items", "household.include_spouse_income",
            "household.spouse_arrangement", "meta.chapter", "meta.division",
            "meta.district", "meta.filing_mode", "meta.planned_filing_date",
        }
        for _k in list(out):
            if _k.startswith(_OTHER) or _k == "parties" or _k in _OTHER_EXACT:
                out.pop(_k)

    elif form == "101":
        # Drop keys the drawer does not list. Form 101 leaves signature/date blank.
        # Do not invent keys or amounts. Missing stays missing.
        # header.chapter (math constant) -> meta.chapter if the source supplies it
        # and meta.chapter is not already set. Accept str or int. Do not invent.
        if "meta.chapter" not in out and "header.chapter" in answers:
            _hc = answers.get("header.chapter")
            if isinstance(_hc, str) and _hc.strip():
                out["meta.chapter"] = _hc.strip()
            elif type(_hc) is int:
                out["meta.chapter"] = str(_hc)
        _DROP = {
            "counseling.certificate_date",
            "venue.other_reason_text",
            "judgments.debt_character_16c_text",
            "header.district",
            "header.chapter",
            "header.debtor_name",
            "header.debtor2_blank",
            "parties",
        }
        # Drop only known other-form meta keys. A typo such as
        # meta.case_numbr is left so the drawer refuses it.
        _OTHER_META = {"meta.division", "meta.district", "meta.filing_mode",
                       "meta.planned_filing_date"}
        for _k in list(out):
            if _k in _DROP:
                out.pop(_k)
            elif _k in _OTHER_META:
                out.pop(_k)
            elif _k.startswith("header."):
                out.pop(_k)
        # Questionnaire address uses line1/street1 and may carry line2/street2 (Apt/Unit)
        # and county. Also accept street_or_po_box so hand-crafted / synthetic data
        # that uses the 107 key is not lost. The drawer expects {street, city, state, zip}.
        # Append line2/street2 to street so the unit is not lost (same as 107).
        for _ak in ("debtor.home_address", "debtor.mailing_address", "attorney.address", "hazard.location"):
            _addr = out.get(_ak)
            if isinstance(_addr, dict):
                _addr = dict(_addr)  # never mutate the caller's object
                _street = (_addr.get("street") or _addr.get("line1")
                           or _addr.get("street1") or _addr.get("street_or_po_box")
                           or "")
                _line2 = _addr.get("line2") or _addr.get("street2") or ""
                if _line2:
                    _street = f"{_street} {_line2}".strip() if _street else _line2
                # Keep the four required parts. Pass optional county and po_box
                # when the answer carries them so Form 101 line 5 blanks print.
                # Absent stays absent. Do not invent.
                _kept = {
                    "street": _street,
                    "city": _addr.get("city") or "",
                    "state": _addr.get("state") or "",
                    "zip": _addr.get("zip") or "",
                }
                _county = _addr.get("county")
                if _county is not None and str(_county).strip():
                    _kept["county"] = str(_county).strip()
                _pobox = _addr.get("po_box") or _addr.get("pobox")
                if _pobox is not None and str(_pobox).strip():
                    _kept["po_box"] = str(_pobox).strip()
                out[_ak] = _kept
        # Questionnaire venue.basis uses lived_here_longest_last_180_days / other_reason.
        # Map the 180-days case. Leave other_reason unmapped (same as 16c): the drawer
        # refuses venue_d1_other because the closed spec has no key for the explanation.
        _vb = out.get("venue.basis")
        if _vb == "lived_here_longest_last_180_days":
            out["venue.basis"] = "venue_d1_180_days"
        # fee.method: questionnaire options -> drawer box ids.
        _fm = out.get("fee.method")
        _FMAP = {
            "pay_entire_fee_at_filing": "fee_full",
            "installments_form_103A": "fee_installments",
            "waiver_form_103B": "fee_waiver",
        }
        if _fm in _FMAP:
            out["fee.method"] = _FMAP[_fm]
        # counseling.status: questionnaire options -> drawer box ids.
        _cs = out.get("counseling.status")
        _CMAP = {
            "received_have_certificate": "counseling_d1_cert",
            "received_no_certificate_yet": "counseling_d1_no_cert",
            "requested_exigent_30_day_waiver": "counseling_d1_waiver",
        }
        if _cs in _CMAP:
            out["counseling.status"] = _CMAP[_cs]
        # Map judgment objects to the box-id strings the drawer expects.
        # 16c_neither_state_type is left as-is; the drawer refuses it (no key for the text).
        _JMAP = {
            "16a_primarily_consumer": "debts_16a_yes",
            "16b_primarily_business": "debts_16b_yes",
            "yes": "funds_yes",
            "no": "funds_no",
        }
        for _jkey in ("judgments.debt_character", "judgments.funds_available",
                      "judgments.creditors_bucket", "judgments.assets_bucket",
                      "judgments.liabilities_bucket"):
            _val = out.get(_jkey)
            if isinstance(_val, dict) and "selected" in _val:
                out[_jkey] = _JMAP.get(_val["selected"], _val["selected"])
        # Known other-form judgment keys. A typo of a 101
        # judgment key (judgments.debt_charcter) is left for the drawer.
        _OTHER_JUDGMENTS = {
            "judgments.exemption_system", "judgments.exemption_list_complete",
            "judgments.exemption_claims",
            "judgments.possible_duplicates",
        }
        for _k in list(out):
            if _k in _OTHER_JUDGMENTS:
                out.pop(_k)
        # Drop only keys that belong to another form. An unrecognized key
        # (a typo such as debtor.home_adress) is left so the drawer refuses it.
        # Do not invent.
        _OTHER = ("ab.", "c.", "d.", "ef.", "g.", "h.", "i.", "j.", "sum.",
                  "sched_", "cmi.", "means_test.", "sofa.", "cp.",
                  "household.", "parties")
        for _k in list(out):
            if _k.startswith(_OTHER) or _k == "parties":
                out.pop(_k)

    elif form == "106I":
        # Questionnaire stores up / down / same. Official line 13 is Yes or No.
        # Up and Down both print as Yes. Stay the same prints as No.
        # Direction is kept in the explanation. Do not invent an explanation.
        _dir = out.get("i.line_13")
        if _dir in ("up", "down"):
            out["i.line_13"] = "yes"
            _ex = out.get("i.line_13_explain")
            _tag = "Income will go up." if _dir == "up" else "Income will go down."
            # Do not invent an explanation. A blank or spaces-only explain stays
            # missing so the drawer refuses. Prepend the direction only when
            # the person wrote a real explanation.
            if isinstance(_ex, str) and _ex.strip():
                if not _ex.strip().startswith(_tag):
                    out["i.line_13_explain"] = _tag + " " + _ex.strip()
            else:
                out.pop("i.line_13_explain", None)
        elif _dir == "same":
            out["i.line_13"] = "no"
            out.pop("i.line_13_explain", None)
        # Adapter has already renamed sched_i.* -> i.*. Flatten money on line keys
        # with the shared 15-digit helper. Drop original questionnaire keys.
        # Do not invent amounts. Stamp tests: HTML shape and fixture shape both rc=0.
        # Employer address: the questionnaire stores an object (street1/line1,
        # optional street2/line2, city, state, zip). The drawer expects a string
        # and splits on a newline (else the first comma). Format the object into
        # the two lines the drawer already draws. A string is left alone. An
        # empty or unusable object is dropped so the drawer refuses if employed.
        # Do not invent a street or a city.
        _addr = out.get("i.employer_address")
        if isinstance(_addr, dict):
            _street = (
                _addr.get("street1")
                or _addr.get("line1")
                or _addr.get("street")
                or ""
            )
            _street = str(_street).strip()
            _street2 = str(_addr.get("street2") or _addr.get("line2") or "").strip()
            if _street2:
                _street = f"{_street}, {_street2}" if _street else _street2
            _csz = " ".join(
                p for p in (
                    str(_addr.get("city") or "").strip(),
                    str(_addr.get("state") or "").strip(),
                    str(_addr.get("zip") or "").strip(),
                ) if p
            )
            if _street and _csz:
                out["i.employer_address"] = f"{_street}\n{_csz}"
            elif _street or _csz:
                out["i.employer_address"] = _street or _csz
            else:
                out.pop("i.employer_address")
        for _k in list(out):
            if _k.startswith("i.line_") and not _k.endswith("_specify") and not _k.endswith("_explain"):
                _v = out[_k]
                if _v in ("yes", "no"):
                    continue  # yes/no line, not money
                _num = _money_to_number(_v)
                if _num is not None:
                    out[_k] = _num
                else:
                    out.pop(_k)  # missing stays missing (bad dict, bare non-number, or over 15 digits)
            elif _k.startswith("sched_i."):
                out.pop(_k)

    elif form == "106J":
        # Adapter has already renamed. Flatten money on line keys with the
        # shared 15-digit helper. Drop originals. Yes/no line keys and
        # _explain text are left alone. j.dependents is kept.
        # i.line_12 is used by the drawer for line 23a. Flatten it with the
        # same helper so the drawer sees a number or absence, never a cents
        # dict. Missing or over-15-digit stays missing. Do not invent.
        for _k in list(out):
            if _k.startswith("j.line_") and not _k.endswith("_specify") and not _k.endswith("_explain"):
                _v = out[_k]
                if _v in ("yes", "no"):
                    continue  # yes/no line, not money
                _num = _money_to_number(_v)
                if _num is not None:
                    out[_k] = _num
                else:
                    out.pop(_k)
            elif _k.startswith("j.") and not _k.startswith("j.line_") and _k != "j.dependents":
                out.pop(_k)

        if "i.line_12" in out:
            _num = _money_to_number(out["i.line_12"])
            if _num is None:
                out.pop("i.line_12")
            else:
                out["i.line_12"] = _num

    elif form == "122A1":
        # Drawer accepts only the exact keys listed in draw_form_122A1 docstring.
        # Drop everything else. No prefix matching.
        # 6-month arrays from the questionnaire are reduced to the monthly average
        # (sum of whole-number cents / 6 / 100) so the drawer sees a single number.
        # Spouse keys are kept only when include_spouse_income is affirmative
        # (same rule as structured_walk._is_spouse_include). Otherwise dropped.
        # Do not invent other_sources = []. Missing or non-list stays so the drawer refuses.
        # 122a1supp_not_in_hand is now conditional in the walk; primarily-consumer stamps.
        from structured_walk import _is_spouse_include
        _MONEY_KEYS = (
            "wages", "alimony_maintenance", "household_contributions",
            "business_gross", "business_expenses", "rental_gross", "rental_expenses",
            "interest_dividends_royalties", "unemployment", "pension_retirement_non_ssa",
        )
        _ALLOWED = {
            "meta.case_number", "meta.amended_filing",
            "debtor.name.first", "debtor.name.middle", "debtor.name.last", "debtor.name.suffix",
            "household.marital_status", "household.include_spouse_income",
            "means_test.household_size", "means_test.median_income",
            "means_test.median_source", "means_test.line14",
        }
        for _k in _MONEY_KEYS:
            _ALLOWED.add(f"cmi.debtor.{_k}")
        _ALLOWED.add("cmi.debtor.other_sources")
        # Translate questionnaire marital facts to the three values the
        # 122A-1 drawer expects. The questionnaire stores married / not_married.
        # The drawer expects not_married / married_joint / married_not_filing.
        # This app is single-debtor only (no second debtor on the petition),
        # so married_joint is never produced. include_spouse_income is set
        # only when the status is settled. Missing or blank status drops
        # the flag (and the status itself). An unrecognized status raises.
        # A stored flag that disagrees with a settled status raises.
        # Already-translated drawer values pass through so a second run
        # does not raise, but an unrecognized flag on those values raises.
        _ms = out.get("household.marital_status")
        if isinstance(_ms, str):
            _ms = _ms.strip()
            if _ms:
                out["household.marital_status"] = _ms
        def _is_definite_false(v):
            return v in (False, "false", "False", "no", "No", "NO")
        # Already-translated drawer values pass through (adapter may run twice).
        # married_joint is never produced by this single-debtor app, so a
        # stored married_joint raises. An unrecognized flag on a
        # married_not_filing value raises.
        if _ms == "married_joint":
            raise ValueError(
                "household.marital_status married_joint is not produced "
                "by this single-debtor app. Refusing."
            )
        if _ms == "married_not_filing":
            _stored = out.get("household.include_spouse_income")
            if _stored is not None and not _is_spouse_include(_stored) and not _is_definite_false(_stored):
                raise ValueError(
                    f"household.include_spouse_income {_stored!r} is not "
                    "a recognized true or false value. Refusing."
                )
        elif _ms in ("", None):
            # Missing or blank: drop the status and any stored flag so
            # nothing about the spouse is supplied unless the status is settled.
            out.pop("household.marital_status", None)
            out.pop("household.include_spouse_income", None)
        elif _ms == "not_married":
            _stored = out.get("household.include_spouse_income")
            if _stored is not None and not _is_definite_false(_stored):
                if _is_spouse_include(_stored):
                    raise ValueError(
                        "household.marital_status is not_married but "
                        "household.include_spouse_income is true. "
                        "Column A only cannot include a spouse. Refusing."
                    )
                raise ValueError(
                    f"household.include_spouse_income {_stored!r} is not "
                    "a recognized true or false value. Refusing."
                )
            out["household.marital_status"] = "not_married"
            out["household.include_spouse_income"] = False
        elif _ms == "married":
            _arr = out.get("household.spouse_arrangement")
            if isinstance(_arr, str):
                _arr = _arr.strip()
            _stored = out.get("household.include_spouse_income")
            if _arr == "same_household_not_legally_separated":
                if _stored is not None and not _is_spouse_include(_stored):
                    if _is_definite_false(_stored):
                        raise ValueError(
                            "household.spouse_arrangement is same household "
                            "but household.include_spouse_income is false. "
                            "Same household must include spouse income. Refusing."
                        )
                    raise ValueError(
                        f"household.include_spouse_income {_stored!r} is not "
                        "a recognized true or false value. Refusing."
                    )
                out["household.marital_status"] = "married_not_filing"
                out["household.include_spouse_income"] = True
            elif _arr == "living_separately_or_legally_separated":
                if _stored is not None and not _is_definite_false(_stored):
                    if _is_spouse_include(_stored):
                        raise ValueError(
                            "household.spouse_arrangement is living apart "
                            "but household.include_spouse_income is true. "
                            "Living apart does not include spouse income. Refusing."
                        )
                    raise ValueError(
                        f"household.include_spouse_income {_stored!r} is not "
                        "a recognized true or false value. Refusing."
                    )
                out["household.marital_status"] = "married_not_filing"
                out["household.include_spouse_income"] = False
            else:
                # Arrangement missing or unrecognized. Raise if a flag
                # is stored; otherwise drop it so nothing about the
                # spouse is supplied.
                _stored = out.get("household.include_spouse_income")
                if _stored is not None:
                    raise ValueError(
                        "household.marital_status is married but "
                        "household.spouse_arrangement is missing or "
                        "unrecognized, and a spouse-income flag is stored. "
                        "Refusing."
                    )
                out.pop("household.include_spouse_income", None)
        else:
            raise ValueError(
                f"household.marital_status {_ms!r} is not a value "
                "this form recognizes (married or not_married). Refusing."
            )
        _include_spouse = _is_spouse_include(out.get("household.include_spouse_income"))
        if _include_spouse:
            for _k in _MONEY_KEYS:
                _ALLOWED.add(f"cmi.spouse.{_k}")
            _ALLOWED.add("cmi.spouse.other_sources")
        def _flat_money(v):
            # Shared 15-digit helper. Bare number is dollars. Money object
            # reads amount_cents as cents (int or ASCII digit string).
            # Over-15-digit, non-ASCII, non-int, or incomplete stays missing.
            return _money_to_number(v)
        def _avg_6(v):
            """Monthly average in dollars from either shape the sources use.
            Schema/synthetic: list of 6 {amount_cents: int}.
            Questionnaire HTML: object with m1..m6 as int or digit-string (cents).
            Incomplete, non-ASCII, or over-15-digit stays missing. Do not invent.
            """
            def _cents(item):
                if isinstance(item, dict):
                    c = item.get("amount_cents")
                else:
                    c = item
                if type(c) is int and 0 <= c < 10 ** 15:
                    return c
                if isinstance(c, str):
                    s = c.strip()
                    if s.isascii() and s.isdigit() and len(s) <= 15:
                        return int(s)
                return None
            months = None
            if isinstance(v, list) and len(v) == 6:
                months = v
            elif isinstance(v, dict):
                keys = [f"m{i}" for i in range(1, 7)]
                if all(k in v for k in keys):
                    months = [v[k] for k in keys]
            if months is None:
                return None
            total = 0
            for item in months:
                c = _cents(item)
                if c is None:
                    return None
                total += c
            return (total / 6.0) / 100.0
        for _k in list(out):
            if _k not in _ALLOWED:
                out.pop(_k)
                continue
            if _k.startswith("cmi.") and _k.split(".")[-1] in _MONEY_KEYS:
                _num = _avg_6(out[_k])
                if _num is None:
                    _num = _flat_money(out[_k])
                if _num is not None:
                    out[_k] = _num
                else:
                    out.pop(_k)
            # other_sources: leave as-is (list or not). Do not convert non-list to [].
        # Flatten median_income the same way as the income lines (dollars).
        # Drawer accepts either form; this keeps money handling consistent.
        if "means_test.median_income" in out:
            _num = _flat_money(out["means_test.median_income"])
            if _num is not None:
                out["means_test.median_income"] = _num
            # else leave the original so the drawer can refuse it
        # Normalize include flag to a form the drawer accepts (True/False or yes/no).
        # HTML exports "true"/"false"; synthetic fixtures use bool or "yes"/"no".
        if "household.include_spouse_income" in out:
            _flag = out["household.include_spouse_income"]
            if _is_spouse_include(_flag):
                out["household.include_spouse_income"] = True
            elif _flag in (False, "false", "False", "no", "No", "NO"):
                out["household.include_spouse_income"] = False
            # else leave so the drawer refuses an unrecognized value

    elif form == "106D":
        # Translate questionnaire claims to drawer claims.
        # Drawer wants creditor_name/street/city/state/zip, who_owes enum,
        # property_description, claim_status list, lien list, last4 string,
        # amount_of_claim / collateral_value as numbers.
        _WHO = {
            "debtor_1_only": "debtor1",
            "debtor1": "debtor1",
            "debtor_2_only": "debtor2",
            "debtor2": "debtor2",
            "debtor_1_and_debtor_2": "debtor1_and_debtor2",
            "debtor1_and_debtor2": "debtor1_and_debtor2",
            "at_least_one_debtor_and_another": "debtor_and_another",
            "debtor_and_another": "debtor_and_another",
        }
        _LIEN = {
            "agreement_you_made": "agreement",
            "agreement": "agreement",
            "statutory": "statutory",
            "judgment": "judgment",
            "other_including_right_to_offset": "other",
            "other": "other",
        }

        def _last4(v):
            if isinstance(v, dict) and "status" in v:
                if v.get("status") == "none":
                    return ""
                if v.get("status") == "entered":
                    return str(v.get("value") or "")
            return v if isinstance(v, str) else ""

        def _money(v):
            if isinstance(v, dict):
                cents = v.get("amount_cents")
                if type(cents) is int:
                    return cents / 100.0
                if isinstance(cents, str) and cents.isdigit():
                    return int(cents) / 100.0
                return None
            if type(v) is int or type(v) is float:
                return float(v)
            return None

        def _status(item):
            out_s = []
            flags = item.get("flags") if isinstance(item.get("flags"), dict) else {}
            for name in ("contingent", "unliquidated", "disputed"):
                v = flags.get(name)
                if v is None:
                    v = item.get(f"flags.{name}")
                if v in ("yes", True):
                    out_s.append(name)
            return out_s

        def _translate_claim(item):
            if not isinstance(item, dict):
                return item
            row = {}
            pid = item.get("party_id")
            if isinstance(pid, dict):
                row["creditor_name"] = pid.get("name") or ""
                row["street"] = pid.get("street") or ""
                row["city"] = pid.get("city") or ""
                row["state"] = pid.get("state") or ""
                row["zip"] = pid.get("zip") or ""
            elif isinstance(pid, str) and pid:
                pobj = _resolve_party(pid, parties, "d.claims")
                row["creditor_name"] = pobj["name"]
                row["street"] = pobj["street"]
                row["city"] = pobj["city"]
                row["state"] = pobj["state"]
                row["zip"] = pobj["zip"]
            who = _WHO.get(item.get("who_owes"))
            if who:
                row["who_owes"] = who
            cd = item.get("community_debt")
            if cd in ("yes", True):
                row["community_debt"] = True
            elif cd in ("no", False):
                row["community_debt"] = False
            if "date_incurred" in item:
                row["date_incurred"] = item["date_incurred"]
            desc = item.get("collateral_description") or item.get("property_description")
            if desc:
                row["property_description"] = desc
            st = _status(item)
            if st:
                row["claim_status"] = st
            liens = item.get("lien_nature") or item.get("lien") or []
            if isinstance(liens, list):
                mapped = [_LIEN.get(x, x) for x in liens if x]
                if mapped:
                    row["lien"] = mapped
            other = item.get("lien_nature_other_text") or item.get("lien_other")
            if other:
                row["lien_other"] = other
            l4 = _last4(item.get("last4"))
            if l4:
                row["last4"] = l4
            amt = _money(item.get("claim_amount") if "claim_amount" in item else item.get("amount_of_claim"))
            if amt is not None:
                row["amount_of_claim"] = amt
            col = _money(item.get("collateral_value"))
            if col is not None:
                row["collateral_value"] = col
            return row

        # Build claim id -> Part 1 line (2.1, 2.2, ...) from the original claims
        # before translation drops the id. Only dict entries count as lines.
        # Duplicate ids raise. Non-dict entries raise (they would shift lines
        # and the drawer would refuse them anyway).
        _claim_line = {}
        _valid_lines = set()
        _raw_claims = out.get("d.claims") if isinstance(out.get("d.claims"), list) else []
        _line_n = 0
        for _c in _raw_claims:
            if not isinstance(_c, dict):
                raise ValueError(
                    "d.claims has a non-object entry; refusing to assign Part 1 lines"
                )
            _line_n += 1
            _line = f"2.{_line_n}"
            _valid_lines.add(_line)
            _cid = _c.get("id")
            if _cid is not None and _cid != "":
                if not isinstance(_cid, str):
                    raise ValueError(
                        f"d.claims id must be text, got {type(_cid).__name__}"
                    )
                if _cid in _claim_line:
                    raise ValueError(
                        f"d.claims has duplicate id {_cid!r}"
                    )
                _claim_line[_cid] = _line
            # A claim with no id still gets a line number so Part 1
            # numbering stays in list order. Nothing can point to it by
            # for_claim_id. Raising here would reject shapes that do not
            # use claim ids (notices can still use an explicit part1_line).

        claims = out.get("d.claims")
        if isinstance(claims, list):
            out["d.claims"] = [_translate_claim(it) for it in claims]

        def _translate_notice(item, idx):
            if not isinstance(item, dict):
                return item
            row = {}
            pid = item.get("party_id")
            if isinstance(pid, dict):
                pobj = pid
            elif isinstance(pid, str) and pid:
                pobj = _resolve_party(pid, parties, "d.notice_parties")
            else:
                pobj = {}
            row["name"] = pobj.get("name") or ""
            row["street"] = pobj.get("street") or ""
            row["city"] = pobj.get("city") or ""
            row["state"] = pobj.get("state") or ""
            row["zip"] = pobj.get("zip") or ""
            # Resolve part1_line. Prefer for_claim_id lookup when present.
            # An explicit part1_line must name a real claim line, and must
            # agree with for_claim_id when both are present. Raise otherwise.
            explicit = item.get("part1_line") or ""
            cid = item.get("for_claim_id")
            looked = None
            if cid is not None and cid != "":
                if not isinstance(cid, str):
                    raise ValueError(
                        f"d.notice_parties item {idx}: for_claim_id must be text, "
                        f"got {type(cid).__name__}"
                    )
                if cid not in _claim_line:
                    raise ValueError(
                        f"d.notice_parties item {idx}: for_claim_id {cid!r} "
                        f"does not match any claim id"
                    )
                looked = _claim_line[cid]
            if explicit:
                if not (isinstance(explicit, str) and explicit in _valid_lines):
                    raise ValueError(
                        f"d.notice_parties item {idx}: part1_line {explicit!r} "
                        f"does not name a real claim line"
                    )
                if looked is not None and explicit != looked:
                    raise ValueError(
                        f"d.notice_parties item {idx}: part1_line {explicit!r} "
                        f"disagrees with for_claim_id {cid!r} ({looked})"
                    )
                row["part1_line"] = explicit
            elif looked is not None:
                row["part1_line"] = looked
            else:
                raise ValueError(
                    f"d.notice_parties item {idx}: no for_claim_id or part1_line"
                )
            l4 = _last4(item.get("last4"))
            if l4:
                row["last4"] = l4
            return row

        notices = out.get("d.notice_parties")
        if isinstance(notices, list):
            out["d.notice_parties"] = [_translate_notice(it, i) for i, it in enumerate(notices, 1)]

        # Drop keys the drawer does not list.
        _KEEP = {
            "meta.case_number", "meta.amended_filing",
            "d.answer", "d.claims", "d.notice_parties",
            "debtor1.first_name", "debtor1.middle_name", "debtor1.last_name", "debtor1.suffix",
        }
        for _k in list(out):
            if _k not in _KEEP:
                out.pop(_k)

    elif form == "108":
        # Questionnaire intention enums -> drawer enums.
        # surrender stays; retain_and_redeem -> redeem; retain_and_reaffirm -> reaffirm;
        # retain_other_explain -> explain. Already-drawer values pass through.
        # Do not invent exempt or intention_explain.
        _INTENT = {
            "surrender": "surrender",
            "retain_and_redeem": "redeem",
            "retain_and_reaffirm": "reaffirm",
            "retain_other_explain": "explain",
            "redeem": "redeem",
            "reaffirm": "reaffirm",
            "explain": "explain",
        }
        claims = out.get("d.claims")
        if isinstance(claims, list):
            new_claims = []
            for it in claims:
                if not isinstance(it, dict):
                    new_claims.append(it)
                    continue
                row = dict(it)
                raw = row.get("intention")
                if isinstance(raw, str):
                    raw = raw.strip()
                if raw is None or raw == "":
                    raise ValueError(
                        "108 claim intention is missing"
                    )
                if raw not in _INTENT:
                    raise ValueError(
                        f"108 claim intention {raw!r} is not a known value"
                    )
                row["intention"] = _INTENT[raw]
                new_claims.append(row)
            out["d.claims"] = new_claims
        # Drop keys the drawer does not list.
        _KEEP = {
            "meta.case_number", "meta.amended_filing",
            "d.answer", "d.claims", "g.answer", "g.contracts",
            "debtor1.first_name", "debtor1.middle_name", "debtor1.last_name", "debtor1.suffix",
        }
        for _k in list(out):
            if _k not in _KEEP:
                out.pop(_k)

    elif form == "106H":
        # Drawer wants cp.spouse_address as {street, city, state, zip}.
        # Questionnaire HTML exports street1 (and optional street2).
        # Map and drop extra keys. Do not invent.
        _addr = out.get("cp.spouse_address")
        if isinstance(_addr, dict):
            street = (_addr.get("line1") or _addr.get("street")
                      or _addr.get("street1") or _addr.get("street_or_po_box") or "")
            line2 = _addr.get("street2") or _addr.get("line2") or ""
            if line2:
                street = f"{street} {line2}".strip() if street else line2
            out["cp.spouse_address"] = {
                "street": street,
                "city": _addr.get("city") or "",
                "state": _addr.get("state") or "",
                "zip": _addr.get("zip") or "",
            }
        # Drop keys the drawer does not list (sofa.q3 is a gate cross-check only).
        _KEEP = {
            "meta.case_number", "meta.amended_filing",
            "h.has_codebtors", "h.codebtors",
            "cp.lived_in_cp_state_8y", "cp.spouse_lived_with_you",
            "cp.state_name", "cp.spouse_name", "cp.spouse_address",
            "debtor1.first_name", "debtor1.middle_name", "debtor1.last_name", "debtor1.suffix",
        }
        for _k in list(out):
            if _k not in _KEEP:
                out.pop(_k)

    elif form == "106Dec":
        # Closed key set. Any other key is refused by the drawer.
        # Drop everything else. No invent. No stamp test until blank is pinned.
        _KEEP = {
            "meta.case_number", "meta.amended_filing",
            "debtor.name.first", "debtor.name.middle", "debtor.name.last", "debtor.name.suffix",
            "preparer.paid_non_attorney", "preparer.non_attorney_name",
        }
        for _k in list(out):
            if _k not in _KEEP:
                # Log so a misspelled key is visible. Do not invent.
                # Do not refuse here. The drop is already the design.
                # A closed stderr must not crash the join.
                try:
                    print(f"106Dec join dropped key not in KEEP: {_k}", file=sys.stderr)
                except Exception:
                    pass
                out.pop(_k)

    return out
