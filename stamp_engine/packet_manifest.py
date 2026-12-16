#!/usr/bin/env python3
"""Step 11 — Packet manifest and read-back check.

Builds a manifest that records:
- answers sha256
- rules_v2.json sha256
- per-form gate result (pass / blocked + problem count)
- matrix result (sha256 of text, or error)
- sha256 of any existing form PDF in packet_out

Read-back check re-reads the manifest and re-computes every hash it claims.
Mismatch -> fail.

Usage:
  python3 -B stamp_engine/packet_manifest.py [answers.json]
  # default: fixtures/sample_101_debts.json
  # writes packet_manifest.json and prints PASS or FAIL
"""
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENGINE = Path(__file__).resolve().parent
RULES = ROOT / "packet_spec_v1" / "rules_v2.json"
PACKET_OUT = ENGINE / "packet_out"
MANIFEST_OUT = ROOT / "packet_manifest_rerun.json"

sys.path.insert(0, str(ENGINE))
from structured_walk import check_form, FORM_MAP
from matrix import generate_matrix


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def sha256_text(text: str) -> str:
    return sha256_bytes(text.encode("utf-8"))


def build_manifest(answers: dict, answers_path: Path = None) -> dict:
    """Build the manifest from answers. Does not write."""
    answers_bytes = json.dumps(answers, sort_keys=True).encode("utf-8")
    rules_hash = sha256_file(RULES) if RULES.exists() else None

    forms = {}
    for form in FORM_MAP:
        problems = check_form(form, answers)
        pdf = PACKET_OUT / f"{form}.pdf"
        forms[form] = {
            "gate": "pass" if not problems else "blocked",
            "problem_count": len(problems),
            "problems_sample": problems[:5],
            "pdf_present": pdf.exists(),
            "pdf_sha256": sha256_file(pdf) if pdf.exists() else None,
        }

    # matrix
    try:
        matrix_text = generate_matrix(answers)
        matrix = {"ok": True, "sha256": sha256_text(matrix_text), "lines": matrix_text.count("\n")}
    except Exception as e:
        matrix = {"ok": False, "error": str(e)}

    return {
        "step": 11,
        "answers_sha256": sha256_bytes(answers_bytes),
        "answers_source": str(answers_path.resolve()) if answers_path else None,
        "rules_sha256": rules_hash,
        "forms": forms,
        "matrix": matrix,
        "forms_passed": sum(1 for f in forms.values() if f["gate"] == "pass"),
        "forms_blocked": sum(1 for f in forms.values() if f["gate"] == "blocked"),
    }


def write_manifest(manifest: dict, path: Path = MANIFEST_OUT) -> Path:
    path.write_text(json.dumps(manifest, indent=2) + "\n")
    return path


def read_back_check(manifest_path: Path, answers: dict = None) -> list:
    """Re-read the manifest, re-run the gate and matrix, re-compute every hash.
    Return list of mismatches. Empty = pass.
    """
    claimed = json.loads(manifest_path.read_text())
    mismatches = []

    # Prefer the answers file named in the manifest; fall back to the passed dict
    source = claimed.get("answers_source")
    if source and Path(source).exists():
        answers = json.loads(Path(source).read_text())
    elif answers is None:
        mismatches.append("answers_source missing and no answers supplied")
        return mismatches

    # answers hash
    actual_answers = sha256_bytes(json.dumps(answers, sort_keys=True).encode("utf-8"))
    if claimed.get("answers_sha256") != actual_answers:
        mismatches.append(f"answers_sha256: claimed {claimed.get('answers_sha256')} got {actual_answers}")

    # rules hash
    if not RULES.exists():
        mismatches.append("rules_v2.json missing at read-back")
    else:
        actual_rules = sha256_file(RULES)
        if claimed.get("rules_sha256") != actual_rules:
            mismatches.append(f"rules_sha256: claimed {claimed.get('rules_sha256')} got {actual_rules}")

    # re-run gate for every form and compare
    claimed_forms = claimed.get("forms", {})
    for form in FORM_MAP:
        problems = check_form(form, answers)
        actual_gate = "pass" if not problems else "blocked"
        actual_count = len(problems)
        info = claimed_forms.get(form, {})
        if info.get("gate") != actual_gate:
            mismatches.append(f"{form} gate: claimed {info.get('gate')} got {actual_gate}")
        if info.get("problem_count") != actual_count:
            mismatches.append(f"{form} problem_count: claimed {info.get('problem_count')} got {actual_count}")

    # forms_passed / forms_blocked
    actual_passed = sum(1 for f in FORM_MAP if not check_form(f, answers))
    actual_blocked = len(FORM_MAP) - actual_passed
    if claimed.get("forms_passed") != actual_passed:
        mismatches.append(f"forms_passed: claimed {claimed.get('forms_passed')} got {actual_passed}")
    if claimed.get("forms_blocked") != actual_blocked:
        mismatches.append(f"forms_blocked: claimed {claimed.get('forms_blocked')} got {actual_blocked}")

    # PDFs: hash whatever is actually in packet_out, and flag claim/reality mismatches
    for form in FORM_MAP:
        pdf = PACKET_OUT / f"{form}.pdf"
        info = claimed_forms.get(form, {})
        claimed_present = info.get("pdf_present", False)
        actually_present = pdf.exists()
        if claimed_present and not actually_present:
            mismatches.append(f"{form}.pdf: claimed present but missing")
        elif not claimed_present and actually_present:
            mismatches.append(f"{form}.pdf: present on disk but claimed absent")
        elif not claimed_present and info.get("pdf_sha256"):
            mismatches.append(f"{form}.pdf: pdf_sha256 set but pdf_present is false")
        elif actually_present:
            actual = sha256_file(pdf)
            if info.get("pdf_sha256") != actual:
                mismatches.append(f"{form}.pdf sha256 mismatch")

    # matrix: always re-run, regardless of the ok flag
    matrix_claimed = claimed.get("matrix", {})
    try:
        text = generate_matrix(answers)
        actual_ok = True
        actual_sha = sha256_text(text)
    except Exception as e:
        actual_ok = False
        actual_sha = None
        actual_err = str(e)
    if matrix_claimed.get("ok") != actual_ok:
        mismatches.append(f"matrix.ok: claimed {matrix_claimed.get('ok')} got {actual_ok}")
    elif actual_ok:
        if matrix_claimed.get("sha256") != actual_sha:
            mismatches.append("matrix sha256 mismatch")
        actual_lines = text.count("\n")
        if matrix_claimed.get("lines") != actual_lines:
            mismatches.append(f"matrix.lines: claimed {matrix_claimed.get('lines')} got {actual_lines}")

    return mismatches


def main():
    answers_path = Path(sys.argv[1]) if len(sys.argv) > 1 else ENGINE / "fixtures" / "sample_101_debts.json"
    answers = json.loads(answers_path.read_text())
    print(f"Answers: {answers_path}")

    manifest = build_manifest(answers, answers_path)
    out = write_manifest(manifest)
    print(f"Wrote {out}")
    print(f"  forms passed: {manifest['forms_passed']}")
    print(f"  forms blocked: {manifest['forms_blocked']}")
    print(f"  matrix: {'ok' if manifest['matrix']['ok'] else 'blocked'}")

    mismatches = read_back_check(out, answers)
    if mismatches:
        print("READ-BACK FAIL:")
        for m in mismatches:
            print(f"  {m}")
        return 1
    print("READ-BACK PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
