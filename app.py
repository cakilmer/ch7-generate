"""Public generate endpoint for the Chapter 7 packet site.

Same logic as serve_shell.py /generate, but CORS-limited to the
workers.dev origin and suitable for a free Render web service.

SSN rules are unchanged: full SSN is allowed only in debtor.ssn or
debtor1.ssn. It is never logged and is never stored after the PDF is sent.
"""

import base64
import io
import json
import os
import re
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

from flask import Flask, request, jsonify
from flask_cors import CORS

# Engine lives next to this file in the deploy package.
ROOT = Path(__file__).resolve().parent
ENGINE = ROOT / "stamp_engine"
sys.path.insert(0, str(ENGINE))

from render_9009 import generate, DRAWERS
from structured_walk import check_form
from matrix import generate_matrix
from packet_manifest import build_manifest
from packet_cross_checks import check_packet_totals
from edva_coversheet import fill_coversheet
from form121 import fill_form121

app = Flask(__name__)

# Restrict CORS to the workers.dev origin (and localhost for testing).
# Replace the origin below with your exact workers.dev URL if you want a tighter lock.
ALLOWED_ORIGINS = [
    "https://weathered-field-caa2.ckilmer.workers.dev",
    "http://127.0.0.1:8765",
    "http://localhost:8765",
]
CORS(app, origins=ALLOWED_ORIGINS, methods=["POST"], allow_headers=["Content-Type"])

PACKET_FORMS = [
    "101", "106AB", "106C", "106D", "106EF", "106G", "106H",
    "106I", "106J", "106Sum", "106Dec", "107", "108", "122A1",
]

_SEP = r"[-\s._/,‐‑‒–—―−－]*"
_SSN = re.compile(rf"(?<!\d)\d{{3}}{_SEP}\d{{2}}{_SEP}\d{{4}}(?!\d)")
_SSN_BARE = re.compile(r"(?<!\d)\d{9}(?!\d)")
_ZIP4 = re.compile(r"\b\d{5}-\d{4}\b")
_SSN_KEYS = {"debtor.ssn", "debtor1.ssn"}


def _looks_like_ssn(text) -> bool:
    s = str(text).strip()
    label = r"(?:\bssn\b|ss\s*#|ss\s+no\.?|soc\.?\s*sec\.?|social\s+security(?:\s+no\.?)?)"
    if re.search(label + r".{0,12}\d{5}-\d{4}", s, re.I) or re.search(r"\d{5}-\d{4}.{0,12}" + label, s, re.I):
        return True
    s = _ZIP4.sub("", s)
    if re.fullmatch(r"\d{9}\.0+", s.strip()):
        return True
    return bool(_SSN.search(s) or _SSN_BARE.search(s))


def _scrub_ssn(text) -> str:
    s = str(text)
    s = re.sub(r"\d{9}\.0+", "[number removed]", s)
    s = _SSN.sub("[number removed]", s)
    s = _SSN_BARE.sub("[number removed]", s)
    return s


def _has_full_ssn(obj, *, in_key=False, allow_ssn_field=False, top=True):
    if isinstance(obj, bool) or obj is None:
        return False
    if isinstance(obj, int):
        s = str(obj)
        return len(s) == 9 and s.isdigit()
    if isinstance(obj, float):
        if obj != obj or obj in (float("inf"), float("-inf")):
            return False
        return obj == int(obj) and len(str(int(obj))) == 9
    if isinstance(obj, str):
        return _looks_like_ssn(obj)
    if isinstance(obj, dict):
        for k, v in obj.items():
            if _has_full_ssn(k, in_key=True, top=False):
                return True
            if allow_ssn_field and top and k in _SSN_KEYS:
                continue
            if _has_full_ssn(v, allow_ssn_field=allow_ssn_field, top=False):
                return True
        return False
    if isinstance(obj, list):
        return any(_has_full_ssn(v, allow_ssn_field=allow_ssn_field, top=False) for v in obj)
    return False


def _has_nonfinite(obj) -> bool:
    if isinstance(obj, float):
        return obj != obj or obj in (float("inf"), float("-inf"))
    if isinstance(obj, dict):
        return any(_has_nonfinite(v) for v in obj.values())
    if isinstance(obj, list):
        return any(_has_nonfinite(v) for v in obj)
    return False


def _copy_sum_lines(answers):
    """Copy schedule totals into sum lines when the sum line is absent.
    Mirrors the join's _COPY table so the cross-check sees the values
    the join would produce. Does not invent a source. Does not overwrite
    a present sum line."""
    if not isinstance(answers, dict):
        return answers
    out = dict(answers)
    copies = (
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
    def _num(v):
        if isinstance(v, dict) and type(v.get("amount_cents")) is int:
            return v["amount_cents"] / 100.0
        if type(v) is int or type(v) is float:
            return float(v)
        return None
    for dst, srcs in copies:
        if dst in out:
            if dst == "sum.line_4" and "i.line_12" not in out:
                n = _num(out[dst])
                if n is not None:
                    out["i.line_12"] = n
            continue
        for s in srcs:
            if s in out:
                n = _num(out[s])
                if n is not None:
                    out[dst] = n
                    if dst == "sum.line_4" and "i.line_12" not in out:
                        out["i.line_12"] = n
                    break
    # Secured claims: 0 when d.answer is no, or when d.claims is present and empty.
    # Sum claim_amount when the list has items. Absent answer stays missing.
    if "sum.line_2a" not in out:
        ans = out.get("d.answer")
        claims = out.get("d.claims")
        if ans in ("no", "No", False) or (isinstance(claims, list) and len(claims) == 0):
            out["sum.line_2a"] = 0.0
        elif isinstance(claims, list) and claims:
            total = 0.0
            for c in claims:
                if not isinstance(c, dict):
                    raise ValueError("sum.line_2a: d.claims item is not an object")
                n = _num(c.get("claim_amount"))
                if n is None:
                    n = _num(c.get("amount_of_claim"))
                if n is None:
                    raise ValueError("sum.line_2a: d.claims item has no readable claim_amount")
                total += n
            out["sum.line_2a"] = total
        # else: no answer and no list. Leave missing.
    # Priority / nonpriority: 0 only on an explicit empty list.
    # Absent list stays missing. Do not invent.
    if "sum.line_3a" not in out:
        pri = out.get("ef.priority_claims")
        if isinstance(pri, list) and len(pri) == 0:
            out["sum.line_3a"] = 0.0
    if "sum.line_3b" not in out:
        non = out.get("ef.nonpriority_claims")
        if isinstance(non, list) and len(non) == 0:
            out["sum.line_3b"] = 0.0
    # Expenses: never default. Require the Schedule J total.
    return out


@app.route("/generate", methods=["POST"])
def generate_endpoint():
    try:
        answers = request.get_json(force=True, silent=False)
    except Exception as e:
        return jsonify({"error": f"bad json: {_scrub_ssn(e)}"}), 400

    if not isinstance(answers, dict):
        return jsonify({"error": "body must be a JSON object"}), 400

    requested = answers.pop("_forms", PACKET_FORMS)
    if not isinstance(requested, list) or any(not isinstance(f, str) for f in requested):
        return jsonify({"error": "_forms must be a list of form codes"}), 400
    # Check _forms for SSN-shaped entries before any echo.
    for f in requested:
        if _looks_like_ssn(f):
            return jsonify({"error": "full SSN detected outside the Social Security number field — refused"}), 400
    if not requested:
        requested = PACKET_FORMS
    if requested == PACKET_FORMS:
        requested = list(PACKET_FORMS) + ["121", "matrix"]
    # Deduplicate so a repeated form code cannot be written twice.
    seen = set()
    requested = [f for f in requested if not (f in seen or seen.add(f))]

    try:
        if _has_nonfinite(answers):
            return jsonify({"error": "JSON rejected: non-finite number"}), 400
        if _has_full_ssn(answers, allow_ssn_field=True):
            return jsonify({"error": "full SSN detected outside the Social Security number field — refused"}), 400
    except Exception as e:
        return jsonify({"error": _scrub_ssn(e)}), 400

    try:
        answers = _copy_sum_lines(answers)
        cross = check_packet_totals(answers)
    except Exception as e:
        return jsonify({
            "ok": [],
            "failed": {"packet_cross_checks": [_scrub_ssn(e)]},
            "notes": [],
        })

    hard = [_scrub_ssn(p) for p in cross if not p.startswith("note:")]
    notes = [_scrub_ssn(p) for p in cross if p.startswith("note:")]
    # 108-only: scope cross-check failures to D (secured claims).
    # Form 108 covers intentions for secured debts and leases.
    # I/E/F one-sided presence must not block a 108 download.
    # Filtered-out problems become notes so the mismatch is still visible.
    # Full-packet and other single-form requests keep every hard problem.
    if hard and set(requested) == {"108"}:
        kept = []
        for h in hard:
            if "d.claims" in h or "sum.line_2a" in h:
                kept.append(h)
            else:
                notes.append(f"note: (not blocking 108) {h}")
        hard = kept
    if hard:
        return jsonify({
            "ok": [],
            "failed": {"packet_cross_checks": hard},
            "notes": notes,
        })

    results = {"ok": [], "failed": {}}
    buf = io.BytesIO()
    # Per-request scratch directory so concurrent requests cannot collide.
    scratch = Path(tempfile.mkdtemp(prefix="pkt_"))
    try:
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for form in requested:
                if form == "121":
                    try:
                        out = scratch / "121.pdf"
                        fill_form121(answers, out)
                        zf.write(out, "121.pdf")
                        results["ok"].append("121")
                    except Exception as e:
                        results["failed"]["121"] = [_scrub_ssn(e)]
                    continue
                if form == "cscredit":
                    try:
                        cs_path = scratch / "cscredit.pdf"
                        fill_coversheet(answers, cs_path)
                        zf.write(cs_path, "cscredit.pdf")
                        results["ok"].append("cscredit")
                    except Exception as e:
                        results["failed"]["cscredit"] = [_scrub_ssn(e)]
                    continue
                if form not in DRAWERS and form != "matrix":
                    results["failed"][form] = ["unknown form"]
                    continue
                if form == "matrix":
                    try:
                        text = generate_matrix(answers)
                        zf.writestr("matrix.txt", text)
                        results["ok"].append("matrix")
                    except Exception as e:
                        results["failed"]["matrix"] = [_scrub_ssn(e)]
                    continue
                problems = check_form(form, answers)
                if problems:
                    results["failed"][form] = [_scrub_ssn(p) for p in problems]
                    continue
                with tempfile.NamedTemporaryFile(
                    mode="w", suffix=".json", delete=False, dir=scratch
                ) as tmp:
                    tmp.write(json.dumps(answers))
                    tmp_path = Path(tmp.name)
                out = scratch / f"{form}.pdf"
                try:
                    rc = generate(form, str(tmp_path), str(out))
                    if rc == 0 and out.exists():
                        zf.write(out, f"{form}.pdf")
                        results["ok"].append(form)
                    else:
                        results["failed"][form] = ["generate returned non-zero"]
                except Exception as e:
                    results["failed"][form] = [_scrub_ssn(e)]
                finally:
                    tmp_path.unlink(missing_ok=True)

            # Automatic cover sheet only when the request did not already ask for it.
            if "cscredit" not in seen:
                try:
                    cs_path = scratch / "cscredit.pdf"
                    fill_coversheet(answers, cs_path)
                    forms_ok = [x for x in results["ok"] if x not in ("manifest", "cscredit")]
                    if forms_ok and cs_path.exists():
                        zf.write(cs_path, "cscredit.pdf")
                        results["ok"].append("cscredit")
                except Exception as e:
                    results["failed"]["cscredit"] = [_scrub_ssn(e)]

            try:
                manifest = build_manifest(answers)
                zf.writestr("packet_manifest.json", json.dumps(manifest, indent=2))
                results["ok"].append("manifest")
            except Exception as e:
                results["failed"]["manifest"] = [_scrub_ssn(e)]

        # notes was already built above (soft notes + any 108-filtered problems).
        # Do not rebuild from cross alone; that drops the "(not blocking 108)" notes.
        payload = {"ok": results["ok"], "failed": results["failed"], "notes": notes}
        produced = [x for x in results["ok"] if x not in ("manifest", "cscredit")]
        if produced:
            payload["zip_base64"] = base64.b64encode(buf.getvalue()).decode("ascii")
        return jsonify(payload)
    except Exception as e:
        return jsonify({"error": _scrub_ssn(e)}), 500
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok"})


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
