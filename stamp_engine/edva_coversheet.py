#!/usr/bin/env python3
"""Fill the EDVA Cover Sheet for List of Creditors (cscredit.pdf, ver. 7/2025).

Official local form. Local writer only. No hosted SSN.
Blank is expected at artifacts/cscredit.pdf (project root, one level above stamp_engine/).

Name shape: drawers after the join read debtor1.* . Questionnaire exports use debtor.name.* .
This filler accepts either; it does not invent a third shape.

Fields filled:
  Debtor Name, In re 1 (same name), Chapter, Case No.
  In re 2 left blank (solo filing).
  Signature fields (Debtor, Joint Debtor) and Coversheet Date left blank.
  Foreign Address Checkbox set to /Yes only when a party country is present
  and is not a recognized US form.
"""

from __future__ import annotations

from pathlib import Path
from pypdf import PdfReader, PdfWriter


# artifacts/cscredit.pdf — one level above stamp_engine/
COVERSHEET = Path(__file__).resolve().parent.parent / "cscredit.pdf"

# Recognized US country strings (case-insensitive, punctuation stripped)
_US = {
    "us", "usa", "u s", "u s a",
    "united states", "united states of america",
    "unitedstates", "unitedstatesofamerica",
}


def _is_us(country: str) -> bool:
    c = "".join(ch for ch in country.lower() if ch.isalnum() or ch.isspace())
    c = " ".join(c.split())
    return c in _US


def _text(v) -> str:
    """Plain string, or a questionnaire text_or_none object. Do not invent."""
    if isinstance(v, dict):
        if v.get("status") == "none":
            return ""
        inner = v.get("value")
        return str(inner).strip() if inner else ""
    return str(v or "").strip()


def _name(answers: dict) -> str:
    """Prefer debtor1.* (drawer shape). Fall back to debtor.name.* (questionnaire).

    An empty preferred part does not block the fallback. A {status: none} under
    debtor1.first_name still lets debtor.name.first supply that part. Nothing
    is invented: a part is used only if one of the two shapes has a value.
    """
    def part(drawer_key, q_key):
        got = _text(answers.get(drawer_key))
        return got if got else _text(answers.get(q_key))
    first = part("debtor1.first_name", "debtor.name.first")
    middle = part("debtor1.middle_name", "debtor.name.middle")
    last = part("debtor1.last_name", "debtor.name.last")
    suffix = part("debtor1.suffix", "debtor.name.suffix")
    return " ".join(p for p in (first, middle, last, suffix) if p)


def fill_coversheet(answers: dict, out_path: str | Path) -> None:
    """Write a filled coversheet PDF. Raises if the blank is missing."""
    if not COVERSHEET.exists():
        raise FileNotFoundError(f"EDVA coversheet blank not found: {COVERSHEET}")

    name = _name(answers)
    chapter = _text(answers.get("meta.chapter"))
    case_no = _text(answers.get("meta.case_number"))
    if not name:
        raise ValueError("EDVA coversheet: debtor name is missing. Refusing to generate.")
    if not chapter:
        raise ValueError("EDVA coversheet: chapter is missing. Refusing to generate.")

    foreign = False
    parties = answers.get("parties") or []
    if isinstance(parties, list):
        for p in parties:
            if isinstance(p, dict):
                ctry = str(p.get("country") or "").strip()
                if ctry and not _is_us(ctry):
                    foreign = True
                    break

    reader = PdfReader(COVERSHEET)
    writer = PdfWriter()
    writer.append(reader)

    fields = {
        "Debtor Name": name,
        "In re 1": name,          # top "In re" line
        "In re 2": "",            # solo filing
        "Chapter": chapter,
        "Case No": case_no,
        # Signature and date left blank — sign at filing
        "Debtor": "",
        "Joint Debtor": "",
        "Joint Debtor Name": "",
        "Coversheet Date": "",
    }
    if foreign:
        fields["Foreign Address Checkbox"] = "/Yes"

    writer.update_page_form_field_values(writer.pages[0], fields)
    with open(out_path, "wb") as f:
        writer.write(f)


if __name__ == "__main__":
    import tempfile
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
        fill_coversheet({
            "debtor1.first_name": "Test",
            "debtor1.last_name": "Debtor",
            "meta.chapter": "7",
        }, tmp.name)
        print(f"wrote {tmp.name}")
