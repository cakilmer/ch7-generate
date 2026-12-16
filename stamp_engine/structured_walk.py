#!/usr/bin/env python3
"""Step 8 — Structured rules walk.

Walks packet_spec_v1/rules_v2.json. Exposes check_form(form, answers)
so the comparison harness can diff against the frozen old gate.

Missing != No. Missing != $0. not-yet-reviewed blocks.
Conditions are structured values only (eq, ne, in, gt0, etc.).
"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RULES_PATH = ROOT / "packet_spec_v1" / "rules_v2.json"
if not RULES_PATH.exists():
    # Flat unzip: rules file sits next to this module.
    RULES_PATH = Path(__file__).resolve().parent / "rules_v2.json"

# Engine form codes -> rules_v2 form keys
FORM_MAP = {
    "101": "101",
    "106AB": "106A/B",
    "106C": "106C",
    "106D": "106D",
    "106EF": "106E/F",
    "106G": "106G",
    "106H": "106H",
    "106I": "106I",
    "106J": "106J",
    "106Sum": "106Sum",
    "106Dec": "106Dec",
    "107": "107",
    "108": "108",
    "122A1": "122A-1",
    "122A2": "122A-2",
    "121": "121",
    "EDVA-cscredit": "EDVA-cscredit",
    "EDVA-matrix": "EDVA-matrix",
}

_NOT_YET = {"not-yet-reviewed", "not_yet_reviewed", "not yet reviewed"}
_RULES = None


def _load_rules():
    global _RULES
    if _RULES is None:
        with open(RULES_PATH) as f:
            _RULES = json.load(f)
    return _RULES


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
    if isinstance(value, dict):
        fields = [value.get(k) for k in ("status", "answer", "selected")]
        yesno = [f.strip().lower() for f in fields if isinstance(f, str) and f.strip().lower() in ("yes", "no")]
        if len(set(yesno)) > 1:
            raise ValueError("contradictory yes/no")
        raw = value.get("status") or value.get("answer") or value.get("selected")
    elif isinstance(value, str):
        raw = value
    else:
        return None
    if isinstance(raw, str):
        low = raw.strip().lower()
        if low in ("yes", "no"):
            return low
        return raw
    return None


def _yn_at(val, path):
    """_yn with the path on a contradictory-yes/no error."""
    try:
        return _yn(val)
    except ValueError as e:
        raise ValueError(f"{e}: {path}")


def _is_not_yet(value):
    if value is None:
        return False
    if isinstance(value, str) and value.strip().lower() in _NOT_YET:
        return True
    if isinstance(value, dict):
        st = value.get("status") or value.get("selected")
        if isinstance(st, str) and st.strip().lower() in _NOT_YET:
            return True
    return False


def _is_spouse_include(val):
    """True if the include-spouse flag is affirmative in any form the
    questionnaire or YAML may produce: True, "true", "yes" (any case),
    or an object whose status, answer, or selected is one of those.
    Checks every string field on a dict so {status: "entered", selected: "yes"}
    is affirmative (status is not preferred over selected).
    """
    if val is True:
        return True
    if isinstance(val, str) and val.strip().lower() in ("true", "yes"):
        return True
    if isinstance(val, dict):
        for key in ("status", "answer", "selected"):
            s = val.get(key)
            if isinstance(s, str) and s.strip().lower() in ("true", "yes"):
                return True
    return False


def _is_definite_zero(val):
    """True only for a definite zero: whole-number amount_cents == 0, or bare 0.
    not-yet-reviewed, text cents, float cents, missing, and nonzero are all False.
    """
    if isinstance(val, dict):
        if _is_not_yet(val):
            return False
        cents = val.get("amount_cents")
        return type(cents) is int and cents == 0
    if type(val) is int:
        return val == 0
    if type(val) is float:
        return val == 0.0 and val.is_integer()
    return False


def _is_present(value, *, allow_blank=False):
    if value is None:
        return False
    if isinstance(value, str) and not value.strip():
        return False if not allow_blank else True
    # A list is present only if it holds a real answer: a non-blank string
    # or a dict. [None], ["", ""], [" "], and [[" "]] are not answers.
    # An empty list is left alone; the list rules handle that.
    if isinstance(value, list) and len(value) > 0:
        def _real(x):
            if isinstance(x, str):
                return bool(x.strip())
            if isinstance(x, dict):
                return len(x) > 0
            return False
        if not any(_real(x) for x in value):
            return False
    if _is_not_yet(value):
        return False
    # Entered status is present only with a real amount or a real text value.
    # A money field (has amount_cents) must have an int. A text field (has value)
    # must have non-empty text. {status:"entered", amount_cents:null, value:"1200"}
    # is a money field with a bad amount and must block, even if value is set.
    if isinstance(value, dict) and value.get("status") == "entered":
        if "amount_cents" in value:
            return type(value.get("amount_cents")) is int
        if "value" in value:
            text = value.get("value")
            return isinstance(text, str) and text.strip() != ""
        # status entered with neither key: blank box
        return False
    return True


def _eval_condition(cond, answers, item=None):
    """Evaluate a structured condition. Returns True/False.
    Unevaluable or missing -> False (caller decides fail-closed).
    """
    if not isinstance(cond, dict) or len(cond) != 1:
        return False
    op, arg = next(iter(cond.items()))

    if op == "eq":
        path, expected = arg
        found, val = _get(answers, path)
        if not found or val is None:
            return False
        yn = _yn_at(val, path)
        if expected in ("yes", "no") and yn not in ("yes", "no"):
            raise ValueError(f"answer is not yes or no: {path}")
        return yn == expected or val == expected
    if op == "ne":
        path, expected = arg
        found, val = _get(answers, path)
        if not found or val is None:
            return False
        yn = _yn_at(val, path)
        if expected in ("yes", "no") and yn not in ("yes", "no"):
            raise ValueError(f"answer is not yes or no: {path}")
        return yn != expected and val != expected
    if op == "in":
        path, options = arg
        found, val = _get(answers, path)
        if not found or val is None:
            return False
        yn = _yn_at(val, path)
        if val in options or yn in options:
            return True
        if any(o in ("yes", "no") for o in options) and yn not in ("yes", "no"):
            raise ValueError(f"answer is not yes or no: {path}")
        return False
    if op == "gt0":
        found, val = _get(answers, arg)
        if not found:
            return False
        if isinstance(val, dict):
            cents = val.get("amount_cents")
            return isinstance(cents, int) and cents > 0
        return isinstance(val, (int, float)) and val > 0
    if op == "nonzero":
        found, val = _get(answers, arg)
        if not found:
            return False
        if isinstance(val, dict):
            cents = val.get("amount_cents")
            return isinstance(cents, int) and cents != 0
        return isinstance(val, (int, float)) and val != 0
    if op == "nonempty":
        found, val = _get(answers, arg)
        if not found:
            return False
        if isinstance(val, (list, str)):
            return len(val) > 0
        return val is not None
    if op == "contains":
        path, needle = arg
        found, val = _get(answers, path)
        if not found:
            return False
        if isinstance(val, list):
            return any(needle.lower() in str(x).lower() for x in val)
        return needle.lower() in str(val or "").lower()
    if op == "any_gt0":
        path, field = arg
        found, val = _get(answers, path)
        if not found or not isinstance(val, list):
            return False
        for it in val:
            if isinstance(it, dict):
                v = it.get(field)
                if isinstance(v, dict):
                    c = v.get("amount_cents")
                    if isinstance(c, int) and c > 0:
                        return True
                elif isinstance(v, (int, float)) and v > 0:
                    return True
        return False
    if op == "all":
        return all(_eval_condition(c, answers, item) for c in arg)
    if op == "any":
        return any(_eval_condition(c, answers, item) for c in arg)
    if op == "not":
        return not _eval_condition(arg, answers, item)
    if op == "item_eq" and item is not None:
        field, expected = arg
        val = item.get(field) if isinstance(item, dict) else None
        if val is None:
            return False
        yn = _yn_at(val, field)
        if expected in ("yes", "no") and yn not in ("yes", "no"):
            raise ValueError(f"answer is not yes or no: {field}")
        return yn == expected or val == expected
    if op == "item_in" and item is not None:
        field, options = arg
        val = item.get(field) if isinstance(item, dict) else None
        if val is None:
            return False
        yn = _yn_at(val, field)
        if any(o in ("yes", "no") for o in options) and yn not in ("yes", "no"):
            raise ValueError(f"answer is not yes or no: {field}")
        return (yn in options) or (val in options)
    if op == "item_contains" and item is not None:
        field, needle = arg
        val = item.get(field) if isinstance(item, dict) else None
        if isinstance(val, list):
            return any(needle.lower() in str(x).lower() for x in val)
        return needle.lower() in str(val or "").lower()
    # Unrecognised operator: fail closed
    raise ValueError(f"unknown operator: {op}")


def _safe_eval(cond, answers, item=None):
    """Evaluate a condition. Returns (True/False, problem or None).
    Unknown operator, contradictory yes/no, or present-but-not-yes/no
    become a problem string. A missing answer returns False with no problem.
    """
    try:
        return _eval_condition(cond, answers, item), None
    except ValueError as e:
        return False, str(e)


def _call_check(name, answers, context):
    """Call a registered check. Returns list of problems.
    Unknown check -> fail closed.
    """
    try:
        from check_registry import resolve
    except ImportError:
        import importlib.util
        reg_path = Path(__file__).resolve().parent / "check_registry.py"
        spec = importlib.util.spec_from_file_location("check_registry", reg_path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        resolve = mod.resolve
    try:
        fn = resolve(name)
    except KeyError:
        return [f"unknown check: {name}"]
    return fn(answers, context)


def check_form(form, answers, context=None):
    """Return list of problem strings. Empty = pass."""
    rules = _load_rules()
    yaml_key = FORM_MAP.get(form, form)
    per = rules["forms"].get(yaml_key)
    problems = []
    if per is None:
        problems.append(f"No rules for form {form} (key {yaml_key})")
        return problems

    ctx = context or {}
    ctx.setdefault("assets", rules.get("assets", {}))

    # Normalize include_spouse_income to "true" when affirmative in any form.
    # Rules check the string "true". Sources produce True, "true", "yes", "Yes",
    # or {status: "yes"}. Look up with _get so nested keys are caught too.
    found_flag, flag_val = _get(answers, "household.include_spouse_income")
    if found_flag and _is_spouse_include(flag_val):
        answers = dict(answers)
        answers["household.include_spouse_income"] = "true"

    # required
    for path in per.get("required") or []:
        found, val = _get(answers, path)
        allow_blank = path.endswith(".suffix") or path.endswith(".middle")
        if allow_blank:
            continue  # court forms allow middle and suffix to be blank or absent
        if not found or not _is_present(val):
            problems.append(f"missing required: {path}")

    # conditional
    for rule in per.get("conditional") or []:
        when = rule.get("when")
        ok, err = _safe_eval(when, answers)
        if err:
            problems.append(err)
            continue
        if ok:
            for path in rule.get("require") or []:
                found, val = _get(answers, path)
                if not found or not _is_present(val):
                    problems.append(f"missing conditional: {path}")

    # lists: yes parent requires items; no parent requires empty
    for rule in per.get("lists") or []:
        ans_path = rule.get("answer")
        items_path = rule.get("items")
        found_a, ans = _get(answers, ans_path)
        found_i, items = _get(answers, items_path)
        # Self-controller: the list is its own answer (no separate yes/no).
        # Empty is allowed only when optional. A filled list still needs its fields.
        # A present non-list is bad data either way.
        if ans_path == items_path:
            empty = not found_i or items is None or (isinstance(items, list) and len(items) == 0)
            if empty:
                if not rule.get("optional"):
                    problems.append(f"required list is empty: {items_path}")
                continue
            if not isinstance(items, list):
                problems.append(f"not a list: {items_path}")
                continue
            for i, item in enumerate(items):
                if not isinstance(item, dict):
                    problems.append(f"{items_path}[{i}] is not an object")
                    continue
                for field in rule.get("item_fields") or []:
                    fpath = field.get("path")
                    fwhen = field.get("when")
                    if fwhen:
                        ok, err = _safe_eval(fwhen, answers, item=item)
                        if err:
                            problems.append(err)
                            continue
                        if not ok:
                            continue
                    if fpath not in item or not _is_present(item.get(fpath)):
                        problems.append(f"missing item field: {items_path}[{i}].{fpath}")
            continue
        try:
            ans_s = _yn_at(ans, ans_path) if found_a else None
        except ValueError as e:
            problems.append(str(e))
            continue
        if isinstance(ans_s, str):
            ans_s = ans_s.strip().lower()
        # Schedule I asks employed / not_employed, not yes / no. Only that question.
        if ans_path in ("sched_i.debtor.employment_status",
                        "sched_i.spouse.employment_status"):
            if ans_s == "employed":
                ans_s = "yes"
            elif ans_s == "not_employed":
                ans_s = "no"
        is_list = found_i and isinstance(items, list)
        if found_a and ans_s not in ("yes", "no"):
            problems.append(f"answer is not yes or no: {ans_path}")
            continue
        if ans_s == "yes":
            # optional: missing, null, or empty list is allowed (Official Form
            # 106D Part 2: use this page only if you have others to notify).
            # A present non-list (string, dict) is bad data and still blocks.
            # If items exist, each must still have its required fields.
            if rule.get("optional") and (not found_i or items is None or (is_list and len(items) == 0)):
                continue
            if not is_list or len(items) == 0:
                if found_i and items is not None and not is_list:
                    problems.append(f"not a list: {items_path}")
                else:
                    problems.append(f"yes parent but empty list: {items_path}")
            else:
                for i, item in enumerate(items):
                    if not isinstance(item, dict):
                        problems.append(f"{items_path}[{i}] is not an object")
                        continue
                    for field in rule.get("item_fields") or []:
                        fpath = field.get("path")
                        fwhen = field.get("when")
                        if fwhen:
                            ok, err = _safe_eval(fwhen, answers, item=item)
                            if err:
                                problems.append(err)
                                continue
                            if not ok:
                                continue
                        if fpath not in item or not _is_present(item.get(fpath)):
                            problems.append(f"missing item field: {items_path}[{i}].{fpath}")
        elif ans_s == "no":
            # A present non-list is bad data on No as well as on Yes.
            if found_i and items is not None and not is_list:
                problems.append(f"not a list: {items_path}")
            elif is_list and len(items) > 0:
                problems.append(f"no parent but list has items: {items_path}")

    # judgments
    for rule in per.get("judgments") or []:
        path = rule.get("path")
        when = rule.get("when")
        per_item = rule.get("per_item", False)
        if per_item:
            # path is list.field; only check items that exist
            if "." not in path:
                continue
            list_path, field = path.rsplit(".", 1)
            found, items = _get(answers, list_path)
            if not found or not isinstance(items, list) or len(items) == 0:
                continue  # no items → nothing to judge
            for i, item in enumerate(items):
                if not isinstance(item, dict):
                    problems.append(f"{list_path}[{i}] is not an object")
                    continue
                if when:
                    ok, err = _safe_eval(when, answers, item=item)
                    if err:
                        problems.append(err)
                        continue
                    if not ok:
                        continue
                val = item.get(field)
                if not isinstance(val, dict) or val.get("status") != "accepted":
                    problems.append(f"per-item judgment not accepted: {list_path}[{i}].{field}")
            continue
        if when:
            ok, err = _safe_eval(when, answers)
            if err:
                problems.append(err)
                continue
            if not ok:
                continue
        found, val = _get(answers, path)
        if not found or not isinstance(val, dict):
            problems.append(f"missing judgment: {path}")
            continue
        if val.get("status") != "accepted":
            problems.append(f"judgment not accepted: {path}")
            continue
        if not val.get("accepted_by"):
            problems.append(f"judgment accepted but no accepted_by: {path}")

    # blocks
    for rule in per.get("blocks") or []:
        if "check" in rule:
            problems.extend(_call_check(rule["check"], answers, ctx))
        elif "when" in rule:
            ok, err = _safe_eval(rule["when"], answers)
            if err:
                problems.append(err)
            elif ok:
                problems.append(f"blocked: {rule.get('reason', '')}")

    # cross_checks
    for rule in per.get("cross_checks") or []:
        if "check" in rule:
            problems.extend(_call_check(rule["check"], answers, ctx))

    # packet_blocks (apply to every form)
    for rule in rules.get("packet_blocks") or []:
        if "check" in rule:
            problems.extend(_call_check(rule["check"], answers, ctx))

    # manual: items here block until resolved (v1 scope limits)
    # business_statement_v1 is fail-closed: skip only on a definite zero
    # (rule text: block if net_rental_business != 0; ambiguous values also block)
    # 122a1supp_not_in_hand is fail-closed: skip only when debt_character is
    # accepted as primarily consumer (16a). Not-primarily-consumer, missing,
    # not-accepted, or other selected values keep the block.
    seen_manual = set()
    for item in per.get("manual") or []:
        mid = item.get("id", "")
        if mid in seen_manual:
            continue  # dedupe
        seen_manual.add(mid)
        if mid == "business_statement_v1":
            # Skip the block only when the debtor value is a definite zero.
            # Anything else (nonzero, not-yet-reviewed, text/float cents, missing)
            # keeps the block. Spouse absent counts as zero; spouse present
            # and not a definite zero keeps the block.
            # Missing debtor is also caught by the required check; this is fail-closed.
            found_d, val_d = _get(answers, "sched_i.debtor.net_rental_business")
            debtor_clear = found_d and _is_definite_zero(val_d)
            found_s, val_s = _get(answers, "sched_i.spouse.net_rental_business")
            spouse_clear = (not found_s) or _is_definite_zero(val_s)
            if debtor_clear and spouse_clear:
                continue
        if mid == "122a1supp_not_in_hand":
            # Rule text: block if judgments.debt_character accepted as not
            # primarily consumer. Skip only on accepted + 16a_primarily_consumer.
            # Missing, not-accepted, 16b, 16c, or any other selected keep the block.
            found, val = _get(answers, "judgments.debt_character")
            if (found and isinstance(val, dict)
                    and val.get("status") == "accepted"
                    and val.get("selected") == "16a_primarily_consumer"):
                continue
        problems.append(f"manual review required: {mid}")

    # requires_assets
    assets = rules.get("assets") or {}
    for name in per.get("requires_assets") or []:
        asset = assets.get(name)
        if not asset:
            problems.append(f"missing asset: {name}")
            continue
        sha = asset.get("sha256", "")
        if not sha or sha == "0" * 64:
            problems.append(f"asset not pinned: {name}")

    # Drop exact duplicate messages (e.g. the same not-yes-or-no raised by
    # several conditions on one field). Order preserved. First occurrence kept.
    # Non-string problems are keyed by repr so a dict cannot crash the dedupe.
    seen = set()
    deduped = []
    for p in problems:
        key = p if isinstance(p, str) else repr(p)
        if key not in seen:
            seen.add(key)
            deduped.append(p)
    return deduped


if __name__ == "__main__":
    # Quick smoke: empty answers on 101
    probs = check_form("101", {})
    print(f"101 empty: {len(probs)} problems")
    for p in probs[:8]:
        print(f"  {p}")
