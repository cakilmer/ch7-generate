#!/usr/bin/env python3
"""Fill Official Form 121 (Statement About Your Social Security Numbers).

Fills name, district, and the Debtor 1 Social Security number from the
shared store. The number is written so the form can be printed. Signature
and date lines stay blank. ITIN lines stay blank. Debtor 2 number lines
stay blank.

The number lives in the shared store under debtor.ssn until the user
finishes and confirms they have a copy. Deletion is the shell's job.

Name shape: debtor1.* (drawer) or debtor.name.* (questionnaire). An empty
preferred part falls through to the other shape. Nothing is invented.
"""

from __future__ import annotations

from pathlib import Path

from pypdf import PdfReader, PdfWriter
from pypdf.generic import NameObject, ArrayObject, NumberObject

from edva_coversheet import _name, _text

BLANK = Path(__file__).resolve().parent.parent / "form121_blank_official.pdf"

# Fields this filler is allowed to write. Everything else stays as the blank left it.
_ALLOWED = {
    "Bankruptcy District Information",
    "Case number1",
    "Debtor1.First name",
    "Debtor1.Middle name",
    "Debtor1.Last name",
    "Debtor1a.SSNum",
}

# Fields that must never be written. Debtor 1 SSN is written on purpose.
# ITIN, Debtor 2 numbers, and signature/date stay blank.
_FORBIDDEN = {
    "Debtor1a.ITINNum", "Debtor1b.SSNum", "Debtor1b.ITINNum",
    "Debtor2a SSNum", "Debtor2a ITINNum", "Debtor2b SSNum", "Debtor2b ITINNum",
    "Debtor1.signature", "Debtor2.signature", "Executed on", "Debtor2.Executed on",
}


def _refuse_full_ssn(answers: dict) -> None:
    """Refuse an SSN shape anywhere except the Debtor 1 SSN field.

    A 9-digit number is an SSN only when it is the answer to the SSN
    question. debtor.ssn (and debtor1.ssn) are allowed. The same shape in
    any other key or value is refused. The error never includes the number.
    """
    import re
    _sep = r"[-\s._/,‐‑‒–—―−－]*"
    pattern = re.compile(rf"(?<!\d)\d{{3}}{_sep}\d{{2}}{_sep}\d{{4}}(?!\d)")
    zip4 = re.compile(r"^\d{5}-\d{4}$")
    allowed_keys = {"debtor.ssn", "debtor1.ssn"}

    def check_text(text, allowed=False):
        if allowed:
            return
        s = str(text).strip()
        if zip4.match(s):
            return
        if pattern.search(s):
            raise ValueError(
                "Form 121: a value looks like a Social Security number and is not "
                "in the Social Security number field. Refusing."
            )

    def walk(val, allowed=False):
        if isinstance(val, dict):
            for inner_key, inner in val.items():
                check_text(inner_key)
                walk(inner, allowed=False)
            return
        if isinstance(val, list):
            for inner in val:
                walk(inner)
            return
        check_text(val, allowed=allowed)

    for key, val in answers.items():
        if key in allowed_keys:
            walk(val, allowed=True)
            continue
        check_text(key)
        walk(val)


def fill_form121(answers: dict, out_path: str | Path) -> None:
    """Write a Form 121 with name, district, and Debtor 1 SSN. Signature stays blank."""
    if not BLANK.exists():
        raise FileNotFoundError(f"Form 121 blank not found: {BLANK}")

    # Refuse an SSN shape outside the SSN field before anything is written.
    _refuse_full_ssn(answers)

    name = _name(answers)
    if not name:
        raise ValueError("Form 121: debtor name is missing. Refusing to generate.")

    # District. This product is Eastern District of Virginia. A short name
    # ("Eastern") is expanded. meta.district overrides when it is already full.
    raw_district = _text(answers.get("meta.district"))
    if not raw_district or raw_district.lower() == "eastern":
        district = "Eastern District of Virginia"
    else:
        district = raw_district
    case_no = _text(answers.get("meta.case_number"))

    first = _text(answers.get("debtor1.first_name")) or _text(answers.get("debtor.name.first"))
    middle = _text(answers.get("debtor1.middle_name")) or _text(answers.get("debtor.name.middle"))
    last = _text(answers.get("debtor1.last_name")) or _text(answers.get("debtor.name.last"))

    raw_ssn = _text(answers.get("debtor.ssn")) or _text(answers.get("debtor1.ssn"))
    digits = "".join(ch for ch in raw_ssn if ch.isdigit())
    if len(digits) != 9:
        raise ValueError("Form 121: Social Security number is missing or not 9 digits. Refusing to generate.")
    ssn = f"{digits[0:3]}-{digits[3:5]}-{digits[5:9]}"

    reader = PdfReader(BLANK)
    writer = PdfWriter()
    writer.append(reader)

    fields = {
        "Bankruptcy District Information": district,
        "Case number1": case_no,
        "Debtor1.First name": first,
        "Debtor1.Middle name": middle,
        "Debtor1.Last name": last,
        "Debtor1a.SSNum": ssn,
    }
    # Write only fields on the allow list. _FORBIDDEN is the read-back check.
    fields = {k: v for k, v in fields.items() if k in _ALLOWED}

    writer.update_page_form_field_values(writer.pages[0], fields)

    # Remove only push-button widgets (Print / Save As / Reset).
    # Walk /Parent to find the field type when the widget does not have one.
    # Keep text fields and checkboxes. Use PDF types so pypdf accepts the assignment.
    page = writer.pages[0]
    if "/Annots" in page:
        annots = page["/Annots"]
        keep = []
        for ref in annots:
            obj = ref.get_object()
            if obj.get("/Subtype") == "/Widget":
                # Resolve field type, walking up parents.
                ft = obj.get("/FT")
                flags = obj.get("/Ff", 0)
                parent = obj.get("/Parent")
                while ft is None and parent is not None:
                    parent = parent.get_object()
                    ft = parent.get("/FT")
                    if flags == 0:
                        flags = parent.get("/Ff", 0)
                    parent = parent.get("/Parent")
                # Push button: /FT /Btn and bit 17 (65536) set.
                if ft == "/Btn" and (int(flags) & 65536):
                    continue
            keep.append(ref)
        page[NameObject("/Annots")] = ArrayObject(keep)

    # Also drop push-button fields from the form dictionary.
    if "/AcroForm" in writer._root_object:
        acro = writer._root_object["/AcroForm"].get_object()
        if "/Fields" in acro:
            fields_arr = acro["/Fields"]
            kept_fields = []
            for fref in fields_arr:
                fobj = fref.get_object()
                ft = fobj.get("/FT")
                flags = int(fobj.get("/Ff", 0))
                if ft == "/Btn" and (flags & 65536):
                    continue
                kept_fields.append(fref)
            acro[NameObject("/Fields")] = ArrayObject(kept_fields)

    with open(out_path, "wb") as f:
        writer.write(f)

    # Read back and confirm no forbidden field was written, and the SSN was.
    # Also confirm the SSN widget is still on the page.
    check = PdfReader(out_path)
    got = check.get_fields() or {}
    for name_ in _FORBIDDEN:
        val = got.get(name_, {}).get("/V")
        if val not in (None, "", "/Off"):
            raise ValueError(f"Form 121: forbidden field {name_} was written. Refusing.")
    written = (got.get("Debtor1a.SSNum") or {}).get("/V")
    if written != ssn:
        raise ValueError("Form 121: Social Security number was not written to the form. Refusing.")
    # Confirm the SSN widget survived on the page.
    # Build the full dotted name by walking up /Parent and joining /T values.
    page0 = check.pages[0]
    ssn_on_page = False
    if "/Annots" in page0:
        for ref in page0["/Annots"]:
            obj = ref.get_object()
            parts = []
            cur = obj
            while cur is not None:
                t = cur.get("/T")
                if t:
                    parts.append(str(t))
                parent = cur.get("/Parent")
                cur = parent.get_object() if parent is not None else None
            full_name = ".".join(reversed(parts))
            if full_name == "Debtor1a.SSNum":
                ssn_on_page = True
                break
    if not ssn_on_page:
        raise ValueError("Form 121: Social Security number widget was removed from the page. Refusing.")
