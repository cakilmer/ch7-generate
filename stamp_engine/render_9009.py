#!/usr/bin/env python3
"""Rule 9009 redraw generator for individual Chapter 7 packet.
Reads answers.json + packet_spec_v1 form_line_map / completeness.
Emits flattened PDF pages that match official wording and order.
Started 15 Nov 2026. Spec: CLAUDE_INSTRUCTIONS_RULE9009_JUST_WORKS_Sep28_2026.md
"""
import json
import re
import sys
from pathlib import Path
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch

# Questionnaire -> renderer key rename for Schedules I and J.
# Pure rename; missing stays missing so the draw functions still refuse $0.00.
try:
    from ij_answer_adapter import adapt_ij
except ImportError:
    adapt_ij = None

ROOT = Path(__file__).resolve().parent.parent
SPEC = ROOT / "packet_spec_v1"
LOCK = Path(__file__).resolve().parent / "official_wording_lock"

def money(value):
    """Accept a plain number or a questionnaire money object {status, amount_cents}."""
    if value is None:
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, dict):
        cents = value.get("amount_cents")
        if cents is not None:
            try:
                return float(cents) / 100.0
            except (TypeError, ValueError):
                return 0.0
    return 0.0


def load_answers(path):
    with open(path) as f:
        return json.load(f)


def completeness_problems(form, answers):
    """Return the list of missing/blocked items (empty = pass).

    The stamp path uses the structured walk. The old prose gate is not
    called. A missing answer is still missing.
    """
    try:
        from structured_walk import check_form
        return check_form(form, answers)
    except Exception as e:
        return [f"structured_walk error: {e}"]


def require_money(answers, key):
    """Return a number. Raise if the key is missing.
    A missing dollar amount must not print as $0.00.
    """
    if key not in answers:
        raise ValueError(f"Missing required amount: {key}")
    return money(answers[key])


def guard_block(c, answers, y, form_code, needed=0.8*inch):
    """Move a whole question block to the next page if it would land in the footer zone.
    Call this before starting a question or part, not inside a list loop.
    """
    if y < needed + 0.6*inch:
        c.showPage()
        y = draw_later_page_header(c, answers, form_code, "continued")
    return y


def maybe_new_page(c, answers, y, form_code, threshold=1.2*inch):
    """Break to a new page before drawing below the footer.
    Returns the y to continue at.
    """
    if y < threshold:
        c.showPage()
        y = draw_later_page_header(c, answers, form_code, "continued")
    return y


def require_list(answers, key):
    """Return a list. Raise if missing. Empty list is allowed (filer said none)."""
    if key not in answers:
        raise ValueError(f"Missing required list: {key}")
    val = answers[key]
    if not isinstance(val, list):
        raise ValueError(f"{key} must be a list, got {type(val).__name__}")
    return val


def draw_footer(c, form_code, title, page_num, total=None):
    """Footer on every page. page x of y when total is known."""
    c.setFont("Times-Roman", 8)
    c.drawString(0.5*inch, 0.45*inch, f"Official Form {form_code}")
    c.drawString(2.4*inch, 0.45*inch, title)
    label = f"page {page_num}" if total is None else f"page {page_num} of {total}"
    c.drawRightString(7.9*inch, 0.45*inch, label)


def draw_signature_block(c, y, debtor_label="Debtor 1"):
    """Official style: blank line, label beneath. Date ____ with no colon. No extra rule."""
    c.setStrokeColorRGB(0, 0, 0)
    c.setLineWidth(0.5)
    c.line(0.5*inch, y, 3.5*inch, y)
    c.setFont("Times-Roman", 8)
    c.drawString(0.5*inch, y - 0.14*inch, f"Signature of {debtor_label}")
    c.drawString(5.0*inch, y - 0.14*inch, "Date")
    c.setFont("Times-Roman", 7)
    c.drawString(5.4*inch, y - 0.14*inch, "________________")
    c.drawString(5.0*inch, y - 0.28*inch, "MM / DD / YYYY")
    return y - 0.5*inch


def require_yes_no(answers, key):
    """Return 'yes' or 'no'. Raise if missing or not exactly yes/no.
    A missing answer must not print as a sworn No.
    """
    if key not in answers:
        raise ValueError(f"Missing required answer: {key}")
    val = answers[key]
    if val not in ("yes", "no"):
        raise ValueError(f"{key} must be 'yes' or 'no', got {val!r}")
    return val


def draw_checkbox(c, x, y, checked):
    """Draw a checkbox. Never use font glyphs — Times-Bold has no ☐/☑.
    x, y is the baseline of the adjacent text.
    """
    size = 8
    c.setStrokeColorRGB(0, 0, 0)
    c.setLineWidth(0.6)
    c.rect(x, y - 1, size, size, fill=0, stroke=1)
    if checked:
        c.setLineWidth(1.0)
        c.line(x + 1.5, y + 1, x + size - 1.5, y + size - 2)
        c.line(x + 1.5, y + size - 2, x + size - 1.5, y + 1)
    return size + 4  # width consumed, so caller can place label after


def draw_check_label(c, x, y, checked, label):
    """Draw a checkbox and its label. Returns nothing; caller manages y."""
    draw_checkbox(c, x, y, checked)
    c.drawString(x + 12, y, label)


def draw_caption_101(c, answers):
    """Form 101 caption. No Debtor 1/2 lines. Chapter choice is in the caption area.
    """
    box_left = 0.5*inch
    box_right = 4.4*inch
    box_top = 10.7*inch
    box_bottom = 8.6*inch
    c.setStrokeColorRGB(0, 0, 0)
    c.setLineWidth(0.8)
    c.rect(box_left, box_bottom, box_right - box_left, box_top - box_bottom)
    bar_h = 0.28*inch
    c.setFillColorRGB(0, 0, 0)
    c.rect(box_left, box_top - bar_h, box_right - box_left, bar_h, fill=1, stroke=0)
    c.setFillColorRGB(1, 1, 1)
    c.setFont("Times-Bold", 8)
    c.drawString(box_left + 6, box_top - bar_h + 6, "Fill in this information to identify your case:")
    c.setFillColorRGB(0, 0, 0)

    district = answers.get("meta.district", "Eastern")
    state = answers.get("meta.state", "Virginia")
    c.setFont("Times-Roman", 9)
    c.drawString(box_left + 6, 10.1*inch, "United States Bankruptcy Court for the:")
    c.drawString(box_left + 6, 9.85*inch, f"{district} District of {state}")
    c.drawString(box_left + 6, 9.3*inch, "Case number (If known):")
    c.drawString(box_left + 6, 9.05*inch, answers.get("meta.case_number", ""))

    # Chapter choice to the right of the box
    chapter = answers.get("meta.chapter", "7")
    c.setFont("Times-Roman", 8)
    c.drawString(4.6*inch, 10.2*inch, "Chapter you are filing under:")
    draw_check_label(c, 4.6*inch, 9.95*inch, chapter == "7", "Chapter 7")
    draw_check_label(c, 4.6*inch, 9.75*inch, chapter == "11", "Chapter 11")
    draw_check_label(c, 4.6*inch, 9.55*inch, chapter == "12", "Chapter 12")
    draw_check_label(c, 4.6*inch, 9.35*inch, chapter == "13", "Chapter 13")

    raw = answers.get("meta.amended", "no")
    if raw not in ("yes", "no"):
        raise ValueError(f"meta.amended must be 'yes' or 'no', got {raw!r}")
    draw_check_label(c, 6.3*inch, 10.2*inch, raw == "yes", "Check if this is an")
    c.drawString(6.3*inch + 12, 10.02*inch, "amended filing")

    c.setFont("Times-Bold", 12)
    c.drawString(0.5*inch, 8.2*inch, "Official Form 101")
    c.setFont("Times-Bold", 10)
    c.drawString(0.5*inch, 7.9*inch, "Voluntary Petition for Individuals Filing for Bankruptcy")
    c.setFont("Times-Roman", 8)
    c.drawRightString(7.9*inch, 7.9*inch, "12/26")
    return 7.5*inch


def draw_caption_122a1(c, answers):
    """Form 122A-1 caption. Shared box plus the three presumption-of-abuse boxes.
    """
    y = draw_shared_caption(
        c, answers,
        title="Chapter 7 Statement of Your Current Monthly Income",
        revision="12/19",
        form_code="122A-1"
    )
    # Presumption boxes to the right of the caption
    c.setFont("Times-Roman", 7)
    c.drawString(5.9*inch, 9.7*inch, "Check one box only as directed:")
    draw_check_label(c, 5.9*inch, 9.5*inch, False, "1. There is no presumption of abuse.")
    draw_check_label(c, 5.9*inch, 9.25*inch, False, "2. The calculation will be made")
    c.drawString(5.9*inch + 12, 9.08*inch, "under Form 122A-2.")
    draw_check_label(c, 5.9*inch, 8.85*inch, False, "3. The Means Test does not apply")
    c.drawString(5.9*inch + 12, 8.68*inch, "now because of qualified military")
    c.drawString(5.9*inch + 12, 8.51*inch, "service.")
    return y


def draw_caption_ij(c, answers, title, form_code):
    """Schedule I / J caption. Same box as shared, plus chapter 13 supplement option.
    """
    y = draw_shared_caption(c, answers, title, "12/15", form_code)
    # Extra option under the amended-filing checkbox
    c.setFont("Times-Roman", 8)
    draw_check_label(c, 5.9*inch, 9.85*inch, False, "A supplement showing postpetition")
    c.drawString(5.9*inch + 12, 9.67*inch, "chapter 13 income as of:")
    return y


def draw_later_page_header(c, answers, form_code, page_label):
    """Name and case number header for pages after page 1.
    Official forms repeat the debtor name and case number on continuation pages.
    Returns y where the body should resume.
    """
    d1 = f"{answers.get('debtor1.first_name','')} {answers.get('debtor1.middle_name','')} {answers.get('debtor1.last_name','')}".strip()
    case = answers.get("meta.case_number", "")
    c.setFont("Times-Roman", 8)
    c.drawString(0.5*inch, 10.6*inch, f"Debtor 1: {d1}")
    c.drawString(0.5*inch, 10.4*inch, f"Case number: {case}" if case else "Case number: (if known)")
    c.drawRightString(7.9*inch, 10.6*inch, f"Official Form {form_code}")
    c.drawRightString(7.9*inch, 10.4*inch, page_label)
    c.setStrokeColorRGB(0, 0, 0)
    c.setLineWidth(0.4)
    c.line(0.5*inch, 10.25*inch, 7.9*inch, 10.25*inch)
    return 10.0*inch


def draw_shared_caption(c, answers, title, revision, form_code):
    """Shared caption. Boxed style matching official form header.
    Returns y position after the caption block (body starts here).
    """
    # Box
    box_left = 0.5*inch
    box_right = 5.6*inch
    box_top = 10.7*inch
    box_bottom = 8.15*inch
    c.setStrokeColorRGB(0, 0, 0)
    c.setLineWidth(0.8)
    c.rect(box_left, box_bottom, box_right - box_left, box_top - box_bottom)

    # Black bar
    bar_h = 0.28*inch
    c.setFillColorRGB(0, 0, 0)
    c.rect(box_left, box_top - bar_h, box_right - box_left, bar_h, fill=1, stroke=0)
    c.setFillColorRGB(1, 1, 1)
    c.setFont("Times-Bold", 8)
    c.drawString(box_left + 6, box_top - bar_h + 6, "Fill in this information to identify your case:")
    c.setFillColorRGB(0, 0, 0)

    # Debtor 1
    d1_first = answers.get("debtor1.first_name", "")
    d1_middle = answers.get("debtor1.middle_name", "")
    d1_last = answers.get("debtor1.last_name", "")
    c.setFont("Times-Roman", 9)
    c.drawString(box_left + 6, 10.2*inch, "Debtor 1")
    c.setFont("Times-Roman", 10)
    c.drawString(box_left + 70, 10.2*inch, f"{d1_first}  {d1_middle}  {d1_last}".strip())
    c.setFont("Times-Roman", 7)
    c.drawString(box_left + 70, 10.02*inch, "First Name          Middle Name          Last Name")

    # Debtor 2
    c.setFont("Times-Roman", 9)
    c.drawString(box_left + 6, 9.7*inch, "Debtor 2")
    c.setFont("Times-Roman", 7)
    c.drawString(box_left + 6, 9.52*inch, "(Spouse, if filing)")
    c.drawString(box_left + 70, 9.52*inch, "First Name          Middle Name          Last Name")

    # Court and case number
    district = answers.get("meta.district", "Eastern")
    state = answers.get("meta.state", "Virginia")
    c.setFont("Times-Roman", 8)
    c.drawString(box_left + 6, 9.2*inch, "United States Bankruptcy Court for the:")
    c.drawString(box_left + 6, 8.98*inch, f"{district} District of {state}")
    c.drawString(box_left + 6, 8.55*inch, "Case number")
    c.drawString(box_left + 80, 8.55*inch, answers.get("meta.case_number", ""))
    c.setFont("Times-Roman", 7)
    c.drawString(box_left + 6, 8.35*inch, "(If known)")

    # Amended filing checkbox (to the right of the box). Drawn, not a glyph.
    raw = answers.get("meta.amended", "no")
    if raw not in ("yes", "no"):
        raise ValueError(f"meta.amended must be 'yes' or 'no', got {raw!r}")
    amended = raw == "yes"
    c.setFont("Times-Roman", 8)
    draw_checkbox(c, 5.9*inch, 10.3*inch, amended)
    c.drawString(5.9*inch + 12, 10.3*inch, "Check if this is an")
    c.drawString(5.9*inch + 12, 10.12*inch, "amended filing")

    # Form title below the box
    c.setFont("Times-Bold", 12)
    c.drawString(0.5*inch, 7.75*inch, f"Official Form {form_code}")
    c.setFont("Times-Bold", 10)
    c.drawString(0.5*inch, 7.45*inch, title)
    c.setFont("Times-Roman", 8)
    c.drawRightString(7.9*inch, 7.45*inch, revision)
    return 7.05*inch


def draw_form_101_page1(c, answers):
    """Minimal Form 101 page 1 caption + Part 1 start. Expand as wording lock is wired."""
    c.setFont("Times-Roman", 9)
    c.drawString(0.75*inch, 10.5*inch, "Fill in this information to identify your case:")
    c.drawString(0.75*inch, 10.2*inch, "United States Bankruptcy Court for the:")
    district = answers.get("meta.district", "Eastern")
    state = answers.get("meta.state", "Virginia")
    c.drawString(0.75*inch, 9.9*inch, f"{district} District of {state}")
    c.drawString(0.75*inch, 9.5*inch, "Official Form 101")
    c.drawString(0.75*inch, 9.3*inch, "Voluntary Petition for Individuals Filing for Bankruptcy")
    c.drawRightString(7.75*inch, 9.3*inch, "12/26")
    y = guard_block(c, answers, y, "101")
    c.drawString(0.75*inch, 8.8*inch, "Part 1: Identify Yourself")
    # Debtor 1 name from answers (example keys; real mapping later)
    d1_first = answers.get("debtor1.first_name", "")
    d1_last = answers.get("debtor1.last_name", "")
    c.drawString(1.5*inch, 8.2*inch, f"1. Your full name")
    c.drawString(2.5*inch, 8.0*inch, f"{d1_first} {d1_last}".strip() or "[from answers]")
    c.drawString(0.75*inch, 0.5*inch, "Official Form 101  Voluntary Petition for Individuals Filing for Bankruptcy  page 1")

def draw_form_108(c, answers):
    """Form 108 — drawn from 108_sequence.json (locked).

    Every piece of official text is read from the sequence file and drawn in the
    file's order. Nothing is typed here except answers, the continuation-page
    header and the footer. Page 1 carries the caption, the instructions and Part 1;
    page 2 carries Part 2, Part 3 and the signature lines.

    Answer keys (no others)
      meta.case_number      text or blank
      meta.amended_filing   the amended-filing box: 'yes' / 'no' (or true / false);
                            absent means not checked
      d.answer              'no' or 'yes' (control only; never drawn)
      d.claims              list, only when d.answer is 'yes' (1 to 3 items, filled
                            into the 3 printed Part 1 frames in list order). Must be
                            absent or empty when d.answer is 'no'. Each item:
                              party_id           party object (see below); the name is drawn
                              intention          'surrender', 'redeem', 'reaffirm' or 'explain'
                              intention_explain  text; required when intention is 'explain',
                                                 must be absent otherwise
                              exempt             'no' or 'yes'
      g.answer              'no' or 'yes' (control only; never drawn)
      g.contracts           list, only when g.answer is 'yes' (1 to 2 items, filled
                            into the 2 printed Part 2 frames in list order). Must be
                            absent or empty when g.answer is 'no'. Each item:
                              party_id           party object; the name is drawn
                              contract_kind      text (description of leased property)
                              assume_lease       'no' or 'yes'

    Party resolution is the same fallback as 106G / 106H: there is no address book,
    so party_id must itself be the party object
        {"name": ..., "street": ..., "city": ..., "state": "VA", "zip": "20176"}
    All five parts are checked; only the name is drawn (Form 108 prints only the name).

    "Description of property securing debt:" has no key and is drawn blank.
    Signature and date lines are drawn blank.

    Refused (ValueError, nothing drawn): d.answer or g.answer not 'no'/'yes'; a
    Part 1 entry when d.answer is 'no'; a Part 2 entry when g.answer is 'no'; a
    drawn entry missing a required key or with a value outside its list;
    intention_explain present when intention is not 'explain', or missing when it
    is; any d.* / g.* key, entry key or party key not listed above. Also refused:
    'yes' with no entries; more entries than printed frames (3 / 2), because the
    separate-sheet layout is not defined; an answer too long for its space.
    Everything is read and checked before anything is drawn.
    """
    seq = json.loads(Path(__file__).parent.joinpath("108_sequence.json").read_text(encoding="utf-8"))
    blocks = {b["name"]: b for b in seq["blocks"]}
    foot = seq["footer"]

    def bad(msg):
        return ValueError(f"108_sequence.json {msg}; this function was not written for it.")

    # ---------------------------------------------------------------- sequence layout check
    names = [b["name"] for b in seq["blocks"]]
    if names != ["caption", "title", "part1", "part1_entries", "part2", "part2_entries", "part3", "signature"]:
        raise bad(f"has blocks {names}")
    cap_left = blocks["caption"]["columns"]["left"]
    cap_right = blocks["caption"]["columns"]["right"]
    title = blocks["title"]["items"]
    part1 = blocks["part1"]["items"]
    part2 = blocks["part2"]["items"]
    part3 = blocks["part3"]["items"]
    sig = blocks["signature"]["columns"]
    if (len(cap_left), len(cap_right), len(title), len(part1), len(part2), len(part3)) != (13, 1, 10, 5, 4, 2) \
            or cap_right[0].get("option", {}).get("id") != "amended" \
            or part1[1].get("n") != "1" or any("n" in it for it in part1[:1] + part1[2:] + part2 + part3) \
            or list(sig) != ["debtor1", "debtor2"] or [len(v) for v in sig.values()] != [3, 3]:
        raise bad("does not have the caption / title / Part 1 / Part 2 / Part 3 / signature layout")

    INTENTS = ["surrender", "redeem", "reaffirm", "explain"]

    def frames(name, cols_want, shape, ids):
        """The labels of each printed entry frame of one entry block, as the file lists them."""
        b = blocks[name]
        cols = b["columns"]
        if list(cols) != cols_want:
            raise bad(f"block {name!r} does not have the columns {cols_want}")
        shown = int(b["repeat"]["rows_shown"])
        out = []
        for r in range(1, shown + 1):
            fr = {k: [it for it in cols[k] if it.get("row") == r] for k in cols_want}
            if [len(fr[k]) for k in cols_want] != shape:
                raise bad(f"block {name!r} frame {r} does not have the entry labels")
            for k, want_ids in ids(r).items():
                if [it.get("option", {}).get("id") for it in fr[k]] != want_ids:
                    raise bad(f"block {name!r} frame {r} column {k} does not have the options {want_ids}")
            out.append(fr)
        if sum(len(v) for v in cols.values()) != shown * sum(shape):
            raise bad(f"block {name!r} has labels outside its {shown} frames")
        return out

    p1 = frames("part1_entries", ["col1", "col2", "col3"], [2, 4, 2],
                lambda r: {"col2": [f"p1_e{r}_{k}" for k in INTENTS],
                           "col3": [f"p1_e{r}_exempt_no", f"p1_e{r}_exempt_yes"]})
    p2 = frames("part2_entries", ["col1", "col2"], [2, 2],
                lambda r: {"col2": [f"p2_e{r}_assume_no", f"p2_e{r}_assume_yes"]})
    for r, fr in enumerate(p1, 1):
        ex = fr["col2"][3]
        if ex.get("answer", {}).get("if_checked") != f"p1_e{r}_explain" or any("answer" in it for it in fr["col2"][:3]):
            raise bad(f"Part 1 frame {r} explain write-in is not tied to its explain box")
    SHOWN1, SHOWN2 = len(p1), len(p2)

    # ---------------------------------------------------------------- answers
    # Everything is read and checked before anything is drawn.
    KNOWN = {"d.answer", "d.claims", "g.answer", "g.contracts"}
    for key in sorted(k for k in answers if (k.startswith("d.") or k.startswith("g.")) and k not in KNOWN):
        raise ValueError(f"{key} is not a key this form uses (keys: {', '.join(sorted(KNOWN))}). Refusing to generate.")
    raw = answers.get("meta.amended_filing", "no")
    if raw in (True, "yes"):
        amended = True
    elif raw in (False, "no"):
        amended = False
    else:
        raise ValueError(f"meta.amended_filing must be 'yes' or 'no', got {raw!r}")
    checked = {"amended"} if amended else set()

    def words(v, what):
        if not isinstance(v, str) or not " ".join(v.split()):
            raise ValueError(f"Missing required answer: {what}")
        v = " ".join(v.split())
        try:
            v.encode("cp1252")
        except UnicodeEncodeError:
            raise ValueError(f"{what} has a character this renderer's font cannot print. Refusing to generate.")
        return v

    def one_of(e, key, allowed, what):
        if key not in e:
            raise ValueError(f"{what}: {key} is missing. Every drawn entry needs it. Refusing to generate.")
        if e[key] not in allowed:
            raise ValueError(f"{what}: {key} must be exactly one of {allowed}, got {e[key]!r}. Refusing to generate.")
        return e[key]

    PARTY_KEYS = {"name", "street", "city", "state", "zip"}

    def party(e, what):
        if "party_id" not in e or e["party_id"] is None:
            raise ValueError(f"{what}: party_id is missing. Every drawn entry needs a party. Refusing to generate.")
        p = e["party_id"]
        if not isinstance(p, dict):
            raise ValueError(f"{what}: party_id is {p!r}, but render_9009.py has no address book to resolve a "
                             f"reference. Give party_id as an object with {sorted(PARTY_KEYS)}. Refusing to generate.")
        extra_keys = sorted(set(p) - PARTY_KEYS)
        if extra_keys:
            raise ValueError(f"{what}: party_id has keys this form does not use: {', '.join(extra_keys)}. Refusing to generate.")
        state = words(p.get("state"), f"{what}: party_id state").upper()
        zipc = words(p.get("zip"), f"{what}: party_id zip")
        if not re.fullmatch(r"[A-Z]{2}", state):
            raise ValueError(f"{what}: party_id state must be the 2-letter abbreviation, got {state!r}")
        if not re.fullmatch(r"\d{5}(-\d{4})?", zipc):
            raise ValueError(f"{what}: party_id zip must be 12345 or 12345-6789, got {zipc!r}")
        words(p.get("street"), f"{what}: party_id street")
        words(p.get("city"), f"{what}: party_id city")
        return words(p.get("name"), f"{what}: party_id name")

    def entries(ctl, key, shown, item_keys, label):
        if ctl not in answers:
            raise ValueError(f"Missing required answer: {ctl}")
        a = answers[ctl]
        if a not in ("no", "yes"):
            raise ValueError(f"{ctl} must be exactly one of 'no' or 'yes', got {a!r}. Refusing to generate.")
        listed = answers.get(key)
        if listed is not None and not isinstance(listed, list):
            raise ValueError(f"{key} must be a list, got {type(listed).__name__}")
        if a == "no":
            if listed:
                raise ValueError(f"{key} has entries but {ctl} is 'no'. Refusing to generate.")
            return []
        if not listed:
            raise ValueError(f"{ctl} is 'yes' but {key} is empty or missing. A Yes needs at least one {label}. Refusing to generate.")
        if len(listed) > shown:
            raise ValueError(f"{key} has {len(listed)} items but the form prints {shown} frames. The separate-sheet "
                             f"layout for overflow is not defined (closed decision). Refusing to generate.")
        for i, e in enumerate(listed, 1):
            if not isinstance(e, dict):
                raise ValueError(f"{key} item {i} must be an object, got {type(e).__name__}")
            extra_keys = sorted(set(e) - item_keys)
            if extra_keys:
                raise ValueError(f"{key} item {i} has keys this form does not use: {', '.join(extra_keys)}. Refusing to generate.")
        return listed

    claims = []
    for i, e in enumerate(entries("d.answer", "d.claims", SHOWN1,
                                  {"party_id", "intention", "intention_explain", "exempt"}, "secured claim"), 1):
        what = f"d.claims item {i}"
        name = party(e, what)
        intent = one_of(e, "intention", INTENTS, what)
        exempt = one_of(e, "exempt", ["no", "yes"], what)
        if intent == "explain":
            if "intention_explain" not in e:
                raise ValueError(f"{what}: intention is 'explain' but intention_explain is missing. Refusing to generate.")
            explain = words(e["intention_explain"], f"{what}: intention_explain")
        else:
            if "intention_explain" in e:
                raise ValueError(f"{what}: intention_explain is given but intention is {intent!r}, not 'explain'. Refusing to generate.")
            explain = None
        claims.append({"name": name, "explain": explain, "n": i})
        checked |= {f"p1_e{i}_{intent}", f"p1_e{i}_exempt_{exempt}"}

    leases = []
    for i, e in enumerate(entries("g.answer", "g.contracts", SHOWN2,
                                  {"party_id", "contract_kind", "assume_lease"}, "personal property lease"), 1):
        what = f"g.contracts item {i}"
        name = party(e, what)
        if "contract_kind" not in e:
            raise ValueError(f"{what}: contract_kind is missing. Every drawn entry needs it. Refusing to generate.")
        kind = words(e["contract_kind"], f"{what}: contract_kind")
        assume = one_of(e, "assume_lease", ["no", "yes"], what)
        leases.append({"name": name, "kind": kind, "n": i})
        checked.add(f"p2_e{i}_assume_{assume}")

    # ---------------------------------------------------------------- layout
    FONT, BOLD, SIZE, LEAD = "Times-Roman", "Times-Bold", 8, 10
    ASIZES = (9, 8.5, 8, 7.5, 7)                 # answers: the largest of these that fits
    EL = 10.5                                    # row step inside an entry frame
    LEFT, TAB = 0.5*inch, 0.3*inch
    RIGHT = 7.9*inch
    FLOOR = 0.75*inch
    tx = LEFT + TAB
    # Part 1 columns. Gaps are wider than the test's 45 pt wrap band, so a word in one
    # column can never be read as the continuation of a wrapped label in the next.
    P1_C1E = 2.55*inch                           # end of creditor / property column
    P1_C2 = 3.05*inch                            # intention checkboxes
    P1_C2E = 6.25*inch                           # end of intention text and the explain write-in
    P1_C3 = 6.55*inch                            # exempt checkboxes
    P1_H1E, P1_H2E = 2.4*inch, 5.9*inch          # heading wrap widths (kept clear of the next heading's band)
    # Part 2 columns
    P2_C1E = 5.0*inch
    P2_C2 = 5.6*inch
    page = [1]
    PAGES = 2
    d1 = "  ".join(p for p in (answers.get("debtor1.first_name", ""), answers.get("debtor1.middle_name", ""), answers.get("debtor1.last_name", "")) if p)
    case = str(answers.get("meta.case_number", "") or "")
    name_labels = "          ".join(it["text"] for it in cap_left[2:5])

    def put(x, y, s, font=FONT, size=SIZE):
        if y < FLOOR:
            raise ValueError("Form 108 layout ran into the footer. Refusing to generate.")
        c.setFont(font, size)
        c.drawString(x, y, s)
        return x + c.stringWidth(s, font, size)

    def para(x, y, s, width, font=FONT, size=SIZE, lead=LEAD):
        """Wrapped official text. Returns (y of last row, x where the last row ends)."""
        end = x
        for i, row in enumerate(wrap_to_width(c, s, font, size, width)):
            if i:
                y -= lead
            end = put(x, y, row, font, size)
        return y, end

    def flow(x_first, x, y, s, x_end, what, max_rows):
        """An answer that starts after a label's colon and continues on the rows below
        at x, kept inside its column: the largest answer size at which it fits."""
        for size in ASIZES:
            rows, cur, width = [], "", x_end - x_first
            for w in s.split():
                t = f"{cur} {w}" if cur else w
                if c.stringWidth(t, FONT, size) <= width:
                    cur = t
                    continue
                if not cur:
                    break                                    # one word wider than the space
                rows.append(cur)
                cur, width = w, x_end - x
                if c.stringWidth(cur, FONT, size) > width:
                    break
            else:
                rows.append(cur)
                if len(rows) <= max_rows:
                    for k, row in enumerate(rows):
                        put(x_first if k == 0 else x, y - k * EL, row, FONT, size)
                    return
        raise ValueError(f"{what} is too long for its space on the form. Refusing to generate.")

    def rule(x0, x1, y, weight=0.4):
        c.setStrokeColorRGB(0, 0, 0)
        c.setLineWidth(weight)
        c.line(x0, y - 1.5, x1, y - 1.5)

    def option(x, y, it, width, lead=LEAD):
        draw_checkbox(c, x, y, it["option"]["id"] in checked)
        return para(x + 12, y, it["text"], width, lead=lead)

    def bullet(y, it):
        """Intro bullet: a graphic dot, never a text character."""
        c.setFillColorRGB(0, 0, 0)
        c.circle(tx + 2, y + 2.6, 1.3, stroke=0, fill=1)
        return para(tx + 10, y, it["text"], RIGHT - tx - 10)

    def part_label(y, it):
        rule(LEFT, RIGHT, y + 12, 1.2)
        y, _ = para(LEFT, y, it["text"], RIGHT - LEFT, BOLD, 10)
        return y

    def footer():
        c.setFont(FONT, 8)
        c.drawString(LEFT, 0.45*inch, foot["form_label"])
        c.drawString(2.4*inch, 0.45*inch, foot["title"])
        c.drawRightString(RIGHT, 0.45*inch, foot["page_format"].format(n=page[0], total=PAGES))

    def new_page():
        """Continuation header, drawn the same way as on 106C / 106D / 106G / 106Sum."""
        footer()
        c.showPage()
        page[0] += 1
        y = 10.6*inch
        put(LEFT, y, "Debtor 1")
        put(LEFT + 70, y, d1, FONT, 9)
        x = put(4.9*inch, y, "Case number (if known)")
        put(x + 6, y, case, FONT, 9)
        put(LEFT + 70, y - 10, name_labels, FONT, 7)
        rule(LEFT, RIGHT, y - 14)
        return 10.1*inch

    # ---------------------------------------------------------------- page 1: caption (same boxed style as 106C / 106D / 106G)
    box_left, box_right, box_top, box_bottom = LEFT, 5.6*inch, 10.7*inch, 8.15*inch
    c.setStrokeColorRGB(0, 0, 0)
    c.setLineWidth(0.8)
    c.rect(box_left, box_bottom, box_right - box_left, box_top - box_bottom)
    bar_h = 0.28*inch
    c.setFillColorRGB(0, 0, 0)
    c.rect(box_left, box_top - bar_h, box_right - box_left, bar_h, fill=1, stroke=0)
    c.setFillColorRGB(1, 1, 1)
    put(box_left + 6, box_top - bar_h + 6, cap_left[0]["text"], BOLD, 8)
    c.setFillColorRGB(0, 0, 0)
    put(box_left + 6, 10.2*inch, cap_left[1]["text"], FONT, 9)                 # Debtor 1
    put(box_left + 70, 10.2*inch, d1, FONT, 10)
    put(box_left + 70, 10.02*inch, name_labels, FONT, 7)
    put(box_left + 6, 9.7*inch, cap_left[5]["text"], FONT, 9)                  # Debtor 2 (blank)
    put(box_left + 6, 9.52*inch, cap_left[6]["text"], FONT, 7)
    put(box_left + 70, 9.52*inch, "          ".join(it["text"] for it in cap_left[7:10]), FONT, 7)
    put(box_left + 6, 9.2*inch, cap_left[10]["text"])                          # court
    put(box_left + 6, 8.98*inch, f"{answers.get('meta.district', 'Eastern')} District of {answers.get('meta.state', 'Virginia')}")
    put(box_left + 6, 8.55*inch, cap_left[11]["text"])                         # case number
    put(box_left + 80, 8.55*inch, case)
    put(box_left + 6, 8.35*inch, cap_left[12]["text"], FONT, 7)
    option(5.9*inch, 10.3*inch, cap_right[0], 1.1*inch)                        # amended box

    # ---------------------------------------------------------------- title and instructions
    put(LEFT, 7.75*inch, title[0]["text"], BOLD, 12)
    put(LEFT, 7.45*inch, title[1]["text"], BOLD, 10)
    c.setFont(FONT, 8)
    c.drawRightString(RIGHT, 7.45*inch, title[2]["text"])
    y, _ = para(LEFT, 7.2*inch, title[3]["text"], RIGHT - LEFT, BOLD)
    for it in title[4:6]:
        y, _ = bullet(y - LEAD - 1, it)
    for it in title[6:]:
        y, _ = para(LEFT, y - LEAD - 5, it["text"], RIGHT - LEFT)

    # ---------------------------------------------------------------- Part 1: label, line 1, column headings
    y = part_label(y - LEAD - 16, part1[0])
    y -= LEAD + 6
    put(LEFT, y, f"{part1[1]['n']}.", BOLD)
    y, _ = para(tx, y, part1[1]["text"], RIGHT - tx, BOLD)
    y -= LEAD + 8
    low = min(para(LEFT, y, part1[2]["text"], P1_H1E - LEFT, BOLD)[0],
              para(P1_C2, y, part1[3]["text"], P1_H2E - P1_C2, BOLD)[0],
              para(P1_C3, y, part1[4]["text"], RIGHT - P1_C3, BOLD)[0])
    rule(LEFT, RIGHT, low - 3, 0.6)
    y = low - 3

    # ---------------------------------------------------------------- Part 1 entry frames (always 3 printed; filled from d.claims)
    for r, fr in enumerate(p1):
        cl = claims[r] if r < len(claims) else None
        top = y - 12
        Y = lambda k: top - k * EL
        what = f"d.claims item {r + 1}"
        # col1: creditor's name (answer after the colon, may run to the row below), then the
        # property description label with two blank underlines (no key: drawn blank)
        x = put(LEFT, Y(0), fr["col1"][0]["text"])
        rule(x + 3, P1_C1E, Y(0))
        rule(LEFT, P1_C1E, Y(1))
        if cl:
            flow(x + 4, LEFT, Y(0), cl["name"], P1_C1E, f"{what}: party_id name", 2)
        dy, _ = para(LEFT, Y(2), fr["col1"][1]["text"], P1_C1E - LEFT)
        rule(LEFT, P1_C1E, dy - EL)
        rule(LEFT, P1_C1E, dy - 2 * EL)
        low1 = dy - 2 * EL
        # col2: the four intentions; the explain write-in follows its colon and the underline below
        yy = Y(0)
        for k, it in enumerate(fr["col2"]):
            if k:
                yy -= EL
            yy, xe = option(P1_C2, yy, it, P1_C2E - P1_C2 - 12, lead=EL)
        rule(xe + 3, P1_C2E, yy)
        rule(P1_C2 + 12, P1_C2E, yy - EL)
        if cl and cl["explain"]:
            flow(xe + 4, P1_C2 + 12, yy, cl["explain"], P1_C2E, f"{what}: intention_explain", 2)
        low2 = yy - EL
        # col3: exempt No / Yes
        yy = Y(0)
        for k, it in enumerate(fr["col3"]):
            yy, _ = option(P1_C3, yy - (EL if k else 0), it, RIGHT - P1_C3 - 12)
        y = min(low1, low2, yy) - 5
        rule(LEFT, RIGHT, y, 0.25)

    # ---------------------------------------------------------------- page 2: Part 2
    y = new_page()
    y = part_label(y - 6, part2[0])
    y, _ = para(LEFT, y - LEAD - 6, part2[1]["text"], RIGHT - LEFT)
    y -= LEAD + 8
    low = min(para(LEFT, y, part2[2]["text"], P2_C1E - LEFT, BOLD)[0],
              para(P2_C2, y, part2[3]["text"], RIGHT - P2_C2, BOLD)[0])
    rule(LEFT, RIGHT, low - 3, 0.6)
    y = low - 3

    for r, fr in enumerate(p2):
        ls = leases[r] if r < len(leases) else None
        top = y - 12
        Y = lambda k: top - k * EL
        what = f"g.contracts item {r + 1}"
        x = put(LEFT, Y(0), fr["col1"][0]["text"])
        rule(x + 3, P2_C1E, Y(0))
        rule(LEFT, P2_C1E, Y(1))
        if ls:
            flow(x + 4, LEFT, Y(0), ls["name"], P2_C1E, f"{what}: party_id name", 2)
        dy, xd = para(LEFT, Y(2), fr["col1"][1]["text"], P2_C1E - LEFT)
        rule(xd + 3, P2_C1E, dy)
        rule(LEFT, P2_C1E, dy - EL)
        if ls:
            flow(xd + 4, LEFT, dy, ls["kind"], P2_C1E, f"{what}: contract_kind", 2)
        yy = Y(0)
        for k, it in enumerate(fr["col2"]):
            yy, _ = option(P2_C2, yy - (EL if k else 0), it, RIGHT - P2_C2 - 12)
        y = min(dy - EL, yy) - 5
        rule(LEFT, RIGHT, y, 0.25)

    # ---------------------------------------------------------------- Part 3 and the signature lines (blank)
    y = part_label(y - LEAD - 16, part3[0])
    y, _ = para(LEFT, y - LEAD - 6, part3[1]["text"], RIGHT - LEFT)
    sy = y - 0.55*inch
    for col, x0 in (("debtor1", LEFT), ("debtor2", 4.4*inch)):
        s_cap, d_word, d_cap = sig[col]
        rule(x0, x0 + 3.0*inch, sy + 10, 0.5)                                   # signature underline
        put(x0, sy, s_cap["text"])
        xd = put(x0, sy - 0.35*inch, d_word["text"])
        rule(xd + 4, xd + 4 + 1.2*inch, sy - 0.35*inch, 0.5)                    # date underline
        put(xd + 4, sy - 0.35*inch - LEAD, d_cap["text"], FONT, 7)
    footer()
    if page[0] != PAGES:
        raise ValueError(f"Form 108 did not come out at {PAGES} page(s). Refusing to generate.")


def draw_form_106H(c, answers):
    """Form 106H — drawn from 106H_sequence.json (locked).

    Every piece of official text is read from the sequence file and drawn in the
    file's order. Nothing is typed here except answers, the continuation-page
    header and the footer. Entry numbers 3.1 ... 3.3, and the "3." of the
    Additional Page's "3._" label, are read from the sequence file too.

    Answer keys (no others)
      meta.case_number          text or blank
      meta.amended_filing       the amended-filing box: 'yes' / 'no' (or true / false);
                                absent means not checked
      h.has_codebtors           'no' or 'yes' (line 1; exactly one)
      h.codebtors               list, only when h.has_codebtors is 'yes' (1 to 11 items,
                                in the order they are to be numbered). Must be absent or
                                empty when h.has_codebtors is 'no'. Items 1-3 fill the
                                printed frames 3.1-3.3 on page 1; items 4-11 go on the
                                Additional Page as "3. 4" ... "3. 11". Each item is an
                                object with one key:
                                  party_id   the party (see below)
      cp.lived_in_cp_state_8y   'no' or 'yes' (line 2; exactly one)
      cp.spouse_lived_with_you  'no' or 'yes' (line 2a); required when line 2 is 'yes',
                                must be absent when line 2 is 'no'
      cp.state_name             text; required when line 2a is 'yes', absent otherwise
      cp.spouse_name            text; required when line 2a is 'yes', absent otherwise
      cp.spouse_address         {"street", "city", "state", "zip"}; required when line 2a
                                is 'yes', absent otherwise

    Party resolution: render_9009.py has no address book (same fallback as 106G), so
    party_id must itself be the party object:
        {"name": ..., "street": ..., "city": ..., "state": "VA", "zip": "20176"}
    state is the 2-letter abbreviation; zip is 12345 or 12345-6789.

    Column 2 (Schedule D / E/F / G boxes) is official text with no answer key, so the
    boxes are drawn unchecked and the line-number blanks are left empty.

    Refused (ValueError, nothing drawn): h.has_codebtors or cp.lived_in_cp_state_8y
    not 'no'/'yes'; any codebtor when line 1 is 'no'; line 1 'yes' with no codebtors;
    a codebtor missing party_id (or any part of the party's address); line 2a given
    when line 2 is 'no', or not 'no'/'yes' when line 2 is 'yes'; state, spouse name
    or spouse address given when line 2a is not 'yes', or missing when it is; any
    h.* / cp.* key, codebtor key, party key or address key not listed above; more
    than 11 codebtors (a further copy of the Additional Page is not in the sequence).
    Everything is read and checked before anything is drawn.
    """
    seq = json.loads(Path(__file__).parent.joinpath("106H_sequence.json").read_text(encoding="utf-8"))
    blocks = {b["name"]: b for b in seq["blocks"]}
    foot = seq["footer"]

    def bad(msg):
        return ValueError(f"106H_sequence.json {msg}; this function was not written for it.")

    names = [b["name"] for b in seq["blocks"]]
    if names != ["caption", "title", "line1", "line2", "line3", "line3_entries", "additional_page", "additional_entries"]:
        raise bad(f"has blocks {names}")
    cap_left = blocks["caption"]["columns"]["left"]
    cap_right = blocks["caption"]["columns"]["right"]
    title = blocks["title"]["items"]
    line1 = blocks["line1"]["items"]
    line2 = blocks["line2"]["items"]
    line3 = blocks["line3"]["items"]
    ap_head = blocks["additional_page"]["items"]
    if (len(cap_left), len(cap_right), len(title), len(line1), len(line2), len(line3), len(ap_head)) != (13, 1, 4, 3, 9, 4, 4) \
            or cap_right[0].get("option", {}).get("id") != "amended" \
            or "n" not in line1[0] or "n" not in line2[0] or "n" not in line3[0] \
            or [it.get("option", {}).get("id") for it in line1[1:]] != ["line1_no", "line1_yes"] \
            or [it.get("option", {}).get("id") for it in line2[1:5]] != ["line2_no", "line2_yes", "line2a_no", "line2a_yes"] \
            or any("option" in it for it in line2[5:]) \
            or line2[5]["text"].split()[0] != "." \
            or line2[7]["text"].split() != ["Number", "Street"] \
            or line2[8]["text"].split() != ["City", "State", "ZIP", "Code"] \
            or [it["text"] for it in line3[1:]] != [it["text"] for it in ap_head[1:]]:
        raise bad("does not have the caption / title / line 1 / line 2 / line 3 layout")

    def entry_table(name, num_pattern):
        """Labels of each entry of one codebtor block (Column 1) and its three schedule boxes (Column 2)."""
        b = blocks[name]
        cols = b["columns"]
        if list(cols) != ["col1", "col2"]:
            raise bad(f"block {name!r} does not have the col1 / col2 columns")
        rows = []
        for r in sorted({it["row"] for it in cols["col1"]}):
            its = [it for it in cols["col1"] if it.get("row") == r]
            if len(its) != 4 or [it["text"] for it in its[1:]] != ["Name", "Number Street", "City State ZIP Code"] \
                    or not re.fullmatch(num_pattern, its[0]["text"]) \
                    or any("answer" not in it for it in its[:3]) or "answer" in its[3]:
                raise bad(f"block {name!r} entry {r} does not have the entry labels")
            rows.append({"num": its[0], "name": its[1], "street": its[2], "city": its[3]})
        boxes = cols["col2"]
        if len(rows) != int(b["repeat"]["rows_shown"]) or len(boxes) != 3 * len(rows):
            raise bad(f"block {name!r} does not list {b['repeat']['rows_shown']} entries")
        for k, row in enumerate(rows):
            trio = boxes[3 * k:3 * k + 3]
            if any("option" not in it for it in trio) or len({it["option"]["group"] for it in trio}) != 1 \
                    or [it["text"] for it in trio] != ["Schedule D, line", "Schedule E/F, line", "Schedule G, line"]:
                raise bad(f"block {name!r} entry {k + 1} does not have the three schedule boxes")
            row["boxes"] = trio
        return rows

    page1 = entry_table("line3_entries", r"3\.\d")
    extra = entry_table("additional_entries", r"3\.")
    for rows in (page1, extra):
        for row in rows:
            if row["street"]["text"].split() != ["Number", "Street"] or row["city"]["text"].split() != ["City", "State", "ZIP", "Code"]:
                raise bad("entry captions changed")
    SHOWN1, SHOWN2 = len(page1), len(extra)
    MAX_CODEBTORS = SHOWN1 + SHOWN2

    # ---------------------------------------------------------------- answers
    # Everything is read and checked before anything is drawn.
    KNOWN = {"h.has_codebtors", "h.codebtors", "cp.lived_in_cp_state_8y", "cp.spouse_lived_with_you",
             "cp.state_name", "cp.spouse_name", "cp.spouse_address"}
    for key in sorted(k for k in answers if (k.startswith("h.") or k.startswith("cp.")) and k not in KNOWN):
        raise ValueError(f"{key} is not a key this form uses (keys: {', '.join(sorted(KNOWN))}). Refusing to generate.")
    raw = answers.get("meta.amended_filing", "no")
    if raw in (True, "yes"):
        amended = True
    elif raw in (False, "no"):
        amended = False
    else:
        raise ValueError(f"meta.amended_filing must be 'yes' or 'no', got {raw!r}")

    def yes_no(key):
        if key not in answers:
            raise ValueError(f"Missing required answer: {key}")
        v = answers[key]
        if v not in ("no", "yes"):
            raise ValueError(f"{key} must be exactly one of 'no' or 'yes', got {v!r}. Refusing to generate.")
        return v

    def words(v, what):
        if not isinstance(v, str) or not " ".join(v.split()):
            raise ValueError(f"Missing required answer: {what}")
        v = " ".join(v.split())
        try:
            v.encode("cp1252")
        except UnicodeEncodeError:
            raise ValueError(f"{what} has a character this renderer's font cannot print. Refusing to generate.")
        return v

    def city_line(p, what):
        state = words(p.get("state"), f"{what} state").upper()
        zipc = words(p.get("zip"), f"{what} zip")
        if not re.fullmatch(r"[A-Z]{2}", state):
            raise ValueError(f"{what} state must be the 2-letter abbreviation, got {state!r}")
        if not re.fullmatch(r"\d{5}(-\d{4})?", zipc):
            raise ValueError(f"{what} zip must be 12345 or 12345-6789, got {zipc!r}")
        return f"{words(p.get('city'), f'{what} city')}, {state} {zipc}"

    PARTY_KEYS = {"name", "street", "city", "state", "zip"}
    ADDRESS_KEYS = {"street", "city", "state", "zip"}

    def party(p, what):
        if p is None:
            raise ValueError(f"{what}: party_id is missing. Every drawn entry needs a party. Refusing to generate.")
        if not isinstance(p, dict):
            raise ValueError(f"{what}: party_id is {p!r}, but render_9009.py has no address book to resolve a "
                             f"reference. Give party_id as an object with {sorted(PARTY_KEYS)}. Refusing to generate.")
        extra_keys = sorted(set(p) - PARTY_KEYS)
        if extra_keys:
            raise ValueError(f"{what}: party_id has keys this form does not use: {', '.join(extra_keys)}. Refusing to generate.")
        return {"name": words(p.get("name"), f"{what}: party_id name"),
                "street": words(p.get("street"), f"{what}: party_id street"),
                "city": city_line(p, f"{what}: party_id")}

    # line 1 and line 3 entries
    l1 = yes_no("h.has_codebtors")
    listed = answers.get("h.codebtors")
    if listed is not None and not isinstance(listed, list):
        raise ValueError(f"h.codebtors must be a list, got {type(listed).__name__}")
    codebtors = []
    if l1 == "no":
        if listed:
            raise ValueError("h.codebtors has entries but h.has_codebtors is 'no'. A No answer draws no codebtor entries. Refusing to generate.")
    else:
        if not listed:
            raise ValueError("h.has_codebtors is 'yes' but h.codebtors is empty or missing. A Yes answer needs at least one codebtor. Refusing to generate.")
        if len(listed) > MAX_CODEBTORS:
            raise ValueError(f"h.codebtors has {len(listed)} items. This sequence covers {MAX_CODEBTORS} "
                             f"({SHOWN1} on page 1, {SHOWN2} on the Additional Page); a further copy of the "
                             f"Additional Page is not in it. Refusing to generate.")
        for i, e in enumerate(listed, 1):
            what = f"h.codebtors item {i}"
            if not isinstance(e, dict):
                raise ValueError(f"{what} must be an object, got {type(e).__name__}")
            extra_keys = sorted(set(e) - {"party_id"})
            if extra_keys:
                raise ValueError(f"{what} has keys this form does not use: {', '.join(extra_keys)}. Refusing to generate.")
            codebtors.append(dict(party(e.get("party_id"), what), n=i))
    first, rest = codebtors[:SHOWN1], codebtors[SHOWN1:]

    # line 2 and line 2a
    l2 = yes_no("cp.lived_in_cp_state_8y")
    SPOUSE_KEYS = ("cp.state_name", "cp.spouse_name", "cp.spouse_address")
    if l2 == "no":
        if "cp.spouse_lived_with_you" in answers:
            raise ValueError("cp.spouse_lived_with_you is given but line 2 (cp.lived_in_cp_state_8y) is 'no'. "
                             "Line 2a must be blank. Refusing to generate.")
        l2a = None
    else:
        l2a = yes_no("cp.spouse_lived_with_you")
    spouse = None
    if l2a == "yes":
        addr = answers.get("cp.spouse_address")
        if not isinstance(addr, dict):
            raise ValueError("Missing required answer: cp.spouse_address (an object with street, city, state, zip)")
        extra_keys = sorted(set(addr) - ADDRESS_KEYS)
        if extra_keys:
            raise ValueError(f"cp.spouse_address has keys this form does not use: {', '.join(extra_keys)}. Refusing to generate.")
        spouse = {"state_name": words(answers.get("cp.state_name"), "cp.state_name"),
                  "name": words(answers.get("cp.spouse_name"), "cp.spouse_name"),
                  "street": words(addr.get("street"), "cp.spouse_address street"),
                  "city": city_line(addr, "cp.spouse_address")}
    else:
        given = [k for k in SPOUSE_KEYS if k in answers]
        if given:
            raise ValueError(f"{', '.join(given)} given but line 2a is not 'yes' (cp.spouse_lived_with_you = {l2a!r}). "
                             "Nothing may be written there. Refusing to generate.")

    checked = {f"line1_{l1}", f"line2_{l2}"}
    if l2a:
        checked.add(f"line2a_{l2a}")
    if amended:
        checked.add("amended")

    # ---------------------------------------------------------------- layout
    FONT, BOLD, SIZE, LEAD = "Times-Roman", "Times-Bold", 8, 10
    CAP = 7                                      # captions under answer lines
    ASIZES = (9, 8.5, 8, 7.5, 7)                 # answers: the largest of these that fits
    EL = 9                                       # row step inside an entry (6 rows)
    LEFT, TAB = 0.5*inch, 0.3*inch
    RIGHT = 7.9*inch
    FLOOR = 0.75*inch
    tx = LEFT + TAB                              # line text, entry answer lines and their captions
    CX = 4.6*inch                                # Column 2: the creditor (schedule boxes)
    PEND = CX - 16                               # right end of Column 1
    PAGES = 1 + bool(rest)
    page = [1]
    d1 = "  ".join(p for p in (answers.get("debtor1.first_name", ""), answers.get("debtor1.middle_name", ""), answers.get("debtor1.last_name", "")) if p)
    case = str(answers.get("meta.case_number", "") or "")
    name_labels = "          ".join(it["text"] for it in cap_left[2:5])

    def put(x, y, s, font=FONT, size=SIZE):
        if y < FLOOR:
            raise ValueError("Form 106H layout ran into the footer. Refusing to generate.")
        c.setFont(font, size)
        c.drawString(x, y, s)
        return x + c.stringWidth(s, font, size)

    def para(x, y, s, width, font=FONT, size=SIZE, lead=LEAD):
        """Wrapped official text. Returns (y of last row, x where the last row ends)."""
        end = x
        for i, row in enumerate(wrap_to_width(c, s, font, size, width)):
            if i:
                y -= lead
            end = put(x, y, row, font, size)
        return y, end

    def answer(x, y, s, x_end, what):
        """An answer on one row, kept inside its space: the largest answer size at which it fits."""
        for size in ASIZES:
            if c.stringWidth(s, FONT, size) <= x_end - x:
                put(x, y, s, FONT, size)
                return
        raise ValueError(f"{what} is too long for its space on the form. Refusing to generate.")

    def rule(x0, x1, y, weight=0.4):
        c.setStrokeColorRGB(0, 0, 0)
        c.setLineWidth(weight)
        c.line(x0, y - 1.5, x1, y - 1.5)

    def option(x, y, it, width, lead=LEAD):
        draw_checkbox(c, x, y, it["option"]["id"] in checked)
        return para(x + 12, y, it["text"], width, lead=lead)

    def footer():
        c.setFont(FONT, 8)
        c.drawString(LEFT, 0.45*inch, foot["form_label"])
        c.drawString(2.4*inch, 0.45*inch, foot["title"])
        c.drawRightString(RIGHT, 0.45*inch, foot["page_format"].format(n=page[0], total=PAGES))

    def new_page():
        """Continuation header, drawn the same way as on 106C / 106D / 106G / 106Sum."""
        footer()
        c.showPage()
        page[0] += 1
        y = 10.6*inch
        put(LEFT, y, "Debtor 1")
        put(LEFT + 70, y, d1, FONT, 9)
        x = put(4.9*inch, y, "Case number (if known)")
        put(x + 6, y, case, FONT, 9)
        put(LEFT + 70, y - 10, name_labels, FONT, 7)
        rule(LEFT, RIGHT, y - 14)
        return 10.1*inch

    def address_block(x, top, labels, filled, x_end, what):
        """Three answer underlines, each with its official caption below:
        name / labels[0], street / labels[1] ("Number Street"), city-state-ZIP / labels[2]."""
        Y = lambda r: top - r * EL
        for r in (0, 2, 4):
            rule(x, x_end, Y(r))
        if filled:
            answer(x, Y(0), filled["name"], x_end, f"{what} name")
            answer(x, Y(2), filled["street"], x_end, f"{what} street")
            answer(x, Y(4), filled["city"], x_end, f"{what} city, state and ZIP")
        put(x, Y(1), labels[0], FONT, CAP)
        number, street = labels[1].split()
        put(x, Y(3), number, FONT, CAP)
        put(x + 50, Y(3), street, FONT, CAP)
        city, state, zip1, zip2 = labels[2].split()
        put(x, Y(5), city, FONT, CAP)
        put(x + 120, Y(5), state, FONT, CAP)
        put(x + 160, Y(5), f"{zip1} {zip2}", FONT, CAP)
        return Y(5)

    def headings(y, items):
        """Column 1 heading on the left, Column 2 heading on the right, then
        "Check all schedules that apply:" at the top of Column 2. Returns y under them."""
        put(LEFT, y, items[0]["text"], BOLD)
        put(CX, y, items[1]["text"], BOLD)
        y -= LEAD
        put(CX, y, items[2]["text"])
        rule(LEFT, RIGHT, y - 3, 0.6)
        return y - 3

    def entry(top, row, cb):
        """One codebtor frame on a fixed 6-row grid. Column 1: number + name, Name, street,
        Number Street, city/state/ZIP, City State ZIP Code. Column 2: the three schedule boxes,
        unchecked, each with a blank line-number underline. cb is None for an unused frame."""
        Y = lambda r: top - 12 - r * EL
        what = f"h.codebtors item {cb['n']}: party_id" if cb else ""
        x = put(LEFT, Y(0), row["num"]["text"], BOLD)
        if row["num"]["text"] == "3.":                       # Additional Page: "3." then the entry number
            x = put(x + 4, Y(0), str(cb["n"]), BOLD)
        nx = max(tx, x + 6)
        rule(nx, PEND, Y(0))
        if cb:
            answer(nx, Y(0), cb["name"], PEND, f"{what} name")
        put(tx, Y(1), row["name"]["text"], FONT, CAP)
        rule(tx, PEND, Y(2))
        rule(tx, PEND, Y(4))
        if cb:
            answer(tx, Y(2), cb["street"], PEND, f"{what} street")
            answer(tx, Y(4), cb["city"], PEND, f"{what} city, state and ZIP")
        number, street = row["street"]["text"].split()
        put(tx, Y(3), number, FONT, CAP)
        put(tx + 50, Y(3), street, FONT, CAP)
        city, state, zip1, zip2 = row["city"]["text"].split()
        put(tx, Y(5), city, FONT, CAP)
        put(tx + 120, Y(5), state, FONT, CAP)
        put(tx + 160, Y(5), f"{zip1} {zip2}", FONT, CAP)
        for r, it in zip((0, 2, 4), row["boxes"]):          # Column 2: no key collects these; unchecked, blank
            _, end = option(CX, Y(r), it, RIGHT - CX - 12)
            rule(end + 4, end + 40, Y(r))
        rule(LEFT, RIGHT, Y(5) - 4, 0.25)
        return Y(5) - 4

    # ---------------------------------------------------------------- page 1: caption (same boxed style as 106C / 106D / 106G / 106Sum)
    box_left, box_right, box_top, box_bottom = LEFT, 5.6*inch, 10.7*inch, 8.15*inch
    c.setStrokeColorRGB(0, 0, 0)
    c.setLineWidth(0.8)
    c.rect(box_left, box_bottom, box_right - box_left, box_top - box_bottom)
    bar_h = 0.28*inch
    c.setFillColorRGB(0, 0, 0)
    c.rect(box_left, box_top - bar_h, box_right - box_left, bar_h, fill=1, stroke=0)
    c.setFillColorRGB(1, 1, 1)
    put(box_left + 6, box_top - bar_h + 6, cap_left[0]["text"], BOLD, 8)
    c.setFillColorRGB(0, 0, 0)
    put(box_left + 6, 10.2*inch, cap_left[1]["text"], FONT, 9)                 # Debtor 1
    put(box_left + 70, 10.2*inch, d1, FONT, 10)
    put(box_left + 70, 10.02*inch, name_labels, FONT, 7)
    put(box_left + 6, 9.7*inch, cap_left[5]["text"], FONT, 9)                  # Debtor 2 (blank)
    put(box_left + 6, 9.52*inch, cap_left[6]["text"], FONT, 7)
    put(box_left + 70, 9.52*inch, "          ".join(it["text"] for it in cap_left[7:10]), FONT, 7)
    put(box_left + 6, 9.2*inch, cap_left[10]["text"])                          # court
    put(box_left + 6, 8.98*inch, f"{answers.get('meta.district', 'Eastern')} District of {answers.get('meta.state', 'Virginia')}")
    put(box_left + 6, 8.55*inch, cap_left[11]["text"])                         # case number
    put(box_left + 80, 8.55*inch, case)
    put(box_left + 6, 8.35*inch, cap_left[12]["text"], FONT, 7)
    option(5.9*inch, 8.45*inch, cap_right[0], 1.1*inch)                        # amended box, bottom right of caption

    put(LEFT, 7.75*inch, title[0]["text"], BOLD, 12)
    put(LEFT, 7.45*inch, title[1]["text"], BOLD, 10)
    c.setFont(FONT, 8)
    c.drawRightString(RIGHT, 7.45*inch, title[2]["text"])
    y, _ = para(LEFT, 7.22*inch, title[3]["text"], RIGHT - LEFT)

    # ---------------------------------------------------------------- line 1
    y -= LEAD + 4
    put(LEFT, y, f"{line1[0]['n']}.", BOLD)
    y, _ = para(tx, y, line1[0]["text"], RIGHT - tx, BOLD)
    for it in line1[1:]:
        y, _ = option(tx, y - LEAD - 1, it, RIGHT - tx - 12)

    # ---------------------------------------------------------------- line 2, line 2a, state, spouse name and address
    y -= LEAD + 4
    put(LEFT, y, f"{line2[0]['n']}.", BOLD)
    y, _ = para(tx, y, line2[0]["text"], RIGHT - tx, BOLD)
    for it in line2[1:3]:                                    # No. Go to line 3. / Yes. Did your spouse ...
        y, _ = option(tx, y - LEAD - 1, it, RIGHT - tx - 12)
    ix = tx + 18                                             # line 2a, indented under line 2 Yes
    y, _ = option(ix, y - LEAD - 1, line2[3], RIGHT - ix - 12)   # No
    y, end = option(ix, y - LEAD - 1, line2[4], RIGHT - ix - 12) # Yes. In which community state ...
    sx = end + 6                                             # state blank on the same line as the Yes question
    s_end = sx + 0.9*inch
    rule(sx, s_end, y)
    if spouse:
        answer(sx, y, spouse["state_name"], s_end - 2, "cp.state_name")
    put(s_end + 4, y, line2[5]["text"])                      # . Fill in the name ... on the same line, after the blank
    address_block(ix + 12, y - LEAD - 1, [line2[6]["text"], line2[7]["text"], line2[8]["text"]],
                  spouse, ix + 12 + 3.2*inch, "cp.spouse")  # under the question text, not the checkbox
    y = y - LEAD - 1 - 5 * EL

    # ---------------------------------------------------------------- line 3, headings, frames 3.1-3.3 (always printed)
    y -= LEAD + 5
    put(LEFT, y, f"{line3[0]['n']}.", BOLD)
    y, _ = para(tx, y, line3[0]["text"], RIGHT - tx, BOLD)
    y = headings(y - LEAD - 4, line3[1:])
    for k, row in enumerate(page1):
        y = entry(y, row, first[k] if k < len(first) else None)

    # ---------------------------------------------------------------- Additional Page: 4th codebtor and later
    if rest:
        y = new_page()
        y, _ = para(LEFT, y, ap_head[0]["text"], RIGHT - LEFT, BOLD, 10)
        y = headings(y - LEAD - 8, ap_head[1:])
        for row, cb in zip(extra, rest):
            y = entry(y, row, cb)
    if page[0] != PAGES:
        raise ValueError(f"Form 106H did not come out at {PAGES} page(s). Refusing to generate.")
    footer()


def print_from_table(c, answers, form_key, title, form_code, y_start=9.0*inch):
    """Print every numbered line and key unnumbered text from a locked table."""
    import json
    from pathlib import Path
    table = json.loads(Path(__file__).parent.joinpath(f"{form_key}_lines.json").read_text())
    y = y_start
    c.setFont("Times-Roman", 7)
    for item in table.get("unnumbered", []):
        where = item.get("where", "")
        text = item["text"]
        if "intro" in where or "Part" in where or "heading" in where.lower() or item.get("check_output"):
            words = text.split()
            line = ""
            for w in words:
                if y < 0.8*inch:
                    c.showPage()
                    y = draw_later_page_header(c, answers, form_code, "continued")
                if len(line) + len(w) > 85:
                    c.drawString(0.5*inch, y, line)
                    y -= 0.12*inch
                    line = w
                else:
                    line = (line + " " + w).strip()
            if line:
                if y < 0.8*inch:
                    c.showPage()
                    y = draw_later_page_header(c, answers, form_code, "continued")
                c.drawString(0.5*inch, y, line)
                y -= 0.12*inch
            y -= 0.04*inch
    for row in table["lines"]:
        if row.get("where") == "caption":
            continue
        n, label = row["n"], row["label"]
        if y < 1.0*inch:
            c.showPage()
            y = draw_later_page_header(c, answers, form_code, "continued")
        c.setFont("Times-Roman", 7)
        full = f"{n}. {label}"
        words = full.split()
        line = ""
        for w in words:
            if len(line) + len(w) > 85:
                c.drawString(0.5*inch, y, line)
                y -= 0.12*inch
                line = w
            else:
                line = (line + " " + w).strip()
        if line:
            c.drawString(0.5*inch, y, line)
        y -= 0.14*inch
    return y


def draw_form_106Sum(c, answers):
    """Form 106Sum — drawn from 106Sum_sequence.json (locked).

    Every piece of official text is read from the sequence file and drawn in the
    file's order. Nothing is typed here except answers, line numbers, the + and $
    signs, and the continuation-page header, all of which are on the official
    form. The page breaks where the official form breaks: after line 5.

    Answer keys
      sum.line_1a, 1b, 2a, 3a, 3b, 4, 5     dollar amounts, always required
      sum.line_6                            'yes' or 'no'
      sum.line_7                            'consumer' or 'not_consumer' (when line 6 is yes)
      sum.line_8, 9a ... 9f                 dollar amounts, required when line 7 is consumer
    Lines 1c, "Your total liabilities" and 9g are computed from the sequence
    file's formulas; a stored total is never read.
    """
    seq = json.loads(Path(__file__).parent.joinpath("106Sum_sequence.json").read_text(encoding="utf-8"))
    blocks = {b["name"]: b for b in seq["blocks"]}
    foot = seq["footer"]
    cap_left = blocks["caption"]["columns"]["left"]
    cap_right = blocks["caption"]["columns"]["right"]
    title = blocks["title"]["items"]
    parts = [b for b in seq["blocks"] if b["name"] not in ("caption", "title")]
    if (len(cap_left), len(cap_right), len(title)) != (13, 1, 4) or "option" not in cap_right[0]:
        raise ValueError("106Sum_sequence.json does not have the caption/title layout this function was written for.")

    by_key, kids, opt = {}, {}, {cap_right[0]["option"]["id"]: cap_right[0]}
    for b in parts:
        for it in b["items"]:
            key = it.get("n") or it.get("id")
            if key:
                by_key[key] = it
            if "option" in it:
                opt[it["option"]["id"]] = it
            elif "parent" in it:
                kids.setdefault(it["parent"], []).append(it)
    for oid in ("amended", "l6_no", "l6_yes", "l7_consumer", "l7_not_consumer"):
        if oid not in opt:
            raise ValueError(f"106Sum_sequence.json has no option {oid!r}.")

    # ---------------------------------------------------------------- answers
    # Everything is read and checked before anything is drawn.
    raw = answers.get("meta.amended", "no")
    if raw not in ("yes", "no"):
        raise ValueError(f"meta.amended must be 'yes' or 'no', got {raw!r}")
    l6 = require_yes_no(answers, "sum.line_6")
    chapter = answers.get("meta.chapter")
    if chapter is not None and (str(chapter) in ("7", "11", "13")) != (l6 == "yes"):
        raise ValueError(f"sum.line_6 is {l6!r} but meta.chapter is {chapter!r}. Refusing to generate.")
    checked = {"l6_yes" if l6 == "yes" else "l6_no"}
    if raw == "yes":
        checked.add("amended")
    if l6 == "yes":
        l7 = answers.get("sum.line_7")
        if l7 not in ("consumer", "not_consumer"):
            raise ValueError(f"sum.line_7 must be 'consumer' or 'not_consumer' when sum.line_6 is 'yes', got {l7!r}")
        checked.add("l7_" + l7)

    def to_cents(key):
        """Whole cents. Raise if the key is missing or holds no number: never $0.00 by default."""
        if key not in answers:
            raise ValueError(f"Missing required amount: {key}")
        v = answers[key]
        if isinstance(v, dict):
            try:
                return int(round(float(v.get("amount_cents"))))
            except (TypeError, ValueError):
                raise ValueError(f"Missing required amount: {key} has no amount_cents") from None
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise ValueError(f"Missing required amount: {key} is not a number, got {v!r}")
        return int(round(v * 100))

    def line_cents(key):
        own = f"sum.line_{key}"
        if key == "4" and "i.line_12" in answers:                              # copied from Schedule I line 12
            v = to_cents("i.line_12")
            if own in answers and to_cents(own) != v:
                raise ValueError("sum.line_4 does not match Schedule I line 12 (i.line_12). Refusing to generate.")
            return v
        return to_cents(own)

    def live(it):
        """False for a line that is left blank because its option is not checked."""
        cond = it.get("answer", {}).get("if_checked")
        return not cond or cond in checked

    targets = [f.split("=")[0].strip() for f in seq["formulas"]]
    cents = {}
    for b in parts:
        for it in b["items"]:
            key = it.get("n") or it.get("id")
            if key and key not in targets and it.get("answer", {}).get("kind") == "money" and live(it):
                cents[key] = line_cents(key)
    for f in seq["formulas"]:
        target, expr = [s.strip() for s in f.split("=")]
        if target not in by_key:
            raise ValueError(f"106Sum_sequence.json formula target {target!r} is not a line on the form.")
        if not live(by_key[target]):
            continue
        total = 0
        for sign, n, optional in re.findall(r"([+-]?)\s*(\w+)(\??)", expr):
            if n not in cents and not optional:
                raise ValueError(f"Line {target} needs line {n}")
            total += (-1 if sign == "-" else 1) * cents.get(n, 0)
        cents[target] = total

    # ---------------------------------------------------------------- layout
    FONT, BOLD, SIZE, LEAD = "Times-Roman", "Times-Bold", 8, 11
    LEFT, SUB, TAB = 0.5*inch, 0.72*inch, 0.3*inch
    RIGHT = 7.9*inch
    COLX = 6.5*inch                              # amount column: headings and the + sign start here
    FLOOR = 0.75*inch
    PAGES = 2                                    # fixed: the form always breaks once, after line 5
    page = [1]
    d1 = "  ".join(p for p in (answers.get("debtor1.first_name", ""), answers.get("debtor1.middle_name", ""), answers.get("debtor1.last_name", "")) if p)
    case = str(answers.get("meta.case_number", ""))
    name_labels = "          ".join(it["text"] for it in cap_left[2:5])

    def put(x, y, s, font=FONT, size=SIZE):
        if y < FLOOR:
            raise ValueError("Form 106Sum layout ran into the footer. Refusing to generate.")
        c.setFont(font, size)
        c.drawString(x, y, s)
        return x + c.stringWidth(s, font, size)

    def para(x, y, s, width, font=FONT, size=SIZE):
        """Wrapped text. Returns (y of last row, x where the last row ends)."""
        end = x
        for i, row in enumerate(wrap_to_width(c, s, font, size, width)):
            if i:
                y -= LEAD
            end = put(x, y, row, font, size)
        return y, end

    def rule(x0, x1, y):
        c.setStrokeColorRGB(0, 0, 0)
        c.setLineWidth(0.4)
        c.line(x0, y - 1.5, x1, y - 1.5)

    def option(x, y, oid, width):
        draw_checkbox(c, x, y, oid in checked)
        return para(x + 12, y, opt[oid]["text"], width)

    def part_heading(y, text):
        label, _, rest = text.partition(": ")
        c.setFillColorRGB(0, 0, 0)
        c.rect(LEFT, y - 3, 0.6*inch, 12, fill=1, stroke=0)
        c.setFillColorRGB(1, 1, 1)
        put(LEFT + 5, y, label + ":", BOLD, 9)
        c.setFillColorRGB(0, 0, 0)
        put(LEFT + 0.75*inch, y, rest, BOLD, 9)
        rule(LEFT, RIGHT, y - 3)
        return y - LEAD - 6

    def footer():
        draw_footer(c, foot["form_label"].replace("Official Form ", ""), foot["title"], page[0], PAGES)
        c.setFont(FONT, 8)

    def new_page():
        footer()
        c.showPage()
        page[0] += 1
        y = 10.6*inch
        put(LEFT, y, cap_left[1]["text"])
        put(LEFT + 70, y, d1, FONT, 9)
        x = put(4.9*inch, y, "Case number (if known)")
        put(x + 6, y, case, FONT, 9)
        put(LEFT + 70, y - 10, name_labels, FONT, 7)
        rule(LEFT, RIGHT, y - 14)
        return 10.1*inch

    def amount(y, key, sign=None):
        """The dollar amount for one line, or a blank rule when the line is not filled in."""
        if key not in cents:
            rule(COLX + 12, RIGHT, y)
            return
        if sign:
            put(COLX, y, sign)
        v = cents[key]
        text = ("-" if v < 0 else "") + f"${abs(v) / 100:,.2f}"
        if RIGHT - c.stringWidth(text, FONT, 9) < COLX + 10:
            raise ValueError(f"The amount on line {key} is too wide for its column. Refusing to generate.")
        c.setFont(FONT, 9)
        c.drawRightString(RIGHT, y, text)

    # ---------------------------------------------------------------- page 1: caption
    box_left, box_right, box_top, box_bottom = LEFT, 5.6*inch, 10.7*inch, 8.15*inch
    c.setStrokeColorRGB(0, 0, 0)
    c.setLineWidth(0.8)
    c.rect(box_left, box_bottom, box_right - box_left, box_top - box_bottom)
    bar_h = 0.28*inch
    c.setFillColorRGB(0, 0, 0)
    c.rect(box_left, box_top - bar_h, box_right - box_left, bar_h, fill=1, stroke=0)
    c.setFillColorRGB(1, 1, 1)
    put(box_left + 6, box_top - bar_h + 6, cap_left[0]["text"], BOLD, 8)
    c.setFillColorRGB(0, 0, 0)
    put(box_left + 6, 10.2*inch, cap_left[1]["text"], FONT, 9)                 # Debtor 1
    put(box_left + 70, 10.2*inch, d1, FONT, 10)
    put(box_left + 70, 10.02*inch, name_labels, FONT, 7)
    put(box_left + 6, 9.7*inch, cap_left[5]["text"], FONT, 9)                  # Debtor 2 (blank)
    put(box_left + 6, 9.52*inch, cap_left[6]["text"], FONT, 7)
    put(box_left + 70, 9.52*inch, "          ".join(it["text"] for it in cap_left[7:10]), FONT, 7)
    put(box_left + 6, 9.2*inch, cap_left[10]["text"])                          # court
    put(box_left + 6, 8.98*inch, f"{answers.get('meta.district', 'Eastern')} District of {answers.get('meta.state', 'Virginia')}")
    put(box_left + 6, 8.55*inch, cap_left[11]["text"])                         # case number
    put(box_left + 80, 8.55*inch, case)
    put(box_left + 6, 8.35*inch, cap_left[12]["text"], FONT, 7)
    option(5.9*inch, 10.3*inch, "amended", 1.1*inch)                           # amended box only on this form

    put(LEFT, 7.75*inch, title[0]["text"], BOLD, 12)
    put(LEFT, 7.45*inch, title[1]["text"], BOLD, 10)
    c.setFont(FONT, 8)
    c.drawRightString(RIGHT, 7.45*inch, title[2]["text"])
    y, _ = para(LEFT, 7.2*inch, title[3]["text"], RIGHT - LEFT)

    # ---------------------------------------------------------------- Parts 1-4
    # Items are drawn strictly in the sequence file's order.
    signs = {"3b": "+", "9f": "+"}
    tx = LEFT + TAB                              # where a main line's text, notes and options start
    for b in parts:
        items = b["items"]
        if b["name"] == "part4":                 # official page 2 starts at Part 4
            y = part_heading(new_page(), items[0]["text"])
        else:
            y = part_heading(y - LEAD - 8, items[0]["text"])
        waiting, in_heads = None, False          # a line whose amount sits on its note's row; inside a column heading
        for it in items[1:]:
            n, key = it.get("n"), it.get("n") or it.get("id")
            has_amount = it.get("answer", {}).get("kind") == "money"
            heading = not ("option" in it or "parent" in it or n or has_amount)
            if "option" in it:
                y, _ = option(tx, y - LEAD - 2, it["option"]["id"], RIGHT - tx - 12)
            elif "parent" in it:
                p = it["parent"]
                y, _ = para(tx, y - LEAD, it["text"], (COLX - 14 if p == waiting else RIGHT) - tx)
                if p == waiting and it is kids[p][-1]:
                    amount(y, p, signs.get(p))
                    waiting = None
            elif n:
                sub = n[-1].isalpha()
                x = SUB if sub else LEFT
                y -= LEAD + (3 if sub else 7)
                put(x, y, f"{n}.")
                y, _ = para(x + TAB, y, it["text"], (COLX - 14 if has_amount or sub else RIGHT) - x - TAB)
                if has_amount and kids.get(n):
                    waiting = n
                elif has_amount:
                    amount(y, n, signs.get(n))
            elif has_amount:                     # unnumbered total: label sits just left of its amount
                y -= LEAD + 5
                c.setFont(BOLD, SIZE)
                c.drawRightString(COLX - 14, y, it["text"])
                amount(y, key)
            else:                                # column heading over the amounts
                y -= LEAD + (0 if in_heads else 3)
                put(COLX, y, it["text"], FONT if in_heads else BOLD)
            in_heads = heading
        if waiting:
            raise ValueError(f"106Sum_sequence.json: line {waiting} has no row for its amount.")
    if page[0] != PAGES:
        raise ValueError("Form 106Sum did not come out at 2 pages. Refusing to generate.")
    footer()


def draw_form_106Dec(c, answers):
    """Form 106Dec — drawn from 106Dec_sequence.json (locked).

    Every piece of official text is read from the sequence file and drawn in the
    file's order. Nothing is typed here except answers and the footer (this is a
    one-page form, so there is no continuation-page header). The footer's
    "page {n}" is the sequence file's page_format, as written there.

    Answer keys (no others; any other key is refused)
      meta.case_number            text or blank
      meta.amended_filing         the amended-filing box: 'yes' / 'no' (or true / false);
                                  absent means not checked
      debtor.name.first           text (required)
      debtor.name.middle          text or blank
      debtor.name.last            text (required)
      debtor.name.suffix          text or blank; drawn after the last name when present
      preparer.paid_non_attorney  exactly one of 'no' or 'yes'
      preparer.non_attorney_name  text; required when paid_non_attorney is 'yes',
                                  must be absent when it is 'no'

    Debtor 2 is blank. The court line uses the shared caption source 106H uses
    (Eastern District of Virginia); no district key is taken here because none is
    on this form's key list. Signature and date lines are official text with no
    answer key: their underlines are drawn empty.

    Refused (ValueError, nothing drawn): paid_non_attorney missing or not 'no'/'yes';
    non_attorney_name present when 'no', or missing/blank when 'yes'; any key not
    listed above; any signature or date value; first or last name missing; a
    value that looks like a Social Security number; text the font cannot print or
    that does not fit its space. Everything is read and checked before anything
    is drawn.
    """
    seq = json.loads(Path(__file__).parent.joinpath("106Dec_sequence.json").read_text(encoding="utf-8"))
    blocks = {b["name"]: b for b in seq["blocks"]}
    foot = seq["footer"]

    def bad(msg):
        return ValueError(f"106Dec_sequence.json {msg}; this function was not written for it.")

    # ---------------------------------------------------------------- sequence shape
    names = [b["name"] for b in seq["blocks"]]
    if names != ["caption", "title", "sign_below", "signatures"]:
        raise bad(f"has blocks {names}")
    cap = blocks["caption"]["columns"]
    sig = blocks["signatures"].get("columns", {})
    if list(cap) != ["left", "right"] or list(sig) != ["left", "right"]:
        raise bad("does not have the caption / signatures columns")
    cap_left, cap_right = cap["left"], cap["right"]
    title = blocks["title"]["items"]
    sb = blocks["sign_below"]["items"]
    sig_left, sig_right = sig["left"], sig["right"]
    if (len(cap_left), len(cap_right), len(title), len(sb), len(sig_left), len(sig_right)) != (13, 1, 5, 6, 3, 3) \
            or cap_right[0].get("option", {}).get("id") != "amended" \
            or [it["text"] for it in cap_left[2:5]] != ["First Name", "Middle Name", "Last Name"] \
            or [it["text"] for it in cap_left[7:10]] != ["First Name", "Middle Name", "Last Name"] \
            or [it.get("answer", {}).get("kind") for it in (cap_left[1], cap_left[5], cap_left[10], cap_left[11])] != ["text", "free", "text", "free"] \
            or [it.get("option", {}).get("id") for it in sb] != [None, None, "preparer_no", "preparer_yes", None, None] \
            or sb[3].get("answer", {}).get("if_checked") != "preparer_yes" \
            or sb[4]["text"].split()[0] != "." \
            or any("answer" in it or "option" in it for it in sig_left + sig_right) \
            or [it["text"] for it in sig_left][1:] != ["Date", "MM / DD / YYYY"] \
            or [it["text"] for it in sig_right][1:] != ["Date", "MM / DD / YYYY"] \
            or seq.get("formulas"):
        raise bad("does not have the caption / title / Sign Below / signatures layout")
    if seq.get("groups", {}).get("preparer", {}).get("rule") != "exactly_one":
        raise bad("does not make the preparer question exactly-one")

    # ---------------------------------------------------------------- answers
    # Everything is read and checked before anything is drawn.
    KNOWN = {"meta.case_number", "meta.amended_filing",
             "debtor.name.first", "debtor.name.middle", "debtor.name.last", "debtor.name.suffix",
             "preparer.paid_non_attorney", "preparer.non_attorney_name"}
    for key in sorted(answers):
        if key in KNOWN:
            continue
        low = key.lower()
        if "sign" in low or "date" in low:
            raise ValueError(f"{key} is a signature or date value. Signature and date lines on Form 106Dec "
                             "are left blank for the debtor to sign by hand. Refusing to generate.")
        raise ValueError(f"{key} is not a key this form uses (keys: {', '.join(sorted(KNOWN))}). Refusing to generate.")

    SSN = re.compile(r"\b\d{3}-\d{2}-\d{4}\b|\b\d{9}\b")

    def words(v, what, required=True):
        if v is None or (isinstance(v, str) and not v.strip()):
            if required:
                raise ValueError(f"Missing required answer: {what}")
            return ""
        if not isinstance(v, str):
            raise ValueError(f"{what} must be text, got {type(v).__name__}. Refusing to generate.")
        v = " ".join(v.split())
        try:
            v.encode("cp1252")
        except UnicodeEncodeError:
            raise ValueError(f"{what} has a character this renderer's font cannot print. Refusing to generate.")
        if SSN.search(v):
            raise ValueError(f"{what} looks like it contains a Social Security number. Refusing to generate.")
        return v

    raw = answers.get("meta.amended_filing", "no")
    if raw in (True, "yes"):
        amended = True
    elif raw in (False, "no"):
        amended = False
    else:
        raise ValueError(f"meta.amended_filing must be 'yes' or 'no', got {raw!r}")
    case = words(answers.get("meta.case_number"), "meta.case_number", required=False)

    first = words(answers.get("debtor.name.first"), "debtor.name.first")
    middle = words(answers.get("debtor.name.middle"), "debtor.name.middle", required=False)
    last = words(answers.get("debtor.name.last"), "debtor.name.last")
    suffix = words(answers.get("debtor.name.suffix"), "debtor.name.suffix", required=False)
    d1 = "  ".join(p for p in (first, middle, last) if p)
    if suffix:
        d1 = f"{d1} {suffix}"

    if "preparer.paid_non_attorney" not in answers:
        raise ValueError("Missing required answer: preparer.paid_non_attorney")
    paid = answers["preparer.paid_non_attorney"]
    if paid not in ("no", "yes"):
        raise ValueError(f"preparer.paid_non_attorney must be exactly one of 'no' or 'yes', got {paid!r}. Refusing to generate.")
    if paid == "no":
        if "preparer.non_attorney_name" in answers:
            raise ValueError("preparer.non_attorney_name is given but preparer.paid_non_attorney is 'no'. "
                             "Nothing may be written on the Yes line. Refusing to generate.")
        preparer = None
    else:
        preparer = words(answers.get("preparer.non_attorney_name"), "preparer.non_attorney_name")

    checked = {f"preparer_{paid}"}
    if amended:
        checked.add("amended")

    # ---------------------------------------------------------------- layout
    FONT, BOLD, SIZE, LEAD = "Times-Roman", "Times-Bold", 8, 10
    ASIZES = (9, 8.5, 8, 7.5, 7)                 # answers: the largest of these that fits
    LEFT, TAB = 0.5*inch, 0.3*inch
    RIGHT = 7.9*inch
    FLOOR = 0.75*inch
    tx = LEFT + TAB
    name_labels = "          ".join(it["text"] for it in cap_left[2:5])

    def put(x, y, s, font=FONT, size=SIZE):
        if y < FLOOR:
            raise ValueError("Form 106Dec layout ran into the footer. Refusing to generate.")
        c.setFont(font, size)
        c.drawString(x, y, s)
        return x + c.stringWidth(s, font, size)

    def para(x, y, s, width, font=FONT, size=SIZE, lead=LEAD):
        """Wrapped official text. Returns (y of last row, x where the last row ends)."""
        end = x
        for i, row in enumerate(wrap_to_width(c, s, font, size, width)):
            if i:
                y -= lead
            end = put(x, y, row, font, size)
        return y, end

    def answer(x, y, s, x_end, what):
        """An answer on one row, kept inside its space: the largest answer size at which it fits."""
        for size in ASIZES:
            if c.stringWidth(s, FONT, size) <= x_end - x:
                put(x, y, s, FONT, size)
                return
        raise ValueError(f"{what} is too long for its space on the form. Refusing to generate.")

    def rule(x0, x1, y, weight=0.4):
        c.setStrokeColorRGB(0, 0, 0)
        c.setLineWidth(weight)
        c.line(x0, y - 1.5, x1, y - 1.5)

    def option(x, y, it, width, font=FONT, size=SIZE):
        draw_checkbox(c, x, y, it["option"]["id"] in checked)
        return para(x + 12, y, it["text"], width, font, size)

    # Check that the answers fit before drawing anything.
    if c.stringWidth(d1, FONT, 10) > 5.6*inch - (LEFT + 70) - 6:
        raise ValueError("Debtor 1 name is too long for its space on the form. Refusing to generate.")
    if c.stringWidth(case, FONT, SIZE) > 5.6*inch - (LEFT + 80) - 6:
        raise ValueError("meta.case_number is too long for its space on the form. Refusing to generate.")
    yes_x = tx + 12 + c.stringWidth(sb[3]["text"], FONT, SIZE) + 4     # name underline start
    yes_end = yes_x + 2.4*inch                                         # name underline end
    if preparer and c.stringWidth(preparer, FONT, ASIZES[-1]) > yes_end - 6 - yes_x:
        raise ValueError("preparer.non_attorney_name is too long for its space on the form. Refusing to generate.")

    # ---------------------------------------------------------------- caption (same boxed style as 106C / 106D / 106G / 106H / 106Sum)
    box_left, box_right, box_top, box_bottom = LEFT, 5.6*inch, 10.7*inch, 8.15*inch
    c.setStrokeColorRGB(0, 0, 0)
    c.setLineWidth(0.8)
    c.rect(box_left, box_bottom, box_right - box_left, box_top - box_bottom)
    bar_h = 0.28*inch
    c.setFillColorRGB(0, 0, 0)
    c.rect(box_left, box_top - bar_h, box_right - box_left, bar_h, fill=1, stroke=0)
    c.setFillColorRGB(1, 1, 1)
    put(box_left + 6, box_top - bar_h + 6, cap_left[0]["text"], BOLD, 8)
    c.setFillColorRGB(0, 0, 0)
    put(box_left + 6, 10.2*inch, cap_left[1]["text"], FONT, 9)                 # Debtor 1
    put(box_left + 70, 10.2*inch, d1, FONT, 10)
    rule(box_left + 70, box_right - 8, 10.2*inch)                             # Debtor 1 writing line
    put(box_left + 70, 10.02*inch, name_labels, FONT, 7)
    put(box_left + 6, 9.7*inch, cap_left[5]["text"], FONT, 9)                  # Debtor 2 (blank)
    rule(box_left + 70, box_right - 8, 9.7*inch)                               # Debtor 2 writing line
    put(box_left + 6, 9.52*inch, cap_left[6]["text"], FONT, 7)
    put(box_left + 70, 9.52*inch, "          ".join(it["text"] for it in cap_left[7:10]), FONT, 7)
    put(box_left + 6, 9.2*inch, cap_left[10]["text"])                          # court
    put(box_left + 6, 8.98*inch, "Eastern District of Virginia")
    put(box_left + 6, 8.55*inch, cap_left[11]["text"])                         # case number
    rule(box_left + 80, box_right - 8, 8.55*inch)                              # case number writing line
    if case:
        put(box_left + 80, 8.55*inch, case)
    put(box_left + 6, 8.35*inch, cap_left[12]["text"], FONT, 7)
    option(5.9*inch, 8.25*inch, cap_right[0], 1.1*inch)                        # amended box, bottom right of caption

    # ---------------------------------------------------------------- title and warning
    put(LEFT, 7.75*inch, title[0]["text"], BOLD, 12)
    put(LEFT, 7.45*inch, title[1]["text"], BOLD, 10)
    c.setFont(FONT, 8)
    c.drawRightString(RIGHT, 7.45*inch, title[2]["text"])
    rule(LEFT, RIGHT, 7.35*inch, 1.2)                                          # heavy line under the title row
    y, _ = para(LEFT, 7.1*inch, title[3]["text"], RIGHT - LEFT, BOLD)          # married-filers sentence is bold
    y, _ = para(LEFT, y - LEAD - 6, title[4]["text"], RIGHT - LEFT, BOLD)

    # ---------------------------------------------------------------- Sign Below
    y -= LEAD + 20                                                             # a little air under the warning
    section_top = y + 18                                                       # room above the heading
    PAD = 6                                                                    # clear of the left border
    # small black square, bold text beside it (closest to the official Arial Black)
    c.setFillColorRGB(0, 0, 0)
    c.rect(LEFT + PAD, y - 2, 8, 8, fill=1, stroke=0)
    put(LEFT + PAD + 14, y, sb[0]["text"], BOLD, 10)
    y, _ = para(tx, y - LEAD - 8, sb[1]["text"], RIGHT - tx, BOLD, 9, 11)
    y, _ = option(tx, y - LEAD - 4, sb[2], RIGHT - tx - 12)                   # No
    y -= LEAD + 4                                                            # Yes. Name of person ____ . Attach ...
    draw_checkbox(c, tx, y, "preparer_yes" in checked)
    put(tx + 12, y, sb[3]["text"])
    rule(yes_x, yes_end, y)
    if preparer:
        answer(yes_x + 2, y, preparer, yes_end - 6, "preparer.non_attorney_name")
    # italicize only the form name; "Attach" and "(Official Form 119)" stay plain.
    # Wrap to the next line if the remainder does not fit.
    _attach = ". Attach "
    _form_name = "Bankruptcy Petition Preparer\u2019s Notice, Declaration, and Signature"
    _form_ref = " (Official Form 119)."
    _room = RIGHT - (yes_end + 1)
    _need = (c.stringWidth(_attach, FONT, SIZE)
             + c.stringWidth(_form_name, "Times-Italic", SIZE)
             + c.stringWidth(_form_ref, FONT, SIZE))
    if _need <= _room:
        _ax = put(yes_end + 1, y, _attach)
        _ax = put(_ax, y, _form_name, "Times-Italic", SIZE)
        put(_ax, y, _form_ref)
    else:
        _ax = put(yes_end + 1, y, _attach)
        y -= LEAD
        _ax = put(tx, y, _form_name, "Times-Italic", SIZE)
        put(_ax, y, _form_ref)
    y, _ = para(tx, y - LEAD - 10, sb[5]["text"], RIGHT - tx, BOLD)            # perjury at the question indent

    # ---------------------------------------------------------------- signatures (underlines empty)
    sig_top = y - 0.35*inch
    y = sig_top - 0.2*inch
    SX = {"left": LEFT + PAD, "right": 4.4*inch + PAD}
    for side, its in (("left", sig_left), ("right", sig_right)):
        x = SX[side]
        # ballot X before the signature line, as on the official form
        c.setStrokeColorRGB(0, 0, 0)
        c.setLineWidth(0.8)
        c.line(x, y + 4, x + 8, y - 4)
        c.line(x, y - 4, x + 8, y + 4)
        rule(x + 14, x + 3.1*inch, y + 2)                                    # signature underline
        put(x + 14, y - 10, its[0]["text"])                                  # Signature of Debtor N
        dx = put(x + 14, y - 34, its[1]["text"]) + 4                         # Date, under the signature label
        rule(dx, dx + 1.1*inch, y - 34)                                      # date underline
        put(dx, y - 44, its[2]["text"], FONT, 7)                             # MM / DD / YYYY
    # thin box around the whole Sign Below section, lined up with the title rule
    c.setStrokeColorRGB(0, 0, 0)
    c.setLineWidth(0.6)
    c.rect(LEFT, y - 52, RIGHT - LEFT, section_top - (y - 52))

    # ---------------------------------------------------------------- footer
    c.setFont(FONT, 8)
    c.drawString(LEFT, 0.45*inch, foot["form_label"])
    c.drawString(2.4*inch, 0.45*inch, foot["title"])
    c.drawRightString(RIGHT, 0.45*inch, foot["page_format"].format(n=1, total=1))


def draw_form_106G(c, answers):
    """Form 106G — drawn from 106G_sequence.json (locked).

    Every piece of official text is read from the sequence file and drawn in the
    file's order. Nothing is typed here except answers, the continuation-page
    header and the footer. Entry numbers 2.1 ... 2.5, and the "2." of the
    Additional Page's "2._" label, are read from the sequence file too.

    Answer keys (no others)
      meta.case_number      text or blank
      meta.amended_filing   the amended-filing box: 'yes' / 'no' (or true / false);
                            absent means not checked
      g.answer              'no' or 'yes' (line 1; exactly one)
      g.contracts           list, only when g.answer is 'yes' (1 to 13 items, in the
                            order they are to be numbered). Must be absent or empty
                            when g.answer is 'no'. Items 1-5 are drawn on page 1
                            (2.1-2.5); items 6-13 on the Additional Page as
                            "2. 6" ... "2. 13". Each item is an object:
                              party_id   the party (see below)
                              what_for   text, drawn in the right column level
                                         with the entry's Name underline

    Party resolution: render_9009.py has no address book or party resolver (no
    other form resolves a party reference), so party_id must itself be the party
    object:
        {"name": ..., "street": ..., "city": ..., "state": "VA", "zip": "20176"}
    state is the 2-letter abbreviation; zip is 12345 or 12345-6789. A bare string
    reference is refused until an address book exists.

    Refused (ValueError, nothing drawn): g.answer not 'no'/'yes'; any contract when
    g.answer is 'no'; Yes with no contracts; a contract missing party_id or
    what_for (or any part of the party's address); any g.* key, contract key or
    party key not listed above; more than 13 contracts (a further copy of the
    Additional Page is not in the sequence file).
    Everything is read and checked before anything is drawn.
    """
    seq = json.loads(Path(__file__).parent.joinpath("106G_sequence.json").read_text(encoding="utf-8"))
    blocks = {b["name"]: b for b in seq["blocks"]}
    foot = seq["footer"]

    def bad(msg):
        return ValueError(f"106G_sequence.json {msg}; this function was not written for it.")

    names = [b["name"] for b in seq["blocks"]]
    if names != ["caption", "title", "line1", "line2", "line2_entries", "additional_page", "additional_entries"]:
        raise bad(f"has blocks {names}")
    cap_left = blocks["caption"]["columns"]["left"]
    cap_right = blocks["caption"]["columns"]["right"]
    title = blocks["title"]["items"]
    line1 = blocks["line1"]["items"]
    line2 = blocks["line2"]["items"]
    ap_head = blocks["additional_page"]["items"]
    if (len(cap_left), len(cap_right), len(title), len(line1), len(line2), len(ap_head)) != (13, 1, 4, 3, 1, 1) \
            or cap_right[0].get("option", {}).get("id") != "amended" \
            or "n" not in line1[0] or "n" not in line2[0] \
            or [it.get("option", {}).get("id") for it in line1[1:]] != ["no", "yes"]:
        raise bad("does not have the caption / title / line 1 / line 2 layout")

    def entry_table(name, num_pattern):
        """Column headings and the labels of each entry of one contract block, as the file lists them."""
        b = blocks[name]
        cols = b["columns"]
        if list(cols) != ["what_for", "party"] or len(cols["what_for"]) != 1:
            raise bad(f"block {name!r} does not have the what_for / party columns")
        lead = [it for it in cols["party"] if "row" not in it]
        rows = {}
        for r in sorted({it["row"] for it in cols["party"] if "row" in it}):
            its = [it for it in cols["party"] if it.get("row") == r]
            if len(its) != 4 or [it["text"] for it in its[1:]] != ["Name", "Number Street", "City State ZIP Code"] \
                    or not re.fullmatch(num_pattern, its[0]["text"]) \
                    or any("answer" not in it for it in its[:3]) or "answer" in its[3]:
                raise bad(f"block {name!r} entry {r} does not have the entry labels")
            rows[r] = {"num": its[0], "name": its[1], "street": its[2], "city": its[3]}
        if len(rows) != int(b["repeat"]["rows_shown"]):
            raise bad(f"block {name!r} does not list {b['repeat']['rows_shown']} entries")
        return {"head": cols["what_for"][0], "lead": lead, "rows": list(rows.values())}

    page1 = entry_table("line2_entries", r"2\.\d")
    extra = entry_table("additional_entries", r"2\.")
    if len(page1["lead"]) != 1 or len(extra["lead"]) != 2:
        raise bad("does not have the party-column headings")
    SHOWN1, SHOWN2 = len(page1["rows"]), len(extra["rows"])
    MAX_CONTRACTS = SHOWN1 + SHOWN2

    # ---------------------------------------------------------------- answers
    # Everything is read and checked before anything is drawn.
    KNOWN = {"g.answer", "g.contracts"}
    for key in sorted(k for k in answers if k.startswith("g.") and k not in KNOWN):
        raise ValueError(f"{key} is not a key this form uses (keys: {', '.join(sorted(KNOWN))}). Refusing to generate.")
    raw = answers.get("meta.amended_filing", "no")
    if raw in (True, "yes"):
        amended = True
    elif raw in (False, "no"):
        amended = False
    else:
        raise ValueError(f"meta.amended_filing must be 'yes' or 'no', got {raw!r}")
    if "g.answer" not in answers:
        raise ValueError("Missing required answer: g.answer")
    l1 = answers["g.answer"]
    if l1 not in ("no", "yes"):
        raise ValueError(f"g.answer must be exactly one of 'no' or 'yes', got {l1!r}")
    checked = {l1}
    if amended:
        checked.add("amended")

    def words(v, what):
        if not isinstance(v, str) or not " ".join(v.split()):
            raise ValueError(f"Missing required answer: {what}")
        v = " ".join(v.split())
        try:
            v.encode("cp1252")
        except UnicodeEncodeError:
            raise ValueError(f"{what} has a character this renderer's font cannot print. Refusing to generate.")
        return v

    PARTY_KEYS = {"name", "street", "city", "state", "zip"}
    ITEM_KEYS = {"party_id", "what_for"}

    def party(p, what):
        if p is None:
            raise ValueError(f"{what}: party_id is missing. Every drawn entry needs a party. Refusing to generate.")
        if not isinstance(p, dict):
            raise ValueError(f"{what}: party_id is {p!r}, but render_9009.py has no address book to resolve a "
                             f"reference. Give party_id as an object with {sorted(PARTY_KEYS)}. Refusing to generate.")
        extra_keys = sorted(set(p) - PARTY_KEYS)
        if extra_keys:
            raise ValueError(f"{what}: party_id has keys this form does not use: {', '.join(extra_keys)}. Refusing to generate.")
        state = words(p.get("state"), f"{what}: party_id state").upper()
        zipc = words(p.get("zip"), f"{what}: party_id zip")
        if not re.fullmatch(r"[A-Z]{2}", state):
            raise ValueError(f"{what}: party_id state must be the 2-letter abbreviation, got {state!r}")
        if not re.fullmatch(r"\d{5}(-\d{4})?", zipc):
            raise ValueError(f"{what}: party_id zip must be 12345 or 12345-6789, got {zipc!r}")
        return {"name": words(p.get("name"), f"{what}: party_id name"),
                "street": words(p.get("street"), f"{what}: party_id street"),
                "city": f"{words(p.get('city'), f'{what}: party_id city')}, {state} {zipc}"}

    listed = answers.get("g.contracts")
    if listed is not None and not isinstance(listed, list):
        raise ValueError(f"g.contracts must be a list, got {type(listed).__name__}")
    contracts = []
    if l1 == "no":
        if listed:
            raise ValueError("g.contracts has entries but g.answer is 'no'. A No filing reports nothing else on this form. Refusing to generate.")
    else:
        if not listed:
            raise ValueError("g.answer is 'yes' but g.contracts is empty or missing. A Yes filing needs at least one contract or lease. Refusing to generate.")
        if len(listed) > MAX_CONTRACTS:
            raise ValueError(f"g.contracts has {len(listed)} items. This sequence covers {MAX_CONTRACTS} "
                             f"({SHOWN1} on page 1, {SHOWN2} on the Additional Page); a further copy of the "
                             f"Additional Page is not in it. Refusing to generate.")
        for i, e in enumerate(listed, 1):
            what = f"g.contracts item {i}"
            if not isinstance(e, dict):
                raise ValueError(f"{what} must be an object, got {type(e).__name__}")
            extra_keys = sorted(set(e) - ITEM_KEYS)
            if extra_keys:
                raise ValueError(f"{what} has keys this form does not use: {', '.join(extra_keys)}. Refusing to generate.")
            if "what_for" not in e:
                raise ValueError(f"{what}: what_for is missing. Every drawn entry needs it. Refusing to generate.")
            contracts.append(dict(party(e.get("party_id"), what), what_for=words(e["what_for"], f"{what}: what_for"), n=i))
    first, rest = contracts[:SHOWN1], contracts[SHOWN1:]

    # ---------------------------------------------------------------- layout
    FONT, BOLD, SIZE, LEAD = "Times-Roman", "Times-Bold", 8, 10
    CAP = 7                                      # captions under answer lines
    ASIZES = (9, 8.5, 8, 7.5, 7)                 # answers: the largest of these that fits
    EL = 9.4                                     # row step inside an entry (6 rows)
    LEFT, TAB = 0.5*inch, 0.3*inch
    RIGHT = 7.9*inch
    FLOOR = 0.75*inch
    tx = LEFT + TAB                              # line text, party answer lines and their captions
    WX = 4.6*inch                                # right column: what the contract or lease is for
    PEND = WX - 16                               # right end of the party column
    PAGES = 1 + bool(rest)
    page = [1]
    d1 = "  ".join(p for p in (answers.get("debtor1.first_name", ""), answers.get("debtor1.middle_name", ""), answers.get("debtor1.last_name", "")) if p)
    case = str(answers.get("meta.case_number", "") or "")
    name_labels = "          ".join(it["text"] for it in cap_left[2:5])

    def put(x, y, s, font=FONT, size=SIZE):
        if y < FLOOR:
            raise ValueError("Form 106G layout ran into the footer. Refusing to generate.")
        c.setFont(font, size)
        c.drawString(x, y, s)
        return x + c.stringWidth(s, font, size)

    def para(x, y, s, width, font=FONT, size=SIZE, lead=LEAD):
        """Wrapped official text. Returns (y of last row, x where the last row ends)."""
        end = x
        for i, row in enumerate(wrap_to_width(c, s, font, size, width)):
            if i:
                y -= lead
            end = put(x, y, row, font, size)
        return y, end

    def answer(x, y, s, x_end, what, max_rows=1, lead=EL):
        """An answer, kept inside its column: the largest answer size at which it fits in max_rows rows."""
        for size in ASIZES:
            rows = wrap_to_width(c, s, FONT, size, x_end - x)
            if len(rows) <= max_rows and all(c.stringWidth(r, FONT, size) <= x_end - x for r in rows):
                for k, row in enumerate(rows):
                    put(x, y - k * lead, row, FONT, size)
                return
        raise ValueError(f"{what} is too long for its space on the form. Refusing to generate.")

    def rule(x0, x1, y, weight=0.4):
        c.setStrokeColorRGB(0, 0, 0)
        c.setLineWidth(weight)
        c.line(x0, y - 1.5, x1, y - 1.5)

    def option(x, y, it, width, lead=LEAD):
        draw_checkbox(c, x, y, it["option"]["id"] in checked)
        return para(x + 12, y, it["text"], width, lead=lead)

    def footer():
        c.setFont(FONT, 8)
        c.drawString(LEFT, 0.45*inch, foot["form_label"])
        c.drawString(2.4*inch, 0.45*inch, foot["title"])
        c.drawRightString(RIGHT, 0.45*inch, foot["page_format"].format(n=page[0], total=PAGES))

    def new_page():
        """Continuation header, drawn the same way as on 106C / 106D / 106Sum. The 106G caption
        label is "Debtor" (no "1"); the official continuation header reads "Debtor 1"."""
        footer()
        c.showPage()
        page[0] += 1
        y = 10.6*inch
        put(LEFT, y, "Debtor 1")
        put(LEFT + 70, y, d1, FONT, 9)
        x = put(4.9*inch, y, "Case number (if known)")
        put(x + 6, y, case, FONT, 9)
        put(LEFT + 70, y - 10, name_labels, FONT, 7)
        rule(LEFT, RIGHT, y - 14)
        return 10.1*inch

    def headings(y, spec):
        """Party heading(s) on the left, the what_for heading on the right. Returns y under them."""
        low_l, _ = para(LEFT, y, spec["lead"][0]["text"], PEND - LEFT, BOLD)
        low_r, _ = para(WX, y, spec["head"]["text"], RIGHT - WX, BOLD)
        low = min(low_l, low_r)
        for it in spec["lead"][1:]:              # the bare "2" on the Additional Page
            low -= LEAD + 2
            put(LEFT, low, it["text"], BOLD)
        rule(LEFT, RIGHT, low - 3, 0.6)
        return low - 3

    def entry(top, row, ct):
        """One contract entry on a fixed 6-row grid: number + name, Name, street, Number Street,
        city/state/ZIP, City State ZIP Code. what_for sits in the right column from row 0."""
        Y = lambda r: top - 12 - r * EL
        what = f"g.contracts item {ct['n']}"
        x = put(LEFT, Y(0), row["num"]["text"], BOLD)
        if row["num"]["text"] == "2.":                       # Additional Page: "2." then the entry number
            x = put(x + 4, Y(0), str(ct["n"]), BOLD)
        nx = max(tx, x + 6)
        for r in (0, 2, 4):
            rule(nx if r == 0 else tx, PEND, Y(r))
        answer(nx, Y(0), ct["name"], PEND, f"{what}: party_id name")
        put(tx, Y(1), row["name"]["text"], FONT, CAP)
        answer(tx, Y(2), ct["street"], PEND, f"{what}: party_id street")
        number, street = row["street"]["text"].split()
        put(tx, Y(3), number, FONT, CAP)
        put(tx + 50, Y(3), street, FONT, CAP)
        answer(tx, Y(4), ct["city"], PEND, f"{what}: party_id city, state and zip")
        city, state, zip1, zip2 = row["city"]["text"].split()
        put(tx, Y(5), city, FONT, CAP)
        put(tx + 120, Y(5), state, FONT, CAP)
        put(tx + 160, Y(5), f"{zip1} {zip2}", FONT, CAP)
        answer(WX, Y(0), ct["what_for"], RIGHT, f"{what}: what_for", 5)
        rule(LEFT, RIGHT, Y(5) - 4, 0.25)
        return Y(5) - 4

    # the captions are drawn as split words above; make sure they are the file's words
    for spec in (page1, extra):
        for row in spec["rows"]:
            if row["street"]["text"].split() != ["Number", "Street"] or row["city"]["text"].split() != ["City", "State", "ZIP", "Code"]:
                raise bad("entry captions changed")

    # ---------------------------------------------------------------- page 1: caption (same boxed style as 106C / 106D / 106Sum)
    box_left, box_right, box_top, box_bottom = LEFT, 5.6*inch, 10.7*inch, 8.15*inch
    c.setStrokeColorRGB(0, 0, 0)
    c.setLineWidth(0.8)
    c.rect(box_left, box_bottom, box_right - box_left, box_top - box_bottom)
    bar_h = 0.28*inch
    c.setFillColorRGB(0, 0, 0)
    c.rect(box_left, box_top - bar_h, box_right - box_left, bar_h, fill=1, stroke=0)
    c.setFillColorRGB(1, 1, 1)
    put(box_left + 6, box_top - bar_h + 6, cap_left[0]["text"], BOLD, 8)
    c.setFillColorRGB(0, 0, 0)
    put(box_left + 6, 10.2*inch, cap_left[1]["text"], FONT, 9)                 # Debtor
    put(box_left + 70, 10.2*inch, d1, FONT, 10)
    put(box_left + 70, 10.02*inch, name_labels, FONT, 7)
    put(box_left + 6, 9.7*inch, cap_left[5]["text"], FONT, 9)                  # Debtor 2 (blank)
    put(box_left + 6, 9.52*inch, cap_left[6]["text"], FONT, 7)
    put(box_left + 70, 9.52*inch, "          ".join(it["text"] for it in cap_left[7:10]), FONT, 7)
    put(box_left + 6, 9.2*inch, cap_left[10]["text"])                          # court
    put(box_left + 6, 8.98*inch, f"{answers.get('meta.district', 'Eastern')} District of {answers.get('meta.state', 'Virginia')}")
    put(box_left + 6, 8.55*inch, cap_left[11]["text"])                         # case number
    put(box_left + 80, 8.55*inch, case)
    put(box_left + 6, 8.35*inch, cap_left[12]["text"], FONT, 7)
    option(5.9*inch, 10.3*inch, cap_right[0], 1.1*inch)                        # amended box

    put(LEFT, 7.75*inch, title[0]["text"], BOLD, 12)
    put(LEFT, 7.45*inch, title[1]["text"], BOLD, 10)
    c.setFont(FONT, 8)
    c.drawRightString(RIGHT, 7.45*inch, title[2]["text"])
    y, _ = para(LEFT, 7.22*inch, title[3]["text"], RIGHT - LEFT)

    # ---------------------------------------------------------------- line 1
    y -= LEAD + 5
    put(LEFT, y, f"{line1[0]['n']}.", BOLD)
    y, _ = para(tx, y, line1[0]["text"], RIGHT - tx, BOLD)
    for it in line1[1:]:
        y, _ = option(tx, y - LEAD - 1, it, RIGHT - tx - 12)

    # ---------------------------------------------------------------- line 2, headings, entries 2.1-2.5 (one per contract)
    y -= LEAD + 7
    put(LEFT, y, f"{line2[0]['n']}.", BOLD)
    y, _ = para(tx, y, line2[0]["text"], RIGHT - tx, BOLD)
    y = headings(y - LEAD - 6, page1)
    for row, ct in zip(page1["rows"], first):
        y = entry(y, row, ct)

    # ---------------------------------------------------------------- Additional Page: 6th contract and later
    if rest:
        y = new_page()
        y, _ = para(LEFT, y, ap_head[0]["text"], RIGHT - LEFT, BOLD, 10)
        y = headings(y - LEAD - 8, extra)
        for row, ct in zip(extra["rows"], rest):
            y = entry(y, row, ct)
    if page[0] != PAGES:
        raise ValueError(f"Form 106G did not come out at {PAGES} page(s). Refusing to generate.")
    footer()


def draw_form_106D(c, answers):
    """Form 106D — drawn from 106D_sequence.json (locked).

    Every piece of official text is read from the sequence file and drawn in the
    file's order. Nothing is typed here except answers, the $ sign of a dollar
    amount, and the continuation-page header. Entry numbers (2.1 ... 2.5) are read
    from the sequence file too.

    Answer keys
      d.answer          'no' or 'yes' (line 1; exactly one)
      d.claims          required when d.answer is 'yes': 1 to 5 secured claims, in the
                        order they are to be numbered (2.1, 2.2, ...). Must be absent or
                        empty when d.answer is 'no'. Claims 1-2 are drawn on page 1,
                        claims 3-5 on the Additional Page. Each claim is an object:
                          creditor_name         required
                          street                required (number and street)
                          city, state, zip      required (state: 2 letters; zip: 12345 or 12345-6789)
                          who_owes              'debtor1', 'debtor2', 'debtor1_and_debtor2'
                                                or 'debtor_and_another' (exactly one)
                          community_debt        optional true/false (default false)
                          date_incurred         required
                          property_description  required
                          claim_status          optional list of 'contingent', 'unliquidated', 'disputed'
                          lien                  required list, at least one of 'agreement',
                                                'statutory', 'judgment', 'other'
                          lien_other            the write-in; required when lien has 'other',
                                                must be absent otherwise
                          last4                 optional string of 1-4 digits; never a full account number
                          amount_of_claim       Column A (number, or {amount_cents})
                          collateral_value      Column B (number, or {amount_cents})
                        Column C is never read: it is A - B when A is larger, blank otherwise.
      d.notice_parties  optional (Part 2): 0 to 6 others to be notified. Only when d.answer
                        is 'yes'. Each is an object:
                          part1_line            '2.1' ... (must be an entry drawn in Part 1)
                          name, street, city, state, zip   required
                          last4                 optional string of 1-4 digits
    Everything is read and checked before anything is drawn. An incomplete claim is
    refused; an empty claim or notice block is never drawn.
    """
    seq = json.loads(Path(__file__).parent.joinpath("106D_sequence.json").read_text(encoding="utf-8"))
    blocks = {b["name"]: b for b in seq["blocks"]}
    foot = seq["footer"]

    def bad(msg):
        return ValueError(f"106D_sequence.json {msg}; this function was not written for it.")

    for name in ("caption", "title", "line1", "part1", "line2_claims", "page1_total",
                 "additional_page_claims", "additional_page_totals", "part2", "part2_entry1"):
        if name not in blocks:
            raise bad(f"has no block {name!r}")
    cap_left = blocks["caption"]["columns"]["left"]
    cap_right = blocks["caption"]["columns"]["right"]
    title = blocks["title"]["items"]
    line1 = blocks["line1"]["items"]
    if (len(cap_left), len(cap_right), len(title), len(line1)) != (13, 1, 4, 3) or "option" not in cap_right[0] \
            or "n" not in line1[0] or [it.get("option", {}).get("id") for it in line1[1:]] != ["l1_no", "l1_yes"]:
        raise bad("does not have the caption / title / line 1 layout")
    if cap_right[0]["option"]["id"] != "amended":
        raise bad("has no amended-filing option")
    for key in ("page 1", "Additional Page", "Part 2 page"):
        if key not in foot.get("title_prefix", {}):
            raise bad(f"has no footer title prefix for {key!r}")

    OWES = ["d1", "d2", "d1d2", "another"]
    STATUS = ["contingent", "unliquidated", "disputed"]
    LIEN = ["agreement", "statutory", "judgment", "other"]

    def claim_table(name):
        """Column headings and the labels of each entry of one secured-claim block, as the file lists them."""
        b = blocks[name]
        cols = b["columns"]
        if list(cols) != ["creditor", "property", "col_a", "col_b", "col_c"]:
            raise bad(f"block {name!r} does not have the five columns")
        spec = {"shown": int(b["repeat"]["rows_shown"]), "rows": {},
                "lead": [it for it in cols["creditor"] if "row" not in it],
                "heads": {k: cols[k] for k in ("col_a", "col_b", "col_c")}}
        if [len(v) for v in spec["heads"].values()] != [3, 2, 3]:
            raise bad(f"block {name!r} does not have the column headings")
        for r in sorted({it["row"] for it in cols["creditor"] if "row" in it}):
            cr = [it for it in cols["creditor"] if it.get("row") == r]
            pr = [it for it in cols["property"] if it.get("row") == r]
            if (len(cr), len(pr)) != (14, 11):
                raise bad(f"block {name!r} entry {r} does not have the labels")
            row = {"num": cr[0], "name": cr[1], "number": cr[2], "street": cr[3], "city": cr[4], "state": cr[5],
                   "zip": cr[6], "owes_head": cr[7], "owes": cr[8:12], "community": cr[12], "date": cr[13],
                   "describe": pr[0], "status_head": pr[1], "status": pr[2:5], "lien_head": pr[5],
                   "lien": pr[6:10], "last4": pr[10]}
            tail = lambda its: [it.get("option", {}).get("id", "").partition("_")[2] for it in its]
            if tail(row["owes"]) != OWES or tail(row["status"]) != STATUS or tail(row["lien"]) != LIEN \
                    or tail([row["community"]]) != ["community"] \
                    or any("answer" not in row[k] for k in ("num", "name", "street", "date", "describe", "last4")) \
                    or "answer" not in row["lien"][3] or not re.fullmatch(r"2\.\d", row["num"]["text"]):
                raise bad(f"block {name!r} entry {r} does not have the options and answer lines")
            spec["rows"][r] = row
        if len(spec["rows"]) != spec["shown"]:
            raise bad(f"block {name!r} does not list {spec['shown']} entries")
        return spec

    page1, extra = claim_table("line2_claims"), claim_table("additional_page_claims")
    if len(page1["lead"]) != 1 or "n" not in page1["lead"][0] or len(extra["lead"]) != 2:
        raise bad("does not have the line 2 label or the Additional Page heading")
    entry_rows = list(page1["rows"].values()) + list(extra["rows"].values())      # 2.1 ... 2.5, in order
    MAX_CLAIMS = len(entry_rows)
    p1_total = blocks["page1_total"]["items"]
    ap_totals = blocks["additional_page_totals"]["items"]
    part2 = blocks["part2"]["items"]
    if (len(p1_total), len(ap_totals), len(part2)) != (1, 2, 2):
        raise bad("does not have the totals or the Part 2 heading")
    notice_rows = []
    while f"part2_entry{len(notice_rows) + 1}" in blocks:
        cols = blocks[f"part2_entry{len(notice_rows) + 1}"]["columns"]
        if list(cols) != ["reference", "creditor"] or (len(cols["reference"]), len(cols["creditor"])) != (2, 6):
            raise bad("does not have the Part 2 entry layout")
        notice_rows.append(dict(zip(("line", "last4", "name", "number", "street", "city", "state", "zip"),
                                    cols["reference"] + cols["creditor"])))
    MAX_NOTICE = len(notice_rows)

    # ---------------------------------------------------------------- answers
    # Everything is read and checked before anything is drawn.
    raw = answers.get("meta.amended", "no")
    if raw not in ("yes", "no"):
        raise ValueError(f"meta.amended must be 'yes' or 'no', got {raw!r}")
    l1 = require_yes_no(answers, "d.answer")
    checked = {"l1_" + l1}
    if raw == "yes":
        checked.add("amended")

    def to_cents(v, what):
        """Whole cents. Raise when there is no number: never $0.00 by default."""
        if isinstance(v, dict):
            v = v.get("amount_cents")
            scale = 1
        else:
            scale = 100
        if v is None or isinstance(v, bool) or not isinstance(v, (int, float)):
            raise ValueError(f"Missing required amount: {what}")
        if v < 0:
            raise ValueError(f"{what} is negative. Refusing to generate.")
        return int(round(v * scale))

    def words(v, what):
        if not isinstance(v, str) or not " ".join(v.split()):
            raise ValueError(f"Missing required answer: {what}")
        v = " ".join(v.split())
        try:
            v.encode("cp1252")
        except UnicodeEncodeError:
            raise ValueError(f"{what} has a character this renderer's font cannot print. Refusing to generate.")
        return v

    def last4(e, what):
        v = e.get("last4")
        if v is None or v == "":
            return ""
        if not isinstance(v, str) or not re.fullmatch(r"\d{1,4}", v):
            raise ValueError(f"{what}: last4 must be a string of 1 to 4 digits (never a full account number), or blank. Refusing to generate.")
        return v

    def address(e, what):
        state = words(e.get("state"), f"{what}: state").upper()
        zipc = words(e.get("zip"), f"{what}: zip")
        if not re.fullmatch(r"[A-Z]{2}", state):
            raise ValueError(f"{what}: state must be the 2-letter abbreviation, got {state!r}")
        if not re.fullmatch(r"\d{5}(-\d{4})?", zipc):
            raise ValueError(f"{what}: zip must be 12345 or 12345-6789, got {zipc!r}")
        return words(e.get("street"), f"{what}: street"), f"{words(e.get('city'), f'{what}: city')}, {state} {zipc}"

    def picks(v, allowed, what, need_one):
        if v is None and not need_one:
            return []
        if not isinstance(v, list) or any(x not in allowed for x in v) or len(set(v)) != len(v):
            raise ValueError(f"{what} must be a list drawn from {allowed} with no repeats, got {v!r}")
        if need_one and not v:
            raise ValueError(f"{what}: at least one box must be checked. Refusing to generate.")
        return v

    def objects(key, limit, what):
        listed = require_list(answers, key)
        if len(listed) > limit:
            raise ValueError(f"{key} has {len(listed)} items. This sequence covers {limit} {what}; "
                             f"a further copy of the page is not in it. Refusing to generate.")
        for i, e in enumerate(listed, 1):
            if not isinstance(e, dict):
                raise ValueError(f"{key} item {i} must be an object, got {type(e).__name__}")
        return listed

    CLAIM_KEYS = {"creditor_name", "street", "city", "state", "zip", "who_owes", "community_debt", "date_incurred",
                  "property_description", "claim_status", "lien", "lien_other", "last4", "amount_of_claim", "collateral_value"}
    NOTICE_KEYS = {"part1_line", "name", "street", "city", "state", "zip", "last4"}
    WHO = {"debtor1": "d1", "debtor2": "d2", "debtor1_and_debtor2": "d1d2", "debtor_and_another": "another"}
    claims, notices = [], []
    if l1 == "no":
        for key in ("d.claims", "d.notice_parties"):
            if answers.get(key):
                raise ValueError(f"{key} has entries but d.answer is 'no'. A No filing reports nothing else on this form. Refusing to generate.")
            if answers.get(key) is not None and not isinstance(answers[key], list):
                raise ValueError(f"{key} must be a list, got {type(answers[key]).__name__}")
    else:
        listed = objects("d.claims", MAX_CLAIMS, "secured claims (2 on page 1, 3 on the Additional Page)")
        if not listed:
            raise ValueError("d.answer is 'yes' but d.claims is empty. A Yes filing needs at least one secured claim. Refusing to generate.")
        for i, e in enumerate(listed, 1):
            what = f"d.claims item {i}"
            row = entry_rows[i - 1]
            extra_keys = sorted(set(e) - CLAIM_KEYS)
            if extra_keys:
                raise ValueError(f"{what} has keys this form does not use: {', '.join(extra_keys)}. "
                                 f"(Column C is computed from Columns A and B, never read.) Refusing to generate.")
            who = e.get("who_owes")
            if not isinstance(who, str) or who not in WHO:
                raise ValueError(f"{what}: who_owes must be one of {sorted(WHO)} (exactly one box), got {who!r}")
            if WHO[who] in ("d2", "d1d2"):
                raise ValueError(f"{what}: who_owes is {who!r}, but this renderer draws the caption with Debtor 2 blank "
                                 f"(individual filing). Refusing to generate.")
            community = e.get("community_debt", False)
            if not isinstance(community, bool):
                raise ValueError(f"{what}: community_debt must be true or false, got {community!r}")
            status = picks(e.get("claim_status"), STATUS, f"{what}: claim_status", False)
            lien = picks(e.get("lien"), LIEN, f"{what}: lien", True)
            if "other" in lien:
                other = words(e.get("lien_other"), f"{what}: lien_other (the write-in beside Other)")
            elif e.get("lien_other") is not None:
                raise ValueError(f"{what}: lien_other is written in but 'other' is not in lien. Refusing to generate.")
            else:
                other = ""
            street, city = address(e, what)
            a = to_cents(e.get("amount_of_claim"), f"{what}: amount_of_claim (Column A)")
            b = to_cents(e.get("collateral_value"), f"{what}: collateral_value (Column B)")
            claims.append({
                "name": words(e.get("creditor_name"), f"{what}: creditor_name"), "street": street, "city": city,
                "date": words(e.get("date_incurred"), f"{what}: date_incurred"),
                "description": words(e.get("property_description"), f"{what}: property_description"),
                "other": other, "last4": last4(e, what),
                "a": a, "b": b, "c": a - b if a > b else None,          # Column C is computed, never read
            })
            checked.add(row["owes"][OWES.index(WHO[who])]["option"]["id"])
            if community:
                checked.add(row["community"]["option"]["id"])
            for s in status:
                checked.add(row["status"][STATUS.index(s)]["option"]["id"])
            for s in lien:
                checked.add(row["lien"][LIEN.index(s)]["option"]["id"])
        names = [cl["name"].casefold() for cl in claims]
        if names != sorted(names):
            print("106D note: d.claims is not in alphabetical order by creditor name; drawn in the order given.", file=sys.stderr)
        drawn = [row["num"]["text"] for row in entry_rows[:len(claims)]]
        if answers.get("d.notice_parties") is not None:
            for i, e in enumerate(objects("d.notice_parties", MAX_NOTICE, "others to be notified (one Part 2 page)"), 1):
                what = f"d.notice_parties item {i}"
                extra_keys = sorted(set(e) - NOTICE_KEYS)
                if extra_keys:
                    raise ValueError(f"{what} has keys this form does not use: {', '.join(extra_keys)}. Refusing to generate.")
                if e.get("part1_line") not in drawn:
                    raise ValueError(f"{what}: part1_line must be one of the entries drawn in Part 1 {drawn}, got {e.get('part1_line')!r}")
                street, city = address(e, what)
                notices.append({"line": e["part1_line"], "name": words(e.get("name"), f"{what}: name"),
                                "street": street, "city": city, "last4": last4(e, what)})
    first, rest = claims[:page1["shown"]], claims[page1["shown"]:]
    total_p1 = sum(cl["a"] for cl in first)
    total_ap = sum(cl["a"] for cl in rest)

    # ---------------------------------------------------------------- layout
    FONT, BOLD, SIZE, LEAD = "Times-Roman", "Times-Bold", 8, 10
    CAP = 7                                      # captions under answer lines
    ASIZES = (9, 8.5, 8, 7.5, 7)                 # answers: the largest of these that fits
    EL = 9.6                                     # row step inside a claim entry (15 rows)
    LEFT, TAB = 0.5*inch, 0.3*inch
    RIGHT = 7.9*inch
    FLOOR = 0.75*inch
    tx = LEFT + TAB                              # line text, creditor answer lines and their captions
    PX, AX, BX, CX = 202, 400, 457, 514          # columns: property, Column A, Column B, Column C
    CEND, PEND = PX - 8, AX - 8                  # right ends of the creditor and property columns
    OX = LEFT + 8                                # creditor-column headings and checkboxes
    RX = 276                                     # Part 2: the reference column; its digits stay left of AX
    PAGES = 1 + bool(rest) + bool(notices)
    page = [1]
    d1 = "  ".join(p for p in (answers.get("debtor1.first_name", ""), answers.get("debtor1.middle_name", ""), answers.get("debtor1.last_name", "")) if p)
    case = str(answers.get("meta.case_number", ""))
    name_labels = "          ".join(it["text"] for it in cap_left[2:5])

    def put(x, y, s, font=FONT, size=SIZE):
        if y < FLOOR:
            raise ValueError("Form 106D layout ran into the footer. Refusing to generate.")
        c.setFont(font, size)
        c.drawString(x, y, s)
        return x + c.stringWidth(s, font, size)

    def para(x, y, s, width, font=FONT, size=SIZE, lead=LEAD):
        """Wrapped official text. Returns (y of last row, x where the last row ends)."""
        end = x
        for i, row in enumerate(wrap_to_width(c, s, font, size, width)):
            if i:
                y -= lead
            end = put(x, y, row, font, size)
        return y, end

    def label_rows(s, font, size, width):
        rows = wrap_to_width(c, s, font, size, width)
        if any(c.stringWidth(r, font, size) > width for r in rows):
            raise bad(f"text {s!r} does not fit its column")
        return rows

    def answer(x, y, s, x_end, what, max_rows=1, lead=EL):
        """An answer, kept inside its column: the largest answer size at which it fits in max_rows rows."""
        for size in ASIZES:
            rows = wrap_to_width(c, s, FONT, size, x_end - x)
            if len(rows) <= max_rows and all(c.stringWidth(r, FONT, size) <= x_end - x for r in rows):
                for k, row in enumerate(rows):
                    put(x, y - k * lead, row, FONT, size)
                return
        raise ValueError(f"{what} is too long for its space on the form. Refusing to generate.")

    def dollars(x, y, cents, x_end, what):
        answer(x, y, f"${cents / 100:,.2f}", x_end, what)          # one word, so it reads as one amount

    def rule(x0, x1, y, weight=0.4):
        c.setStrokeColorRGB(0, 0, 0)
        c.setLineWidth(weight)
        c.line(x0, y - 1.5, x1, y - 1.5)

    def option(x, y, it, width, lead=LEAD):
        draw_checkbox(c, x, y, it["option"]["id"] in checked)
        return para(x + 12, y, it["text"], width, lead=lead)

    def digits(x, y, s):
        """Four short blanks, or the digits written as one word on a single line."""
        if s:
            rule(x, x + 33, y)
            put(x + 2, y, s, FONT, ASIZES[0])
        else:
            for k in range(4):
                rule(x + k * 9, x + k * 9 + 6, y)

    def part_heading(y, text):
        label, _, rest_ = text.partition(": ")
        c.setFillColorRGB(0, 0, 0)
        c.rect(LEFT, y - 3, 0.6*inch, 12, fill=1, stroke=0)
        c.setFillColorRGB(1, 1, 1)
        put(LEFT + 5, y, label + ":", BOLD, 9)
        c.setFillColorRGB(0, 0, 0)
        put(LEFT + 0.75*inch, y, rest_, BOLD, 9)
        rule(LEFT, RIGHT, y - 3)
        return y - LEAD - 6

    def footer(kind):
        prefix = foot["title_prefix"][kind]
        c.setFont(FONT, 8)
        c.drawString(LEFT, 0.45*inch, foot["form_label"])
        c.drawString(2.4*inch, 0.45*inch, f"{prefix} {foot['title']}".strip())
        c.drawRightString(RIGHT, 0.45*inch, foot["page_format"].format(n=page[0], total=PAGES))

    def new_page(kind_of_page_ending):
        footer(kind_of_page_ending)
        c.showPage()
        page[0] += 1
        y = 10.6*inch
        put(LEFT, y, cap_left[1]["text"])
        put(LEFT + 70, y, d1, FONT, 9)
        x = put(4.9*inch, y, "Case number (if known)")
        put(x + 6, y, case, FONT, 9)
        put(LEFT + 70, y - 10, name_labels, FONT, 7)
        rule(LEFT, RIGHT, y - 14)
        return 10.1*inch

    def headings(y, spec):
        """Column A / B / C headings, with the block's opening text to their left. y is the 'Column A' row."""
        xs = {"col_a": AX, "col_b": BX, "col_c": CX}
        ends = {"col_a": BX - 4, "col_b": CX - 4, "col_c": RIGHT}
        depth = 0
        for col, items in spec["heads"].items():
            k = 0
            for h, it in enumerate(items):
                font = BOLD if h < 2 else FONT
                for row in label_rows(it["text"], font, 7.5, ends[col] - xs[col]):
                    put(xs[col], y - k * LEAD, row, font, 7.5)
                    k += 1
            depth = max(depth, k)
        it = spec["lead"][-1]                       # line 2 on page 1; the numbering note on the Additional Page
        if "n" in it:
            put(LEFT, y - LEAD, f"{it['n']}.", BOLD)
        low, _ = para(tx, y - LEAD, it["text"], AX - 12 - tx, BOLD if "n" in it else FONT)
        low = min(low, y - (depth - 1) * LEAD)
        rule(LEFT, RIGHT, low - 3, 0.6)
        return low - 3

    def entry(top, row, cl, where):
        """One secured-claim entry on a fixed 15-row grid. cl is None for the blank 2.1 of a No filing.
        The grid is fixed so that an answer can never sit on the row where the test looks for the
        second half of a wrapped label in the other column."""
        Y = lambda r: top - 12 - r * EL
        what = f"{where} entry {row['num']['text']}"
        # creditor column
        put(LEFT, Y(0), row["num"]["text"], BOLD)
        for r in (0, 2, 4, 5):                                          # name, street, second address line, city
            rule(tx, CEND, Y(r))
        put(tx, Y(1), row["name"]["text"], FONT, CAP)
        put(tx, Y(3), row["number"]["text"], FONT, CAP)
        put(tx + 50, Y(3), row["street"]["text"], FONT, CAP)
        put(tx, Y(6), row["city"]["text"], FONT, CAP)
        put(tx + 76, Y(6), row["state"]["text"], FONT, CAP)
        put(tx + 104, Y(6), row["zip"]["text"], FONT, CAP)
        put(OX, Y(7), row["owes_head"]["text"], BOLD)
        for k, it in enumerate(row["owes"]):
            option(OX, Y(8 + k), it, CEND - OX - 12)
        if len(label_rows(row["community"]["text"], FONT, SIZE, CEND - OX - 12)) > 2:
            raise bad("community-debt label does not fit two rows")
        option(OX, Y(12), row["community"], CEND - OX - 12, EL)
        x = put(OX, Y(14), row["date"]["text"], BOLD) + 5
        rule(x, CEND, Y(14))
        # property column
        if put(PX, Y(0), row["describe"]["text"], BOLD) > PEND:
            raise bad("'Describe the property' label does not fit its column")
        c.setLineWidth(0.4)
        c.rect(PX - 2, Y(2) - 2, PEND - PX + 4, 2 * EL, fill=0, stroke=1)
        for x0, x1 in ((AX, BX - 6), (BX, CX - 6), (CX, RIGHT)):
            rule(x0, x1, Y(0))
        size = next((s for s in (SIZE, 7.5, 7) if c.stringWidth(row["status_head"]["text"], BOLD, s) <= PEND - PX), None)
        if size is None:
            raise bad("'As of the date you file' label does not fit its column")
        put(PX, Y(3), row["status_head"]["text"], BOLD, size)
        for k, it in enumerate(row["status"]):
            option(PX, Y(4 + k), it, PEND - PX - 12)
        put(PX, Y(7), row["lien_head"]["text"], BOLD)
        r = 8
        for it in row["lien"]:
            option(PX, Y(r), it, PEND - PX - 12, EL)
            r += len(label_rows(it["text"], FONT, SIZE, PEND - PX - 12))
        if r != 13:
            raise bad("nature-of-lien options do not fill rows 8-12 of the entry")
        rule(PX + 12, PEND, Y(13))                                     # write-in for Other
        x = put(PX, Y(14), row["last4"]["text"], BOLD) + 6
        digits(x, Y(14), cl["last4"] if cl else "")
        if cl:
            answer(tx, Y(0), cl["name"], CEND, f"{what}: creditor_name")
            answer(tx, Y(2), cl["street"], CEND, f"{what}: street", 2, 2 * EL)     # a long street runs on to the line under its caption
            answer(tx, Y(5), cl["city"], CEND, f"{what}: city, state and zip")
            answer(put(OX, Y(14), row["date"]["text"], BOLD) + 5, Y(14), cl["date"], CEND, f"{what}: date_incurred")
            answer(PX, Y(1), cl["description"], PEND, f"{what}: property_description", 2)
            if cl["other"]:
                answer(PX + 12, Y(13), cl["other"], PEND, f"{what}: lien_other")
            dollars(AX, Y(0), cl["a"], BX - 4, f"{what}: Column A")
            dollars(BX, Y(0), cl["b"], CX - 4, f"{what}: Column B")
            if cl["c"] is not None:
                dollars(CX, Y(0), cl["c"], RIGHT, f"{what}: Column C")
        rule(LEFT, RIGHT, Y(14) - 4, 0.6)
        return Y(14) - 4

    def total(y, it, cents):
        y, _ = para(tx, y, it["text"], AX - 12 - tx, BOLD)
        rule(AX, RIGHT, y)
        if cents is not None:
            dollars(AX, y, cents, RIGHT, "Column A total")
        return y

    def notice(top, row, n):
        Y = lambda r: top - r * LEAD
        x = put(RX, Y(0), row["line"]["text"])
        rule(x + 4, x + 30, Y(0))
        put(x + 6, Y(0), n["line"], FONT, ASIZES[0])
        for r in (1, 3, 5):
            rule(tx, RX - 12, Y(r))
        answer(tx, Y(1), n["name"], RX - 12, "d.notice_parties: name", lead=LEAD)
        put(tx, Y(2), row["name"]["text"], FONT, CAP)
        x = put(RX, Y(2), row["last4"]["text"]) + 6
        digits(x, Y(2), n["last4"])
        answer(tx, Y(3), n["street"], RX - 12, "d.notice_parties: street", lead=LEAD)
        put(tx, Y(4), row["number"]["text"], FONT, CAP)
        put(tx + 50, Y(4), row["street"]["text"], FONT, CAP)
        answer(tx, Y(5), n["city"], RX - 12, "d.notice_parties: city, state and zip", lead=LEAD)
        put(tx, Y(6), row["city"]["text"], FONT, CAP)
        put(tx + 130, Y(6), row["state"]["text"], FONT, CAP)
        put(tx + 180, Y(6), row["zip"]["text"], FONT, CAP)
        rule(LEFT, RIGHT, Y(6) - 4, 0.25)
        return Y(6) - 4

    # ---------------------------------------------------------------- page 1: caption (same boxed style as 106C / 106Sum)
    box_left, box_right, box_top, box_bottom = LEFT, 5.6*inch, 10.7*inch, 8.15*inch
    c.setStrokeColorRGB(0, 0, 0)
    c.setLineWidth(0.8)
    c.rect(box_left, box_bottom, box_right - box_left, box_top - box_bottom)
    bar_h = 0.28*inch
    c.setFillColorRGB(0, 0, 0)
    c.rect(box_left, box_top - bar_h, box_right - box_left, bar_h, fill=1, stroke=0)
    c.setFillColorRGB(1, 1, 1)
    put(box_left + 6, box_top - bar_h + 6, cap_left[0]["text"], BOLD, 8)
    c.setFillColorRGB(0, 0, 0)
    put(box_left + 6, 10.2*inch, cap_left[1]["text"], FONT, 9)                 # Debtor 1
    put(box_left + 70, 10.2*inch, d1, FONT, 10)
    put(box_left + 70, 10.02*inch, name_labels, FONT, 7)
    put(box_left + 6, 9.7*inch, cap_left[5]["text"], FONT, 9)                  # Debtor 2 (blank)
    put(box_left + 6, 9.52*inch, cap_left[6]["text"], FONT, 7)
    put(box_left + 70, 9.52*inch, "          ".join(it["text"] for it in cap_left[7:10]), FONT, 7)
    put(box_left + 6, 9.2*inch, cap_left[10]["text"])                          # court
    put(box_left + 6, 8.98*inch, f"{answers.get('meta.district', 'Eastern')} District of {answers.get('meta.state', 'Virginia')}")
    put(box_left + 6, 8.55*inch, cap_left[11]["text"])                         # case number
    put(box_left + 80, 8.55*inch, case)
    put(box_left + 6, 8.35*inch, cap_left[12]["text"], FONT, 7)
    option(5.9*inch, 10.3*inch, cap_right[0], 1.1*inch)                        # amended box only on this form

    put(LEFT, 7.75*inch, title[0]["text"], BOLD, 12)
    put(LEFT, 7.45*inch, title[1]["text"], BOLD, 10)
    c.setFont(FONT, 8)
    c.drawRightString(RIGHT, 7.45*inch, title[2]["text"])
    y, _ = para(LEFT, 7.22*inch, title[3]["text"], RIGHT - LEFT)

    # ---------------------------------------------------------------- line 1
    y -= LEAD + 5
    put(LEFT, y, f"{line1[0]['n']}.", BOLD)
    y, _ = para(tx, y, line1[0]["text"], RIGHT - tx, BOLD)
    for it in line1[1:]:
        y, _ = option(tx, y - LEAD - 1, it, RIGHT - tx - 12)

    # ---------------------------------------------------------------- Part 1: line 2 and entries 2.1, 2.2
    y = part_heading(y - LEAD - 7, blocks["part1"]["items"][0]["text"])
    y = headings(y + 3, page1)
    rows1 = list(page1["rows"].values())
    y = entry(y, rows1[0], first[0] if first else None, "page 1")              # 2.1 is always drawn
    for row, cl in zip(rows1[1:], first[1:]):                                  # 2.2 only for a second claim
        y = entry(y, row, cl, "page 1")
    total(y - LEAD - 2, p1_total[0], total_p1 if l1 == "yes" else None)

    # ---------------------------------------------------------------- Additional Page: entries 2.3-2.5, only for a 3rd claim and later
    if rest:
        y = part_heading(new_page("page 1"), extra["lead"][0]["text"])
        y = headings(y + 3, extra)
        for row, cl in zip(extra["rows"].values(), rest):
            y = entry(y, row, cl, "Additional Page")
        y = total(y - LEAD - 2, ap_totals[0], total_ap)
        total(y - LEAD - 2, ap_totals[1], total_p1 + total_ap)                 # the figure Form 106Sum line 2a asks for

    # ---------------------------------------------------------------- Part 2: only when there is someone to notify
    if notices:
        y = part_heading(new_page("Additional Page" if rest else "page 1"), part2[0]["text"])
        y, _ = para(LEFT, y, part2[1]["text"], RIGHT - LEFT)
        y -= LEAD + 8
        for row, n in zip(notice_rows, notices):
            y = notice(y, row, n) - LEAD - 4
    if page[0] != PAGES:
        raise ValueError(f"Form 106D did not come out at {PAGES} page(s). Refusing to generate.")
    footer("Part 2 page" if notices else "Additional Page" if rest else "page 1")


def draw_form_106C(c, answers):
    """Form 106C — drawn from 106C_sequence.json (locked).

    Every piece of official text is read from the sequence file and drawn in the
    file's order. Nothing is typed here except answers, line numbers, the $ sign
    of a dollar amount, and the continuation-page header, all of which are on the
    official form. The page breaks where the official form breaks: after line 3.

    Answer keys
      c.line_1        'state' or 'federal' (exactly one set of exemptions)
      c.exemptions    list of claimed items, in the order claimed. 0 to 13 items.
                      Items 1-2 are drawn on page 1; items 3-13 on Part 2: Additional Page.
                      Each item is an object with exactly these keys:
                        description       brief description of the property
                        schedule_ab_line  line on Schedule A/B that lists it, e.g. "3.1"
                        current_value     dollar amount (number, or {amount_cents})
                        amount_box        'dollar' or 'fmv' (exactly one box)
                        amount            dollar amount; required when amount_box is
                                          'dollar', must be absent when it is 'fmv'
                        law               the specific law that allows the exemption
      (line 2.1)      no key: computed here from the specific amounts in c.exemptions
      c.line_3        'yes' or 'no'
      c.line_3a       'yes' or 'no' when c.line_3 is 'yes'; must be absent otherwise
    Everything is read and checked before anything is drawn. A row that is missing
    any part is refused; an empty row is never drawn.
    """
    seq = json.loads(Path(__file__).parent.joinpath("106C_sequence.json").read_text(encoding="utf-8"))
    blocks = {b["name"]: b for b in seq["blocks"]}
    foot = seq["footer"]
    for name in ("caption", "title", "part1", "line2_rows", "line2_1", "line3", "part2", "part2_rows"):
        if name not in blocks:
            raise ValueError(f"106C_sequence.json has no block {name!r}.")
    cap_left = blocks["caption"]["columns"]["left"]
    cap_right = blocks["caption"]["columns"]["right"]
    title = blocks["title"]["items"]
    if (len(cap_left), len(cap_right), len(title)) != (13, 1, 5) or "option" not in cap_right[0]:
        raise ValueError("106C_sequence.json does not have the caption/title layout this function was written for.")

    def table_spec(name):
        """Column headings and per-row labels of one repeating-row block, as the file lists them."""
        b = blocks[name]
        cols = b["columns"]
        if list(cols) != ["property", "value", "amount", "laws"]:
            raise ValueError(f"106C_sequence.json block {name!r} does not have the four columns this function was written for.")
        spec = {"shown": int(b["repeat"]["rows_shown"]), "rows": {},
                "heads": {k: [it for it in v if "row" not in it] for k, v in cols.items()}}
        if [len(spec["heads"][k]) for k in cols] != [1, 2, 2, 1]:
            raise ValueError(f"106C_sequence.json block {name!r} does not have the column headings this function was written for.")
        for r in range(1, spec["shown"] + 1):
            prop = [it for it in cols["property"] if it.get("row") == r]
            amt = [it for it in cols["amount"] if it.get("row") == r]
            dollar = [it for it in amt if "answer" in it]
            fmv = [it for it in amt if "answer" not in it]
            if (len(prop), len(dollar), len(fmv)) != (2, 1, 1) or any("option" not in it for it in amt) \
                    or dollar[0]["option"]["group"] != fmv[0]["option"]["group"]:
                raise ValueError(f"106C_sequence.json block {name!r} row {r} does not have the labels this function was written for.")
            spec["rows"][r] = (prop[0], prop[1], dollar[0], fmv[0])
        return spec

    page1, page2 = table_spec("line2_rows"), table_spec("part2_rows")
    if not blocks["part2"]["items"]:
        raise ValueError("106C_sequence.json has no Part 2 heading.")

    opt = {cap_right[0]["option"]["id"]: cap_right[0]}
    for name in ("part1", "line3"):
        for it in blocks[name]["items"]:
            if "option" in it:
                opt[it["option"]["id"]] = it
    for oid in ("amended", "l1_state", "l1_federal", "l3_no", "l3_yes", "l3a_no", "l3a_yes"):
        if oid not in opt:
            raise ValueError(f"106C_sequence.json has no option {oid!r}.")

    # ---------------------------------------------------------------- answers
    # Everything is read and checked before anything is drawn.
    raw = answers.get("meta.amended", "no")
    if raw not in ("yes", "no"):
        raise ValueError(f"meta.amended must be 'yes' or 'no', got {raw!r}")
    l1 = answers.get("c.line_1")
    if l1 not in ("state", "federal"):
        raise ValueError(f"c.line_1 must be 'state' or 'federal' (exactly one), got {l1!r}")
    l3 = require_yes_no(answers, "c.line_3")
    checked = {"l1_" + l1, "l3_" + l3}
    if raw == "yes":
        checked.add("amended")
    if l3 == "yes":
        checked.add("l3a_" + require_yes_no(answers, "c.line_3a"))
    elif answers.get("c.line_3a") is not None:
        raise ValueError("c.line_3a is answered but c.line_3 is 'no'. The 1,215-day question is answered only when line 3 is Yes. Refusing to generate.")

    def to_cents(v, what):
        """Whole cents. Raise when there is no number: never $0.00 by default."""
        if isinstance(v, dict):
            v = v.get("amount_cents")
            scale = 1
        else:
            scale = 100
        if v is None or isinstance(v, bool) or not isinstance(v, (int, float)):
            raise ValueError(f"Missing required amount: {what} is not a number (got {v!r}). Refusing to generate.")
        if v < 0:
            raise ValueError(f"{what} is negative. Refusing to generate.")
        return int(round(v * scale))

    def words(v, what, kinds=(str,)):
        if isinstance(v, bool) or not isinstance(v, kinds) or not " ".join(str(v).split()):
            raise ValueError(f"Missing required answer: {what}")
        return " ".join(str(v).split())

    listed = require_list(answers, "c.exemptions")
    # Empty is allowed. Official Form 106C does not require a claim.
    # Line 1 and line 3 are still required (checked above). No rows are drawn.
    # Do not invent a claim. Do not print None or N/A.
    if len(listed) > page1["shown"] + page2["shown"]:
        raise ValueError(f"c.exemptions has {len(listed)} items. This sequence covers {page1['shown']} + {page2['shown']} = "
                         f"{page1['shown'] + page2['shown']}; a second Additional Page is not in it. Refusing to generate.")
    ROW_KEYS = {"description", "schedule_ab_line", "current_value", "amount_box", "amount", "law"}
    claims = []
    for i, e in enumerate(listed, 1):
        what = f"c.exemptions item {i}"
        if not isinstance(e, dict):
            raise ValueError(f"{what} must be an object, got {type(e).__name__}")
        extra = sorted(set(e) - ROW_KEYS)
        if extra:
            raise ValueError(f"{what} has keys this form does not use: {', '.join(extra)}. Refusing to generate.")
        box = e.get("amount_box")
        if box not in ("dollar", "fmv"):
            raise ValueError(f"{what}: amount_box must be 'dollar' or 'fmv' (exactly one box), got {box!r}")
        if box == "fmv" and e.get("amount") is not None:
            raise ValueError(f"{what}: amount must be absent when amount_box is 'fmv'. Refusing to generate.")
        claims.append({
            "description": words(e.get("description"), f"{what}: description"),
            "line": words(e.get("schedule_ab_line"), f"{what}: schedule_ab_line", (str, int, float)),
            "value": to_cents(e.get("current_value"), f"{what}: current_value"),
            "amount": to_cents(e.get("amount"), f"{what}: amount") if box == "dollar" else None,
            "law": words(e.get("law"), f"{what}: law"),
        })
    first, rest = claims[:page1["shown"]], claims[page1["shown"]:]
    for spec, part in ((page1, first), (page2, rest)):
        for r, cl in enumerate(part, 1):
            dol_it, fmv_it = spec["rows"][r][2], spec["rows"][r][3]
            checked.add((dol_it if cl["amount"] is not None else fmv_it)["option"]["id"])

    # Line 2.1: the specific-dollar amounts in Column C, page 1 and Additional Page together.
    # 100% of fair market value claims are not added. Always print the line (Rule 9009); blank amount when no specific dollars.
    specific = [cl["amount"] for cl in claims if cl["amount"] is not None]
    line21 = blocks["line2_1"]["items"]
    if len(line21) != 1 or not line21[0]["text"].startswith("2.1 ") or line21[0].get("answer", {}).get("kind") != "money_optional":
        raise ValueError("106C_sequence.json block 'line2_1' does not have the line 2.1 label this function was written for.")
    if any(type(a) is not int or a < 0 for a in specific):
        raise ValueError("Line 2.1 total cannot be computed: a specific amount in Column C is not a dollar amount. Refusing to generate.")
    total21 = f"${sum(specific) / 100:,.2f}" if specific else ""          # blank when nothing to sum; always draw the line
    # Official blank shows $_____. Print the $ and an underline when there is no total, so the sequence test accepts it and no number is invented.

    # ---------------------------------------------------------------- layout
    FONT, BOLD, SIZE, LEAD = "Times-Roman", "Times-Bold", 8, 11
    ASIZE = 9                                    # answers
    LEFT, TAB = 0.5*inch, 0.3*inch
    RIGHT = 7.9*inch
    # Page 1 may use 0.48 so line 2.1 does not refuse forms that stamped before the line was added.
    # Page 2 (Additional Page) keeps 0.75. Footer text is at 0.45; 0.48 on page 2 lets rows print over the footer.
    FLOOR_PAGE1 = 0.48*inch
    FLOOR_PAGE2 = 0.75*inch
    PX, VX, AX, LX = 46, 224, 304, 438           # table columns: property, value, amount, laws
    PAGES = 2 if rest else 1
    tx = LEFT + TAB                              # where a line's text, notes and options start
    page = [1]
    d1 = "  ".join(p for p in (answers.get("debtor1.first_name", ""), answers.get("debtor1.middle_name", ""), answers.get("debtor1.last_name", "")) if p)
    case = str(answers.get("meta.case_number", ""))
    name_labels = "          ".join(it["text"] for it in cap_left[2:5])

    def put(x, y, s, font=FONT, size=SIZE):
        floor = FLOOR_PAGE1 if page[0] == 1 else FLOOR_PAGE2
        if y < floor:
            raise ValueError("Form 106C layout ran into the footer (descriptions or laws are too long for the page). Refusing to generate.")
        c.setFont(font, size)
        c.drawString(x, y, s)
        return x + c.stringWidth(s, font, size)

    def para(x, y, s, width, font=FONT, size=SIZE):
        """Wrapped text. Returns (y of last row, x where the last row ends)."""
        end = x
        for i, row in enumerate(wrap_to_width(c, s, font, size, width)):
            if i:
                y -= LEAD
            end = put(x, y, row, font, size)
        return y, end

    def fitted(s, font, size, width, what):
        """Wrapped rows; refuse a single word that is wider than its column."""
        rows = wrap_to_width(c, s, font, size, width)
        if any(c.stringWidth(r, font, size) > width for r in rows):
            raise ValueError(f"{what} has a word too wide for its column. Refusing to generate.")
        return rows

    def rule(x0, x1, y, weight=0.4):
        c.setStrokeColorRGB(0, 0, 0)
        c.setLineWidth(weight)
        c.line(x0, y - 1.5, x1, y - 1.5)

    def option(x, y, oid, width):
        draw_checkbox(c, x, y, oid in checked)
        return para(x + 12, y, opt[oid]["text"], width)

    def part_heading(y, text):
        label, _, rest_ = text.partition(": ")
        c.setFillColorRGB(0, 0, 0)
        c.rect(LEFT, y - 3, 0.6*inch, 12, fill=1, stroke=0)
        c.setFillColorRGB(1, 1, 1)
        put(LEFT + 5, y, label + ":", BOLD, 9)
        c.setFillColorRGB(0, 0, 0)
        put(LEFT + 0.75*inch, y, rest_, BOLD, 9)
        rule(LEFT, RIGHT, y - 3)
        return y - LEAD - 6

    def footer():
        draw_footer(c, foot["form_label"].replace("Official Form ", ""), foot["title"], page[0], PAGES)
        c.setFont(FONT, 8)

    def new_page():
        footer()
        c.showPage()
        page[0] += 1
        y = 10.6*inch
        put(LEFT, y, cap_left[1]["text"])
        put(LEFT + 70, y, d1, FONT, 9)
        x = put(4.9*inch, y, "Case number (if known)")
        put(x + 6, y, case, FONT, 9)
        put(LEFT + 70, y - 10, name_labels, FONT, 7)
        rule(LEFT, RIGHT, y - 14)
        return 10.1*inch

    def flow(y, items):
        """Numbered lines, their notes and their options, strictly in the file's order."""
        for it in items:
            if "option" in it:
                nested = "if_checked" in seq["groups"][it["option"]["group"]]      # a follow-up under another option
                x = tx + (24 if nested else 0)
                y, _ = option(x, y - LEAD - 2, it["option"]["id"], RIGHT - x - 12)
            elif "n" in it:
                y -= LEAD + 7
                put(LEFT, y, f"{it['n']}.")
                y, _ = para(tx, y, it["text"], RIGHT - tx)
            else:
                y, _ = para(tx, y - LEAD, it["text"], RIGHT - tx)
        return y

    def table(y, spec, part, where):
        """Column headings, then one row per claimed item. y is the baseline of the first heading row."""
        xs = {"property": PX, "value": VX, "amount": AX, "laws": LX}
        ends = {"property": VX - 8, "value": AX - 8, "amount": LX - 8, "laws": RIGHT}
        depth = 0
        for col, heads in spec["heads"].items():
            k = 0
            for h, it in enumerate(heads):
                font = FONT if h else BOLD
                for row in fitted(it["text"], font, SIZE, ends[col] - xs[col], f"106C_sequence.json heading {it['text']!r}"):
                    put(xs[col], y - k * LEAD, row, font)
                    k += 1
            depth = max(depth, k)
        y -= (depth - 1) * LEAD
        rule(PX, RIGHT, y - 3, 0.6)
        y -= LEAD + 8
        DX = PX + 62                                                   # description answer starts here
        for r, cl in enumerate(part, 1):
            desc_it, line_it, dol_it, fmv_it = spec["rows"][r]
            what = f"{where} row {r}"
            desc = fitted(cl["description"], FONT, ASIZE, ends["property"] - DX, f"{what}: description")
            law = fitted(cl["law"], FONT, ASIZE, RIGHT - LX, f"{what}: law")
            fmv = fitted(fmv_it["text"], FONT, SIZE, ends["amount"] - AX - 12, "106C_sequence.json 100% label")
            value = f"${cl['value'] / 100:,.2f}"                       # one word, so it reads as one amount
            if c.stringWidth(value, FONT, ASIZE) > ends["value"] - VX:
                raise ValueError(f"{what}: current value is too wide for its column. Refusing to generate.")
            at_line = max(len(desc), 2)                                # row of the Schedule A/B line label
            depth = max(at_line + 1, 1 + len(fmv), len(law))
            # property: description, then the Schedule A/B line
            if put(PX, y, desc_it["text"]) > DX - 3:
                raise ValueError("106C_sequence.json description label is too wide for its column.")
            for k, row in enumerate(desc):
                put(DX, y - k * LEAD, row, FONT, ASIZE)
            x = put(PX, y - at_line * LEAD, line_it["text"])
            if x + 6 + c.stringWidth(cl["line"], FONT, ASIZE) > ends["property"]:
                raise ValueError(f"{what}: schedule_ab_line is too wide for its column. Refusing to generate.")
            put(x + 6, y - at_line * LEAD, cl["line"], FONT, ASIZE)
            # current value
            put(VX, y, value, FONT, ASIZE)
            # amount: the $ box with its official $ label, then the 100% box
            draw_checkbox(c, AX, y, dol_it["option"]["id"] in checked)
            x = put(AX + 12, y, dol_it["text"])
            if cl["amount"] is not None:
                amount = f"{cl['amount'] / 100:,.2f}"                  # a separate word; the $ is the label's
                if x + 4 + c.stringWidth(amount, FONT, ASIZE) > ends["amount"]:
                    raise ValueError(f"{what}: amount is too wide for its column. Refusing to generate.")
                put(x + 4, y, amount, FONT, ASIZE)
            else:
                rule(x + 4, x + 64, y)                                 # left blank: the 100% box is checked
            draw_checkbox(c, AX, y - LEAD, fmv_it["option"]["id"] in checked)
            for k, row in enumerate(fmv):
                put(AX + 12, y - (1 + k) * LEAD, row)
            # laws
            for k, row in enumerate(law):
                put(LX, y - k * LEAD, row, FONT, ASIZE)
            y -= (depth - 1) * LEAD
            rule(PX, RIGHT, y - 4, 0.25)
            y -= LEAD + 8
        return y + LEAD + 8 - 4                                        # the last rule

    # ---------------------------------------------------------------- page 1: caption (same boxed style as 106Sum)
    box_left, box_right, box_top, box_bottom = LEFT, 5.6*inch, 10.7*inch, 8.15*inch
    c.setStrokeColorRGB(0, 0, 0)
    c.setLineWidth(0.8)
    c.rect(box_left, box_bottom, box_right - box_left, box_top - box_bottom)
    bar_h = 0.28*inch
    c.setFillColorRGB(0, 0, 0)
    c.rect(box_left, box_top - bar_h, box_right - box_left, bar_h, fill=1, stroke=0)
    c.setFillColorRGB(1, 1, 1)
    put(box_left + 6, box_top - bar_h + 6, cap_left[0]["text"], BOLD, 8)
    c.setFillColorRGB(0, 0, 0)
    put(box_left + 6, 10.2*inch, cap_left[1]["text"], FONT, 9)                 # Debtor 1
    put(box_left + 70, 10.2*inch, d1, FONT, 10)
    put(box_left + 70, 10.02*inch, name_labels, FONT, 7)
    put(box_left + 6, 9.7*inch, cap_left[5]["text"], FONT, 9)                  # Debtor 2 (blank)
    put(box_left + 6, 9.52*inch, cap_left[6]["text"], FONT, 7)
    put(box_left + 70, 9.52*inch, "          ".join(it["text"] for it in cap_left[7:10]), FONT, 7)
    put(box_left + 6, 9.2*inch, cap_left[10]["text"])                          # court
    put(box_left + 6, 8.98*inch, f"{answers.get('meta.district', 'Eastern')} District of {answers.get('meta.state', 'Virginia')}")
    put(box_left + 6, 8.55*inch, cap_left[11]["text"])                         # case number
    put(box_left + 80, 8.55*inch, case)
    put(box_left + 6, 8.35*inch, cap_left[12]["text"], FONT, 7)
    option(5.9*inch, 10.3*inch, "amended", 1.1*inch)                           # amended box only on this form

    put(LEFT, 7.75*inch, title[0]["text"], BOLD, 12)
    put(LEFT, 7.45*inch, title[1]["text"], BOLD, 10)
    c.setFont(FONT, 8)
    c.drawRightString(RIGHT, 7.45*inch, title[2]["text"])
    y, _ = para(LEFT, 7.2*inch, title[3]["text"], RIGHT - LEFT)
    y, _ = para(LEFT, y - LEAD - 3, title[4]["text"], RIGHT - LEFT)

    # ---------------------------------------------------------------- Part 1: lines 1-2, the rows, line 3
    items = blocks["part1"]["items"]
    y = part_heading(y - LEAD - 6, items[0]["text"]) + 5
    y = flow(y, items[1:])
    y = table(y - LEAD - 4, page1, first, "page 1")
    # line 2.1: always printed (Rule 9009). Amount is the specific-dollar sum, or $ and an underline when none.
    number, _, label = line21[0]["text"].partition(" ")
    y -= LEAD
    put(LEFT, y, number)
    y, _ = para(tx, y, label, AX - 8 - tx)
    if total21:
        if AX + 12 + c.stringWidth(total21, FONT, ASIZE) > LX - 8:
            raise ValueError("Line 2.1 total is too wide for Column C. Refusing to generate.")
        put(AX + 12, y, total21, FONT, ASIZE)
    else:
        put(AX + 12, y, "$", FONT, ASIZE)
        rule(AX + 12 + c.stringWidth("$", FONT, ASIZE) + 2, AX + 12 + 64, y)
    y = flow(y, blocks["line3"]["items"])

    # ---------------------------------------------------------------- Part 2: Additional Page, only for a 3rd item and later
    if rest:
        y = part_heading(new_page(), blocks["part2"]["items"][0]["text"])
        table(y - 2, page2, rest, "Additional Page")
    if page[0] != PAGES:
        raise ValueError(f"Form 106C did not come out at {PAGES} page(s). Refusing to generate.")
    footer()


def draw_form_106I(c, answers):
    """Schedule I — drawn from 106I_sequence.json (locked).

    Every piece of official text is read from the sequence file, in the file's
    order. Nothing is typed here except answers, the right-hand line-number
    column, the +, = and $ signs of the amount columns, and the continuation-page
    header, all of which are on the official form. The page breaks where the
    official form breaks: after line 4.

    The Debtor 2 / non-filing spouse column is drawn blank. Answers for a
    Debtor 2 or non-filing spouse are not built.
    """
    seq = json.loads(Path(__file__).parent.joinpath("106I_sequence.json").read_text(encoding="utf-8"))
    blocks = {b["name"]: b for b in seq["blocks"]}
    foot = seq["footer"]
    cap_left = blocks["caption"]["columns"]["left"]
    cap_right = blocks["caption"]["columns"]["right"]
    title = blocks["title"]["items"]
    p1_left = blocks["part1"]["columns"]["left"]
    part2 = blocks["part2"]["items"]
    if (len(cap_left), len(cap_right), len(title), len(p1_left)) != (13, 4, 5, 4):
        raise ValueError("106I_sequence.json does not have the caption/title/Part 1 layout this function was written for.")
    if [it.get("n") for it in part2[:6]] != [None] * 5 + ["2"]:
        raise ValueError("106I_sequence.json does not have the Part 2 opening this function was written for.")

    by_n, kids, opt, field = {}, {}, {}, {}
    for b in seq["blocks"]:
        for lst in (b["columns"].values() if "columns" in b else [b["items"]]):
            for it in lst:
                if "n" in it:
                    by_n[it["n"]] = it
                if "option" in it:
                    opt[it["option"]["id"]] = it
                elif "parent" in it and not it.get("optional"):
                    kids.setdefault(it["parent"], []).append(it)
    for it in blocks["part1"]["columns"]["fields"]:
        if "option" not in it:
            field[it["text"].split()[0]] = it          # Debtor, Employment, Occupation, Employer’s (address is last), Number, City, How
    f_items = [it for it in blocks["part1"]["columns"]["fields"] if "option" not in it]
    if len(f_items) != 9:
        raise ValueError("106I_sequence.json does not have the Part 1 fields this function was written for.")
    F_D1, F_D2, F_STATUS, F_OCC, F_NAME, F_ADDR, F_STREET, F_CITY, F_LONG = f_items
    copy4 = next(it for it in part2 if it.get("optional") and it.get("parent") == "4")

    # ---------------------------------------------------------------- answers
    # Everything is read and checked before anything is drawn.
    def need_text(key):
        val = str(answers.get(key, "")).strip()
        if not val:
            raise ValueError(f"Missing required answer: {key}")
        return val

    status = str(answers.get("i.employment_status", "")).strip().lower()
    if status not in ("employed", "not employed"):
        raise ValueError(f"i.employment_status must be 'Employed' or 'Not employed', got {answers.get('i.employment_status')!r}")
    employed = status == "employed"
    # Official line is blank when not employed. The form does not ask it then.
    occupation = need_text("i.occupation") if employed else ""
    emp_name = emp_long = ""
    emp_addr = []
    if employed:
        emp_name = need_text("i.employer_name")
        emp_long = need_text("i.how_long")
        raw_addr = need_text("i.employer_address")
        # street on the first line, the rest on the next: split at a line break, else at the first comma
        parts = raw_addr.split("\n", 1) if "\n" in raw_addr else raw_addr.split(",", 1)
        emp_addr = [" ".join(p.split()) for p in parts if p.strip()]
    change = require_yes_no(answers, "i.line_13")
    explain = ""
    if change == "yes":
        explain = need_text("i.line_13_explain")

    targets = [f.split("=")[0].strip() for f in seq["formulas"]]
    cents, specify = {}, {}
    for it in part2:
        n, kind = it.get("n"), it.get("answer", {}).get("kind")
        if not n or n in targets or kind not in ("money", "money+text"):
            continue
        key = f"i.line_{n}"
        # Wages and payroll deductions are asked only when employed.
        # A not-employed filer has no amounts. Official lines print $0.
        if not employed and n in ("2", "3", "5a", "5b", "5c", "5d", "5e", "5f", "5g", "5h"):
            cents[n] = 0
            continue
        cents[n] = int(round(require_money(answers, key) * 100))
        if kind == "money+text":
            specify[n] = str(answers.get(f"{key}_specify", "")).strip()
            if cents[n] and not specify[n]:
                raise ValueError(f"Line {n} has an amount but no description: {key}_specify")
    for f in seq["formulas"]:
        target, expr = [s.strip() for s in f.split("=")]
        total = 0
        for sign, n, optional in re.findall(r"([+-]?)\s*(\w+)(\??)", expr):
            if n not in cents and not optional:
                raise ValueError(f"Line {target} needs line {n}")
            total += (-1 if sign == "-" else 1) * cents.get(n, 0)
        cents[target] = total

    # ---------------------------------------------------------------- layout
    FONT, BOLD, SIZE, LEAD = "Times-Roman", "Times-Bold", 8, 11
    LEFT, SUB, TAB = 0.5*inch, 0.72*inch, 0.3*inch
    RIGHT = 7.9*inch
    # Part 1: label column, Debtor 1 column, Debtor 2 column
    LBL_X, D1_X, D2_X = 2.2*inch, 3.5*inch, 5.95*inch
    # Part 2: line number, then Debtor 1 amounts, Debtor 2 blanks, and the last column (lines 10-12)
    NUMCOL, SIGN1, D1R = 4.6*inch, 4.95*inch, 5.8*inch
    SIGN2, D2S, D2E = 5.95*inch, 6.08*inch, 6.8*inch
    TOTNUM, EQX = 6.5*inch, 6.9*inch
    FLOOR = 0.75*inch
    LAST_COL = ("11", "12")                          # amount sits in the last column only
    page = [1]
    d1 = "  ".join(p for p in (answers.get("debtor1.first_name", ""), answers.get("debtor1.middle_name", ""), answers.get("debtor1.last_name", "")) if p)
    case = str(answers.get("meta.case_number", ""))
    name_labels = "          ".join(it["text"] for it in cap_left[2:5])

    def put(x, y, s, font=FONT, size=SIZE):
        if y < FLOOR:
            raise ValueError("Schedule I layout ran into the footer. Refusing to generate.")
        c.setFont(font, size)
        c.drawString(x, y, s)
        return x + c.stringWidth(s, font, size)

    def para(x, y, s, width, font=FONT, size=SIZE):
        """Wrapped text. Returns (y of last row, x where the last row ends)."""
        end = x
        for i, row in enumerate(wrap_to_width(c, s, font, size, width)):
            if i:
                y -= LEAD
            end = put(x, y, row, font, size)
        return y, end

    def rule(x0, x1, y, dash=None):
        c.setStrokeColorRGB(0, 0, 0)
        c.setLineWidth(0.4)
        if dash:
            c.setDash(*dash)
        c.line(x0, y - 1.5, x1, y - 1.5)
        if dash:
            c.setDash()

    def option(x, y, oid, checked, width=RIGHT):
        draw_checkbox(c, x, y, checked)
        return para(x + 12, y, opt[oid]["text"], width - x - 12)

    def part_heading(y, text):
        label, _, rest = text.partition(": ")
        c.setFillColorRGB(0, 0, 0)
        c.rect(LEFT, y - 3, 0.6*inch, 12, fill=1, stroke=0)
        c.setFillColorRGB(1, 1, 1)
        put(LEFT + 5, y, label + ":", BOLD, 9)
        c.setFillColorRGB(0, 0, 0)
        put(LEFT + 0.75*inch, y, rest, BOLD, 9)
        rule(LEFT, RIGHT, y - 3)
        return y - LEAD - 6

    def footer():
        draw_footer(c, foot["form_label"].replace("Official Form ", ""), foot["title"], page[0])
        c.setFont(FONT, 8)

    def new_page():
        footer()
        c.showPage()
        page[0] += 1
        y = 10.6*inch
        put(LEFT, y, cap_left[1]["text"])
        put(LEFT + 70, y, d1, FONT, 9)
        x = put(4.9*inch, y, "Case number (if known)")
        put(x + 6, y, case, FONT, 9)
        put(LEFT + 70, y - 10, name_labels, FONT, 7)
        rule(LEFT, RIGHT, y - 14)
        return 10.1*inch

    def fmt(v):
        return ("-" if v < 0 else "") + f"${abs(v) / 100:,.2f}"

    def right(x, y, s):
        if y < FLOOR:
            raise ValueError("Schedule I layout ran into the footer. Refusing to generate.")
        c.setFont(FONT, 9)
        c.drawRightString(x, y, s)

    def column_heads(y, h1, h2):
        """'For Debtor 1' and 'For Debtor 2 or non-filing spouse' over the amount columns."""
        c.setFont(BOLD, 8)
        c.drawRightString(D1R, y, h1["text"])
        return para(SIGN2, y, h2["text"], D2E - SIGN2, BOLD)[0]

    def amount(y, n, sign=None):
        """The amount cells of line n, with the line number repeated to their left."""
        if n in LAST_COL:
            put(TOTNUM, y, f"{n}.")
            if sign:
                put(EQX, y, sign)
            right(RIGHT, y, fmt(cents[n]))
            return
        put(NUMCOL, y, f"{n}.")
        if sign:
            put(SIGN1, y, sign)
        right(D1R, y, fmt(cents[n]))
        if n == "10":                                # Debtor 1 + Debtor 2 = last column
            put(SIGN2, y, "+")
        elif sign:
            put(SIGN2, y, sign)
        put(D2S, y, "$")                             # Debtor 2 or non-filing spouse: blank
        rule(D2S + 7, D2E, y)
        if n == "10":
            put(EQX, y, "=")
            right(RIGHT, y, fmt(cents[n]))           # no Debtor 2 amount, so the total is Debtor 1's

    def numbered(n, x, y, sign=None, hold=0):
        """One numbered line: label, the notes that belong to it, write-in, amount.
        `hold` notes at the end are left for the caller. Returns the y of its last row."""
        it = by_n[n]
        has_amount = it.get("answer", {}).get("kind") in ("money", "money+text")
        tx = x + TAB
        edge = (TOTNUM if n in LAST_COL else NUMCOL) - 10 if has_amount else RIGHT
        put(x, y, f"{n}.")
        y, end = para(tx, y, it["text"], edge - tx)
        last = it["text"]
        notes = kids.get(n, [])
        for ch in notes[:len(notes) - hold]:
            y, end = para(tx, y - LEAD, ch["text"], edge - tx)
            last = ch["text"]
        if n in specify and last.endswith(":"):
            if specify[n]:
                if end + 5 + c.stringWidth(specify[n], FONT, 9) > edge:
                    raise ValueError(f"i.line_{n}_specify is too long for the line. Refusing to generate.")
                put(end + 5, y, specify[n], FONT, 9)
            else:
                rule(end + 4, edge - 4, y)
        if has_amount:
            amount(y, n, sign)
        return y

    def write_in(x, y, val, x1):
        """An answer in a Part 1 column, wrapped to the column; a blank line when there is none.
        Returns the y of its last row."""
        if not val:
            rule(x, x1, y)
            return y
        for i, row in enumerate(wrap_to_width(c, val, FONT, 9, x1 - x)):
            if c.stringWidth(row, FONT, 9) > x1 - x:
                raise ValueError(f"A Part 1 answer has a word too long for its column: {row!r}. Refusing to generate.")
            if i:
                y -= LEAD
            put(x, y, row, FONT, 9)
        return y

    # ---------------------------------------------------------------- page 1: caption
    box_left, box_right, box_top, box_bottom = LEFT, 5.6*inch, 10.7*inch, 8.15*inch
    c.setStrokeColorRGB(0, 0, 0)
    c.setLineWidth(0.8)
    c.rect(box_left, box_bottom, box_right - box_left, box_top - box_bottom)
    bar_h = 0.28*inch
    c.setFillColorRGB(0, 0, 0)
    c.rect(box_left, box_top - bar_h, box_right - box_left, bar_h, fill=1, stroke=0)
    c.setFillColorRGB(1, 1, 1)
    put(box_left + 6, box_top - bar_h + 6, cap_left[0]["text"], BOLD, 8)
    c.setFillColorRGB(0, 0, 0)
    put(box_left + 6, 10.2*inch, cap_left[1]["text"], FONT, 9)                 # Debtor 1
    put(box_left + 70, 10.2*inch, d1, FONT, 10)
    put(box_left + 70, 10.02*inch, name_labels, FONT, 7)
    put(box_left + 6, 9.7*inch, cap_left[5]["text"], FONT, 9)                  # Debtor 2 (blank)
    put(box_left + 6, 9.52*inch, cap_left[6]["text"], FONT, 7)
    put(box_left + 70, 9.52*inch, "          ".join(it["text"] for it in cap_left[7:10]), FONT, 7)
    put(box_left + 6, 9.2*inch, cap_left[10]["text"])                          # court
    put(box_left + 6, 8.98*inch, f"{answers.get('meta.district', 'Eastern')} District of {answers.get('meta.state', 'Virginia')}")
    put(box_left + 6, 8.55*inch, cap_left[11]["text"])                         # case number
    put(box_left + 80, 8.55*inch, case)
    put(box_left + 6, 8.35*inch, cap_left[12]["text"], FONT, 7)

    raw = answers.get("meta.amended", "no")
    if raw not in ("yes", "no"):
        raise ValueError(f"meta.amended must be 'yes' or 'no', got {raw!r}")
    cx = 5.9*inch
    put(cx, 10.3*inch, cap_right[0]["text"])
    option(cx, 10.08*inch, "amended", raw == "yes")
    y, _ = option(cx, 9.86*inch, "supplement", False)                          # chapter 13 only; never checked here
    rule(cx + 12, cx + 12 + 1.1*inch, y - LEAD - 2)
    put(cx + 12, y - 2*LEAD - 2, cap_right[3]["text"], FONT, 7)

    put(LEFT, 7.75*inch, title[0]["text"], BOLD, 12)
    put(LEFT, 7.45*inch, title[1]["text"], BOLD, 10)
    c.setFont(FONT, 8)
    c.drawRightString(RIGHT, 7.45*inch, title[2]["text"])

    # ---------------------------------------------------------------- page 1: Part 1
    y, _ = para(LEFT, 7.2*inch, title[3]["text"], RIGHT - LEFT)
    top = part_heading(y - LEAD - 6, title[4]["text"])

    # line 1, left column: the question and its notes
    put(LEFT, top, f'{p1_left[0]["n"]}.')
    yl, _ = para(LEFT + 13, top, p1_left[0]["text"], LBL_X - LEFT - 25)
    for note in p1_left[1:]:
        yl, _ = para(LEFT + 13, yl - LEAD - 5, note["text"], LBL_X - LEFT - 25)

    # line 1, right: label column, Debtor 1 column, Debtor 2 column (blank)
    D1_END, D2_END = D2_X - 14, RIGHT
    put(D1_X, top, F_D1["text"], BOLD)
    put(D2_X, top, F_D2["text"], BOLD)
    yf = top - 2*LEAD
    put(LBL_X, yf, F_STATUS["text"])
    option(D1_X, yf, "employed", employed)
    option(D2_X, yf, "d2_employed", False)
    yf -= LEAD + 2
    option(D1_X, yf, "not_employed", not employed)
    option(D2_X, yf, "d2_not_employed", False)

    yf -= 2*LEAD
    put(LBL_X, yf, F_OCC["text"])
    rule(D2_X, D2_END, yf)
    yf = write_in(D1_X, yf, occupation, D1_END)

    yf -= 2*LEAD
    put(LBL_X, yf, F_NAME["text"])
    rule(D2_X, D2_END, yf)
    yf = write_in(D1_X, yf, emp_name, D1_END)

    yf -= 2*LEAD
    put(LBL_X, yf, F_ADDR["text"])
    rule(D2_X, D2_END, yf)
    yf = write_in(D1_X, yf, emp_addr[0] if emp_addr else "", D1_END)
    yf -= LEAD - 2
    put(D1_X, yf, F_STREET["text"], FONT, 7)
    yf -= LEAD + 3
    rule(D2_X, D2_END, yf)
    yf = write_in(D1_X, yf, emp_addr[1] if len(emp_addr) > 1 else "", D1_END)
    yf -= LEAD - 2
    put(D1_X, yf, F_CITY["text"], FONT, 7)

    yf -= 2*LEAD
    x = put(LBL_X, yf, F_LONG["text"])
    rule(D2_X, D2_X + 0.9*inch, yf)
    yf = write_in(max(D1_X, x + 8), yf, emp_long, D1_END)
    y = min(yl, yf)

    # ---------------------------------------------------------------- Part 2, lines 2-4
    y = part_heading(y - LEAD - 8, part2[0]["text"])
    y, _ = para(LEFT + 13, y, part2[1]["text"], RIGHT - LEFT - 13)
    y, _ = para(LEFT + 13, y - LEAD, part2[2]["text"], RIGHT - LEFT - 13)
    y = column_heads(y - LEAD - 6, part2[3], part2[4])

    signs = {"3": "+", "5h": "+", "8h": "+", "11": "+"}
    heads_again = []
    for it in part2[5:]:
        if it.get("optional"):
            if "parent" not in it:
                heads_again.append(it)
                if len(heads_again) == 2:                                      # official page 2 starts here
                    y = new_page()
                    y = column_heads(y, *heads_again)
                    y -= LEAD + 6
                    end = put(LEFT + TAB, y, copy4["text"])
                    rule(end + 4, NUMCOL - 8, y - 1, dash=(1, 3))
                    amount(y, copy4["parent"])
            continue
        if "parent" in it or "option" in it:
            continue                                                           # drawn with the line they belong to
        n = it["n"]
        sub = n[-1].isalpha()
        gap = 2 if sub else 6
        if n == "12":
            y = numbered(n, LEFT, y - LEAD - gap, hold=1)
            cap = kids[n][-1]                                                  # "Combined monthly income", under the amount
            y, _ = para(RIGHT - 0.75*inch, y - LEAD, cap["text"], 0.75*inch, FONT, 7)
        else:
            y = numbered(n, SUB if sub else LEFT, y - LEAD - gap, signs.get(n))

    # line 13 options
    y, _ = option(LEFT + TAB, y - LEAD - 2, "no", change == "no")
    y -= LEAD
    _, end = option(LEFT + TAB, y, "yes", change == "yes")
    if change == "yes":
        x = end + 6
        for row in wrap_to_width(c, explain, FONT, 9, RIGHT - x):
            put(x, y, row, FONT, 9)
            y -= LEAD
    footer()


_NUMDOT_106J = re.compile(r"^\d{1,2}[a-z]?\.$")


def wrap_to_width(c, text, font, size, max_width):
    """Split text into rows no wider than max_width.
    A continuation row never starts with something that looks like a line number
    (for example "20." at the end of "... in lines 4 or 20.").
    """
    rows, line = [], []
    for w in text.split():
        if line and c.stringWidth(" ".join(line + [w]), font, size) > max_width:
            rows.append(line)
            line = [w]
        else:
            line.append(w)
    if line:
        rows.append(line)
    for i in range(1, len(rows)):
        while _NUMDOT_106J.match(rows[i][0]) and len(rows[i - 1]) > 1:
            rows[i].insert(0, rows[i - 1].pop())
    return [" ".join(r) for r in rows]


def draw_form_106J(c, answers):
    """Schedule J — drawn from 106J_sequence.json (locked).

    Every piece of official text is read from the sequence file, in the file's
    order. Nothing is typed here except answers, the right-hand line-number
    column, the + and – operator signs, and the continuation-page header, all of
    which are on the official form. Pages break where the official form breaks:
    after line 4d and after line 20e.
    """
    seq = json.loads(Path(__file__).parent.joinpath("106J_sequence.json").read_text(encoding="utf-8"))
    blocks = {b["name"]: b for b in seq["blocks"]}
    foot = seq["footer"]
    cap_left = blocks["caption"]["columns"]["left"]
    cap_right = blocks["caption"]["columns"]["right"]
    title = blocks["title"]["items"]
    line2 = blocks["line2"]["columns"]
    line3 = blocks["line3"]["columns"]
    part2 = blocks["part2"]["items"]
    if (len(cap_left), len(cap_right), len(title)) != (13, 4, 10):
        raise ValueError("106J_sequence.json does not have the caption/title layout this function was written for.")

    by_n, kids, opt = {}, {}, {}
    for b in seq["blocks"]:
        for lst in (b["columns"].values() if "columns" in b else [b["items"]]):
            for it in lst:
                if "n" in it:
                    by_n[it["n"]] = it
                if "option" in it:
                    opt[it["option"]["id"]] = it
                elif "parent" in it:
                    kids.setdefault(it["parent"], []).append(it)

    # ---------------------------------------------------------------- answers
    # Everything is read and checked before anything is drawn.
    joint = require_yes_no(answers, "j.line_1")
    separate = require_yes_no(answers, "j.line_1_separate_household") if joint == "yes" else None
    has_deps = require_yes_no(answers, "j.line_2")
    deps = []
    if has_deps == "yes":
        deps = require_list(answers, "j.dependents")
        max_rows = len([i for i in opt if i.startswith("dep") and i.endswith("_no")])
        if not deps:
            raise ValueError("j.line_2 is 'yes' but j.dependents is empty")
        if len(deps) > max_rows:
            raise ValueError(f"Schedule J has {max_rows} dependent rows; an attached sheet for more is not yet built. Refusing to generate.")
        for d in deps:
            if not str(d.get("relationship", "")).strip() or str(d.get("age", "")).strip() == "":
                raise ValueError("Each j.dependents entry needs relationship and age")
            if d.get("lives_with_you") not in ("yes", "no"):
                raise ValueError("Each j.dependents entry needs lives_with_you 'yes' or 'no'")
    others = require_yes_no(answers, "j.line_3")
    change = require_yes_no(answers, "j.line_24")
    explain = ""
    if change == "yes":
        explain = str(answers.get("j.line_24_explain", "")).strip()
        if not explain:
            raise ValueError("Missing required answer: j.line_24_explain")

    targets = [f.split("=")[0].strip() for f in seq["formulas"]]
    cents, specify = {}, {}
    for it in part2:
        n, kind = it.get("n"), it.get("answer", {}).get("kind")
        if not n or n in targets or kind not in ("money", "money+text", "money_optional"):
            continue
        key = f"j.line_{n}"
        if n == "23a":
            # copied from Schedule I line 12
            if "i.line_12" in answers:
                cents[n] = int(round(money(answers["i.line_12"]) * 100))
            elif key in answers:
                cents[n] = int(round(money(answers[key]) * 100))
            else:
                raise ValueError("Missing Schedule I line 12 for 23a")
        elif kind == "money_optional":
            if key in answers and answers[key] is not None:
                cents[n] = int(round(money(answers[key]) * 100))
        else:
            cents[n] = int(round(require_money(answers, key) * 100))
        if kind == "money+text":
            specify[n] = str(answers.get(f"{key}_specify", "")).strip()
            if cents.get(n) and not specify[n]:
                raise ValueError(f"Line {n} has an amount but no description: {key}_specify")
    for f in seq["formulas"]:
        target, expr = [s.strip() for s in f.split("=")]
        total = 0
        for sign, n, optional in re.findall(r"([+-]?)\s*(\w+)(\??)", expr):
            if n not in cents and not optional:
                raise ValueError(f"Line {target} needs line {n}")
            total += (-1 if sign == "-" else 1) * cents.get(n, 0)
        cents[target] = total

    # ---------------------------------------------------------------- layout
    FONT, BOLD, SIZE, LEAD = "Times-Roman", "Times-Bold", 8, 11
    LEFT, SUB, TAB = 0.5*inch, 0.72*inch, 0.3*inch
    RIGHT = 7.9*inch
    NUMCOL, SIGNX = 5.95*inch, 6.4*inch          # right-hand line number, operator sign
    OPT_X, REL_X, AGE_X, LIVE_X = 2.6*inch, 4.25*inch, 6.05*inch, 6.85*inch
    FLOOR = 0.75*inch
    page = [1]
    d1 = "  ".join(p for p in (answers.get("debtor1.first_name", ""), answers.get("debtor1.middle_name", ""), answers.get("debtor1.last_name", "")) if p)
    case = str(answers.get("meta.case_number", ""))
    name_labels = "          ".join(it["text"] for it in cap_left[2:5])

    def put(x, y, s, font=FONT, size=SIZE):
        if y < FLOOR:
            raise ValueError("Schedule J layout ran into the footer. Refusing to generate.")
        c.setFont(font, size)
        c.drawString(x, y, s)
        return x + c.stringWidth(s, font, size)

    def para(x, y, s, width, font=FONT, size=SIZE):
        """Wrapped text. Returns (y of last row, x where the last row ends)."""
        end = x
        for i, row in enumerate(wrap_to_width(c, s, font, size, width)):
            if i:
                y -= LEAD
            end = put(x, y, row, font, size)
        return y, end

    def rule(x0, x1, y):
        c.setStrokeColorRGB(0, 0, 0)
        c.setLineWidth(0.4)
        c.line(x0, y - 1.5, x1, y - 1.5)

    def option(x, y, oid, checked, width=RIGHT):
        draw_checkbox(c, x, y, checked)
        return para(x + 12, y, opt[oid]["text"], width)

    def part_heading(y, text):
        label, _, rest = text.partition(": ")
        c.setFillColorRGB(0, 0, 0)
        c.rect(LEFT, y - 3, 0.6*inch, 12, fill=1, stroke=0)
        c.setFillColorRGB(1, 1, 1)
        put(LEFT + 5, y, label + ":", BOLD, 9)
        c.setFillColorRGB(0, 0, 0)
        put(LEFT + 0.75*inch, y, rest, BOLD, 9)
        rule(LEFT, RIGHT, y - 3)
        return y - LEAD - 6

    def footer():
        draw_footer(c, foot["form_label"].replace("Official Form ", ""), foot["title"], page[0])
        c.setFont(FONT, 8)

    def new_page():
        footer()
        c.showPage()
        page[0] += 1
        y = 10.6*inch
        put(LEFT, y, cap_left[1]["text"])
        put(LEFT + 70, y, d1, FONT, 9)
        x = put(4.9*inch, y, "Case number (if known)")
        put(x + 6, y, case, FONT, 9)
        put(LEFT + 70, y - 10, name_labels, FONT, 7)
        rule(LEFT, RIGHT, y - 14)
        return 10.1*inch

    def amount(y, n, sign=None):
        put(NUMCOL, y, f"{n}.")
        if sign:
            put(SIGNX, y, sign)
        if n in cents:
            v = cents[n]
            c.setFont(FONT, 9)
            c.drawRightString(RIGHT, y, ("-" if v < 0 else "") + f"${abs(v) / 100:,.2f}")
        else:
            rule(SIGNX + 12, RIGHT, y)

    def numbered(n, x, y, sign=None):
        """One numbered line: label, the notes that belong to it, write-in, amount.
        Returns the y of its last row."""
        it = by_n[n]
        has_amount = it.get("answer", {}).get("kind") in ("money", "money+text", "money_optional")
        tx = x + TAB
        width = (NUMCOL - 10 if has_amount or n[-1].isalpha() or kids.get(n) is None else RIGHT) - tx
        put(x, y, f"{n}.")
        y, end = para(tx, y, it["text"], width)
        last = it["text"]
        for ch in kids.get(n, []):
            y, end = para(tx, y - LEAD, ch["text"], (NUMCOL - 10 if has_amount else RIGHT) - tx)
            last = ch["text"]
        if n in specify and last.endswith(":"):
            if specify[n]:
                if end + 5 + c.stringWidth(specify[n], FONT, 9) > NUMCOL - 8:
                    raise ValueError(f"j.line_{n}_specify is too long for the line. Refusing to generate.")
                put(end + 5, y, specify[n], FONT, 9)
            else:
                rule(end + 4, NUMCOL - 14, y)
        if has_amount:
            amount(y, n, sign)
        return y

    # ---------------------------------------------------------------- page 1: caption
    box_left, box_right, box_top, box_bottom = LEFT, 5.6*inch, 10.7*inch, 8.15*inch
    c.setStrokeColorRGB(0, 0, 0)
    c.setLineWidth(0.8)
    c.rect(box_left, box_bottom, box_right - box_left, box_top - box_bottom)
    bar_h = 0.28*inch
    c.setFillColorRGB(0, 0, 0)
    c.rect(box_left, box_top - bar_h, box_right - box_left, bar_h, fill=1, stroke=0)
    c.setFillColorRGB(1, 1, 1)
    put(box_left + 6, box_top - bar_h + 6, cap_left[0]["text"], BOLD, 8)
    c.setFillColorRGB(0, 0, 0)
    put(box_left + 6, 10.2*inch, cap_left[1]["text"], FONT, 9)                 # Debtor 1
    put(box_left + 70, 10.2*inch, d1, FONT, 10)
    put(box_left + 70, 10.02*inch, name_labels, FONT, 7)
    put(box_left + 6, 9.7*inch, cap_left[5]["text"], FONT, 9)                  # Debtor 2 (blank)
    put(box_left + 6, 9.52*inch, cap_left[6]["text"], FONT, 7)
    put(box_left + 70, 9.52*inch, "          ".join(it["text"] for it in cap_left[7:10]), FONT, 7)
    put(box_left + 6, 9.2*inch, cap_left[10]["text"])                          # court
    put(box_left + 6, 8.98*inch, f"{answers.get('meta.district', 'Eastern')} District of {answers.get('meta.state', 'Virginia')}")
    put(box_left + 6, 8.55*inch, cap_left[11]["text"])                         # case number
    put(box_left + 80, 8.55*inch, case)
    put(box_left + 6, 8.35*inch, cap_left[12]["text"], FONT, 7)

    raw = answers.get("meta.amended", "no")
    if raw not in ("yes", "no"):
        raise ValueError(f"meta.amended must be 'yes' or 'no', got {raw!r}")
    cx = 5.9*inch
    put(cx, 10.3*inch, cap_right[0]["text"])
    option(cx, 10.08*inch, "amended", raw == "yes")
    y, _ = option(cx, 9.86*inch, "supplement", False, width=RIGHT - cx - 12)   # chapter 13 only; never checked here
    rule(cx + 12, cx + 12 + 1.1*inch, y - LEAD - 2)
    put(cx + 12, y - 2*LEAD - 2, cap_right[3]["text"], FONT, 7)

    put(LEFT, 7.75*inch, title[0]["text"], BOLD, 12)
    put(LEFT, 7.45*inch, title[1]["text"], BOLD, 10)
    c.setFont(FONT, 8)
    c.drawRightString(RIGHT, 7.45*inch, title[2]["text"])

    # ---------------------------------------------------------------- page 1: Part 1
    y, _ = para(LEFT, 7.2*inch, title[3]["text"], RIGHT - LEFT)
    y = part_heading(y - LEAD - 6, title[4]["text"])
    put(LEFT, y, f'{title[5]["n"]}. {title[5]["text"]}')
    y, _ = option(LEFT + TAB, y - LEAD - 1, "l1_no", joint == "no")
    y, _ = option(LEFT + TAB, y - LEAD, "l1_yes", joint == "yes")
    y, _ = option(LEFT + 3*TAB, y - LEAD, "l1_household_no", separate == "no")
    y, _ = option(LEFT + 3*TAB, y - LEAD, "l1_household_yes", separate == "yes")

    # line 2: three columns side by side
    top = y - LEAD - 5
    left2 = line2["left"]
    put(LEFT, top, f'{left2[0]["n"]}. {left2[0]["text"]}')
    yl, _ = para(LEFT + 13, top - LEAD, left2[1]["text"], OPT_X - LEFT - 20)
    yo, _ = option(OPT_X, top, "l2_no", has_deps == "no")
    yo, _ = option(OPT_X, yo - LEAD, "l2_yes", has_deps == "yes", width=REL_X - OPT_X - 24)
    yd = top
    max_rows = len([i for i in opt if i.startswith("dep") and i.endswith("_no")])
    if has_deps == "yes" or max_rows:
        heads = [it for it in line2["dependents"] if "option" not in it]
        edges = [REL_X, AGE_X, LIVE_X, RIGHT + 8]
        yd = min(para(edges[i], top, h["text"], edges[i + 1] - edges[i] - 8)[0] for i, h in enumerate(heads))
        for k in range(1, max_rows + 1):
            d = deps[k - 1] if k <= len(deps) else None
            yd -= LEAD + 2
            if d:
                for x, val, x1 in ((REL_X, str(d["relationship"]).strip(), AGE_X), (AGE_X, str(d["age"]).strip(), LIVE_X)):
                    if x + c.stringWidth(val, FONT, 9) > x1 - 6:
                        raise ValueError("A j.dependents relationship or age is too long for its column. Refusing to generate.")
                    put(x, yd, val, FONT, 9)
            else:
                rule(REL_X, AGE_X - 8, yd)
                rule(AGE_X, LIVE_X - 8, yd)
            option(LIVE_X, yd, f"dep{k}_no", bool(d) and d["lives_with_you"] == "no")
            yd -= LEAD
            option(LIVE_X, yd, f"dep{k}_yes", bool(d) and d["lives_with_you"] == "yes")
    # The last left-column note goes below the last dependent row. test_form_sequence.py
    # looks for line 3's No/Yes after this note, before it looks at the dependent rows,
    # so a dependent row drawn lower than the note would be read as line 3's answer.
    yl, _ = para(LEFT + 13, min(yl, yd) - LEAD, left2[2]["text"], OPT_X - LEFT - 20)
    y = min(yl, yo, yd)

    # line 3: label in the left column, boxes in the middle column
    top = y - LEAD - 5
    put(LEFT, top, f'{line3["left"][0]["n"]}.')
    yl, _ = para(LEFT + 13, top, line3["left"][0]["text"], OPT_X - LEFT - 20)
    option(OPT_X, top, "l3_no", others == "no")
    yo, _ = option(OPT_X, top - LEAD, "l3_yes", others == "yes")
    y = min(yl, yo)

    # ---------------------------------------------------------------- Part 2
    y = part_heading(y - LEAD - 8, part2[0]["text"])
    y, _ = para(LEFT, y, part2[1]["text"], RIGHT - LEFT)
    y, _ = para(LEFT, y - LEAD, part2[2]["text"], NUMCOL - LEFT - 20)
    c.setFont(BOLD, 8)
    c.drawRightString(RIGHT, y, part2[3]["text"])                              # "Your expenses" over the amount column
    signs = {"21": "+", "23b": "–"}
    for it in part2[4:]:
        if "parent" in it or "option" in it:
            continue                                                           # drawn with the line they belong to
        n = it.get("n")
        if n is None:
            if it.get("optional"):                                             # repeated column heading: top of page 2
                y = new_page()
                c.setFont(BOLD, 8)
                c.drawRightString(RIGHT, y, it["text"])
            else:
                y, _ = para(SUB, y - LEAD - 2, it["text"], NUMCOL - SUB)
            continue
        if n == "21":                                                          # official page 3 starts at line 21
            y = new_page() + LEAD
        sub = n[-1].isalpha()
        y = numbered(n, SUB if sub else LEFT, y - LEAD - (2 if sub else 6), signs.get(n))

    # line 24 options
    y, _ = option(LEFT + TAB, y - LEAD - 4, "l24_no", change == "no")
    y -= LEAD
    _, end = option(LEFT + TAB, y, "l24_yes", change == "yes")
    if change == "yes":
        x = end + 6
        for row in wrap_to_width(c, explain, FONT, 9, RIGHT - x):
            put(x, y, row, FONT, 9)
            y -= LEAD
    footer()


def draw_form_122A1(c, answers):
    """Form 122A-1 - drawn from 122A1_sequence.json (locked).

    Every piece of official text is read from the sequence file and drawn in the
    file's order. Nothing is typed here except answers, the continuation-page
    header, the footer, and the form's own operator signs (- + = x) and repeated
    line numbers beside amounts. Page 2 starts at the repeated Column A / Column B
    headings before line 8, where the official form breaks.

    Answer keys (no others; any other key is refused)
      meta.case_number                 text or blank
      meta.amended_filing              'yes' / 'no' (or true / false); absent means not checked
      debtor.name.first / .last        text (required)
      debtor.name.middle / .suffix     text or blank; suffix is drawn after the last name
      household.marital_status         exactly one of the line 1 option ids:
                                         'not_married', 'married_joint', 'married_not_filing'
      household.include_spouse_income  true / false or 'yes' / 'no' (required)
      cmi.debtor.<money key>           every money key below (required)
      cmi.debtor.other_sources         list of {description, amounts}; [] means none
      cmi.spouse.*                     the same set; required when include_spouse_income
                                       is true, refused when it is false
      means_test.household_size        whole number, text or int (required)
      means_test.median_income         money (required)
      means_test.median_source         free; not drawn
      means_test.line14                '14a' or '14b'; computed from 12b vs 13 when absent

    Money keys: wages, alimony_maintenance, household_contributions, business_gross,
    business_expenses, rental_gross, rental_expenses, interest_dividends_royalties,
    unemployment, pension_retirement_non_ssa. A money value is a number or a
    questionnaire money object {"amount_cents": int}.

    Derived, not keyed
      Presumption box 1 / 2      from line 14 (14a -> box 1, 14b -> box 2); box 3 never.
      Line 1 sub-box             'married_not_filing' with spouse income -> same household
                                 (both columns); without -> living separately (Column A only).
                                 This is what the two sub-boxes' own text says.
      Line 13 state              "Virginia", from the shared caption source (court line,
                                 Eastern District of Virginia). No state key is on the list.
      Debtor 2                   blank.

    Refused (ValueError, nothing drawn): any key not listed above; any signature or
    date value; a spouse key when include_spouse_income is false; a missing spouse key
    when it is true; marital status that contradicts include_spouse_income; line14 not
    '14a' / '14b', or supplied but contradicting 12b vs 13; a missing or negative money
    value; a business or rental net below zero (clinic question, not guessed); more
    other_sources rows than the two printed rows (separate-page sheet not built); a
    value that looks like a Social Security number; text the font cannot print or that
    does not fit; any U+2500 in drawn text; layout that runs into the footer.
    """
    seq = json.loads(Path(__file__).parent.joinpath("122A1_sequence.json").read_text(encoding="utf-8"))
    blocks = {b["name"]: b for b in seq["blocks"]}
    foot = seq["footer"]

    def bad(msg):
        return ValueError(f"122A1_sequence.json {msg}; this function was not written for it.")

    # ---------------------------------------------------------------- sequence shape
    names = [b["name"] for b in seq["blocks"]]
    if names != ["caption", "title", "part1", "part2", "part3", "signatures", "part3_after"]:
        raise bad(f"has blocks {names}")
    cap, sig = blocks["caption"]["columns"], blocks["signatures"]["columns"]
    if list(cap) != ["left", "right"] or list(sig) != ["left", "right"]:
        raise bad("does not have the caption / signatures columns")
    cap_left, cap_right = cap["left"], cap["right"]
    sig_left, sig_right = sig["left"], sig["right"]
    title = blocks["title"]["items"]
    p1, p2 = blocks["part1"]["items"], blocks["part2"]["items"]
    p3, after = blocks["part3"]["items"], blocks["part3_after"]["items"]

    def oid(it):
        return it.get("option", {}).get("id")

    def key(it):
        return it.get("n") or it.get("id")

    if (len(cap_left), len(cap_right), len(title), len(p1), len(p2), len(p3), len(sig_left), len(sig_right), len(after)) \
            != (13, 5, 4, 43, 17, 2, 3, 3, 2):
        raise bad("does not have the item counts")
    if [oid(it) for it in cap_right] != [None, "box1", "box2", "box3", "amended"] \
            or [it["text"] for it in cap_left[2:5]] != ["First Name", "Middle Name", "Last Name"] \
            or [it["text"] for it in cap_left[7:10]] != ["First Name", "Middle Name", "Last Name"] \
            or [oid(it) for it in p1[2:7]] != ["not_married", "married_joint", "married_not_filing", "same_household", "living_separately"] \
            or [key(p1[i]) for i in (1, 12, 13, 14, 15, 18, 19, 20, 22, 25, 26, 27, 29, 34, 36, 37, 38, 39, 40, 41)] \
            != ["1", "2", "3", "4", "5", "5_gross", "5_expenses", "5_net", "6", "6_gross", "6_expenses", "6_net",
                "7", "8", "8_ssa_you", "8_ssa_spouse", "9", "10", "10_separate_pages", "11"] \
            or [p1[i].get("parent") for i in (16, 17, 21, 23, 24, 28, 35, 42)] != ["5", "5", "5", "6", "6", "6", "8", "11"] \
            or [p1[i]["text"] for i in (8, 9, 30, 31)] != ["Column A", "Column B", "Column A", "Column B"] \
            or [key(p2[i]) for i in (1, 2, 6, 7, 8, 9, 12)] != ["12", "12a", "12b", "13", "13_state", "13_household_size", "14"] \
            or [oid(p2[i]) for i in (13, 15)] != ["14a", "14b"] \
            or [p2[i].get("parent") for i in (3, 10, 14, 16)] != ["12a", "13", "14a", "14b"] \
            or p1[41].get("value") != "last" \
            or any("answer" in it or "option" in it for it in sig_left + sig_right + p3 + after) \
            or [it["text"] for it in sig_left][1:] != ["Date", "MM / DD / YYYY"] \
            or [it["text"] for it in sig_right][1:] != ["Date", "MM / DD / YYYY"]:
        raise bad("does not have the caption / Part 1 / Part 2 / signatures layout")
    grp = seq.get("groups", {})
    if any(grp.get(g, {}).get("rule") != "exactly_one" for g in ("presumption", "line1", "line1_spouse", "line14")) \
            or grp["line1_spouse"].get("if_checked") != "married_not_filing":
        raise bad("does not have the checkbox group rules")

    # ---------------------------------------------------------------- answers
    # Everything is read and checked before anything is drawn.
    MONEY_KEYS = ("wages", "alimony_maintenance", "household_contributions", "business_gross", "business_expenses",
                  "rental_gross", "rental_expenses", "interest_dividends_royalties", "unemployment",
                  "pension_retirement_non_ssa")
    PERSON = set(MONEY_KEYS) | {"other_sources"}
    BASE = {"meta.case_number", "meta.amended_filing",
            "debtor.name.first", "debtor.name.middle", "debtor.name.last", "debtor.name.suffix",
            "household.marital_status", "household.include_spouse_income",
            "means_test.household_size", "means_test.median_income", "means_test.median_source", "means_test.line14"}
    DEBTOR = {f"cmi.debtor.{k}" for k in PERSON}
    SPOUSE = {f"cmi.spouse.{k}" for k in PERSON}

    def yes_no(v, what):
        if v in (True, "yes"):
            return True
        if v in (False, "no"):
            return False
        raise ValueError(f"{what} must be true / false or 'yes' / 'no', got {v!r}. Refusing to generate.")

    if "household.include_spouse_income" not in answers:
        raise ValueError("Missing required answer: household.include_spouse_income")
    spouse = yes_no(answers["household.include_spouse_income"], "household.include_spouse_income")
    for k in sorted(answers):
        if k in BASE or k in DEBTOR or (spouse and k in SPOUSE):
            continue
        if k in SPOUSE:
            raise ValueError(f"{k} is given but household.include_spouse_income is false. Column B must be blank. Refusing to generate.")
        low = k.lower()
        if "sign" in low or "date" in low:
            raise ValueError(f"{k} is a signature or date value. Signature and date lines on Form 122A-1 "
                             "are left blank for the debtor to sign by hand. Refusing to generate.")
        raise ValueError(f"{k} is not a key this form uses. Refusing to generate.")

    SSN = re.compile(r"\b\d{3}-\d{2}-\d{4}\b|\b\d{9}\b")

    def words(v, what, required=True):
        if isinstance(v, int) and not isinstance(v, bool):
            v = str(v)
        if v is None or (isinstance(v, str) and not v.strip()):
            if required:
                raise ValueError(f"Missing required answer: {what}")
            return ""
        if not isinstance(v, str):
            raise ValueError(f"{what} must be text, got {type(v).__name__}. Refusing to generate.")
        v = " ".join(v.split())
        try:
            v.encode("cp1252")
        except UnicodeEncodeError:
            raise ValueError(f"{what} has a character this renderer's font cannot print. Refusing to generate.")
        if SSN.search(v):
            raise ValueError(f"{what} looks like it contains a Social Security number. Refusing to generate.")
        return v

    def cents_of(v, what):
        if isinstance(v, bool) or v is None:
            raise ValueError(f"{what} must be a dollar amount, got {v!r}. Refusing to generate.")
        if isinstance(v, (int, float)):
            out = int(round(v * 100))
        elif isinstance(v, dict) and isinstance(v.get("amount_cents"), int) and not isinstance(v.get("amount_cents"), bool):
            out = v["amount_cents"]
        else:
            raise ValueError(f"{what} must be a number or {{'amount_cents': int}}, got {v!r}. Refusing to generate.")
        if out < 0:
            raise ValueError(f"{what} is negative. Refusing to generate.")
        return out

    raw = answers.get("meta.amended_filing", "no")
    amended = yes_no(raw, "meta.amended_filing")
    case = words(answers.get("meta.case_number"), "meta.case_number", required=False)
    first = words(answers.get("debtor.name.first"), "debtor.name.first")
    middle = words(answers.get("debtor.name.middle"), "debtor.name.middle", required=False)
    last = words(answers.get("debtor.name.last"), "debtor.name.last")
    suffix = words(answers.get("debtor.name.suffix"), "debtor.name.suffix", required=False)
    d1 = "  ".join(p for p in (first, middle, last) if p) + (f" {suffix}" if suffix else "")

    status = answers.get("household.marital_status")
    if status not in ("not_married", "married_joint", "married_not_filing"):
        raise ValueError("household.marital_status must be exactly one of 'not_married', 'married_joint', "
                         f"'married_not_filing', got {status!r}. Refusing to generate.")
    if status == "not_married" and spouse:
        raise ValueError("household.marital_status is 'not_married' (Column A only) but include_spouse_income is true. Refusing to generate.")
    if status == "married_joint" and not spouse:
        raise ValueError("household.marital_status is 'married_joint' (both columns) but include_spouse_income is false. Refusing to generate.")
    checked = {status}
    if status == "married_not_filing":
        checked.add("same_household" if spouse else "living_separately")
    if amended:
        checked.add("amended")

    who = ["debtor"] + (["spouse"] if spouse else [])
    col = {}                                       # col[w][line] = cents for Column A ("debtor") / B ("spouse")
    sub = {}                                       # sub[w]["5_gross"] ... for the line 5 / 6 sub-columns
    other = {}
    for w in who:
        v = {}
        for k in MONEY_KEYS:
            full = f"cmi.{w}.{k}"
            if full not in answers:
                raise ValueError(f"Missing required amount: {full}")
            v[k] = cents_of(answers[full], full)
        s = {"5_gross": v["business_gross"], "5_expenses": v["business_expenses"],
             "6_gross": v["rental_gross"], "6_expenses": v["rental_expenses"]}
        s["5_net"] = s["5_gross"] - s["5_expenses"]
        s["6_net"] = s["6_gross"] - s["6_expenses"]
        for n in ("5_net", "6_net"):
            if s[n] < 0:
                raise ValueError(f"cmi.{w}: line {n[0]} net is below zero. How to report a loss is a clinic question; "
                                 "it is not guessed here. Refusing to generate.")
        sub[w] = s
        lst = answers.get(f"cmi.{w}.other_sources")
        if not isinstance(lst, list):
            raise ValueError(f"Missing required list: cmi.{w}.other_sources (use [] for none)")
        rows = []
        for i, e in enumerate(lst):
            what = f"cmi.{w}.other_sources[{i}]"
            if not isinstance(e, dict) or set(e) != {"description", "amounts"}:
                raise ValueError(f"{what} must have exactly description and amounts. Refusing to generate.")
            desc = words(e["description"], f"{what}.description")
            if any(re.fullmatch(r"\d{1,2}[a-z]?\.|[+=x-]|.*\$.*", t) for t in desc.split()):
                raise ValueError(f"{what}.description has a word that reads as a line number, sign or dollar amount. Refusing to generate.")
            rows.append((desc, cents_of(e["amounts"], f"{what}.amounts")))
        other[w] = rows
        col[w] = {"2": v["wages"], "3": v["alimony_maintenance"], "4": v["household_contributions"],
                  "5": s["5_net"], "6": s["6_net"], "7": v["interest_dividends_royalties"],
                  "8": v["unemployment"], "9": v["pension_retirement_non_ssa"],
                  "10": sum(a for _, a in rows)}

    # line 10 write-in rows: Debtor 1 entries, then spouse entries; two printed rows
    rows10 = [[d, a, None] for d, a in other["debtor"]] + [[d, None, b] for d, b in other.get("spouse", [])]
    if len(rows10) > 2:
        raise ValueError("Line 10 has two printed rows; the separate-page sheet for more is not built yet. Refusing to generate.")
    while len(rows10) < 2:
        rows10.append(["", None, None])
    if not other["debtor"]:
        rows10[0][1] = 0                                # nothing to report: $0 in Column A
    if spouse and not other["spouse"]:
        next(r for r in rows10 if r[2] is None)[2] = 0

    total_a = sum(col["debtor"][n] for n in map(str, range(2, 11)))
    total_b = sum(col["spouse"][n] for n in map(str, range(2, 11))) if spouse else None
    line11 = total_a + (total_b or 0)
    line12a = line11
    line12b = line12a * 12
    if "means_test.median_income" not in answers:
        raise ValueError("Missing required amount: means_test.median_income")
    median = cents_of(answers["means_test.median_income"], "means_test.median_income")
    hh = words(answers.get("means_test.household_size"), "means_test.household_size")
    if not re.fullmatch(r"[1-9]\d?", hh):
        raise ValueError(f"means_test.household_size must be a whole number of people, got {hh!r}. Refusing to generate.")
    computed14 = "14a" if line12b <= median else "14b"
    l14 = answers.get("means_test.line14", computed14)
    if l14 not in ("14a", "14b"):
        raise ValueError(f"means_test.line14 must be exactly one of '14a' or '14b', got {l14!r}. Refusing to generate.")
    if l14 != computed14:
        raise ValueError(f"means_test.line14 is {l14!r} but line 12b ${line12b / 100:,.2f} vs line 13 ${median / 100:,.2f} "
                         f"gives {computed14!r}. Refusing to generate.")
    checked |= {l14, "box1" if l14 == "14a" else "box2"}
    state = "Virginia"                                  # shared caption source: Eastern District of Virginia

    # ---------------------------------------------------------------- layout
    FONT, BOLD, SIZE, LEAD = "Times-Roman", "Times-Bold", 8, 10
    LEFT, RIGHT, FLOOR = 0.5*inch, 7.9*inch, 0.75*inch
    TX, SUBX = 0.8*inch, 1.0*inch                       # numbered text; sub-rows
    TEXT_R = 5.95*inch                                  # right edge of a numbered label's text
    A_R, B_R = 6.85*inch, 7.9*inch                      # Column A / B amount right edges
    A_L, B_L = 6.15*inch, 7.2*inch                      # column headings
    A_OP, B_OP = 6.03*inch, 7.06*inch                   # operator signs
    S1_R, S2_R, S1_L, S2_L = 4.45*inch, 5.35*inch, 3.85*inch, 4.75*inch   # line 5 / 6 sub-columns
    S1_OP, S2_OP, SUB_TEXT_R = 3.72*inch, 4.62*inch, 3.6*inch
    COPY_X = 5.45*inch
    CELL = 0.62*inch
    page = [1]
    name_labels = "          ".join(it["text"] for it in cap_left[2:5])

    def put(x, y, s, font=FONT, size=SIZE):
        if chr(0x2500) in s:
            raise ValueError("Text with U+2500 would be drawn; use a plain hyphen. Refusing to generate.")
        if y < FLOOR:
            raise ValueError("Form 122A-1 layout ran into the footer. Refusing to generate.")
        c.setFont(font, size)
        c.drawString(x, y, s)
        return x + c.stringWidth(s, font, size)

    def para(x, y, s, width, font=FONT, size=SIZE, lead=LEAD):
        end = x
        for i, row in enumerate(wrap_to_width(c, s, font, size, width)):
            if i:
                y -= lead
            end = put(x, y, row, font, size)
        return y, end

    def rule(x0, x1, y, weight=0.4):
        c.setStrokeColorRGB(0, 0, 0)
        c.setLineWidth(weight)
        c.line(x0, y - 1.5, x1, y - 1.5)

    def amt(right, y, v, op=None, op_x=None):
        """One amount cell: operator sign, then the amount or an empty underline."""
        if op:
            put(op_x, y, op)
        if v is None:
            rule(right - CELL, right, y)
            return
        s = f"${v / 100:,.2f}"
        if c.stringWidth(s, FONT, 9) > CELL:
            raise ValueError(f"Amount {s} is too wide for its cell. Refusing to generate.")
        put(right - c.stringWidth(s, FONT, 9), y, s, FONT, 9)

    def option(x, y, it, width, size=SIZE, lead=LEAD):
        draw_checkbox(c, x, y, oid(it) in checked)
        return para(x + 12, y, it["text"], width, FONT, size, lead)

    def part_heading(y, text):
        label, _, rest = text.partition(": ")
        c.setFillColorRGB(0, 0, 0)
        c.rect(LEFT, y - 3, 0.6*inch, 12, fill=1, stroke=0)
        c.setFillColorRGB(1, 1, 1)
        put(LEFT + 5, y, label + ":", BOLD, 9)
        c.setFillColorRGB(0, 0, 0)
        put(LEFT + 0.75*inch, y, rest, BOLD, 9)
        rule(LEFT, RIGHT, y - 3)
        return y - LEAD - 6

    def numbered(it, y, width=TEXT_R - TX):
        put(LEFT, y, f"{it['n']}.", BOLD)
        y, _ = para(TX, y, it["text"], width)
        return y

    def columns(y, n):
        amt(A_R, y, col["debtor"][n])
        amt(B_R, y, col["spouse"][n] if spouse else None)

    def headings(y, a, b, d1h, d2h):
        put(A_L, y, a["text"], BOLD)
        put(B_L, y, b["text"], BOLD)
        y -= LEAD
        put(A_L, y, d1h["text"])
        yb, _ = para(B_L, y, d2h["text"], B_R - B_L)
        return yb

    def footer():
        draw_footer(c, foot["form_label"].replace("Official Form ", ""), foot["title"], page[0])

    def new_page():
        footer()
        c.showPage()
        page[0] += 1
        y = 10.6*inch
        put(LEFT, y, cap_left[1]["text"])
        put(LEFT + 70, y, d1, FONT, 9)
        x = put(4.9*inch, y, "Case number (if known)")
        if case:
            put(x + 6, y, case, FONT, 9)
        put(LEFT + 70, y - 10, name_labels, FONT, 7)
        rule(LEFT, RIGHT, y - 14)
        return 10.1*inch

    # fit checks before drawing anything
    if c.stringWidth(d1, FONT, 10) > 5.6*inch - (LEFT + 70) - 6 or c.stringWidth(d1, FONT, 9) > 4.9*inch - (LEFT + 70) - 6:
        raise ValueError("Debtor 1 name is too long for its space on the form. Refusing to generate.")
    if c.stringWidth(case, FONT, 9) > 5.6*inch - (LEFT + 80) - 6 or c.stringWidth(case, FONT, 9) > RIGHT - 6.4*inch:
        raise ValueError("meta.case_number is too long for its space on the form. Refusing to generate.")
    for d, _, _ in rows10:
        if c.stringWidth(d, FONT, 9) > S2_R - SUBX:
            raise ValueError(f"Line 10 description {d!r} is too long for its row. Refusing to generate.")

    # ---------------------------------------------------------------- page 1: caption
    box_left, box_right, box_top, box_bottom = LEFT, 5.6*inch, 10.7*inch, 8.15*inch
    c.setStrokeColorRGB(0, 0, 0)
    c.setLineWidth(0.8)
    c.rect(box_left, box_bottom, box_right - box_left, box_top - box_bottom)
    bar_h = 0.28*inch
    c.setFillColorRGB(0, 0, 0)
    c.rect(box_left, box_top - bar_h, box_right - box_left, bar_h, fill=1, stroke=0)
    c.setFillColorRGB(1, 1, 1)
    put(box_left + 6, box_top - bar_h + 6, cap_left[0]["text"], BOLD, 8)
    c.setFillColorRGB(0, 0, 0)
    put(box_left + 6, 10.2*inch, cap_left[1]["text"], FONT, 9)                 # Debtor 1
    put(box_left + 70, 10.2*inch, d1, FONT, 10)
    put(box_left + 70, 10.02*inch, name_labels, FONT, 7)
    put(box_left + 6, 9.7*inch, cap_left[5]["text"], FONT, 9)                  # Debtor 2 (blank)
    put(box_left + 6, 9.52*inch, cap_left[6]["text"], FONT, 7)
    put(box_left + 70, 9.52*inch, "          ".join(it["text"] for it in cap_left[7:10]), FONT, 7)
    put(box_left + 6, 9.2*inch, cap_left[10]["text"])                          # court
    put(box_left + 6, 8.98*inch, "Eastern District of Virginia")
    put(box_left + 6, 8.55*inch, cap_left[11]["text"])                         # case number
    if case:
        put(box_left + 80, 8.55*inch, case)
    put(box_left + 6, 8.35*inch, cap_left[12]["text"], FONT, 7)

    cx, cw, cl = 5.9*inch, RIGHT - 5.9*inch - 12, 8.5                          # presumption boxes, amended box
    y, _ = para(cx, 10.55*inch, cap_right[0]["text"], RIGHT - cx, BOLD, 7, cl)
    for it in cap_right[1:]:
        y, _ = option(cx, y - cl - 4, it, cw, 7, cl)

    put(LEFT, 7.75*inch, title[0]["text"], BOLD, 12)
    put(LEFT, 7.45*inch, title[1]["text"], BOLD, 10)
    c.setFont(FONT, 8)
    c.drawRightString(RIGHT, 7.45*inch, title[2]["text"])
    y, _ = para(LEFT, 7.2*inch, title[3]["text"], RIGHT - LEFT)

    # ---------------------------------------------------------------- page 1: Part 1, lines 1-7
    y = part_heading(y - LEAD - 8, p1[0]["text"])
    y = numbered(p1[1], y, RIGHT - TX)
    for i, x in ((2, TX), (3, TX), (4, TX), (5, TX + 0.3*inch), (6, TX + 0.3*inch)):
        y, _ = option(x, y - LEAD - 1, p1[i], RIGHT - x - 12)
    y, _ = para(LEFT, y - LEAD - 6, p1[7]["text"], RIGHT - LEFT)
    y = headings(y - LEAD - 4, *p1[8:12])

    def sub_block(y, base):
        """Line 5 or 6: label, sub-column headings, gross / expenses / net rows, Copy here, columns."""
        it, h1, h2, g, e, net, copy = (p1[base + k] for k in range(7))
        n = it["n"]
        top = y
        put(LEFT, y, f"{n}.", BOLD)
        put(TX, y, it["text"])
        put(S1_L, y, h1["text"])
        put(S2_L, y, h2["text"])
        y = top
        for row, op in ((g, None), (e, "-")):
            y -= LEAD
            y, _ = para(SUBX, y, row["text"], SUB_TEXT_R - SUBX)
            amt(S1_R, y, sub["debtor"][row["id"]], op, S1_OP)
            amt(S2_R, y, sub["spouse"][row["id"]] if spouse else None, op, S2_OP)
        y, _ = para(SUBX, y - LEAD, net["text"], SUB_TEXT_R - SUBX)
        amt(S1_R, y, sub["debtor"][net["id"]])
        amt(S2_R, y, sub["spouse"][net["id"]] if spouse else None)
        put(COPY_X, y, copy["text"])
        columns(y, n)
        return y

    for i in (12, 13, 14):                                                     # lines 2, 3, 4
        y = numbered(p1[i], y - LEAD - 5)
        columns(y, p1[i]["n"])
    y = sub_block(y - LEAD - 5, 15)                                            # line 5
    y = sub_block(y - LEAD - 5, 22)                                            # line 6
    y = numbered(p1[29], y - LEAD - 5)                                         # line 7
    columns(y, "7")

    # ---------------------------------------------------------------- page 2: lines 8-11
    y = headings(new_page(), *p1[30:34])
    y = numbered(p1[34], y - LEAD - 5)                                         # line 8
    columns(y, "8")
    y, _ = para(SUBX, y - LEAD, p1[35]["text"], TEXT_R - SUBX)
    for it in (p1[36], p1[37]):                                                # For you / For your spouse: blank
        y -= LEAD + 1
        end = put(SUBX + 0.2*inch, y, it["text"])
        rule(end + 6, end + 6 + CELL, y)
    y = numbered(p1[38], y - LEAD - 5)                                         # line 9
    columns(y, "9")
    y = numbered(p1[39], y - LEAD - 5)                                         # line 10
    for d, a, b in rows10:
        y -= LEAD + 2
        if d:
            put(SUBX, y, d, FONT, 9)
        else:
            rule(SUBX, S2_R, y)
        amt(A_R, y, a)
        amt(B_R, y, b)
    y -= LEAD + 2
    put(SUBX, y, p1[40]["text"])                                               # separate pages: blank
    amt(A_R, y, None, "+", A_OP)
    amt(B_R, y, None, "+", B_OP)
    y = numbered(p1[41], y - LEAD - 6, 4.4*inch - TX)                          # line 11
    amt(A_R, y, total_a)
    amt(B_R, y, total_b, "+", B_OP)
    y -= LEAD + 3
    put(4.5*inch, y, p1[42]["text"], BOLD)                                     # Total current monthly income
    amt(B_R, y, line11, "=", B_OP)

    # ---------------------------------------------------------------- page 2: Part 2
    y = part_heading(y - LEAD - 10, p2[0]["text"])
    y = numbered(p2[1], y)                                                     # 12
    y = numbered(p2[2], y - LEAD - 2, 4.4*inch - TX)                           # 12a
    put(4.6*inch, y, p2[3]["text"])                                            # Copy line 11 here
    amt(B_R, y, line12a)
    y -= LEAD
    put(SUBX, y, p2[4]["text"])                                                # Multiply by 12
    put(B_OP, y, p2[5]["text"])                                                # x 12
    y = numbered(p2[6], y - LEAD - 2)                                          # 12b
    put(B_OP - 0.4*inch, y, "12b.", BOLD)
    amt(B_R, y, line12b)
    y = numbered(p2[7], y - LEAD - 6)                                          # 13
    for it, val in ((p2[8], state), (p2[9], hh)):
        y -= LEAD + 1
        end = put(SUBX, y, it["text"])
        put(max(end + 8, 4.6*inch), y, val, FONT, 9)
    y -= LEAD + 1
    put(SUBX, y, p2[10]["text"])                                               # median row
    put(B_OP - 0.4*inch, y, "13.", BOLD)
    amt(B_R, y, median)
    y, _ = para(SUBX, y - LEAD - 2, p2[11]["text"], TEXT_R - SUBX)
    y = numbered(p2[12], y - LEAD - 6)                                         # 14
    for opt_i, kid_i in ((13, 14), (15, 16)):
        it = p2[opt_i]
        y -= LEAD + 2
        draw_checkbox(c, TX, y, oid(it) in checked)
        put(TX + 12, y, f"{it['n']}.", BOLD)
        y, _ = para(TX + 12 + 18, y, it["text"], RIGHT - (TX + 30))
        y, _ = para(TX + 12 + 18, y - LEAD, p2[kid_i]["text"], RIGHT - (TX + 30), BOLD)

    # ---------------------------------------------------------------- Part 3 and the signature lines (blank)
    y = part_heading(y - LEAD - 10, p3[0]["text"])
    y, _ = para(TX, y, p3[1]["text"], RIGHT - TX)
    y -= 0.42*inch
    for x, its in ((TX, sig_left), (4.4*inch, sig_right)):
        rule(x, x + 3.0*inch, y + 2)                                           # signature underline, empty
        put(x, y - 10, its[0]["text"])                                         # Signature of Debtor N
        dx = put(x, y - 26, its[1]["text"]) + 4                                # Date
        rule(dx, dx + 1.1*inch, y - 26)                                        # date underline, empty
        put(dx, y - 35, its[2]["text"], FONT, 7)                               # MM / DD / YYYY
    y -= 35
    for it in after:
        y, _ = para(TX, y - LEAD - 4, it["text"], RIGHT - TX, BOLD)
    footer()


def draw_form_106AB(c, answers):
    """Form 106A/B (Schedule A/B: Property) - drawn from 106AB_sequence.json (locked).

    Every piece of official text is read from the sequence file and drawn in the
    file's order. Nothing is typed here except answers, the continuation-page
    header (pages 2 and later) and the footer. The footer's "page {n}" is the
    sequence file's page_format, as written there. Schedule A/B has no signature
    or date line; any signature or date value is refused.

    Answer keys (no others; any other key is refused). Keys are flat, dotted.
      meta.case_number            text or blank
      meta.amended_filing         'yes' / 'no' (or true / false); absent = not checked
      debtor.name.first / .last   text (required)
      debtor.name.middle / .suffix  text or blank
      ab.<category>.answer        'no' or 'yes', required for every category below
      ab.<category>.items         list; only when that answer is 'yes' (1 or more entries)
      ab.cash.amount              money; only when ab.cash.answer is 'yes'
      ab.business_property.line38.answer ... .line44.answer   'no' / 'yes'
      ab.business_property.line38.items  ... .line44.items    list, line answer 'yes' only
      ab.farm_property.line47.answer ... .line51.answer       'no' / 'yes'
      ab.farm_property.line47.items  ... .line51.items        list, line answer 'yes' only
    Per-line keys are required when the Part's answer (line 37 / line 46) is 'yes'.
    When the Part is 'no' every sub-line is drawn blank; a sub-line 'yes' or a
    sub-line .items list is then refused as a contradiction.

    Entry fields (the sequence names these; nothing else is accepted)
      real_property    address (text), property_type (list of the line 1 box ids:
                       single_family, duplex, condo, manufactured, land, investment,
                       timeshare), current_value
      vehicles         make, model, year, current_value
      other_vehicles   make, current_value; model and year may be blank
      every other      description, current_value
    current_value is the value of the portion you own: a number of dollars or
    {"amount_cents": N}. A missing value is refused; it is never drawn as $0.00.

    Refused (ValueError, nothing drawn): any .answer that is not 'no' or 'yes';
    an .items list (or ab.cash.amount) present when its answer is 'no'; an .items
    list missing or empty when its answer is 'yes'; any key not listed above; any
    signature or date value; a Yes entry with no current value;
    ab.business_property.line43.answer = 'yes' (the inner personally identifiable
    information question has no key); a Yes on a line whose printed rows need an
    entry field that is not locked (lines 17, 19, 21, 22, 28, 29, 31, 42); the
    property type "Other" (its write-in has no key); more entries than the printed
    rows, or a description too long for its rows (this function does not draw the
    continuation sheet); text the font cannot print; a value that looks like a
    Social Security number. Everything is read and checked, and the whole layout
    is run once without drawing, before anything is drawn.
    """
    seq = json.loads(Path(__file__).parent.joinpath("106AB_sequence.json").read_text(encoding="utf-8"))
    foot = seq["footer"]
    groups = seq["groups"]

    def bad(msg):
        return ValueError(f"106AB_sequence.json {msg}; this function was not written for it.")

    # ---------------------------------------------------------------- sequence shape
    ROWBLOCKS = {"real_property": ["real_property_row_1.1", "real_property_row_1.2", "real_property_row_1.3"],
                 "vehicles": ["vehicles_row_3.1", "vehicles_row_3.2", "vehicles_row_3.3", "vehicles_row_3.4"],
                 "other_vehicles": ["other_vehicles_row_4.1", "other_vehicles_row_4.2"]}
    NAMES = (["caption", "title", "part1"] + ROWBLOCKS["real_property"] + ["line2", "part2"] + ROWBLOCKS["vehicles"]
             + ["line4"] + ROWBLOCKS["other_vehicles"] + ["line5", "part3", "part4", "part5", "part6", "part7", "part8"])
    names = [b["name"] for b in seq["blocks"]]
    if names != NAMES:
        raise bad(f"has blocks {names}")
    blocks = {b["name"]: b for b in seq["blocks"]}
    cap = blocks["caption"]["columns"]
    if list(cap) != ["left", "right"]:
        raise bad("does not have the caption columns")
    cap_left, cap_right = cap["left"], cap["right"]
    title = blocks["title"]["items"]
    if (len(cap_left), len(cap_right), len(title)) != (12, 1, 4) \
            or cap_right[0].get("option", {}).get("id") != "amended" \
            or [it["text"] for it in cap_left[2:5]] != ["First Name", "Middle Name", "Last Name"] \
            or [it["text"] for it in cap_left[7:10]] != ["First Name", "Middle Name", "Last Name"] \
            or [it.get("answer", {}).get("kind") for it in (cap_left[1], cap_left[5], cap_left[10], cap_left[11])] != ["text", "free", "text", "free"]:
        raise bad("does not have the caption / title layout")
    for cat, bnames in ROWBLOCKS.items():
        for bn in bnames:
            if list(blocks[bn].get("columns", {})) != ["left", "middle", "right"]:
                raise bad(f"block {bn!r} does not have the left / middle / right columns")
            left = blocks[bn]["columns"]["left"]
            want = ["Make:", "Model:", "Year:"] if cat != "real_property" else None
            if "n" not in left[0] or (want and [it["text"] for it in left[:3]] != want) \
                    or (cat == "real_property" and left[0].get("answer", {}).get("kind") != "text"):
                raise bad(f"block {bn!r} does not have the entry labels")
            money_items = [it for it in blocks[bn]["columns"]["right"] if it.get("answer", {}).get("kind") == "money"]
            if len(money_items) != 1:
                raise bad(f"block {bn!r} does not have one current-value amount")

    opt_group, opt_item = {}, {}
    for b in seq["blocks"]:
        for lst in (b["columns"].values() if "columns" in b else [b["items"]]):
            for it in lst:
                if "option" in it:
                    opt_group[it["option"]["id"]] = it["option"]["group"]
                    opt_item[it["option"]["id"]] = it

    CATS = ("real_property", "vehicles", "other_vehicles", "household_goods", "electronics", "collectibles",
            "sports_hobby_equipment", "firearms", "clothes", "jewelry", "non_farm_animals", "other_personal_household",
            "cash", "deposits", "bonds_funds_stocks", "business_interests", "instruments", "retirement",
            "security_deposits", "annuities", "education_accounts", "trusts_future_interests", "intellectual_property",
            "licenses_intangibles", "tax_refunds", "family_support", "other_amounts_owed", "insurance",
            "due_from_decedent", "claims_against_others", "contingent_claims", "other_financial_assets",
            "business_property", "farm_property", "other_property")
    SUB = {"business_property": range(38, 45), "farm_property": range(47, 52)}

    def base_of(group):
        """Sequence group -> answer key base ('ab.cash', 'ab.farm_property.line47'), or None (no key)."""
        m = re.fullmatch(r"(business_property|farm_property)_(\d+)", group)
        if m and int(m[2]) in SUB[m[1]]:
            return f"ab.{m[1]}.line{m[2]}"
        return f"ab.{group}" if group in CATS else None

    keyed = {g for g in groups if base_of(g)}
    if keyed != set(CATS) | {f"{p}_{n}" for p, r in SUB.items() for n in r}:
        raise bad("groups do not match the README answer keys")
    for g in groups:
        if base_of(g):
            ids = sorted(i for i, gg in opt_group.items() if gg == g)
            if ids != sorted([f"{g}_no", f"{g}_yes"]) or groups[g]["rule"] != "exactly_one":
                raise bad(f"group {g!r} is not a No / Yes pair")
        elif not re.fullmatch(r"caption|re_\d_\d_(type|owner|community)|veh_\d_\d_(owner|community)|business_property_43_pii", g):
            raise bad(f"has group {g!r}")
    TYPE_IDS = [i.split("_", 3)[3] for i, g in opt_group.items() if g == "re_1_1_type"]

    # Lines whose printed rows need an entry field the README does not lock. A Yes is refused.
    GAP = {
        "ab.deposits": "rows 17.1-17.9 are printed by account type (checking, savings, ...) and no entry field for the account type is locked",
        "ab.business_interests": "each row needs the entity name and % of ownership, and no entry fields for them are locked",
        "ab.retirement": "the rows are printed by account type (401(k), pension, IRA, ...) and no entry field for the account type is locked",
        "ab.security_deposits": "the rows are printed by deposit type (electric, gas, rent, ...) and no entry field for the type is locked",
        "ab.tax_refunds": "the Federal / State / Local rows need an entry field for the kind of refund, and none is locked",
        "ab.family_support": "the Alimony / Maintenance / Support / settlement rows need an entry field for the kind, and none is locked",
        "ab.insurance": "each row needs the company name and the beneficiary, and no entry fields for them are locked",
        "ab.business_property.line42": "each row needs the entity name and % of ownership, and no entry fields for them are locked",
        "ab.business_property.line43": "the inner personally identifiable information question (11 U.S.C. § 101(41A)) has no answer key",
    }

    # Where each category's answer is drawn, and how many printed rows it has.
    slot = {}                     # base -> {"mode": rowblocks|combined|rows|money, "max": n or None, "part": p}
    part_of_n, part = {}, 0
    for b in seq["blocks"]:
        for lst in (b["columns"].values() if "columns" in b else [b["items"]]):
            for it in lst:
                m = re.match(r"Part (\d):", it["text"])
                if m and "n" not in it and "option" not in it:
                    part = int(m[1])
                if "n" in it:
                    part_of_n[it["n"]] = part
                ans = it.get("answer", {})
                cond = ans.get("if_checked")
                if b["name"] in sum(ROWBLOCKS.values(), []) or not cond or cond not in opt_group:
                    continue
                base = base_of(opt_group[cond]) or ("ab.business_property.line43" if opt_group[cond] == "business_property_43_pii" else None)
                if base is None or it.get("optional"):
                    continue
                if base in slot:
                    raise bad(f"draws {base} in two places")
                if ans["kind"] == "money":
                    slot[base] = {"mode": "money", "max": None, "part": part}
                elif ans["kind"] == "text":
                    slot[base] = {"mode": "text", "max": None, "part": part}
                elif "n" in it:
                    slot[base] = {"mode": "combined", "max": None, "part": part}
                else:
                    rows = re.search(r"(\d+) printed unlabeled rows", it.get("why", ""))
                    if not rows:
                        raise bad(f"does not say how many rows {base} has")
                    slot[base] = {"mode": "rows", "max": int(rows[1]), "part": part}
    for cat, bnames in ROWBLOCKS.items():
        slot[f"ab.{cat}"] = {"mode": "rowblocks", "max": len(bnames), "part": 1 if cat == "real_property" else 2}
    valued = {f"ab.{c}" for c in CATS if c not in SUB} | {f"ab.{p}.line{n}" for p, r in SUB.items() for n in r}
    for base in sorted(valued - set(slot) - set(GAP)):
        raise bad(f"has no place to draw {base}")

    # ---------------------------------------------------------------- answers
    # Everything is read and checked before anything is drawn.
    KNOWN = {"meta.case_number", "meta.amended_filing",
             "debtor.name.first", "debtor.name.middle", "debtor.name.last", "debtor.name.suffix", "ab.cash.amount"}
    for cat in CATS:
        KNOWN.add(f"ab.{cat}.answer")
        if cat not in SUB and cat != "cash":
            KNOWN.add(f"ab.{cat}.items")
    for p, r in SUB.items():
        for n in r:
            KNOWN |= {f"ab.{p}.line{n}.answer", f"ab.{p}.line{n}.items"}
    for key in sorted(answers):
        if key in KNOWN:
            continue
        if re.search(r"sign|date", key, re.I):
            raise ValueError(f"{key} is a signature or date value. Schedule A/B takes none; the debtor signs "
                             "Form 106Dec by hand. Refusing to generate.")
        raise ValueError(f"{key} is not a key this form uses. Refusing to generate.")

    SSN = re.compile(r"\b\d{3}-\d{2}-\d{4}\b|\b\d{9}\b")

    def words(v, what, required=True):
        if isinstance(v, int) and not isinstance(v, bool):
            v = str(v)
        if v is None or (isinstance(v, str) and not v.strip()):
            if required:
                raise ValueError(f"Missing required answer: {what}")
            return ""
        if not isinstance(v, str):
            raise ValueError(f"{what} must be text, got {type(v).__name__}. Refusing to generate.")
        v = " ".join(v.split())
        try:
            v.encode("cp1252")
        except UnicodeEncodeError:
            raise ValueError(f"{what} has a character this renderer's font cannot print. Refusing to generate.")
        if SSN.search(v):
            raise ValueError(f"{what} looks like it contains a Social Security number. Refusing to generate.")
        return v

    def cents(v, what):
        """Whole cents. Raise when there is no number: never $0.00 by default."""
        if isinstance(v, dict) and set(v) <= {"status", "amount_cents"}:
            v = v.get("amount_cents")
            if isinstance(v, bool) or not isinstance(v, int):
                raise ValueError(f"Missing required amount: {what} has no whole-number amount_cents. Refusing to generate.")
            x = v
        elif isinstance(v, (int, float)) and not isinstance(v, bool):
            x = int(round(v * 100))
        else:
            raise ValueError(f"Missing required amount: {what}. A Yes entry needs its current value. Refusing to generate.")
        if x < 0:
            raise ValueError(f"{what} is negative. Refusing to generate.")
        return x

    def yes_no(key, required=True):
        if key not in answers:
            if required:
                raise ValueError(f"Missing required answer: {key} (must be 'no' or 'yes'). Refusing to generate.")
            return None
        v = answers[key]
        if v not in ("no", "yes"):
            raise ValueError(f"{key} must be exactly one of 'no' or 'yes', got {v!r}. Refusing to generate.")
        return v

    FIELDS = {"ab.real_property": ({"address", "property_type", "current_value"}, ("address",)),
              "ab.vehicles": ({"make", "model", "year", "current_value"}, ("make", "model", "year")),
              "ab.other_vehicles": ({"make", "model", "year", "current_value"}, ("make",))}

    def entries(base):
        key = f"{base}.items"
        listed = answers.get(key)
        if not isinstance(listed, list) or not listed:
            raise ValueError(f"{base}.answer is 'yes' but {key} is missing or empty. A Yes needs at least one entry. Refusing to generate.")
        cap_n = slot[base]["max"]
        if cap_n is not None and len(listed) > cap_n:
            raise ValueError(f"{key} has {len(listed)} entries; the form prints {cap_n}. The continuation sheet for the rest "
                             "is not drawn by this function. Refusing to generate.")
        allowed, required = FIELDS.get(base, ({"description", "current_value"}, ("description",)))
        out = []
        for i, e in enumerate(listed, 1):
            what = f"{key} entry {i}"
            if not isinstance(e, dict):
                raise ValueError(f"{what} must be an object, got {type(e).__name__}. Refusing to generate.")
            extra = sorted(set(e) - allowed)
            if extra:
                raise ValueError(f"{what} has fields this form does not use: {', '.join(extra)}. Refusing to generate.")
            row = {f: words(e.get(f), f"{what}: {f}", f in required) for f in sorted(allowed - {"property_type", "current_value"})}
            row["cents"] = cents(e.get("current_value"), f"{what}: current_value")
            if base == "ab.real_property":
                types = e.get("property_type")
                if not isinstance(types, list) or not types:
                    raise ValueError(f"Missing required answer: {what}: property_type (a list of {TYPE_IDS}). Refusing to generate.")
                for t in types:
                    if t == "other":
                        raise ValueError(f"{what}: property_type 'other' has no key for its write-in. Refusing to generate.")
                    if t not in TYPE_IDS:
                        raise ValueError(f"{what}: property_type {t!r} is not one of {TYPE_IDS}. Refusing to generate.")
                row["types"] = set(types)
            out.append(row)
        return out

    def no_items(base, why="its answer is 'no'"):
        if f"{base}.items" in answers:
            raise ValueError(f"{base}.items is given but {why}. Refusing to generate.")

    raw = answers.get("meta.amended_filing", "no")
    if raw in (True, "yes"):
        amended = True
    elif raw in (False, "no"):
        amended = False
    else:
        raise ValueError(f"meta.amended_filing must be 'yes' or 'no', got {raw!r}")
    case = words(answers.get("meta.case_number"), "meta.case_number", required=False)
    first = words(answers.get("debtor.name.first"), "debtor.name.first")
    middle = words(answers.get("debtor.name.middle"), "debtor.name.middle", required=False)
    last = words(answers.get("debtor.name.last"), "debtor.name.last")
    suffix = words(answers.get("debtor.name.suffix"), "debtor.name.suffix", required=False)
    d1 = "  ".join(p for p in (first, middle, last) if p) + (f" {suffix}" if suffix else "")

    checked = {"amended"} if amended else set()
    got = {}                                       # base -> list of entries (Yes only)
    value = {}                                     # base -> cents (Yes only)

    def take(base, ans):
        checked.add(f"{base[3:].replace('.line', '_')}_{ans}")
        if ans == "no":
            no_items(base)
            return
        if base in GAP:
            raise ValueError(f"{base}.answer is 'yes', but {GAP[base]}. Refusing to generate until that key is locked.")
        got[base] = entries(base)
        value[base] = sum(e["cents"] for e in got[base])

    for cat in CATS:
        base = f"ab.{cat}"
        ans = yes_no(f"{base}.answer")
        if cat == "cash":
            checked.add(f"cash_{ans}")
            if ans == "no":
                if "ab.cash.amount" in answers:
                    raise ValueError("ab.cash.amount is given but ab.cash.answer is 'no'. Refusing to generate.")
            else:
                if "ab.cash.amount" not in answers:
                    raise ValueError("Missing required amount: ab.cash.amount (ab.cash.answer is 'yes'). Refusing to generate.")
                value[base] = cents(answers["ab.cash.amount"], "ab.cash.amount")
        elif cat in SUB:
            checked.add(f"{cat}_{ans}")
            for n in SUB[cat]:
                sub = f"{base}.line{n}"
                sans = yes_no(f"{sub}.answer", required=(ans == "yes"))
                if ans == "no":
                    if sans == "yes":
                        raise ValueError(f"{sub}.answer is 'yes' but {base}.answer is 'no'. Refusing to generate.")
                    no_items(sub, f"{base}.answer is 'no'")
                else:
                    take(sub, sans)
        else:
            take(base, ans)
    for i, e in enumerate(got.get("ab.real_property", []), 1):
        checked |= {f"re_1_{i}_{t}" for t in e["types"]}

    # ---------------------------------------------------------------- totals (cents, computed here)
    line_value = {}                                 # line number -> cents
    n_base = {}
    for base, s in slot.items():
        if s["mode"] == "combined":
            for b in seq["blocks"]:
                for it in b.get("items", []):
                    cond = it.get("answer", {}).get("if_checked")
                    if "n" in it and cond and cond in opt_group and (base_of(opt_group[cond]) == base
                                                                        or (base.endswith("line43") and opt_group[cond] == "business_property_43_pii")):
                        n_base[it["n"]] = base
    for n, base in n_base.items():
        if base in value:
            line_value[n] = value[base]
    totals_n = []
    for b in seq["blocks"]:
        for it in b.get("items", []):
            if "n" in it and it.get("answer", {}).get("kind") == "money" and "if_checked" not in it["answer"]:
                totals_n.append(it["n"])
    formula_t = {f.split("=")[0].strip() for f in seq.get("formulas", [])}
    for n in totals_n:
        if n not in formula_t:
            p = part_of_n[n]
            line_value[n] = sum(v for base, v in value.items() if slot[base]["part"] == p)
    for f in seq.get("formulas", []):
        target, expr = [s.strip() for s in f.split("=")]
        total = 0
        for sign, term, q in re.findall(r"([+-]?)\s*(\w+)(\??)", expr):
            if term not in line_value and not q:
                raise bad(f"formula {f!r} uses line {term}, which has no amount")
            total += (-1 if sign == "-" else 1) * line_value.get(term, 0)
        if target in line_value and line_value[target] != total:
            raise ValueError(f"Line {target} does not add up ({f}). Refusing to generate.")
        line_value[target] = total
    for n in totals_n:
        if n not in line_value:
            raise bad(f"line {n} has no computed amount")

    def dollars(x, sign=""):
        return f"{sign}${x // 100:,}.{x % 100:02d}"

    # ---------------------------------------------------------------- layout
    FONT, BOLD, SIZE, LEAD = "Times-Roman", "Times-Bold", 8, 10
    TS, EL = 7.5, 9                              # row tables (Parts 1 and 2)
    ASIZES = (9, 8.5, 8, 7.5, 7)                 # answers: the largest of these that fits
    LEFT, TAB, RIGHT = 0.5*inch, 0.3*inch, 7.9*inch
    FLOOR = 0.75*inch
    tx = LEFT + TAB
    AMT_L = 6.3*inch                             # descriptions and labels end here; amounts sit right of it
    HX = 6.4*inch                                # "Current value of the portion you own?" headings
    # three-column entry rows: kept apart so no column's words start within 45 pt of another's
    LX, LT, L_END = LEFT, LEFT + 16, 2.1*inch
    MX, M_END = 2.7*inch, 4.85*inch
    RX, R_END = 5.55*inch, RIGHT
    name_labels = "          ".join(it["text"] for it in cap_left[2:5])
    RH = [it["text"] for it in blocks["part3"]["items"][2:4]]
    if not RH[0].startswith("Current value") or "option" in blocks["part3"]["items"][2]:
        raise bad("part3 does not open with the current-value headings")
    F = {"quiet": 0, "measure": 0, "page": 1}

    def drawing():
        return not F["quiet"] and not F["measure"]

    def put(x, y, s, font=FONT, size=SIZE):
        if y < FLOOR and not F["measure"]:
            raise ValueError("Form 106A/B layout ran into the footer. Refusing to generate.")
        if drawing():
            c.setFont(font, size)
            c.drawString(x, y, s)
        return x + c.stringWidth(s, font, size)

    def put_right(x, y, s, font=FONT, size=SIZE):
        return put(x - c.stringWidth(s, font, size), y, s, font, size)

    def para(x, y, s, width, font=FONT, size=SIZE, lead=LEAD):
        """Wrapped official text from row y down. Returns (y of last row, x where the last row ends)."""
        end = x
        for i, row in enumerate(wrap_to_width(c, s, font, size, width)):
            if i:
                y -= lead
            end = put(x, y, row, font, size)
        return y, end

    def fit(s, width, max_rows, what):
        for size in ASIZES:
            rows = wrap_to_width(c, s, FONT, size, width)
            if len(rows) <= max_rows and all(c.stringWidth(r, FONT, size) <= width for r in rows):
                return rows, size
        raise ValueError(f"{what} is too long for its space on the form. The continuation sheet is not drawn by "
                         "this function. Refusing to generate.")

    def rule(x0, x1, y, weight=0.4):
        if drawing():
            c.setStrokeColorRGB(0, 0, 0)
            c.setLineWidth(weight)
            c.line(x0, y - 1.5, x1, y - 1.5)

    def box(x, y, on):
        if drawing():
            draw_checkbox(c, x, y, on)

    def option(x, y, it, width, size=SIZE, lead=LEAD):
        box(x, y, it["option"]["id"] in checked)
        return para(x + 12, y, it["text"], width, FONT, size, lead)

    def footer():
        if drawing():
            c.setFont(FONT, 8)
            c.drawString(LEFT, 0.45*inch, foot["form_label"])
            c.drawString(2.4*inch, 0.45*inch, foot["title"])
            c.drawRightString(RIGHT, 0.45*inch, foot["page_format"].format(n=F["page"]))

    def new_page():
        """Continuation header, drawn the same way as on 106C / 106D / 106G."""
        footer()
        if drawing():
            c.showPage()
        F["page"] += 1
        y = 10.6*inch
        put(LEFT, y, "Debtor 1")
        put(LEFT + 70, y, d1, FONT, 9)
        x = put(4.9*inch, y, "Case number (if known)")
        put(x + 6, y, case, FONT, 9)
        put(LEFT + 70, y - 10, name_labels, FONT, 7)
        rule(LEFT, RIGHT, y - 14)
        return y - 14

    Y = [0.0]

    def place(unit):
        """Draw one unit; move it whole to the next page if it would run into the footer."""
        F["measure"] += 1
        try:
            need = 10*inch - unit(10*inch)
        finally:
            F["measure"] -= 1
        if Y[0] - need < FLOOR + 4:
            Y[0] = new_page()
        Y[0] = unit(Y[0])

    # ---------------------------------------------------------------- entry rows (Parts 1 and 2)
    def entry_block(cat, k, e, count):
        """One printed entry row (1.1, 3.2, ...): left / middle / right columns on one row grid."""
        cols = blocks[ROWBLOCKS[cat][k]]["columns"]
        fields = ["address"] if cat == "real_property" else ["make", "model", "year"]

        def unit(y):
            top = y - 4
            Yr = lambda r: top - EL - r * EL

            # left: number and labels; answers
            r = 0
            for i, it in enumerate(cols["left"]):
                if "answer" not in it:                                   # "If you own or have more than one ..."
                    if k == 0 and count >= 2:
                        r += 1
                        rr, _ = para(LX, Yr(r), it["text"], L_END - LX, BOLD, TS, EL)
                        r = round((top - EL - rr) / EL) + 1
                    continue
                field = fields[i] if i < len(fields) else None
                if "n" in it:
                    put(LX, Yr(r), f"{it['n']}.", BOLD, TS)
                if it["text"].endswith(":"):                             # label, answer on the same row
                    xe = put(LT, Yr(r), it["text"], FONT, TS) + 4
                    v = e.get(field, "") if field else ""
                    if v:
                        rows, size = fit(v, L_END - xe, 1, f"ab.{cat}.items entry {k + 1}: {field}")
                        put(xe, Yr(r), rows[0], FONT, size)
                    else:
                        rule(xe, L_END, Yr(r))
                    r += 1
                elif field:                                               # caption first, answer rows under it
                    rr, _ = para(LT, Yr(r), it["text"], L_END - LT, FONT, TS, EL)
                    r = round((top - EL - rr) / EL) + 1
                    rows, size = fit(e[field], L_END - LT, 3, f"ab.{cat}.items entry {k + 1}: {field}")
                    for row in rows:
                        put(LT, Yr(r), row, FONT, size)
                        r += 1
                else:                                                     # caption under an empty blank
                    rule(LT, L_END, Yr(r) + EL - 1)
                    rr, _ = para(LT, Yr(r), it["text"], L_END - LT, FONT, 7, EL)
                    r = round((top - EL - rr) / EL) + 1
            rows_l = r

            # middle: who has an interest, property type
            r = 0
            for it in cols["middle"]:
                if "option" in it:
                    rr, _ = option(MX, Yr(r), it, M_END - MX - 12, TS, EL)
                else:
                    rr, _ = para(MX + 12, Yr(r), it["text"], M_END - MX - 12, FONT, TS, EL)
                r = round((top - EL - rr) / EL) + 1
                if "answer" in it and "option" not in it:                 # empty write-in
                    rule(MX + 12, M_END, Yr(r))
                    r += 1
            rows_m = r

            # right: values
            r = 0
            lst = cols["right"]
            for i, it in enumerate(lst):
                if "option" in it:
                    rr, _ = option(RX, Yr(r), it, R_END - RX - 12, TS, EL)
                    r = round((top - EL - rr) / EL) + 1
                    continue
                rr, _ = para(RX, Yr(r), it["text"], R_END - RX, FONT, TS, EL)
                r = round((top - EL - rr) / EL) + 1
                kind = it.get("answer", {}).get("kind")
                if kind == "money":
                    put(RX + 4, Yr(r), dollars(e["cents"]), FONT, 9)
                    r += 1
                elif kind == "free":
                    nxt = lst[i + 1] if i + 1 < len(lst) else {}
                    if nxt.get("answer", {}).get("kind") == "money":       # the entire-property value: "$" and a blank
                        put(RX + 4, Yr(r), "$", FONT, 9)
                    rule(RX + 4, R_END - 20, Yr(r))
                    r += 1
            rows_r = r

            low = Yr(max(rows_l, rows_m, rows_r) - 1) - 4
            rule(LEFT, RIGHT, low, 0.25)
            return low

        return unit

    # ---------------------------------------------------------------- the numbered lines
    def is_part(it):
        return "n" not in it and "option" not in it and bool(re.match(r"Part \d:", it["text"]))

    def is_caption(it):
        return "n" not in it and "option" not in it and it["text"].endswith(":") and not is_part(it)

    def units_of(items):
        """Split one block's items into units that are kept on one page."""
        items = [it for it in items if not it.get("optional")]
        units, cur, body = [], [], False
        for k, it in enumerate(items):
            nxt = items[k + 1] if k + 1 < len(items) else {}
            lead = is_part(it) or ("n" not in it and "option" not in it and "answer" not in it
                                   and "parent" not in it and it["text"] not in RH and nxt.get("text") in RH)
            if cur and ((lead and body) or ("n" in it and body)):
                units.append(cur)
                cur, body = [], False
            cur.append(it)
            if not lead and it["text"] not in RH:
                body = True
        if cur:
            units.append(cur)
        return units

    for b in ("part3", "part4", "part5", "part6", "part7", "part8"):
        for it in blocks[b]["items"]:
            cond = it.get("answer", {}).get("if_checked")
            if it.get("optional") and not (cond and cond in opt_group and
                                           (base_of(opt_group[cond]) in GAP)):
                raise bad(f"has an optional line that this function cannot place: {it['text'][:40]!r}")

    def answer_base(it):
        cond = it.get("answer", {}).get("if_checked")
        if not cond or cond not in opt_group:
            return None
        g = opt_group[cond]
        return "ab.business_property.line43" if g == "business_property_43_pii" else base_of(g)

    def draw_answer(y, it):
        """Rows under an answer's own label (or under its Yes box). y is the last row drawn."""
        base = answer_base(it)
        if it["answer"]["if_checked"] not in checked:
            return y
        mode = slot[base]["mode"]
        if mode == "combined":
            y -= LEAD
            desc = "; ".join(e["description"] for e in got[base])
            rows, size = fit(desc, AMT_L - tx - 24, 3, f"{base}.items description")
            for i, row in enumerate(rows):
                if i:
                    y -= LEAD
                put(tx + 24, y, row, FONT, size)
                if not i:
                    put_right(RIGHT, y, dollars(value[base]), FONT, 9)
        elif mode == "rows":
            for i, e in enumerate(got[base], 1):
                y -= LEAD
                rows, size = fit(e["description"], AMT_L - tx - 24, 2, f"{base}.items entry {i}: description")
                for j, row in enumerate(rows):
                    if j:
                        y -= LEAD
                    put(tx + 24, y, row, FONT, size)
                    if not j:
                        put_right(RIGHT, y, dollars(e["cents"]), FONT, 9)
        else:
            raise ValueError(f"{base}: no place to draw this answer. Refusing to generate.")
        return y

    def render(items):
        def unit(y):
            k, lead_y, after_lead = 0, None, False
            # where each answer's rows go: after its label, or after the Yes box it depends on
            pending = {}
            for i, it in enumerate(items):
                ans = it.get("answer", {})
                if ans.get("if_checked") and ans["kind"] != "money":
                    at = i
                    for j, o in enumerate(items):
                        if o.get("option", {}).get("id") == ans["if_checked"]:
                            at = max(i, j)
                    pending.setdefault(at, []).append(it)
            while k < len(items):
                start = k
                it = items[k]
                ans = it.get("answer", {})
                nxt = items[k + 1] if k + 1 < len(items) else {}
                if is_part(it):
                    y -= 18
                    rule(LEFT, RIGHT, y + 12, 0.8)
                    y, _ = para(LEFT, y, it["text"], RIGHT - LEFT, BOLD, 10, 12)
                    after_lead = True
                elif "n" in it:
                    total = ans.get("kind") == "money" and "if_checked" not in ans
                    copy = total and "n" not in nxt and nxt.get("answer", {}).get("kind") == "money" and "option" not in nxt
                    y -= LEAD + 5
                    put(LEFT, y, f"{it['n']}.", BOLD)
                    if copy:                                              # line 62, its amount, then "Copy ..." and the copy
                        y, _ = para(tx, y, it["text"], 4.3*inch - tx, BOLD)
                        put_right(5.05*inch, y, dollars(line_value[it["n"]]), FONT, 9)
                        put(5.2*inch, y, nxt["text"])
                        if c.stringWidth(nxt["text"], FONT, SIZE) > 6.75*inch - 5.2*inch:
                            raise bad("copy-total label is too wide for its row")
                        put_right(RIGHT, y, dollars(line_value[it["n"]], "+"), FONT, 9)
                        k += 1
                    elif total:
                        y, _ = para(tx, y, it["text"], AMT_L - tx, BOLD)
                        sign = "+" if it["n"] == "61" else ""
                        put_right(RIGHT, y, dollars(line_value[it["n"]], sign), FONT, 9)
                    else:
                        y, _ = para(tx, y, it["text"], AMT_L - tx, BOLD)
                    after_lead = False
                elif "option" in it:
                    x = tx + 24 if it["option"]["group"].endswith("_pii") else tx
                    y, _ = option(x, y - LEAD, it, AMT_L - x - 12)
                    after_lead = False
                elif it["text"] in RH:                                    # current-value heading, right side
                    hy = lead_y if (lead_y is not None and it["text"] == RH[0]) else y - LEAD
                    hy, _ = para(HX, hy, it["text"], RIGHT - HX, BOLD if it["text"] == RH[0] else FONT)
                    y = min(y, hy)
                    if it["text"] == RH[1]:
                        lead_y = None
                elif is_caption(it):
                    run = [it]
                    while k + len(run) < len(items) and is_caption(items[k + len(run)]) and len(run) < 3:
                        run.append(items[k + len(run)])
                    if len(run) > 1 and all(len(o["text"]) <= 32 for o in run):
                        y -= LEAD
                        for j, o in enumerate(run):
                            put(tx + 12 + j * 1.9*inch, y, o["text"])
                        k += len(run) - 1
                        it = run[-1]
                        ans = it.get("answer", {})
                    else:
                        y, _ = para(tx + 12, y - LEAD, it["text"], AMT_L - tx - 12)
                        if ans.get("kind") == "money" and ans.get("if_checked") in checked:      # Cash:
                            put_right(RIGHT, y, dollars(value[answer_base(it)]), FONT, 9)
                else:
                    x = LEFT if (after_lead or "parent" not in it and nxt.get("text") in RH) else tx
                    lead = nxt.get("text") in RH
                    y -= LEAD + (3 if x == LEFT else 0)
                    if lead:
                        lead_y = y
                    y, _ = para(x, y, it["text"], (HX - 10 if lead else AMT_L) - x, BOLD if lead else FONT)
                    after_lead = False
                for j in range(start, k + 1):
                    for a in pending.get(j, []):
                        y = draw_answer(y, a)
                k += 1
            return y - 3
        return unit

    # the caption, the totals and every heading are drawn from the sequence; check the totals fit
    if c.stringWidth(d1, FONT, 10) > 5.6*inch - (LEFT + 70) - 6:
        raise ValueError("Debtor 1 name is too long for its space on the form. Refusing to generate.")
    if c.stringWidth(case, FONT, SIZE) > 5.6*inch - (LEFT + 80) - 6:
        raise ValueError("meta.case_number is too long for its space on the form. Refusing to generate.")

    def layout():
        F["page"] = 1
        # caption (same boxed style as 106C / 106D / 106G / 106Dec)
        box_left, box_right, box_top, box_bottom = LEFT, 5.6*inch, 10.7*inch, 8.15*inch
        if drawing():
            c.setStrokeColorRGB(0, 0, 0)
            c.setLineWidth(0.8)
            c.rect(box_left, box_bottom, box_right - box_left, box_top - box_bottom)
            bar_h = 0.28*inch
            c.setFillColorRGB(0, 0, 0)
            c.rect(box_left, box_top - bar_h, box_right - box_left, bar_h, fill=1, stroke=0)
            c.setFillColorRGB(1, 1, 1)
        put(box_left + 6, box_top - 0.28*inch + 6, cap_left[0]["text"], BOLD, 8)
        if drawing():
            c.setFillColorRGB(0, 0, 0)
        put(box_left + 6, 10.2*inch, cap_left[1]["text"], FONT, 9)                 # Debtor 1
        put(box_left + 70, 10.2*inch, d1, FONT, 10)
        put(box_left + 70, 10.02*inch, name_labels, FONT, 7)
        put(box_left + 6, 9.7*inch, cap_left[5]["text"], FONT, 9)                  # Debtor 2 (blank)
        put(box_left + 6, 9.52*inch, cap_left[6]["text"], FONT, 7)
        put(box_left + 70, 9.52*inch, "          ".join(it["text"] for it in cap_left[7:10]), FONT, 7)
        x = put(box_left + 6, 9.1*inch, cap_left[10]["text"])                      # court, district after the colon
        put(x + 5, 9.1*inch, "Eastern District of Virginia")
        put(box_left + 6, 8.55*inch, cap_left[11]["text"])                         # case number
        if case:
            put(box_left + 80, 8.55*inch, case)
        option(5.9*inch, 10.3*inch, cap_right[0], 1.1*inch)                        # amended box

        put(LEFT, 7.75*inch, title[0]["text"], BOLD, 12)
        put(LEFT, 7.45*inch, title[1]["text"], BOLD, 10)
        put_right(RIGHT, 7.45*inch, title[2]["text"])
        Y[0], _ = para(LEFT, 7.22*inch, title[3]["text"], RIGHT - LEFT)

        for b in seq["blocks"][2:]:
            name = b["name"]
            m = re.fullmatch(r"(real_property|vehicles|other_vehicles)_row_\d\.(\d)", name)
            if m:
                cat, k = m[1], int(m[2]) - 1
                listed = got.get(f"ab.{cat}", [])
                if k < len(listed):
                    place(entry_block(cat, k, listed[k], len(listed)))
                continue
            for u in units_of(b["items"]):
                place(render(u))
        footer()

    F["quiet"] = 1                     # dry run: every fit and layout check, nothing drawn
    try:
        layout()
    finally:
        F["quiet"] = 0
    layout()

def draw_form_106EF(c, answers):
    """Form 106E/F — drawn from 106EF_sequence.json (locked).

    Every piece of official text is read from the sequence file and drawn in the
    file's order. Nothing is typed here except answers, the $ sign of a dollar
    amount, and the continuation-page header. Entry numbers (2.1 ... 2.5, 4.1 ... 4.6)
    are read from the sequence file too.

    Answer keys
      ef.line_1             'no' or 'yes' (line 1; exactly one)
      ef.priority_claims    list, 0 to 5. Required and non-empty when line 1 is 'yes';
                            must be absent or empty when line 1 is 'no'. Claims 1-2 are
                            drawn on page 1 (2.1, 2.2), claims 3-5 on the Part 1
                            Continuation Page (2.3-2.5).
      ef.line_3             'no' or 'yes' (line 3; exactly one)
      ef.nonpriority_claims list, 0 to 6. Required and non-empty when line 3 is 'yes';
                            must be absent or empty when line 3 is 'no'. Claims 1-3 are
                            drawn on the Part 2 page (4.1-4.3), claims 4-6 on the Part 2
                            Continuation Page (4.4-4.6).
      ef.notice_parties     optional list, 0 to 7 (Part 3).

    Each claim is an object:
      creditor_name, street, city   required
      state, zip                    required (state: 2 letters; zip: 12345 or 12345-6789)
      who_incurred                  'debtor1', 'debtor2', 'both' or 'another' (exactly one box)
      community_debt                optional 'yes' / 'no' (default 'no')
      date_incurred                 required
      offset                        'yes' or 'no' (exactly one box)
      status                        optional list of 'contingent', 'unliquidated', 'disputed'
      claim_type                    priority:    'domestic_support', 'taxes', 'death_injury', 'other'
                                    nonpriority: 'student_loans', 'separation', 'pension', 'other'
      claim_type_other              the write-in; required when claim_type is 'other', absent otherwise
      last4                         optional: exactly 4 digits, or blank; never a full account number
      priority claim:    priority_amount (required), nonpriority_amount (optional; blank when
                         absent or zero). Total claim is computed: priority + nonpriority.
      nonpriority claim: total_claim (required)
      Amounts are numbers or {amount_cents}.

    Each notice party (Part 3) is an object:
      part     '1' or '2' (which Part lists the original creditor)
      entry    the entry number drawn in that Part ('2.1', '4.3', ...)
      name, street, city, state, zip   required
      last4    optional: exactly 4 digits, or blank

    Part 4 (lines 6a-6j) is always computed here from the claims, never read: a stored
    Part 4 total in the answers is refused.
    Everything is read and checked before anything is drawn. An incomplete claim is
    refused; an empty claim or notice block is never drawn.
    """
    seq = json.loads(Path(__file__).parent.joinpath("106EF_sequence.json").read_text(encoding="utf-8"))
    blocks = {b["name"]: b for b in seq["blocks"]}
    foot = seq["footer"]

    def bad(msg):
        return ValueError(f"106EF_sequence.json {msg}; this function was not written for it.")

    for name in ("caption", "title", "part1", "line1", "line2_claims", "part1_continuation_claims", "part2",
                 "line3", "line4_claims", "part2_continuation_claims", "part3", "part3_entry1", "part4",
                 "part4_part1_totals", "part4_part2_totals"):
        if name not in blocks:
            raise bad(f"has no block {name!r}")
    cap_left = blocks["caption"]["columns"]["left"]
    cap_right = blocks["caption"]["columns"]["right"]
    title = blocks["title"]["items"]
    line1 = blocks["line1"]["items"]
    line3 = blocks["line3"]["items"]
    if (len(cap_left), len(cap_right), len(title), len(line1), len(line3)) != (13, 1, 4, 3, 3) \
            or cap_right[0].get("option", {}).get("id") != "amended":
        raise bad("does not have the caption / title / line 1 / line 3 layout")
    if [it.get("option", {}).get("id") for it in line1[1:]] != ["l1_no", "l1_yes"] or "n" not in line1[0] \
            or [it.get("option", {}).get("id") for it in line3[1:]] != ["l3_no", "l3_yes"] or "n" not in line3[0]:
        raise bad("does not have the line 1 / line 3 options")
    for key in ("form_label", "title", "page_format"):
        if key not in foot:
            raise bad(f"footer has no {key!r}")

    WHO_IDS = ["d1", "d2", "d1d2", "another"]
    OFFSET_IDS = ["offset_no", "offset_yes"]
    STATUS = ["contingent", "unliquidated", "disputed"]
    P_TYPES = {"domestic_support": "dso", "taxes": "taxes", "death_injury": "injury", "other": "other"}
    N_TYPES = {"student_loans": "student", "separation": "separation", "pension": "pension", "other": "other"}

    def claim_table(name, money_cols, type_ids):
        """Lead text, column headings and the labels of each entry of one claim block, as the file lists them."""
        b = blocks[name]
        cols = b["columns"]
        if list(cols) != ["creditor", "details"] + money_cols:
            raise bad(f"block {name!r} does not have the columns {['creditor', 'details'] + money_cols}")
        spec = {"shown": int(b["repeat"]["rows_shown"]), "rows": {},
                "lead": [it for it in cols["creditor"] if "row" not in it],
                "heads": [cols[k] for k in money_cols]}
        if any(len(h) != 1 or h[0].get("answer", {}).get("kind") not in ("money", "money_optional") for h in spec["heads"]):
            raise bad(f"block {name!r} does not have the amount column headings")
        tail = lambda its: [it.get("option", {}).get("id", "").partition("_")[2] for it in its]
        for r in sorted({it["row"] for it in cols["creditor"] if "row" in it}):
            cr = [it for it in cols["creditor"] if it.get("row") == r]
            dt = [it for it in cols["details"] if it.get("row") == r]
            if (len(cr), len(dt)) != (16, 11):
                raise bad(f"block {name!r} entry {r} does not have the labels")
            row = {"num": cr[0], "name": cr[1], "number": cr[2], "street": cr[3], "city": cr[4], "state": cr[5],
                   "zip": cr[6], "who_head": cr[7], "who": cr[8:12], "community": cr[12], "offset_head": cr[13],
                   "offset": cr[14:16], "last4": dt[0], "date": dt[1], "status_head": dt[2], "status": dt[3:6],
                   "type_head": dt[6], "types": dt[7:11]}
            if tail(row["who"]) != WHO_IDS or tail(row["offset"]) != OFFSET_IDS or tail(row["status"]) != STATUS \
                    or tail(row["types"]) != type_ids or tail([row["community"]]) != ["community"] \
                    or any("answer" not in row[k] for k in ("num", "name", "street", "last4", "date")) \
                    or "answer" not in row["types"][3] or not re.fullmatch(r"\d\.\d", row["num"]["text"]):
                raise bad(f"block {name!r} entry {r} does not have the options and answer lines")
            spec["rows"][r] = row
        if len(spec["rows"]) != spec["shown"]:
            raise bad(f"block {name!r} does not list {spec['shown']} entries")
        return spec

    P_MONEY = ["col_total", "col_priority", "col_nonpriority"]
    p1 = claim_table("line2_claims", P_MONEY, list(P_TYPES.values()))
    p1c = claim_table("part1_continuation_claims", P_MONEY, list(P_TYPES.values()))
    p2 = claim_table("line4_claims", ["col_total"], list(N_TYPES.values()))
    p2c = claim_table("part2_continuation_claims", ["col_total"], list(N_TYPES.values()))
    if len(p1["lead"]) != 2 or "n" not in p1["lead"][0] or len(p2["lead"]) != 1 or "n" not in p2["lead"][0] \
            or len(p1c["lead"]) != 2 or len(p2c["lead"]) != 2:
        raise bad("does not have the line 2 / line 4 labels or the Continuation Page headings")
    for spec in (p1c, p2c):
        if spec["lead"][0]["text"].count("-") != 1:
            raise bad("Continuation Page heading does not have its one hyphen")
    p_rows = list(p1["rows"].values()) + list(p1c["rows"].values())          # 2.1 ... 2.5, in order
    n_rows = list(p2["rows"].values()) + list(p2c["rows"].values())          # 4.1 ... 4.6, in order
    MAX_P, MAX_N = len(p_rows), len(n_rows)
    part3 = blocks["part3"]["items"]
    if len(part3) != 2 or "n" not in part3[1]:
        raise bad("does not have the Part 3 heading and line 5")
    notice_rows = []
    while f"part3_entry{len(notice_rows) + 1}" in blocks:
        cols = blocks[f"part3_entry{len(notice_rows) + 1}"]["columns"]
        if list(cols) != ["reference", "creditor"] or (len(cols["reference"]), len(cols["creditor"])) != (6, 6):
            raise bad("does not have the Part 3 entry layout")
        ref = cols["reference"]
        if [it.get("option", {}).get("id", "").partition("_")[2] for it in ref[3:5]] != ["part1", "part2"]:
            raise bad("does not have the Part 3 'Part 1 / Part 2' options")
        notice_rows.append(dict(zip(("entry_q", "line", "of", "part1", "part2", "last4",
                                     "name", "number", "street", "city", "state", "zip"), ref + cols["creditor"])))
    MAX_NOTICE = len(notice_rows)
    part4 = blocks["part4"]["items"]
    if len(part4) != 3 or "n" not in part4[1]:
        raise bad("does not have the Part 4 heading and line 6")
    totals = []
    for name, ns in (("part4_part1_totals", ["6a", "6b", "6c", "6d", "6e"]), ("part4_part2_totals", ["6f", "6g", "6h", "6i", "6j"])):
        cols = blocks[name]["columns"]
        if list(cols) != ["lines", "side"] or len(cols["side"]) != 1 or len(cols["lines"]) != 6 \
                or [it.get("n") for it in cols["lines"]] != [None] + ns:
            raise bad(f"block {name!r} does not have lines {ns[0]}-{ns[-1]}")
        totals.append({"head": cols["lines"][0], "lines": cols["lines"][1:], "side": cols["side"][0]})
    if seq.get("formulas") != ["6e = 6a + 6b + 6c + 6d", "6j = 6f + 6g + 6h + 6i"]:
        raise bad("does not have the Part 4 formulas")

    # ---------------------------------------------------------------- answers
    # Everything is read and checked before anything is drawn.
    KNOWN = {"ef.line_1", "ef.priority_claims", "ef.line_3", "ef.nonpriority_claims", "ef.notice_parties"}
    for key in sorted(k for k in answers if k.startswith("ef.") and k not in KNOWN):
        if re.search(r"(^ef\.(line_?)?6[a-j]?$|total|part_?4|line_?6)", key, re.I):
            raise ValueError(f"{key}: Part 4 totals are computed from the claims, never stored. Remove {key}. Refusing to generate.")
        raise ValueError(f"{key} is not a key this form uses (keys: {', '.join(sorted(KNOWN))}). Refusing to generate.")
    raw = answers.get("meta.amended", "no")
    if raw not in ("yes", "no"):
        raise ValueError(f"meta.amended must be 'yes' or 'no', got {raw!r}")
    l1 = require_yes_no(answers, "ef.line_1")
    l3 = require_yes_no(answers, "ef.line_3")
    checked = {"l1_" + l1, "l3_" + l3}
    if raw == "yes":
        checked.add("amended")

    def to_cents(v, what):
        """Whole cents. Raise when there is no number: never $0.00 by default."""
        if isinstance(v, dict):
            v = v.get("amount_cents")
            scale = 1
        else:
            scale = 100
        if v is None or isinstance(v, bool) or not isinstance(v, (int, float)):
            raise ValueError(f"Missing required amount: {what}")
        if v < 0:
            raise ValueError(f"{what} is negative. Refusing to generate.")
        return int(round(v * scale))

    def words(v, what):
        if not isinstance(v, str) or not " ".join(v.split()):
            raise ValueError(f"Missing required answer: {what}")
        v = " ".join(v.split())
        try:
            v.encode("cp1252")
        except UnicodeEncodeError:
            raise ValueError(f"{what} has a character this renderer's font cannot print. Refusing to generate.")
        return v

    def last4(e, what):
        v = e.get("last4")
        if v is None or v == "":
            return ""
        if not isinstance(v, str) or not re.fullmatch(r"\d{4}", v):
            raise ValueError(f"{what}: last4 must be exactly 4 digits (never a full account number), or blank. Refusing to generate.")
        return v

    def address(e, what):
        state = words(e.get("state"), f"{what}: state").upper()
        zipc = words(e.get("zip"), f"{what}: zip")
        if not re.fullmatch(r"[A-Z]{2}", state):
            raise ValueError(f"{what}: state must be the 2-letter abbreviation, got {state!r}")
        if not re.fullmatch(r"\d{5}(-\d{4})?", zipc):
            raise ValueError(f"{what}: zip must be 12345 or 12345-6789, got {zipc!r}")
        return words(e.get("street"), f"{what}: street"), f"{words(e.get('city'), f'{what}: city')}, {state} {zipc}"

    def yes_no(e, key, what, default=None):
        v = e.get(key, default)
        if v not in ("yes", "no"):
            raise ValueError(f"{what}: {key} must be 'yes' or 'no', got {v!r}. Refusing to generate.")
        return v

    def objects(key, limit, what):
        if answers.get(key) is None:
            return []
        listed = require_list(answers, key)
        if len(listed) > limit:
            raise ValueError(f"{key} has {len(listed)} items. This sequence covers {limit} {what}; "
                             f"a further copy of the page is not in it. Refusing to generate.")
        for i, e in enumerate(listed, 1):
            if not isinstance(e, dict):
                raise ValueError(f"{key} item {i} must be an object, got {type(e).__name__}")
        return listed

    COMMON = {"creditor_name", "street", "city", "state", "zip", "who_incurred", "community_debt", "date_incurred",
              "offset", "status", "claim_type", "claim_type_other", "last4"}
    WHO = {"debtor1": "d1", "debtor2": "d2", "both": "d1d2", "another": "another"}

    def read_claims(key, line_key, answer, rows, types, priority, what_part):
        listed = objects(key, len(rows), what_part)
        if answer == "no":
            if listed:
                raise ValueError(f"{key} has entries but {line_key} is 'no'. Refusing to generate.")
            return []
        if not listed:
            raise ValueError(f"{line_key} is 'yes' but {key} is empty. A Yes answer needs at least one claim. Refusing to generate.")
        allowed = COMMON | ({"priority_amount", "nonpriority_amount"} if priority else {"total_claim"})
        out = []
        for i, e in enumerate(listed, 1):
            what = f"{key} item {i}"
            row = rows[i - 1]
            extra = sorted(set(e) - allowed)
            if extra:
                hint = " (Total claim is computed as priority + nonpriority, never read.)" if priority else ""
                raise ValueError(f"{what} has keys this form does not use: {', '.join(extra)}.{hint} Refusing to generate.")
            name = words(e.get("creditor_name"), f"{what}: creditor_name")
            street, city = address(e, what)
            who = e.get("who_incurred")
            if not isinstance(who, str) or who not in WHO:
                raise ValueError(f"{what}: who_incurred must be one of {sorted(WHO)} (exactly one box), got {who!r}")
            if WHO[who] in ("d2", "d1d2"):
                raise ValueError(f"{what}: who_incurred is {who!r}, but this renderer draws the caption with Debtor 2 blank "
                                 f"(individual filing). Refusing to generate.")
            community = yes_no(e, "community_debt", what, "no")
            date = words(e.get("date_incurred"), f"{what}: date_incurred")
            offset = yes_no(e, "offset", what)
            status = e.get("status", [])
            if status is None:
                status = []
            if not isinstance(status, list) or any(s not in STATUS for s in status) or len(set(status)) != len(status):
                raise ValueError(f"{what}: status must be a list drawn from {STATUS} with no repeats, got {status!r}")
            ctype = e.get("claim_type")
            if not isinstance(ctype, str) or ctype not in types:
                raise ValueError(f"{what}: claim_type must be one of {list(types)} (exactly one box), got {ctype!r}")
            if ctype == "other":
                other = words(e.get("claim_type_other"), f"{what}: claim_type_other (the write-in after 'Other. Specify')")
            elif e.get("claim_type_other") not in (None, ""):
                raise ValueError(f"{what}: claim_type_other is written in but claim_type is {ctype!r}. Refusing to generate.")
            else:
                other = ""
            if priority:
                pa = to_cents(e.get("priority_amount"), f"{what}: priority_amount")
                raw_np = e.get("nonpriority_amount")
                npa = 0 if raw_np is None or raw_np == "" else to_cents(raw_np, f"{what}: nonpriority_amount")
                amounts = {"total": pa + npa, "priority": pa, "nonpriority": npa or None}   # blank when there is none
            else:
                amounts = {"total": to_cents(e.get("total_claim"), f"{what}: total_claim")}
            out.append({"name": name, "street": street, "city": city, "date": date, "other": other,
                        "last4": last4(e, what), "type": ctype, **amounts})
            checked.add(row["who"][WHO_IDS.index(WHO[who])]["option"]["id"])
            checked.add(row["offset"][OFFSET_IDS.index("offset_" + offset)]["option"]["id"])
            if community == "yes":
                checked.add(row["community"]["option"]["id"])
            for s in status:
                checked.add(row["status"][STATUS.index(s)]["option"]["id"])
            checked.add(row["types"][list(types).index(ctype)]["option"]["id"])
        names = [cl["name"].casefold() for cl in out]
        if names != sorted(names):
            print(f"106EF note: {key} is not in alphabetical order by creditor name; drawn in the order given.", file=sys.stderr)
        return out

    pclaims = read_claims("ef.priority_claims", "ef.line_1", l1, p_rows, P_TYPES, True,
                          "priority claims (2 on page 1, 3 on the Continuation Page)")
    nclaims = read_claims("ef.nonpriority_claims", "ef.line_3", l3, n_rows, N_TYPES, False,
                          "nonpriority claims (3 on the Part 2 page, 3 on the Continuation Page)")
    drawn = {"1": [row["num"]["text"] for row in p_rows[:len(pclaims)]],
             "2": [row["num"]["text"] for row in n_rows[:len(nclaims)]]}
    notices = []
    NOTICE_KEYS = {"part", "entry", "name", "street", "city", "state", "zip", "last4"}
    for i, e in enumerate(objects("ef.notice_parties", MAX_NOTICE, "others to be notified (one Part 3 page)"), 1):
        what = f"ef.notice_parties item {i}"
        extra = sorted(set(e) - NOTICE_KEYS)
        if extra:
            raise ValueError(f"{what} has keys this form does not use: {', '.join(extra)}. Refusing to generate.")
        part = e.get("part")
        part = str(part) if isinstance(part, int) and not isinstance(part, bool) else part
        if part not in ("1", "2"):
            raise ValueError(f"Missing required answer: {what}: part must be '1' or '2', got {e.get('part')!r}")
        entry = e.get("entry")
        if not isinstance(entry, str) or not entry.strip():
            raise ValueError(f"Missing required answer: {what}: entry")
        if entry not in drawn[part]:
            raise ValueError(f"{what}: entry must be one of the entries drawn in Part {part} {drawn[part]}, got {entry!r}")
        name = words(e.get("name"), f"{what}: name")
        street, city = address(e, what)
        notices.append({"part": part, "entry": entry, "name": name, "street": street, "city": city, "last4": last4(e, what)})
        checked.add(notice_rows[i - 1][f"part{part}"]["option"]["id"])

    # Part 4: computed from the claims by type, never read
    p_sum = {t: sum(cl["total"] for cl in pclaims if cl["type"] == t) for t in P_TYPES}
    n_sum = {t: sum(cl["total"] for cl in nclaims if cl["type"] == t) for t in N_TYPES}
    part4_values = [list(p_sum.values()) + [sum(p_sum.values())], list(n_sum.values()) + [sum(n_sum.values())]]

    p_first, p_rest = pclaims[:p1["shown"]], pclaims[p1["shown"]:]
    n_first, n_rest = nclaims[:p2["shown"]], nclaims[p2["shown"]:]

    # ---------------------------------------------------------------- layout
    FONT, BOLD, SIZE, LEAD = "Times-Roman", "Times-Bold", 8, 10
    CAP = 7                                      # captions under answer lines
    ASIZES = (9, 8.5, 8, 7.5, 7)                 # answers: the largest of these that fits
    EL = 9.0                                     # row step inside a claim entry (17 rows)
    LEFT, TAB = 0.5*inch, 0.3*inch
    RIGHT = 7.9*inch
    FLOOR = 0.75*inch
    tx = LEFT + TAB                              # line text, creditor answer lines and their captions
    OX = LEFT + 8                                # creditor-column headings and checkboxes
    CEND = 194                                   # right end of the creditor column
    PX = 202                                     # details column
    GEOM = {1: {"pend": 392, "money": [400, 457, 514]},     # Part 1: Total claim, Priority amount, Nonpriority amount
            2: {"pend": 466, "money": [474]}}               # Part 2: Total claim
    RX = 276                                     # Part 3: the reference column
    PAGES = 3 + bool(p_rest) + bool(n_rest) + bool(notices)
    page = [1]
    d1 = "  ".join(p for p in (answers.get("debtor1.first_name", ""), answers.get("debtor1.middle_name", ""), answers.get("debtor1.last_name", "")) if p)
    case = str(answers.get("meta.case_number", ""))
    name_labels = "          ".join(it["text"] for it in cap_left[2:5])

    def put(x, y, s, font=FONT, size=SIZE):
        if y < FLOOR:
            raise ValueError("Form 106E/F layout ran into the footer. Refusing to generate.")
        c.setFont(font, size)
        c.drawString(x, y, s)
        return x + c.stringWidth(s, font, size)

    def para(x, y, s, width, font=FONT, size=SIZE, lead=LEAD):
        """Wrapped official text. Returns (y of last row, x where the last row ends)."""
        end = x
        for i, row in enumerate(wrap_to_width(c, s, font, size, width)):
            if i:
                y -= lead
            end = put(x, y, row, font, size)
        return y, end

    def label_rows(s, font, size, width):
        rows = wrap_to_width(c, s, font, size, width)
        if any(c.stringWidth(r, font, size) > width for r in rows):
            raise bad(f"text {s!r} does not fit its column")
        return rows

    def answer(x, y, s, x_end, what, max_rows=1, lead=EL):
        """An answer, kept inside its column: the largest answer size at which it fits in max_rows rows."""
        for size in ASIZES:
            rows = wrap_to_width(c, s, FONT, size, x_end - x)
            if len(rows) <= max_rows and all(c.stringWidth(r, FONT, size) <= x_end - x for r in rows):
                for k, row in enumerate(rows):
                    put(x, y - k * lead, row, FONT, size)
                return
        raise ValueError(f"{what} is too long for its space on the form. Refusing to generate.")

    def dollars(x, y, cents, x_end, what):
        answer(x, y, f"${cents / 100:,.2f}", x_end, what)          # one word, so it reads as one amount

    def rule(x0, x1, y, weight=0.4):
        c.setStrokeColorRGB(0, 0, 0)
        c.setLineWidth(weight)
        c.line(x0, y - 1.5, x1, y - 1.5)

    def option(x, y, it, width, lead=LEAD):
        draw_checkbox(c, x, y, it["option"]["id"] in checked)
        return para(x + 12, y, it["text"], width, lead=lead)

    def digits(x, y, s):
        """Four short blanks, or the digits written as one word on a single line."""
        if s:
            rule(x, x + 33, y)
            put(x + 2, y, s, FONT, ASIZES[0])
        else:
            for k in range(4):
                rule(x + k * 9, x + k * 9 + 6, y)

    def part_box(y, label):
        c.setFillColorRGB(0, 0, 0)
        c.rect(LEFT, y - 3, 0.6*inch, 12, fill=1, stroke=0)
        c.setFillColorRGB(1, 1, 1)
        put(LEFT + 5, y, label, BOLD, 9)
        c.setFillColorRGB(0, 0, 0)

    def part_heading(y, text):
        label, _, rest_ = text.partition(": ")
        part_box(y, label + ":")
        put(LEFT + 0.75*inch, y, rest_, BOLD, 9)
        rule(LEFT, RIGHT, y - 3)
        return y - LEAD - 6

    def continuation_heading(y, text):
        """'Part 1: Your PRIORITY Unsecured Claims - Continuation Page'. The sequence uses a
        plain hyphen, which Times can print. Draw the heading as text so the test can match it."""
        label, _, rest_ = text.partition(": ")
        part_box(y, label + ":")
        put(LEFT + 0.75*inch, y, rest_, BOLD, 9)
        rule(LEFT, RIGHT, y - 3)
        return y - LEAD - 6

    def footer():
        c.setFont(FONT, 8)
        c.drawString(LEFT, 0.45*inch, foot["form_label"])
        c.drawString(2.4*inch, 0.45*inch, foot["title"])
        c.drawRightString(RIGHT, 0.45*inch, foot["page_format"].format(n=page[0], total=PAGES))

    def new_page():
        footer()
        c.showPage()
        page[0] += 1
        y = 10.6*inch
        put(LEFT, y, cap_left[1]["text"])
        put(LEFT + 70, y, d1, FONT, 9)
        x = put(4.9*inch, y, "Case number (if known)")
        put(x + 6, y, case, FONT, 9)
        put(LEFT + 70, y - 10, name_labels, FONT, 7)
        rule(LEFT, RIGHT, y - 14)
        return 10.1*inch

    def headings(y, spec, part):
        """Amount column headings, top row at y. Returns the y of the lowest heading row."""
        xs = GEOM[part]["money"]
        ends = xs[1:] + [RIGHT + 4]
        low = y
        for x, x_end, (it,) in zip(xs, ends, spec["heads"]):
            for k, row in enumerate(label_rows(it["text"], BOLD, 7.5, x_end - 4 - x)):
                put(x, y - k * LEAD, row, BOLD, 7.5)
                low = min(low, y - k * LEAD)
        return low

    def entry(top, row, cl, part, where):
        """One claim entry on a fixed 17-row grid. cl is None for the blank 2.1 / 4.1 of a No answer.
        The grid is fixed so that an answer can never sit on the row where the test looks for the
        second half of a wrapped label in the other column."""
        Y = lambda r: top - 12 - r * EL
        pend, money = GEOM[part]["pend"], GEOM[part]["money"]
        what = f"{where} entry {row['num']['text']}"
        # creditor column: the entry number owns the name, the name caption owns the street,
        # 'Street' owns city/state/ZIP (each caption sits under its line, so answers hang one step up)
        put(LEFT, Y(0), row["num"]["text"], BOLD)
        for r in (0, 2, 4, 5):                                          # name, street, second address line, city
            rule(tx, CEND, Y(r))
        put(tx, Y(1), row["name"]["text"], FONT, CAP)
        put(tx, Y(3), row["number"]["text"], FONT, CAP)
        put(tx + 50, Y(3), row["street"]["text"], FONT, CAP)
        put(tx, Y(6), row["city"]["text"], FONT, CAP)
        put(tx + 76, Y(6), row["state"]["text"], FONT, CAP)
        put(tx + 104, Y(6), row["zip"]["text"], FONT, CAP)
        put(OX, Y(7), row["who_head"]["text"], BOLD)
        for k, it in enumerate(row["who"]):
            option(OX, Y(8 + k), it, CEND - OX - 12)
        if len(label_rows(row["community"]["text"], FONT, SIZE, CEND - OX - 12)) > 2:
            raise bad("community-debt label does not fit two rows")
        option(OX, Y(12), row["community"], CEND - OX - 12, EL)
        put(OX, Y(14), row["offset_head"]["text"], BOLD)
        for k, it in enumerate(row["offset"]):
            option(OX, Y(15 + k), it, CEND - OX - 12)
        # details column
        x = put(PX, Y(0), row["last4"]["text"], BOLD) + 6
        digits(x, Y(0), cl["last4"] if cl else "")
        x = put(PX, Y(2), row["date"]["text"], BOLD) + 6
        rule(x, min(x + 80, pend), Y(2))
        size = next((s for s in (SIZE, 7.5, 7) if c.stringWidth(row["status_head"]["text"], BOLD, s) <= pend - PX), None)
        if size is None:
            raise bad("'As of the date you file' label does not fit its column")
        put(PX, Y(4), row["status_head"]["text"], BOLD, size)
        for k, it in enumerate(row["status"]):
            option(PX, Y(5 + k), it, pend - PX - 12)
        put(PX, Y(8), row["type_head"]["text"], BOLD)
        r = 9
        for it in row["types"][:3]:
            option(PX, Y(r), it, pend - PX - 12, EL)
            r += len(label_rows(it["text"], FONT, SIZE, pend - PX - 12))
        _, other_end = option(PX, Y(r), row["types"][3], pend - PX - 12)
        if r > 16 or other_end + 40 > pend:
            raise bad("type-of-claim options do not fit the entry")
        rule(other_end + 4, pend, Y(r))                                 # write-in after 'Other. Specify'
        # amounts: on the 'Last 4 digits' row, each at its column heading's left edge
        for x0, x1 in zip(money, money[1:] + [RIGHT + 6]):
            rule(x0, x1 - 6, Y(0))
        if cl:
            answer(tx, Y(0), cl["name"], CEND, f"{what}: creditor_name")
            answer(tx, Y(2), cl["street"], CEND, f"{what}: street", 2, 2 * EL)     # a long street runs on to the line under its caption
            answer(tx, Y(5), cl["city"], CEND, f"{what}: city, state and zip")
            answer(x, Y(2), cl["date"], pend, f"{what}: date_incurred")
            if cl["other"]:
                answer(other_end + 6, Y(r), cl["other"], pend, f"{what}: claim_type_other")
            keys = ["total", "priority", "nonpriority"][:len(money)]
            for x0, x1, k in zip(money, money[1:] + [RIGHT + 6], keys):
                if cl[k] is not None:
                    dollars(x0, Y(0), cl[k], x1 - 6, f"{what}: {k} amount")
        rule(LEFT, RIGHT, Y(16) - 4, 0.6)
        return Y(16) - 4

    def notice(top, row, n):
        """One Part 3 block. 'On which entry' owns the name, 'Line' owns the entry number,
        'Name' owns the street, 'Street' owns city/state/ZIP."""
        Y = lambda r: top - r * LEAD
        put(LEFT, Y(0), row["entry_q"]["text"], BOLD)
        rule(tx, RX - 12, Y(1))
        answer(tx, Y(1), n["name"], RX - 12, "ef.notice_parties: name", lead=LEAD)
        x = put(RX, Y(1), row["line"]["text"]) + 4
        rule(x, x + 30, Y(1))
        put(x + 3, Y(1), n["entry"], FONT, ASIZES[0])
        put(x + 36, Y(1), row["of"]["text"])
        put(tx, Y(2), row["name"]["text"], FONT, CAP)
        option(RX, Y(2), row["part1"], RIGHT - RX - 12)
        rule(tx, RX - 12, Y(3))
        answer(tx, Y(3), n["street"], RX - 12, "ef.notice_parties: street", lead=LEAD)
        option(RX, Y(3), row["part2"], RIGHT - RX - 12)
        put(tx, Y(4), row["number"]["text"], FONT, CAP)
        put(tx + 50, Y(4), row["street"]["text"], FONT, CAP)
        x = put(RX, Y(4), row["last4"]["text"]) + 6
        digits(x, Y(4), n["last4"])
        rule(tx, RX - 12, Y(5))
        answer(tx, Y(5), n["city"], RX - 12, "ef.notice_parties: city, state and zip", lead=LEAD)
        put(tx, Y(6), row["city"]["text"], FONT, CAP)
        put(tx + 130, Y(6), row["state"]["text"], FONT, CAP)
        put(tx + 180, Y(6), row["zip"]["text"], FONT, CAP)
        rule(LEFT, RIGHT, Y(6) - 4, 0.25)
        return Y(6) - 4

    # ---------------------------------------------------------------- page 1: caption (same boxed style as 106D)
    box_left, box_right, box_top, box_bottom = LEFT, 5.6*inch, 10.7*inch, 8.15*inch
    c.setStrokeColorRGB(0, 0, 0)
    c.setLineWidth(0.8)
    c.rect(box_left, box_bottom, box_right - box_left, box_top - box_bottom)
    bar_h = 0.28*inch
    c.setFillColorRGB(0, 0, 0)
    c.rect(box_left, box_top - bar_h, box_right - box_left, bar_h, fill=1, stroke=0)
    c.setFillColorRGB(1, 1, 1)
    put(box_left + 6, box_top - bar_h + 6, cap_left[0]["text"], BOLD, 8)
    c.setFillColorRGB(0, 0, 0)
    put(box_left + 6, 10.2*inch, cap_left[1]["text"], FONT, 9)                 # Debtor 1
    put(box_left + 70, 10.2*inch, d1, FONT, 10)
    put(box_left + 70, 10.02*inch, name_labels, FONT, 7)
    put(box_left + 6, 9.7*inch, cap_left[5]["text"], FONT, 9)                  # Debtor 2 (blank)
    put(box_left + 6, 9.52*inch, cap_left[6]["text"], FONT, 7)
    put(box_left + 70, 9.52*inch, "          ".join(it["text"] for it in cap_left[7:10]), FONT, 7)
    put(box_left + 6, 9.2*inch, cap_left[10]["text"])                          # court
    put(box_left + 6, 8.98*inch, f"{answers.get('meta.district', 'Eastern')} District of {answers.get('meta.state', 'Virginia')}")
    put(box_left + 6, 8.55*inch, cap_left[11]["text"])                         # case number
    put(box_left + 80, 8.55*inch, case)
    put(box_left + 6, 8.35*inch, cap_left[12]["text"], FONT, 7)
    option(5.9*inch, 10.3*inch, cap_right[0], 1.1*inch)                        # amended box only on this form

    put(LEFT, 7.85*inch, title[0]["text"], BOLD, 12)
    put(LEFT, 7.6*inch, title[1]["text"], BOLD, 10)
    c.setFont(FONT, 8)
    c.drawRightString(RIGHT, 7.6*inch, title[2]["text"])
    y, _ = para(LEFT, 7.4*inch, title[3]["text"], RIGHT - LEFT, lead=9)

    # ---------------------------------------------------------------- Part 1: line 1, line 2 and entries 2.1, 2.2
    y = part_heading(y - LEAD - 6, blocks["part1"]["items"][0]["text"])
    put(LEFT, y, f"{line1[0]['n']}.", BOLD)
    y, _ = para(tx, y, line1[0]["text"], RIGHT - tx, BOLD)
    for it in line1[1:]:
        y, _ = option(tx, y - LEAD, it, RIGHT - tx - 12)
    y -= LEAD + 3
    lead2 = p1["lead"][0]
    put(LEFT, y, f"{lead2['n']}.", BOLD)
    y, _ = para(tx, y, lead2["text"], RIGHT - tx, lead=9)
    y, _ = para(tx, y - 9, p1["lead"][1]["text"], GEOM[1]["money"][0] - 12 - tx, lead=9)
    y = min(y, headings(y - 9, p1, 1))
    rule(LEFT, RIGHT, y - 3, 0.6)
    y -= 3
    y = entry(y, p_rows[0], p_first[0] if p_first else None, 1, "Part 1")       # 2.1 is always drawn
    for row, cl in zip(p_rows[1:], p_first[1:]):                                # 2.2 only for a second claim
        y = entry(y, row, cl, 1, "Part 1")

    # ---------------------------------------------------------------- Part 1 Continuation Page: 2.3-2.5, only for a 3rd claim and later
    if p_rest:
        y = continuation_heading(new_page(), p1c["lead"][0]["text"])
        y, _ = para(LEFT, y, p1c["lead"][1]["text"], GEOM[1]["money"][0] - 12 - LEFT)
        y = min(y, headings(y - LEAD, p1c, 1))
        rule(LEFT, RIGHT, y - 3, 0.6)
        y -= 3
        for row, cl in zip(p_rows[p1["shown"]:], p_rest):
            y = entry(y, row, cl, 1, "Part 1 Continuation Page")

    # ---------------------------------------------------------------- Part 2: line 3, line 4 and entries 4.1-4.3
    y = part_heading(new_page(), blocks["part2"]["items"][0]["text"])
    put(LEFT, y, f"{line3[0]['n']}.", BOLD)
    y, _ = para(tx, y, line3[0]["text"], RIGHT - tx, BOLD)
    for it in line3[1:]:
        y, _ = option(tx, y - LEAD, it, RIGHT - tx - 12)
    y -= LEAD + 3
    lead4 = p2["lead"][0]
    put(LEFT, y, f"{lead4['n']}.", BOLD)
    y, _ = para(tx, y, lead4["text"], RIGHT - tx, lead=9)
    y = headings(y - 9, p2, 2)
    rule(LEFT, RIGHT, y - 3, 0.6)
    y -= 3
    y = entry(y, n_rows[0], n_first[0] if n_first else None, 2, "Part 2")       # 4.1 is always drawn
    for row, cl in zip(n_rows[1:], n_first[1:]):                                # 4.2, 4.3 only when claimed
        y = entry(y, row, cl, 2, "Part 2")

    # ---------------------------------------------------------------- Part 2 Continuation Page: 4.4-4.6
    if n_rest:
        y = continuation_heading(new_page(), p2c["lead"][0]["text"])
        y, _ = para(LEFT, y, p2c["lead"][1]["text"], GEOM[2]["money"][0] - 12 - LEFT)
        y = min(y, headings(y - LEAD, p2c, 2))
        rule(LEFT, RIGHT, y - 3, 0.6)
        y -= 3
        for row, cl in zip(n_rows[p2["shown"]:], n_rest):
            y = entry(y, row, cl, 2, "Part 2 Continuation Page")

    # ---------------------------------------------------------------- Part 3: only when there is someone to notify
    if notices:
        y = part_heading(new_page(), part3[0]["text"])
        put(LEFT, y, f"{part3[1]['n']}.", BOLD)
        y, _ = para(tx, y, part3[1]["text"], RIGHT - tx)
        y -= LEAD + 8
        for row, n in zip(notice_rows, notices):
            y = notice(y, row, n) - LEAD - 4

    # ---------------------------------------------------------------- Part 4: always drawn, computed from Parts 1 and 2
    y = part_heading(new_page(), part4[0]["text"])
    put(LEFT, y, f"{part4[1]['n']}.", BOLD)
    y, _ = para(tx, y, part4[1]["text"], RIGHT - tx, BOLD)
    y, _ = para(tx, y - LEAD - 2, part4[2]["text"], RIGHT - tx)
    LX, MX = LEFT + 72, 470                      # line labels; the Total claim column
    for blk, vals in zip(totals, part4_values):
        y -= LEAD + 8
        put(MX, y, blk["head"]["text"], BOLD, 7.5)
        y -= LEAD + 2
        side = label_rows(blk["side"]["text"], BOLD, SIZE, LX - LEFT - 8)
        for k, s in enumerate(side):
            put(LEFT, y - k * (LEAD + 6), s, BOLD)
        for k, (it, cents) in enumerate(zip(blk["lines"], vals)):
            if k == len(blk["lines"]) - 1:
                y -= 4
                rule(MX, RIGHT, y + LEAD + 2, 0.8)
            last = k == len(blk["lines"]) - 1
            put(LX, y, f"{it['n']}.", BOLD)
            y_end, _ = para(LX + 18, y, it["text"], MX - 16 - (LX + 18), BOLD if last else FONT)
            rule(MX, RIGHT, y)
            dollars(MX + 2, y, cents, RIGHT, f"line {it['n']}")
            y = y_end - LEAD - 6
    if page[0] != PAGES:
        raise ValueError(f"Form 106E/F did not come out at {PAGES} page(s). Refusing to generate.")
    footer()


def draw_form_107(c, answers):
    """Form 107 - drawn from 107_sequence.json (locked).

    Every piece of official text is read from the sequence file and drawn in the
    file's order. Nothing is typed here except answers, the continuation-page
    header ("Debtor 1 <name> ... Case number (if known) <number>") and the footer.
    The footer's "page {n}" is the sequence file's page_format, as written there.

    Answer keys (no others; any other key is refused)
      meta.case_number              text or blank
      meta.amended_filing           'yes' / 'no' (or true / false); absent means not checked
      debtor.name.first / .last     text (required)
      debtor.name.middle / .suffix  text or blank
      household.marital_status      "Married" or "Not married" (case ignored)
      <controlling answers>         'no' or 'yes', read from the sequence's option notes
                                    ("<key> = yes"): sofa.prior_addresses.answer,
                                    sofa.q3.answer ... sofa.q28.answer (no sofa.q6.answer),
                                    sofa.q6.paid_600_or_more, preparer.paid_non_attorney
      <lists>                       the list each Yes note names ("Draw one slot per
                                    <key>[] entry"): sofa.prior_addresses.items,
                                    sofa.q6.payments, sofa.q13.recipients,
                                    sofa.q14.charities, sofa.qN.items. Required (1 or more
                                    entries, no more than the official slots) when the
                                    answer is yes; must be absent when it is no.
      sofa.q4.cal_ytd / cal_prior_1 / cal_prior_2 .wages_gross / .business_gross   money
      sofa.q4.cal_prior_1.year, sofa.q4.cal_prior_2.year                           text YYYY
      sofa.q5.cal_ytd, sofa.q5.cal_prior_1, sofa.q5.cal_prior_2                    money
      sofa.q5.cal_prior_1.year, sofa.q5.cal_prior_2.year                           text YYYY
      sofa.q5.source_description                                                   text
      sofa.q27.connections          list of official box texts; non-empty when Yes, empty or
                                    absent when No
      preparer.non_attorney_name    text; required on Yes, absent on No (named in the
                                    sequence's preparer note, same key as 106Dec)
      cp.lived_in_cp_state_8y       optional; when present must equal sofa.q3.answer

    List entries. The sequence names no field keys inside a list entry, so none are
    invented: each entry is a JSON array holding one value per Debtor 1 answer space of
    its slot, in the sequence's order (Debtor 2 spaces are drawn blank). A text space
    takes a string; a "free" space takes a string or null; a money space takes a number
    (or {"amount_cents": n}); a box group takes the official text of the box checked
    (check-one groups) or a list of official texts (check-all groups); an "Other"
    write-in takes a string when Other is checked and null otherwise.

    Q4 draws wages + business as one Gross income amount per period; the Sources of
    income boxes are checked when the matching amount is above $0.00. Q5 draws one
    amount per period on source line 1, with the one source description; source lines
    2 and 3 are never drawn. Q6 draws the consumer-debt Yes checked (see the sequence's
    q6_consumer group). "Did you attach additional pages" is drawn No.

    Refused (ValueError, nothing drawn): an answer that is neither 'no' nor 'yes'; a list
    present when its answer is no; a list missing or empty when its answer is yes; a list
    longer than its official slots; any key not listed above; any signature or date value;
    a Yes without its required amounts, years or source description; a No with any of them
    present; Q27 connections that are not official box texts, or present on No, or empty
    on Yes; a value that looks like a Social Security number; text the font cannot print
    or that does not fit its space. Everything is read, checked and laid out on a scratch
    canvas before anything is drawn on the real page.
    """
    import io
    seq = json.loads(Path(__file__).parent.joinpath("107_sequence.json").read_text(encoding="utf-8"))
    blocks = seq["blocks"]
    by_name = {b["name"]: b for b in blocks}
    foot = seq["footer"]
    groups = seq.get("groups", {})

    def bad(msg):
        return ValueError(f"107_sequence.json {msg}; this function was not written for it.")

    # ---------------------------------------------------------------- sequence shape
    names = [b["name"] for b in blocks]
    if names[:2] != ["caption", "title"] or names[-2:] != ["signatures", "part12_after_signatures"] \
            or names[-3] != "part12_sign":
        raise bad(f"has blocks {names}")
    cap = by_name["caption"]["columns"]
    sig = by_name["signatures"]["columns"]
    if list(cap) != ["left", "right"] or list(sig) != ["left", "right"]:
        raise bad("does not have the caption / signatures columns")
    cap_left, cap_right = cap["left"], cap["right"]
    title = by_name["title"]["items"]
    sig_left, sig_right = sig["left"], sig["right"]
    if (len(cap_left), len(cap_right), len(title), len(sig_left), len(sig_right)) != (13, 1, 4, 2, 2) \
            or cap_right[0].get("option", {}).get("id") != "amended" \
            or [it["text"] for it in cap_left[2:5]] != ["First Name", "Middle Name", "Last Name"] \
            or [it["text"] for it in cap_left[7:10]] != ["First Name", "Middle Name", "Last Name"] \
            or [it.get("answer", {}).get("kind") for it in (cap_left[1], cap_left[5], cap_left[10], cap_left[11])] != ["text", "free", "text", "free"] \
            or any("answer" in it or "option" in it for it in sig_left + sig_right) \
            or [it["text"] for it in sig_left + sig_right] != ["Signature of Debtor 1", "Date", "Signature of Debtor 2", "Date"] \
            or seq.get("formulas"):
        raise bad("does not have the caption / title / signatures layout")
    body = [b for b in blocks if b["name"] not in ("caption", "title", "signatures")]
    for b in body:
        if "items" not in b:
            raise bad(f"block {b['name']!r} has columns")
        for it in b["items"]:
            if "\u2500" in it["text"] or "\u2013" in it["text"]:
                raise bad(f"item {it['text'][:40]!r} has a dash this redraw does not print")
            try:
                it["text"].encode("cp1252")
            except UnicodeEncodeError:
                raise bad(f"item {it['text'][:40]!r} has a character the font cannot print")
            if "option" in it and it["option"]["group"] not in groups:
                raise bad(f"option {it['option']['id']!r} has no group")

    # Controlling Yes/No answers, read from each option's note ("<key> = yes").
    CTRL = {}                                  # key -> {"no": option id, "yes": option id, "block": name, "group": g}
    for b in body:
        for it in b["items"]:
            if "option" not in it or it.get("optional"):
                continue
            m = re.match(r"([a-z][a-z0-9_]*(?:\.[a-z0-9_]+)+) = (yes|no)\b", it.get("why", ""))
            if m:
                d = CTRL.setdefault(m.group(1), {"block": b["name"], "group": it["option"]["group"]})
                if d["group"] != it["option"]["group"] or m.group(2) in d:
                    raise bad(f"has two option sets for {m.group(1)}")
                d[m.group(2)] = it
    for key, d in CTRL.items():
        if "no" not in d or "yes" not in d or groups[d["group"]]["rule"] != "exactly_one":
            raise bad(f"does not give {key} a No and a Yes box in an exactly-one group")
        m = re.search(r"Draw one slot per ([a-z][a-z0-9_.]*)\[\] entry", d["yes"].get("why", ""))
        d["list"] = m.group(1) if m else None
    expected = {"sofa.prior_addresses.answer", "sofa.q6.paid_600_or_more", "preparer.paid_non_attorney"} \
        | {f"sofa.q{n}.answer" for n in range(3, 29) if n != 6}
    if set(CTRL) != expected:
        raise bad(f"has controlling answers {sorted(CTRL)}")

    # Slots: optional items of a list block, split at each "entry slot k of N" note.
    def slots_of(b):
        out = []
        for it in b["items"]:
            if not it.get("optional"):
                if out:
                    raise bad(f"block {b['name']!r} has official text after its entry slots")
                continue
            m = re.match(r"(entry slot|period row) (\d+) of (\d+)", it.get("why", ""))
            if m:
                if int(m.group(2)) != len(out) + 1:
                    raise bad(f"block {b['name']!r} slots are out of order")
                out.append([])
            elif not out:
                raise bad(f"block {b['name']!r} has an optional item before its first slot")
            out[-1].append(it)
        return out

    def fields_of(slot, bname):
        """Debtor 1 answer spaces of one slot, in order. Debtor 2 spaces are not fields."""
        out, seen, d2 = [], set(), False
        for it in slot:
            if it["text"] in ("Debtor 2:", "Debtor 2"):
                d2 = True
            if d2:
                continue
            if "option" in it:
                g = it["option"]["group"]
                if g not in seen:
                    seen.add(g)
                    opts = [o for o in slot if o.get("option", {}).get("group") == g]
                    out.append({"kind": "choice", "group": g, "rule": groups[g]["rule"], "items": opts})
                if "answer" in it:
                    out.append({"kind": "other", "item": it, "option": it["option"]["id"]})
            elif "answer" in it:
                out.append({"kind": it["answer"]["kind"], "item": it})
        for f in out:
            if f["kind"] not in ("text", "free", "money", "choice", "other"):
                raise bad(f"block {bname!r} has an answer kind {f['kind']!r}")
        return out

    LISTS = {}                                 # list key -> {"ctrl": key, "slots": [...], "fields": [...]}
    for key, d in CTRL.items():
        if not d["list"]:
            continue
        sl = slots_of(by_name[d["block"]])
        if not sl:
            raise bad(f"block {d['block']!r} has no entry slots for {d['list']}")
        f0 = fields_of(sl[0], d["block"])
        for s in sl[1:]:
            if [(f["kind"], f.get("rule")) for f in fields_of(s, d["block"])] != [(f["kind"], f.get("rule")) for f in f0]:
                raise bad(f"block {d['block']!r} slots do not have the same answer spaces")
        LISTS[d["list"]] = {"ctrl": key, "block": d["block"], "slots": sl}
    for bn in ("part2_q4", "part2_q5"):
        if len(slots_of(by_name[bn])) != 3:
            raise bad(f"block {bn!r} does not have three period rows")
    q27 = by_name["part11_q27"]["items"]
    conn_opts = [it for it in q27 if it.get("option", {}).get("group") == "q27_connections"]
    if len(conn_opts) != 5:
        raise bad("does not have the five Q27 connection boxes")
    att = by_name["part12_after_signatures"]["items"]
    if [it.get("option", {}).get("id") for it in att] != [None, "attached_no", "attached_yes", None, "preparer_no", "preparer_yes", None] \
            or att[5].get("answer", {}).get("if_checked") != "preparer_yes" or att[6]["text"].split()[0] != ".":
        raise bad("does not have the Part 12 additional-pages / preparer layout")
    q6 = by_name["part3_q6"]["items"]
    if [it.get("option", {}).get("id") for it in q6 if "option" in it and not it.get("optional")] != \
            ["q6_not_consumer", "q6_8575_no", "q6_8575_yes", "q6_consumer", "q6_600_no", "q6_600_yes"]:
        raise bad("does not have the Q6 consumer-debt layout")

    Q4_AMT = [f"sofa.q4.{p}.{k}" for p in ("cal_ytd", "cal_prior_1", "cal_prior_2") for k in ("wages_gross", "business_gross")]
    Q4_YR = ["sofa.q4.cal_prior_1.year", "sofa.q4.cal_prior_2.year"]
    Q5_AMT = ["sofa.q5.cal_ytd", "sofa.q5.cal_prior_1", "sofa.q5.cal_prior_2"]
    Q5_YR = ["sofa.q5.cal_prior_1.year", "sofa.q5.cal_prior_2.year"]
    Q5_SRC = "sofa.q5.source_description"
    for k in Q4_AMT + Q4_YR:
        if k not in CTRL["sofa.q4.answer"]["yes"]["why"]:
            raise bad(f"Q4 Yes note does not name {k}")
    for k in Q5_AMT + Q5_YR + [Q5_SRC]:
        if k not in CTRL["sofa.q5.answer"]["yes"]["why"]:
            raise bad(f"Q5 Yes note does not name {k}")

    # ---------------------------------------------------------------- answers
    # Everything is read and checked before anything is drawn.
    KNOWN = {"meta.case_number", "meta.amended_filing",
             "debtor.name.first", "debtor.name.middle", "debtor.name.last", "debtor.name.suffix",
             "household.marital_status", "sofa.q27.connections", "preparer.non_attorney_name",
             "cp.lived_in_cp_state_8y", Q5_SRC} | set(CTRL) | set(LISTS) | set(Q4_AMT + Q4_YR + Q5_AMT + Q5_YR)
    for key in sorted(answers):
        if key in KNOWN:
            continue
        low = key.lower()
        if "sign" in low or "date" in low:
            raise ValueError(f"{key} is a signature or date value. Signature and date lines on Form 107 "
                             "are left blank for the debtor to sign by hand. Refusing to generate.")
        raise ValueError(f"{key} is not a key this form uses. Refusing to generate.")

    SSN = re.compile(r"\b\d{3}-\d{2}-\d{4}\b|\b\d{9}\b")

    def words(v, what, required=True):
        if v is None or (isinstance(v, str) and not v.strip()):
            if required:
                raise ValueError(f"Missing required answer: {what}")
            return ""
        if not isinstance(v, str):
            raise ValueError(f"{what} must be text, got {type(v).__name__}. Refusing to generate.")
        v = " ".join(v.split())
        try:
            v.encode("cp1252")
        except UnicodeEncodeError:
            raise ValueError(f"{what} has a character this renderer's font cannot print. Refusing to generate.")
        if "\u2500" in v:
            raise ValueError(f"{what} has a box-drawing dash (U+2500); use a plain hyphen. Refusing to generate.")
        if SSN.search(v):
            raise ValueError(f"{what} looks like it contains a Social Security number. Refusing to generate.")
        return v

    def cents(v, what):
        if isinstance(v, bool) or v is None:
            raise ValueError(f"Missing required amount: {what}")
        if isinstance(v, (int, float)):
            return int(round(v * 100))
        if isinstance(v, dict) and isinstance(v.get("amount_cents"), int) and not isinstance(v.get("amount_cents"), bool) \
                and set(v) <= {"amount_cents", "status"}:
            return v["amount_cents"]
        raise ValueError(f"{what} must be a dollar amount, got {v!r}. Refusing to generate.")

    def dollars(n):
        return ("-" if n < 0 else "") + f"${abs(n) // 100:,}.{abs(n) % 100:02d}"

    def year(v, what):
        v = words(v, what)
        if not re.fullmatch(r"\d{4}", v):
            raise ValueError(f"{what} must be a year written YYYY, got {v!r}. Refusing to generate.")
        return v

    def yes_no(key):
        if key not in answers:
            raise ValueError(f"Missing required answer: {key}")
        v = answers[key]
        if v not in ("no", "yes"):
            raise ValueError(f"{key} must be exactly one of 'no' or 'yes', got {v!r}. Refusing to generate.")
        return v

    raw = answers.get("meta.amended_filing", "no")
    if raw in (True, "yes"):
        amended = True
    elif raw in (False, "no"):
        amended = False
    else:
        raise ValueError(f"meta.amended_filing must be 'yes' or 'no', got {raw!r}")
    case = words(answers.get("meta.case_number"), "meta.case_number", required=False)
    first = words(answers.get("debtor.name.first"), "debtor.name.first")
    middle = words(answers.get("debtor.name.middle"), "debtor.name.middle", required=False)
    last = words(answers.get("debtor.name.last"), "debtor.name.last")
    suffix = words(answers.get("debtor.name.suffix"), "debtor.name.suffix", required=False)
    d1 = "  ".join(p for p in (first, middle, last) if p)
    if suffix:
        d1 = f"{d1} {suffix}"

    checked = set()
    if amended:
        checked.add("amended")
    ms = words(answers.get("household.marital_status"), "household.marital_status").lower()
    if ms not in ("married", "not married"):
        raise ValueError(f"household.marital_status must be 'Married' or 'Not married', got "
                         f"{answers.get('household.marital_status')!r}. Refusing to generate.")
    checked.add("q1_married" if ms == "married" else "q1_not_married")

    ctrl = {k: yes_no(k) for k in sorted(CTRL)}
    for k, v in ctrl.items():
        checked.add(CTRL[k][v]["option"]["id"])
    checked.add("q6_consumer")                 # see the sequence's q6_consumer group
    checked.add("attached_no")                 # see the sequence's attached_pages group
    if "cp.lived_in_cp_state_8y" in answers:
        if yes_no("cp.lived_in_cp_state_8y") != ctrl["sofa.q3.answer"]:
            raise ValueError("cp.lived_in_cp_state_8y and sofa.q3.answer disagree. Refusing to generate.")

    fills = {}                                 # id(item) -> answer text drawn after it

    # Q4 / Q5 period rows
    def present(keys):
        return [k for k in keys if k in answers]

    period_show = {"part2_q4": False, "part2_q5": False}
    if ctrl["sofa.q4.answer"] == "no":
        if present(Q4_AMT + Q4_YR):
            raise ValueError(f"sofa.q4.answer is 'no' but {', '.join(present(Q4_AMT + Q4_YR))} given. "
                             "A No draws no income rows. Refusing to generate.")
    else:
        period_show["part2_q4"] = True
        amt = {k: cents(answers.get(k), k) for k in Q4_AMT}
        yrs = [year(answers.get(k), k) for k in Q4_YR]
        for p, (pname, slot) in enumerate(zip(("cal_ytd", "cal_prior_1", "cal_prior_2"), slots_of(by_name["part2_q4"]))):
            w, bz = amt[f"sofa.q4.{pname}.wages_gross"], amt[f"sofa.q4.{pname}.business_gross"]
            d1side = slot[:[it["text"] for it in slot].index("Debtor 2")]
            gross = [it for it in d1side if it.get("answer", {}).get("kind") == "money"]
            opts = [it for it in d1side if "option" in it]
            yr = [it for it in d1side if it.get("answer", {}).get("kind") == "text"]
            if len(gross) != 1 or len(opts) != 2 or len(yr) != (1 if p else 0):
                raise bad(f"Q4 period row {p + 1} does not have the layout this function was written for")
            fills[id(gross[0])] = dollars(w + bz)
            if yr:
                fills[id(yr[0])] = yrs[p - 1]
            if w > 0:
                checked.add(opts[0]["option"]["id"])
            if bz > 0:
                checked.add(opts[1]["option"]["id"])
    q5_skip = set()
    for slot in slots_of(by_name["part2_q5"]):
        for it in slot:
            if re.match(r"source line [23]: never drawn", it.get("why", "")):
                q5_skip.add(id(it))
    if ctrl["sofa.q5.answer"] == "no":
        if present(Q5_AMT + Q5_YR + [Q5_SRC]):
            raise ValueError(f"sofa.q5.answer is 'no' but {', '.join(present(Q5_AMT + Q5_YR + [Q5_SRC]))} given. "
                             "A No draws no income rows. Refusing to generate.")
    else:
        period_show["part2_q5"] = True
        amt = [dollars(cents(answers.get(k), k)) for k in Q5_AMT]
        yrs = [year(answers.get(k), k) for k in Q5_YR]
        src = words(answers.get(Q5_SRC), Q5_SRC)
        for p, slot in enumerate(slots_of(by_name["part2_q5"])):
            d1side = [it for it in slot[:[it["text"] for it in slot].index("Debtor 2")] if id(it) not in q5_skip]
            txt = [it for it in d1side if it.get("answer", {}).get("kind") == "text"]
            mon = [it for it in d1side if it.get("answer", {}).get("kind") == "money"]
            if len(mon) != 1 or len(txt) != (2 if p else 1):
                raise bad(f"Q5 period row {p + 1} does not have the layout this function was written for")
            if p:
                fills[id(txt[0])] = yrs[p - 1]
            fills[id(txt[-1])] = src
            fills[id(mon[0])] = amt[p]

    # Lists
    shown_slots = {}                           # block name -> number of slots drawn
    for lkey, L in LISTS.items():
        v = ctrl[L["ctrl"]]
        listed = answers.get(lkey)
        if listed is not None and not isinstance(listed, list):
            raise ValueError(f"{lkey} must be a list, got {type(listed).__name__}. Refusing to generate.")
        if v == "no":
            if lkey in answers:
                raise ValueError(f"{lkey} is given but {L['ctrl']} is 'no'. A No answer draws no entries. Refusing to generate.")
            shown_slots[L["block"]] = 0
            continue
        if not listed:
            raise ValueError(f"{L['ctrl']} is 'yes' but {lkey} is missing or empty. A Yes answer needs at least one entry. Refusing to generate.")
        if len(listed) > len(L["slots"]):
            raise ValueError(f"{lkey} has {len(listed)} entries; the official form has {len(L['slots'])} slot(s). The rest "
                             "would need an attached page, which this redraw does not draw (and the additional-pages "
                             "answer is drawn No). Refusing to generate.")
        shown_slots[L["block"]] = len(listed)
        for n, (entry, slot) in enumerate(zip(listed, L["slots"]), 1):
            what = f"{lkey} entry {n}"
            fields = fields_of(slot, L["block"])
            if not isinstance(entry, list) or len(entry) != len(fields):
                raise ValueError(f"{what} must be a list of {len(fields)} values, one per answer space in the slot "
                                 f"({', '.join(f['item']['text'] if 'item' in f else f['group'] for f in fields)}). Refusing to generate.")
            for f, val in zip(fields, entry):
                if f["kind"] == "choice":
                    texts = [o["text"] for o in f["items"]]
                    pick = [val] if f["rule"] == "exactly_one" else val
                    if not isinstance(pick, list) or any(not isinstance(p, str) or p not in texts for p in pick) \
                            or len(set(pick)) != len(pick) or (f["rule"] == "exactly_one" and len(pick) != 1):
                        raise ValueError(f"{what}: {f['group']} must be {'one of' if f['rule'] == 'exactly_one' else 'a list of'} "
                                         f"{texts}, got {val!r}. Refusing to generate.")
                    for o in f["items"]:
                        if o["text"] in pick:
                            checked.add(o["option"]["id"])
                    continue
                it = f["item"]
                label = f"{what}: {it['text']}"
                if f["kind"] == "other":
                    if f["option"] in checked:
                        fills[id(it)] = words(val, label)
                    elif val not in (None, ""):
                        raise ValueError(f"{label} is written in but Other is not checked. Refusing to generate.")
                elif f["kind"] == "money":
                    fills[id(it)] = dollars(cents(val, label))
                else:
                    s = words(val, label, required=f["kind"] == "text")
                    if it["text"].startswith("Last 4 digits") and not re.fullmatch(r"\d{4}", s):
                        raise ValueError(f"{label} must be exactly the last 4 digits. Refusing to generate.")
                    if it["text"] == "EIN:" and re.search(r"\d", s) and not re.fullmatch(r"\d{2}-\d{7}", s):
                        raise ValueError(f"{label} must be an EIN written 12-3456789 (never an SSN or ITIN). Refusing to generate.")
                    if s:
                        fills[id(it)] = s

    # Q27 connection boxes
    conn = answers.get("sofa.q27.connections")
    if conn is not None and not isinstance(conn, list):
        raise ValueError("sofa.q27.connections must be a list. Refusing to generate.")
    conn = conn or []
    texts = [o["text"] for o in conn_opts]
    if any(not isinstance(t, str) or t not in texts for t in conn) or len(set(conn)) != len(conn):
        raise ValueError(f"sofa.q27.connections values must each be one of the official box texts {texts}. Refusing to generate.")
    if ctrl["sofa.q27.answer"] == "no" and conn:
        raise ValueError("sofa.q27.connections is not empty but sofa.q27.answer is 'no'. Refusing to generate.")
    if ctrl["sofa.q27.answer"] == "yes" and not conn:
        raise ValueError("sofa.q27.answer is 'yes' but sofa.q27.connections is empty. The Yes says "
                         "\"Check all that apply above\". Refusing to generate.")
    for o in conn_opts:
        if o["text"] in conn:
            checked.add(o["option"]["id"])

    # Preparer
    if ctrl["preparer.paid_non_attorney"] == "no":
        if "preparer.non_attorney_name" in answers:
            raise ValueError("preparer.non_attorney_name is given but preparer.paid_non_attorney is 'no'. Refusing to generate.")
    else:
        fills[id(att[5])] = words(answers.get("preparer.non_attorney_name"), "preparer.non_attorney_name")

    # ---------------------------------------------------------------- what is drawn, and where
    FONT, BOLD, SIZE, LEAD, CAP = "Times-Roman", "Times-Bold", 8, 10, 7
    ASIZES = (9, 8.5, 8, 7.5, 7)
    LEFT, RIGHT, FLOOR = 0.5*inch, 7.9*inch, 0.75*inch
    tx = LEFT + 0.3*inch
    ANS_X = 4.4*inch                           # answer column inside entry slots
    PART = re.compile(r"^Part \d+:")

    plan = []                                  # (block name, item, x, style)
    for b in body:
        bn, items = b["name"], b["items"]
        slot_no, d_shift = 0, 0
        sub = 0                                # Q6 nesting under its two top boxes
        for it in items:
            optional = it.get("optional")
            why = it.get("why", "")
            m = re.match(r"(entry slot|period row) (\d+) of (\d+)", why)
            if m:
                slot_no = int(m.group(2))
            if optional:
                if bn in period_show:
                    if not period_show[bn] or id(it) in q5_skip:
                        continue
                elif slot_no > shown_slots.get(bn, 0):
                    continue
            if bn == "part3_q6" and it.get("option", {}).get("id") in ("q6_not_consumer", "q6_consumer"):
                sub = 0
            base = tx + sub
            if PART.match(it["text"]):
                style, x = "part", LEFT
            elif "n" in it:
                style, x = "num", LEFT
            elif bn == "part12_after_signatures" and "option" not in it and "answer" not in it and it["text"][0] != ".":
                style, x = "question", LEFT
            elif optional:
                x = base + 18
                if "option" in it:
                    x += 10
                style = "lead" if m else ("sub" if it["text"] in ("Debtor 1", "Debtor 2", "Debtor 1:", "Debtor 2:") else "field")
            else:
                style, x = "text", base
            plan.append((bn, it, x, style))
            if bn == "part3_q6" and it.get("option", {}).get("id") in ("q6_not_consumer", "q6_consumer"):
                sub = 12

    # ---------------------------------------------------------------- layout (dry run first, then the real page)
    def layout(cv):
        state = {"page": 1}

        def put(x, y, s, font=FONT, size=SIZE):
            if y < FLOOR:
                raise ValueError("Form 107 layout ran into the footer. Refusing to generate.")
            cv.setFont(font, size)
            cv.drawString(x, y, s)
            return x + cv.stringWidth(s, font, size)

        def wrap(s, width, font=FONT, size=SIZE):
            return wrap_to_width(cv, s, font, size, width)

        def para(x, y, s, width, font=FONT, size=SIZE):
            end = x
            for i, row in enumerate(wrap(s, width, font, size)):
                if i:
                    y -= LEAD
                end = put(x, y, row, font, size)
            return y, end

        def rule(x0, x1, y, weight=0.4):
            cv.setStrokeColorRGB(0, 0, 0)
            cv.setLineWidth(weight)
            cv.line(x0, y - 1.5, x1, y - 1.5)

        def fit(s, width, what):
            for size in ASIZES:
                if cv.stringWidth(s, FONT, size) <= width:
                    return [s], size
            rows = wrap_to_width(cv, s, FONT, ASIZES[-1], width)
            if len(rows) <= 3 and all(cv.stringWidth(r, FONT, ASIZES[-1]) <= width for r in rows):
                return rows, ASIZES[-1]
            raise ValueError(f"{what} is too long for its space on the form. Refusing to generate.")

        def footer():
            cv.setFont(FONT, 8)
            cv.drawString(LEFT, 0.45*inch, foot["form_label"])
            cv.drawString(2.4*inch, 0.45*inch, foot["title"])
            cv.drawRightString(RIGHT, 0.45*inch, foot["page_format"].format(n=state["page"]))

        name_labels = "          ".join(it["text"] for it in cap_left[2:5])

        def new_page():
            footer()
            cv.showPage()
            state["page"] += 1
            y = 10.6*inch
            put(LEFT, y, "Debtor 1")
            put(LEFT + 70, y, d1, FONT, 9)
            x = put(4.9*inch, y, "Case number (if known)")
            if case:
                put(x + 6, y, case, FONT, 9)
            put(LEFT + 70, y - 10, name_labels, FONT, 7)
            rule(LEFT, RIGHT, y - 14)
            return 10.1*inch

        def room(y, rows):
            return new_page() if y - rows * LEAD < FLOOR + 4 else y

        # caption (same boxed style as 106Dec)
        if cv.stringWidth(d1, FONT, 10) > 5.6*inch - (LEFT + 70) - 6:
            raise ValueError("Debtor 1 name is too long for its space on the form. Refusing to generate.")
        if cv.stringWidth(case, FONT, SIZE) > 5.6*inch - (LEFT + 80) - 6:
            raise ValueError("meta.case_number is too long for its space on the form. Refusing to generate.")
        box_left, box_right, box_top, box_bottom = LEFT, 5.6*inch, 10.7*inch, 8.15*inch
        cv.setStrokeColorRGB(0, 0, 0)
        cv.setLineWidth(0.8)
        cv.rect(box_left, box_bottom, box_right - box_left, box_top - box_bottom)
        bar_h = 0.28*inch
        cv.setFillColorRGB(0, 0, 0)
        cv.rect(box_left, box_top - bar_h, box_right - box_left, bar_h, fill=1, stroke=0)
        cv.setFillColorRGB(1, 1, 1)
        put(box_left + 6, box_top - bar_h + 6, cap_left[0]["text"], BOLD, 8)
        cv.setFillColorRGB(0, 0, 0)
        put(box_left + 6, 10.2*inch, cap_left[1]["text"], FONT, 9)              # Debtor 1
        put(box_left + 70, 10.2*inch, d1, FONT, 10)
        put(box_left + 70, 10.02*inch, name_labels, FONT, 7)
        put(box_left + 6, 9.7*inch, cap_left[5]["text"], FONT, 9)               # Debtor 2 (blank)
        put(box_left + 6, 9.52*inch, cap_left[6]["text"], FONT, 7)
        put(box_left + 70, 9.52*inch, "          ".join(it["text"] for it in cap_left[7:10]), FONT, 7)
        put(box_left + 6, 9.2*inch, cap_left[10]["text"])                       # court
        put(box_left + 6, 8.98*inch, "Eastern District of Virginia")
        put(box_left + 6, 8.55*inch, cap_left[11]["text"])                      # case number
        if case:
            put(box_left + 80, 8.55*inch, case)
        put(box_left + 6, 8.35*inch, cap_left[12]["text"], FONT, 7)
        draw_checkbox(cv, 5.9*inch, 10.3*inch, "amended" in checked)
        para(5.9*inch + 12, 10.3*inch, cap_right[0]["text"], 1.1*inch)

        # title
        put(LEFT, 7.75*inch, title[0]["text"], BOLD, 12)
        put(LEFT, 7.45*inch, title[1]["text"], BOLD, 10)
        cv.setFont(FONT, 8)
        cv.drawRightString(RIGHT, 7.45*inch, title[2]["text"])
        y, _ = para(LEFT, 7.2*inch, title[3]["text"], RIGHT - LEFT)

        # body, strictly in the sequence's order
        last = {}                                    # id -> (y, answer x, answer end) of the item a parent caption belongs to
        prev_block = None
        for k, (bn, it, x, style) in enumerate(plan):
            nxt = plan[k + 1][1] if k + 1 < len(plan) else None
            if bn == "part12_after_signatures" and prev_block != bn:
                # signatures block sits between Part 12's declaration and these questions
                y -= 0.5*inch
                y = room(y, 5)
                SX = {"left": LEFT, "right": 4.4*inch}
                for side, its in (("left", sig_left), ("right", sig_right)):
                    sx = SX[side]
                    rule(sx, sx + 3.1*inch, y + 2)                        # signature underline, empty
                    put(sx, y - 10, its[0]["text"])                         # Signature of Debtor N
                    dx = put(sx, y - 30, its[1]["text"]) + 4                # Date
                    rule(dx, dx + 1.1*inch, y - 30)                         # date underline, empty
                y -= 30
            prev_block = bn
            txt = it["text"]
            fill = fills.get(id(it))
            par = it.get("parent")

            if par:                                                         # parts of a blank drawn with it
                py, ax, aend = last[par]
                if txt == ")":
                    put(aend + 1, py, txt)
                elif txt in ("YYYY", "MM / DD / YYYY"):
                    y = room(y, 1)
                    y -= 9
                    put(ax, y, txt, FONT, CAP)
                else:
                    rows = wrap(txt, ANS_X - x - 8, FONT, CAP)
                    y = room(y, len(rows))
                    y -= 9
                    y, _ = para(x, y, txt, ANS_X - x - 8, FONT, CAP)
                continue

            if style == "part":
                y -= LEAD + 12
                y = room(y, 6)
                rule(LEFT, RIGHT, y + 13, 0.8)
                y, _ = para(LEFT, y, txt, RIGHT - LEFT, BOLD, 10)
                continue
            if style == "num":
                rows = wrap(txt, RIGHT - tx, BOLD, SIZE)
                y -= LEAD + 7
                y = room(y, len(rows) + 2)
                put(LEFT, y, f"{it['n']}.", BOLD)
                y, _ = para(tx, y, txt, RIGHT - tx, BOLD)
                continue
            if style == "question":
                rows = wrap(txt, RIGHT - LEFT, BOLD, SIZE)
                y -= LEAD + 8
                y = room(y, len(rows) + 2)
                y, _ = para(LEFT, y, txt, RIGHT - LEFT, BOLD)
                continue

            font = BOLD if style in ("lead", "sub") else FONT
            gap = 6 if style == "lead" else (3 if style == "sub" else 2)
            if "option" in it:
                tw = RIGHT - x - 12
                if "answer" in it:                                          # Other ___ / Yes. Name of person ___
                    tw = min(tw, cv.stringWidth(txt, font, SIZE) + 1)
                rows = wrap(txt, tw, font, SIZE)
                y -= LEAD + gap
                y = room(y, len(rows))
                draw_checkbox(cv, x, y, it["option"]["id"] in checked)
                y, end = para(x + 12, y, txt, tw, font)
                if "answer" in it:
                    ax = end + 4
                    aend = ax + (2.4*inch if nxt is not None and nxt["text"].startswith(".") else 2.2*inch)
                    aend = min(aend, RIGHT)
                    rule(ax, aend, y)
                    if fill:
                        r, size = fit(fill, aend - ax - 4, txt)
                        if len(r) > 1:
                            raise ValueError(f"{txt} answer is too long for its space on the form. Refusing to generate.")
                        put(ax + 2, y, r[0], FONT, size)
                    if nxt is not None and nxt["text"].startswith(". "):    # ". Attach the ..." continues the row
                        y, _ = para(aend + 1, y, nxt["text"], RIGHT - aend - 1)
                        plan[k + 1] = (plan[k + 1][0], plan[k + 1][1], None, "done")
                continue
            if style == "done":
                continue

            ans = "answer" in it
            if ans and nxt is not None and nxt.get("parent") == it.get("id") and nxt["text"] == ")":
                # year blank: label, YYYY answer, ")" on one row
                y -= LEAD + gap
                y = room(y, 2)
                end = put(x, y, txt, font)
                ax, aend = end + 4, end + 4 + 34
                rule(ax, aend, y)
                if fill:
                    put(ax + 2, y, fill, FONT, 9)
                last[it["id"]] = (y, ax + 2, aend)
                continue
            if ans and x < ANS_X - 40:
                lw = ANS_X - x - 8
                rows = wrap(txt, lw, font, SIZE)
                arows, asize = fit(fill, RIGHT - ANS_X - 2, txt) if fill else ([], SIZE)
                y -= LEAD + gap
                y = room(y, max(len(rows), len(arows), 1))
                top = y
                y, _ = para(x, y, txt, lw, font)
                ay = top
                for i, r in enumerate(arows):
                    put(ANS_X, ay - i * LEAD, r, FONT, asize)
                rule(ANS_X, RIGHT, top)
                y = min(y, top - (len(arows) - 1) * LEAD) if arows else y
                if "id" in it:
                    last[it["id"]] = (top, ANS_X, RIGHT)
                continue
            if ans and fill:
                raise ValueError(f"{txt}: no room for its answer. Refusing to generate.")
            rows = wrap(txt, RIGHT - x, font, SIZE)
            y -= LEAD + gap
            y = room(y, len(rows))
            y, _ = para(x, y, txt, RIGHT - x, font)
        footer()
        return state["page"]

    from reportlab.pdfgen import canvas as _canvas
    layout(_canvas.Canvas(io.BytesIO(), pagesize=letter))   # dry run: every fit and layout check, nothing drawn
    layout(c)

def draw_form_101(c, answers):
    """Form 101 - drawn from 101_sequence.json (locked).

    Every piece of official text is read from the sequence file and drawn in the
    file's order. Nothing is typed here except answers, the continuation-page
    header (pages 2 and later) and the footer. The footer's "page {n}" is the
    sequence file's page_format, as written there.

    Answer keys (no others; any other key is refused). Keys are flat, dotted.
      meta.case_number                 text or blank
      meta.amended_filing              'yes' / 'no' (or true / false); absent = not checked
      meta.chapter                     exactly one of '7', '11', '12', '13' (text)
      debtor.name.first / .last        text (required)
      debtor.name.middle / .suffix     text or blank
      debtor.other_names.answer        'no' / 'yes'
      debtor.other_names.items         yes only: 1-2 of {first, middle, last}
      debtor.business_names.answer     'no' / 'yes'
      debtor.business_names.items      yes only: 1-2 of {name}
      debtor.ssn_or_itin_kind          'ssn' / 'itin'
      debtor.ssn_or_itin_last4         exactly 4 digits (text). Never a full number.
      debtor.eins.answer               'no' / 'yes'
      debtor.eins.items                yes only: 1-2 of {ein}, written NN-NNNNNNN
      debtor.home_address              {street, city, state, zip, optional county}. Street required.
      debtor.mailing_address_different 'no' / 'yes'
      debtor.mailing_address           yes only: {street, city, state, zip, optional po_box}.
                                       Street required unless po_box is present. One of the two is required.
      venue.basis                      venue_d1_180_days
      fee.method                       fee_full / fee_installments / fee_waiver
      prior_cases.answer               'no' / 'yes'
      prior_cases.items                yes only: 1-3 entries
      related_cases.answer             'no' / 'yes'
      related_cases.items              yes only: 1-2 entries
      residence.rents                  'no' / 'yes'
      residence.eviction_judgment      rents yes only: 'no' / 'yes'
      sole_prop.answer                 'no' / 'yes'
      sole_prop.items                  yes only: exactly 1 entry
      hazard.answer                    'no' / 'yes'
      hazard.what_hazard / .why_urgent yes only: text (at least one of the two)
      hazard.location                  yes only: {street, city, state, zip}
      counseling.status                one of the counseling_d1_* box ids
      judgments.debt_character         debts_16a_yes / debts_16b_yes
      judgments.funds_available        Chapter 7 only: funds_no / funds_yes
      judgments.creditors_bucket / .assets_bucket / .liabilities_bucket
                                       the id of the one box checked on line 18 / 19 / 20
      preparer.paid_non_attorney       'no' (see refusals for 'yes')
      representation.status            'pro_se' / 'attorney'
      attorney only: attorney.printed_name, .firm_name, .address {street, city, state, zip},
                     .phone, .email, .bar_number, .bar_state
      pro se only:   debtor.contact_phone (required), debtor.cell_phone, debtor.email,
                     pro_se.aware_serious / pro_se.aware_fraud ('no' / 'yes')

    The closed spec gives no sub-field names for prior_cases / related_cases /
    sole_prop entries; the sequence file says they are described by the form's
    own captions. So each entry is an object keyed by those captions, read from
    the sequence file ("District", "When", "Case number"; "Debtor", "Relationship
    to you", "District", "When", "Case number, if known"; "Name of business, if
    any", "Number Street", "City", "State", "ZIP Code", and "Check the
    appropriate box to describe your business:" whose value is the box id).

    Debtor 2 is blank. The court line uses the shared caption source 106H and
    106Dec use (Eastern District of Virginia). Signature and date lines are
    official text with no answer key: their underlines are drawn empty.

    Refused (ValueError, nothing drawn; everything is read, checked and laid out
    in a dry run before anything is drawn):
      meta.chapter not exactly one of 7/11/12/13; Chapter 11 (line 13 has no key);
      representation.status neither pro_se nor attorney; last 4 not exactly 4 digits;
      a conditional entry list (or eviction / mailing / hazard value) present when its
      controlling answer is no; any key not listed above; any signature or date value;
      a full SSN (9 digits or xxx-xx-xxxx) in any value; venue_d1_other, debts_16b_no and
      preparer 'yes' (the closed spec has no key for the text they need); fee_waiver
      when not Chapter 7; funds_available given when not Chapter 7 or missing when it is;
      attorney keys on a pro se filing or pro se keys on an attorney filing; text the
      font cannot print or that does not fit its space.
    """
    seq = json.loads(Path(__file__).parent.joinpath("101_sequence.json").read_text(encoding="utf-8"))
    foot = seq["footer"]

    def bad(msg):
        return ValueError(f"101_sequence.json {msg}; this function was not written for it.")

    # ---------------------------------------------------------------- sequence shape
    EXPECT = ["caption", "title", "part1_heading", "part1_about", "line1", "line2", "line3", "page2_about",
              "line4", "line5", "line6", "part2_heading", "line7", "line8", "line9", "line10", "line11",
              "part3_heading", "line12", "line13", "part4_heading", "line14", "part5_heading", "part5_about",
              "line15", "part6_heading", "line16", "line17", "line18", "line19", "line20", "part7_heading",
              "sign_below", "signatures", "attorney", "attorney_signature", "attorney_details",
              "pro_se", "pro_se_signatures"]
    names = [b["name"] for b in seq["blocks"]]
    if names != EXPECT:
        raise bad(f"has blocks {names}")
    if seq.get("formulas"):
        raise bad("has formulas")
    B = {}
    for b in seq["blocks"]:
        B[b["name"]] = b["columns"] if "columns" in b else {"main": b["items"]}

    COLS = {
        "caption": ["left", "middle", "right"], "part1_about": ["d1", "d2"], "page2_about": ["d1", "d2"],
        "part5_about": ["d1", "d2"], "line1": ["label", "d1", "d2"], "line2": ["label", "d1", "d2"],
        "line3": ["label", "d1", "d2"], "line4": ["label", "d1", "d2"], "line5": ["label", "d1", "d2"],
        "line6": ["label", "d1", "d2"], "line15": ["label", "d1", "d2"],
        "line18": ["label", "c1", "c2", "c3"], "line19": ["label", "c1", "c2", "c3"],
        "line20": ["label", "c1", "c2", "c3"], "signatures": ["left", "right"],
        "attorney_signature": ["left", "right"], "pro_se_signatures": ["left", "right"],
    }
    for name in EXPECT:
        want = COLS.get(name)
        if want is None:
            want = ["main"] if list(B[name]) == ["main"] else ["label", "main"]
        if list(B[name]) != want:
            raise bad(f"block {name!r} has columns {list(B[name])}")

    def T(name, col, i, text):
        """The item at this place, checked against the text this function expects there."""
        lst = B[name][col]
        if i >= len(lst) or lst[i]["text"] != text:
            raise bad(f"block {name!r} column {col!r} item {i} is not {text!r}")
        return lst[i]

    def opt(it):
        return it.get("option", {}).get("id")

    def group_ids(group):
        out = []
        for b in seq["blocks"]:
            for lst in B[b["name"]].values():
                out += [opt(it) for it in lst if it.get("option", {}).get("group") == group]
        return out

    cap_left, cap_mid, cap_right = B["caption"]["left"], B["caption"]["middle"], B["caption"]["right"]
    T("caption", "left", 1, "United States Bankruptcy Court for the:")
    T("caption", "left", 2, "Case number (If known):")
    if [opt(it) for it in cap_mid] != [None, "caption_ch7", "caption_ch11", "caption_ch12", "caption_ch13"] \
            or [opt(it) for it in cap_right] != ["amended"] or len(cap_left) != 3:
        raise bad("does not have the caption layout")
    if len(B["title"]["main"]) != 5:
        raise bad("does not have the title layout")
    for i, t in enumerate(["First name", "Middle name", "Last name", "Suffix (Sr., Jr., II, III)"]):
        T("line1", "d1", i, t)
    for i, t in enumerate(["First name", "Middle name", "Last name"] * 2 + ["Business name (if applicable)"] * 2):
        T("line2", "d1", i, t)
    for i, t in enumerate(["xxx - xx -", "OR", "9 xx - xx -"]):
        T("line3", "d1", i, t)
    T("line4", "d1", 0, "EIN"), T("line4", "d1", 1, "EIN")
    for i, t in enumerate(["Number Street", "City", "State", "ZIP Code", "County"]):
        T("line5", "d1", i, t)
    for i, t in enumerate(["Number Street", "P.O. Box", "City", "State", "ZIP Code"]):
        T("line5", "d1", 6 + i, t)
    for i, t in enumerate(["No", "Yes.", "District", "When", "Case number", "MM / DD / YYYY"]
                          + ["District", "When", "Case number", "MM / DD / YYYY"] * 2):
        T("line9", "main", i, t)
    for i, t in enumerate(["No", "Yes."] + ["Debtor", "Relationship to you", "District", "When",
                                            "Case number, if known", "MM / DD / YYYY"] * 2):
        T("line10", "main", i, t)
    for i, t in enumerate(["Name of business, if any", "Number Street", "City", "State", "ZIP Code",
                           "Check the appropriate box to describe your business:"]):
        T("line12", "main", 2 + i, t)
    for i, t in enumerate(["Where is the property?", "Number Street", "City", "State", "ZIP Code"]):
        T("line14", "main", 3 + i, t)
    for i, t in enumerate(["Printed name", "Firm name", "Number Street", "City", "State", "ZIP Code",
                           "Contact phone", "Email address", "Bar number", "State"]):
        T("attorney_details", "main", i, t)
    for side in ("left", "right"):
        for i, t in enumerate(["Executed on", "MM / DD / YYYY"]):
            T("signatures", side, 1 + i, t)
        for i, t in enumerate(["Date", "MM / DD / YYYY", "Contact phone", "Cell phone", "Email address"]):
            T("pro_se_signatures", side, 1 + i, t)
    T("attorney_signature", "right", 0, "Date"), T("attorney_signature", "right", 1, "MM / DD / YYYY")
    prose = B["pro_se"]["main"]
    i_prep_yes = next((i for i, it in enumerate(prose) if opt(it) == "preparer_yes"), None)
    if i_prep_yes is None or prose[i_prep_yes + 1]["text"] != "." or i_prep_yes + 4 != len(prose):
        raise bad("does not have the pro se preparer row")
    for name in ("signatures", "attorney_signature", "pro_se_signatures"):
        for lst in B[name].values():
            for it in lst:
                if ("answer" in it or "option" in it) and not it["text"] in ("Contact phone", "Cell phone", "Email address"):
                    raise bad(f"block {name!r} has an answer on a signature or date line")
    for g in ("caption_chapter", "chapter", "venue_d1", "fee", "creditors", "assets", "liabilities", "preparer"):
        if seq["groups"].get(g, {}).get("rule") != "exactly_one":
            raise bad(f"does not make group {g!r} exactly-one")

    # ---------------------------------------------------------------- answers
    # Everything is read and checked before anything is drawn.
    KNOWN = {
        "meta.case_number", "meta.amended_filing", "meta.chapter",
        "debtor.name.first", "debtor.name.middle", "debtor.name.last", "debtor.name.suffix",
        "debtor.other_names.answer", "debtor.other_names.items",
        "debtor.business_names.answer", "debtor.business_names.items",
        "debtor.ssn_or_itin_kind", "debtor.ssn_or_itin_last4",
        "debtor.eins.answer", "debtor.eins.items",
        "debtor.home_address", "debtor.mailing_address_different", "debtor.mailing_address",
        "venue.basis", "fee.method",
        "prior_cases.answer", "prior_cases.items",
        "related_cases.answer", "related_cases.items",
        "residence.rents", "residence.eviction_judgment",
        "sole_prop.answer", "sole_prop.items",
        "hazard.answer", "hazard.what_hazard", "hazard.why_urgent", "hazard.location",
        "counseling.status",
        "judgments.debt_character", "judgments.funds_available",
        "judgments.creditors_bucket", "judgments.assets_bucket", "judgments.liabilities_bucket",
        "preparer.paid_non_attorney", "representation.status",
    }
    ATTY = {"attorney.printed_name", "attorney.firm_name", "attorney.address", "attorney.phone",
            "attorney.email", "attorney.bar_number", "attorney.bar_state"}
    PROSE = {"debtor.contact_phone", "debtor.cell_phone", "debtor.email", "pro_se.aware_serious", "pro_se.aware_fraud"}
    for key in sorted(answers):
        if key in KNOWN or key in ATTY or key in PROSE:
            continue
        low = key.lower()
        if "sign" in low or "date" in low or "executed" in low:
            raise ValueError(f"{key} is a signature or date value. Signature and date lines on Form 101 "
                             "are left blank for the debtor (and attorney) to sign by hand. Refusing to generate.")
        raise ValueError(f"{key} is not a key Form 101 uses. Refusing to generate.")

    SSN = re.compile(r"\b\d{3}-\d{2}-\d{4}\b|\b\d{3} \d{2} \d{4}\b|\b\d{9}\b")

    def scan(v, where):
        """Every value, nested ones too: no full SSN, and only characters the font can print."""
        if isinstance(v, dict):
            for k, w in v.items():
                scan(k, where)
                scan(w, f"{where}.{k}")
        elif isinstance(v, list):
            for k, w in enumerate(v):
                scan(w, f"{where}[{k}]")
        elif v is not None and not isinstance(v, bool):
            s = str(v)
            if SSN.search(s):
                raise ValueError(f"{where} looks like it contains a full Social Security number. Form 101 shows "
                                 "only the last 4 digits. Refusing to generate.")
            try:
                s.encode("cp1252")
            except UnicodeEncodeError:
                raise ValueError(f"{where} has a character this renderer's font cannot print. Refusing to generate.")

    for key in sorted(answers):
        scan(answers[key], key)

    def words(v, what, required=True):
        if v is None or (isinstance(v, str) and not v.strip()):
            if required:
                raise ValueError(f"Missing required answer: {what}")
            return ""
        if not isinstance(v, str):
            raise ValueError(f"{what} must be text, got {type(v).__name__}. Refusing to generate.")
        return " ".join(v.split())

    def pick(key, allowed, required=True):
        if key not in answers:
            if required:
                raise ValueError(f"Missing required answer: {key}")
            return None
        v = answers[key]
        if v not in allowed:
            raise ValueError(f"{key} must be exactly one of {', '.join(repr(a) for a in allowed)}, got {v!r}. "
                             "Refusing to generate.")
        return v

    def absent(key, because):
        if key in answers:
            raise ValueError(f"{key} is given but {because}. Nothing may be written there. Refusing to generate.")

    def address(key, what, optional=()):
        v = answers.get(key)
        if not isinstance(v, dict):
            raise ValueError(f"Missing required answer: {key} (an object with street, city, state, zip)")
        # Optional parts are named per call. County only on the home address.
        # P.O. Box only on the mailing address. Other addresses refuse both.
        # A mailing address may be a P.O. Box with no street. One of the two is required.
        # Absent optional parts stay blank. Do not invent.
        allowed = {"street", "city", "state", "zip"} | set(optional)
        extra = set(v) - allowed
        if extra:
            raise ValueError(f"{key} has parts {sorted(extra)}; only {', '.join(('street', 'city', 'state', 'zip') + tuple(optional))} are used. Refusing to generate.")
        has_box = "po_box" in optional and bool(str(v.get("po_box") or "").strip())
        out = {p: words(v.get(p), f"{key}.{p}", required=not (p == "street" and has_box))
               for p in ("street", "city", "state", "zip")}
        for opt in optional:
            raw = v.get(opt)
            if raw is not None and str(raw).strip():
                out[opt] = words(raw, f"{key}.{opt}")
        return out

    def entries(ans_key, items_key, limit, fields, required_fields):
        """A conditional list: absent when its answer is no; 1..limit objects when yes."""
        a = pick(ans_key, ("no", "yes"))
        if a == "no":
            absent(items_key, f"{ans_key} is 'no'")
            return []
        lst = answers.get(items_key)
        if not isinstance(lst, list) or not lst:
            raise ValueError(f"{ans_key} is 'yes' but {items_key} has no entries. Refusing to generate.")
        if len(lst) > limit:
            raise ValueError(f"{items_key} has {len(lst)} entries. Form 101 has room for {limit}; the extra "
                             "sheet is not in this sequence. Refusing to generate.")
        out = []
        for n, e in enumerate(lst):
            if not isinstance(e, dict):
                raise ValueError(f"{items_key}[{n}] must be an object. Refusing to generate.")
            extra = set(e) - set(fields)
            if extra:
                raise ValueError(f"{items_key}[{n}] has parts {sorted(extra)}; the parts are {fields}. Refusing to generate.")
            row = {f: words(e.get(f), f"{items_key}[{n}].{f}", f in required_fields) for f in fields}
            if not any(row.values()):
                raise ValueError(f"{items_key}[{n}] is empty. Refusing to generate.")
            out.append(row)
        return a, out

    raw = answers.get("meta.amended_filing", "no")
    if raw in (True, "yes"):
        amended = True
    elif raw in (False, "no"):
        amended = False
    else:
        raise ValueError(f"meta.amended_filing must be 'yes' or 'no', got {raw!r}")
    case = words(answers.get("meta.case_number"), "meta.case_number", required=False)

    chapter = pick("meta.chapter", ("7", "11", "12", "13"))
    if chapter == "11":
        raise ValueError("meta.chapter is '11'. Line 13 (small business debtor) has no answer key in the closed "
                         "spec, so a Chapter 11 petition cannot be drawn. Refusing to generate.")
    status = pick("representation.status", ("pro_se", "attorney"))

    first = words(answers.get("debtor.name.first"), "debtor.name.first")
    middle = words(answers.get("debtor.name.middle"), "debtor.name.middle", required=False)
    last = words(answers.get("debtor.name.last"), "debtor.name.last")
    suffix = words(answers.get("debtor.name.suffix"), "debtor.name.suffix", required=False)
    d1 = "  ".join(p for p in (first, middle, last) if p) + (f" {suffix}" if suffix else "")

    other = entries("debtor.other_names.answer", "debtor.other_names.items", 2,
                    ["first", "middle", "last"], [])
    biz = entries("debtor.business_names.answer", "debtor.business_names.items", 2, ["name"], ["name"])
    eins = entries("debtor.eins.answer", "debtor.eins.items", 2, ["ein"], ["ein"])
    for e in (eins[1] if eins else []):
        if not re.fullmatch(r"\d{2}-\d{7}", e["ein"]):
            raise ValueError(f"EIN {e['ein']!r} must be written NN-NNNNNNN with a plain hyphen. Refusing to generate.")

    kind = pick("debtor.ssn_or_itin_kind", ("ssn", "itin"))
    last4 = answers.get("debtor.ssn_or_itin_last4")
    if not isinstance(last4, str) or not re.fullmatch(r"\d{4}", last4):
        raise ValueError("debtor.ssn_or_itin_last4 must be exactly 4 digits, written as text. Line 3 shows only "
                         "the last 4 digits; never a full number. Refusing to generate.")

    home = address("debtor.home_address", "home address", ("county",))
    if pick("debtor.mailing_address_different", ("no", "yes")) == "yes":
        mail = address("debtor.mailing_address", "mailing address", ("po_box",))
    else:
        absent("debtor.mailing_address", "debtor.mailing_address_different is 'no'")
        mail = None

    venue = pick("venue.basis", group_ids("venue_d1"))
    if venue == "venue_d1_other":
        raise ValueError("venue.basis is 'venue_d1_other', but the closed spec has no key for the explanation that "
                         "box needs. Refusing to generate.")
    fee = pick("fee.method", group_ids("fee"))
    if fee == "fee_waiver" and chapter != "7":
        raise ValueError("fee.method is 'fee_waiver', but line 8 allows a waiver only in Chapter 7. Refusing to generate.")

    p9 = [it["text"] for it in B["line9"]["main"][2:5]]
    p10 = [it["text"] for it in B["line10"]["main"][2:7]]
    s12 = [it["text"] for it in B["line12"]["main"][2:8]]
    prior = entries("prior_cases.answer", "prior_cases.items", 3, p9, p9)
    related = entries("related_cases.answer", "related_cases.items", 2, p10, p10[:4])
    for lst, when in ((prior, p9[1]), (related, p10[3])):
        for e in (lst[1] if lst else []):
            if not re.fullmatch(r"\d{2}/\d{2}/\d{4}", e[when]):
                raise ValueError(f"Filing date {e[when]!r} must be written MM/DD/YYYY. Refusing to generate.")

    rents = pick("residence.rents", ("no", "yes"))
    if rents == "yes":
        evict = pick("residence.eviction_judgment", ("no", "yes"))
    else:
        absent("residence.eviction_judgment", "residence.rents is 'no'")
        evict = None

    sole = entries("sole_prop.answer", "sole_prop.items", 1, s12, s12[1:])
    if sole:
        btype = sole[1][0][s12[5]]
        if btype not in group_ids("sole_prop_type"):
            raise ValueError(f"sole_prop.items[0] business type {btype!r} is not one of {group_ids('sole_prop_type')}. "
                             "Refusing to generate.")

    hz = pick("hazard.answer", ("no", "yes"))
    if hz == "no":
        for k in ("hazard.what_hazard", "hazard.why_urgent", "hazard.location"):
            absent(k, "hazard.answer is 'no'")
        hz_what = hz_why = hz_loc = None
    else:
        hz_what = words(answers.get("hazard.what_hazard"), "hazard.what_hazard", required=False)
        hz_why = words(answers.get("hazard.why_urgent"), "hazard.why_urgent", required=False)
        if not hz_what and not hz_why:
            raise ValueError("hazard.answer is 'yes' but neither hazard.what_hazard nor hazard.why_urgent says what "
                             "the hazard or the urgency is. Refusing to generate.")
        hz_loc = address("hazard.location", "hazard location")

    REASONS = ("counseling_d1_incapacity", "counseling_d1_disability", "counseling_d1_active_duty")
    counsel = pick("counseling.status", [i for i in group_ids("counseling_d1") if i != "counseling_d1_not_required"]
                   + [i for i in group_ids("counseling_d1_reason")])

    debt = pick("judgments.debt_character", ("debts_16a_yes", "debts_16b_yes", "debts_16b_no"))
    if debt == "debts_16b_no":
        raise ValueError("judgments.debt_character is 'debts_16b_no', but the closed spec has no key for the line 16c "
                         "description. Refusing to generate.")
    if chapter == "7":
        funds = pick("judgments.funds_available", group_ids("funds"))
    else:
        absent("judgments.funds_available", f"meta.chapter is {chapter!r} (line 17 asks only in Chapter 7)")
        funds = None
    cred = pick("judgments.creditors_bucket", group_ids("creditors"))
    assets = pick("judgments.assets_bucket", group_ids("assets"))
    liab = pick("judgments.liabilities_bucket", group_ids("liabilities"))

    if pick("preparer.paid_non_attorney", ("no", "yes")) == "yes":
        raise ValueError("preparer.paid_non_attorney is 'yes', but the Form 101 key list has no key for the preparer's "
                         "name. Refusing to generate.")

    if status == "attorney":
        for k in sorted(PROSE):
            absent(k, "representation.status is 'attorney' (the pro se page is not drawn)")
        atty = {k: words(answers.get(k), k) for k in sorted(ATTY - {"attorney.address"})}
        atty_addr = address("attorney.address", "attorney address")
    else:
        for k in sorted(ATTY):
            absent(k, "representation.status is 'pro_se' (the attorney page is not drawn)")
        contact = words(answers.get("debtor.contact_phone"), "debtor.contact_phone")
        cell = words(answers.get("debtor.cell_phone"), "debtor.cell_phone", required=False)
        email = words(answers.get("debtor.email"), "debtor.email", required=False)
        aware_s = pick("pro_se.aware_serious", ("no", "yes"))
        aware_f = pick("pro_se.aware_fraud", ("no", "yes"))

    # ---------------------------------------------------------------- checked boxes
    checked = {f"caption_ch{chapter}", f"ch_{chapter}", venue, fee, f"prior_{prior[0] if prior else 'no'}",
               f"related_{related[0] if related else 'no'}", f"rents_{rents}",
               f"sole_prop_{sole[0] if sole else 'no'}", "sb_not_ch11", f"hazard_{hz}",
               "ch7_yes" if chapter == "7" else "ch7_no", cred, assets, liab, "preparer_no"}
    if amended:
        checked.add("amended")
    if evict:
        checked.add(f"eviction_{evict}")
    if sole:
        checked.add(btype)
    if counsel in REASONS:
        checked |= {"counseling_d1_not_required", counsel}
    else:
        checked.add(counsel)
    checked |= {"debts_16a_yes"} if debt == "debts_16a_yes" else {"debts_16a_no", "debts_16b_yes"}
    if funds:
        checked.add(funds)
    if status == "pro_se":
        checked |= {f"aware_serious_{aware_s}", f"aware_fraud_{aware_f}"}

    # ---------------------------------------------------------------- answers by caption
    V = {}

    def setv(name, col, i, v):
        if v:
            V[id(B[name][col][i])] = v

    setv("caption", "left", 1, "Eastern District of Virginia")
    setv("caption", "left", 2, case)
    for i, v in enumerate((first, middle, last, suffix)):
        setv("line1", "d1", i, v)
    for n, e in enumerate(other[1] if other else []):
        for i, f in enumerate(("first", "middle", "last")):
            setv("line2", "d1", 3 * n + i, e[f])
    for n, e in enumerate(biz[1] if biz else []):
        setv("line2", "d1", 6 + n, e["name"])
    setv("line3", "d1", 0 if kind == "ssn" else 2, last4)
    for n, e in enumerate(eins[1] if eins else []):
        setv("line4", "d1", n, e["ein"])
    for i, p in enumerate(("street", "city", "state", "zip")):
        setv("line5", "d1", i, home[p])
    # County blank on the official form. Prints only when the answer carries it.
    if home.get("county"):
        setv("line5", "d1", 4, home["county"])
    if mail:
        for i, p in ((6, "street"), (8, "city"), (9, "state"), (10, "zip")):
            setv("line5", "d1", i, mail[p])
        # P.O. Box blank. Prints only when the answer carries a separate po_box.
        # A box number typed as the street still prints on Number Street; this
        # blank stays empty unless the answer has an explicit po_box part.
        if mail.get("po_box"):
            setv("line5", "d1", 7, mail["po_box"])
    for n, e in enumerate(prior[1] if prior else []):
        for i, f in enumerate(p9):
            setv("line9", "main", 2 + 4 * n + i, e[f])
    for n, e in enumerate(related[1] if related else []):
        for i, f in enumerate(p10):
            setv("line10", "main", 2 + 6 * n + i, e[f])
    if sole:
        for i, f in enumerate(s12[:5]):
            setv("line12", "main", 2 + i, sole[1][0][f])
    if hz == "yes":
        setv("line14", "main", 1, hz_what)
        setv("line14", "main", 2, hz_why)
        for i, p in enumerate(("street", "city", "state", "zip")):
            setv("line14", "main", 4 + i, hz_loc[p])
    if status == "attorney":
        for i, v in ((0, atty["attorney.printed_name"]), (1, atty["attorney.firm_name"]),
                     (2, atty_addr["street"]), (3, atty_addr["city"]), (4, atty_addr["state"]),
                     (5, atty_addr["zip"]), (6, atty["attorney.phone"]), (7, atty["attorney.email"]),
                     (8, atty["attorney.bar_number"]), (9, atty["attorney.bar_state"])):
            setv("attorney_details", "main", i, v)
    else:
        for i, v in ((3, contact), (4, cell), (5, email)):
            setv("pro_se_signatures", "left", i, v)

    # ---------------------------------------------------------------- layout
    FONT, BOLD, SIZE, LEAD, GAP = "Times-Roman", "Times-Bold", 8, 10, 3
    ASIZES = (9, 8.5, 8, 7.5, 7)                 # answers: the largest of these that fits
    LEFT, RIGHT = 0.5*inch, 7.9*inch
    D1X, D2X = 2.5*inch, 5.25*inch               # Debtor 1 / Debtor 2 columns
    MX = D1X                                     # single answer column
    # test_form_sequence.py ends a wrapped line's search at the first row holding any word
    # within 45 pt of where the line began, so no label-column word may start that close
    # to the answer columns: the label column ends 46 pt before them.
    LW, DW1, DW2, MW = D1X - LEFT - 46, D2X - D1X - 12, RIGHT - D2X, RIGHT - D1X
    CW = MW / 3                                  # lines 18-20
    SIGR = 4.4*inch                              # right signature column
    TOP, FLOOR = 10.05*inch, 0.75*inch
    DRY = [True]
    page = [1]
    AX = {}                                      # answer x of inline captions (for MM / DD / YYYY)

    def put(x, y, s, font=FONT, size=SIZE):
        if "─" in s:
            raise ValueError("U+2500 in drawn text. Refusing to generate.")
        if not DRY[0]:
            if y < FLOOR:
                raise ValueError("Form 101 layout ran into the footer. Refusing to generate.")
            c.setFont(font, size)
            c.drawString(x, y, s)
        return x + c.stringWidth(s, font, size)

    def rule(x0, x1, y, weight=0.4):
        if not DRY[0]:
            c.setStrokeColorRGB(0, 0, 0)
            c.setLineWidth(weight)
            c.line(x0, y - 1.5, x1, y - 1.5)

    def box(x, y, on):
        if not DRY[0]:
            draw_checkbox(c, x, y, on)

    def para(x, y, s, width, font=FONT, size=SIZE, lead=LEAD):
        """Wrapped official text. Returns (y of last row, x where the last row ends)."""
        end = x
        for i, row in enumerate(wrap_to_width(c, s, font, size, width)):
            if i:
                y -= lead
            end = put(x, y, row, font, size)
        return y, end

    def answer(x, y, s, x_end, what):
        """An answer on one row, kept inside its space: the largest answer size at which it fits."""
        for size in ASIZES:
            if c.stringWidth(s, FONT, size) <= x_end - x:
                put(x, y, s, FONT, size)
                return
        raise ValueError(f"{what} is too long for its space on the form. Refusing to generate.")

    def answer_rows(x, y, s, x_end, what, most=3):
        rows = wrap_to_width(c, s, FONT, SIZE, x_end - x)
        if len(rows) > most:
            raise ValueError(f"{what} is too long for its space on the form. Refusing to generate.")
        for k, r in enumerate(rows):
            put(x, y - k * LEAD, r)
        return y - (len(rows) - 1) * LEAD

    def footer():
        if not DRY[0]:
            c.setFont(FONT, 8)
            c.drawString(LEFT, 0.45*inch, foot["form_label"])
            c.drawString(2.4*inch, 0.45*inch, foot["title"])
            c.drawRightString(RIGHT, 0.45*inch, foot["page_format"].format(n=page[0]))

    def new_page():
        footer()
        if not DRY[0]:
            c.showPage()
        page[0] += 1
        y = 10.6*inch                            # continuation-page header (typed)
        put(LEFT, y, "Debtor 1")
        answer(LEFT + 70, y, d1, 4.9*inch - 6, "Debtor 1 name")
        x = put(4.9*inch, y, "Case number (if known)")
        if case:
            answer(x + 6, y, case, RIGHT, "meta.case_number")
        put(LEFT + 70, y - 10, "First Name          Middle Name          Last Name", FONT, 7)
        rule(LEFT, RIGHT, y - 14)
        return TOP

    Y = [0.0]

    def ensure(h):
        if Y[0] - h < FLOOR:
            Y[0] = new_page()
            if Y[0] - h < FLOOR:
                raise ValueError("A Form 101 block is taller than a page. Refusing to generate.")

    def measure(fn):
        was = DRY[0]
        DRY[0] = True
        try:
            return 1000 - fn(1000)
        finally:
            DRY[0] = was

    CAPS = {it["text"] for b in seq["blocks"] for lst in B[b["name"]].values() for it in lst
            if "answer" in it and "option" not in it and "n" not in it}

    # ---- one item
    def draw_item(it, x, width, y, ind=0, what=""):
        """First row at baseline y. Returns the baseline of the item's last row."""
        v = V.get(id(it))
        what = f"{what} {it['text']!r}".strip()
        if "option" in it:
            box(x + ind, y, opt(it) in checked)
            tx = x + ind + 12
            y, end = para(tx, y, it["text"], x + width - tx)
            if v:                                # answer drawn on the option's own rows
                if c.stringWidth(v, FONT, SIZE) <= x + width - end - 8:
                    put(end + 6, y, v)
                else:
                    y = answer_rows(tx, y - LEAD, v, x + width, what)
            return y
        if "answer" in it and "n" in it:         # numbered caption (16c): text, then an answer row
            y, _ = para(x + ind, y, f"{it['n']}. {it['text']}", width - ind, BOLD)
            y -= LEAD + 2
            rule(x + ind + 12, x + width, y)
            if v:
                y = answer_rows(x + ind + 14, y, v, x + width - 2, what)
            return y
        if "answer" in it or it["text"] in CAPS:  # caption, then its answer on the same row
            # (a Debtor 2 caption has no answer key; it gets the same empty underline,
            # so both columns stay row for row)
            ax = put(x + ind, y, it["text"]) + 5
            rule(ax, x + width, y)
            if v:
                if it["answer"]["kind"] == "free" and c.stringWidth(v, FONT, ASIZES[-1]) > x + width - ax - 4:
                    y = answer_rows(ax + 2, y, v, x + width - 2, what)
                else:
                    answer(ax + 2, y, v, x + width - 2, what)
            if it["text"] == "Number Street":   # the official second street line
                y -= LEAD + 2
                rule(ax, x + width, y)
            return y
        text = f"{it['n']}. {it['text']}" if "n" in it else it["text"]
        y, _ = para(x + ind, y, text, width - ind, BOLD if "n" in it else FONT)
        return y

    def irow(items, specs, x, y, x_end, what):
        """Captions with their answers side by side on one row. The numbers in specs are
        weights: the room left after the captions is shared among the answers by weight."""
        caps = sum(c.stringWidth(items[i]["text"], FONT, SIZE) + 4 for i, _ in specs) + 8 * (len(specs) - 1)
        room = x_end - x - caps
        if room < 30 * len(specs):
            raise bad(f"row of {what} does not fit its column")
        total = sum(w for _, w in specs)
        cx = x
        for i, w in specs:
            it = items[i]
            w = room * w / total
            ax = put(cx, y, it["text"]) + 4
            rule(ax, ax + w, y)
            AX[id(it)] = ax
            v = V.get(id(it))
            if v:
                answer(ax + 2, y, v, ax + w - 2, f"{what} {it['text']}")
            cx = ax + w + 8
        return y

    ALIGN = [0.0]                                # x of the first caption after an option row

    def run(items, x, width, y, plan=None, ind=None, follow=False, flow=False, what=""):
        """Draw a column's items in order. plan steps:
           i                          item i
           ("optrow", i, [(i, w)...]) option i, then captions with answers on the same row
           ("row", [(i, w), ...])     captions with answers side by side, aligned under the optrow
           ("row12", [(i, w), ...])   the same, indented 12
           ("under", i, ref)          item i on the next row, under ref's answer
           ("prep", i)                pro se 'Yes. Name of Person ____ .' row
        Returns the baseline of the last row drawn."""
        ind = ind or {}
        plan = plan if plan is not None else list(range(len(items)))
        state = {"last_opt": None}
        y0, first = y, True
        for step in plan:
            if not first:
                y -= LEAD + GAP
            if flow and not DRY[0]:
                saved = dict(state)
                h = measure(lambda yy: one(step, yy, items, x, width, ind, follow, dict(saved), what))
                if y - h < FLOOR:
                    y = Y[0] = new_page()
            y = one(step, y, items, x, width, ind, follow, state, what)
            first = False
        return y0 + LEAD if first else y

    def one(step, y, items, x, width, ind, follow, state, what):
        if isinstance(step, int):
            it = items[step]
            k = ind.get(opt(it), ind.get(step, 0))
            if follow and "option" not in it and state["last_opt"] is not None and step not in ind:
                k = state["last_opt"] + 12
            if "option" in it:
                state["last_opt"] = k
            return draw_item(it, x, width, y, k, what)
        if step[0] == "optrow":
            it = items[step[1]]
            box(x, y, opt(it) in checked)
            ALIGN[0] = put(x + 12, y, it["text"]) + 8
            return irow(items, step[2], ALIGN[0], y, x + width, what)
        if step[0] == "row":
            return irow(items, step[1], ALIGN[0], y, x + width, what)
        if step[0] == "row0":
            return irow(items, step[1], x, y, x + width, what)
        if step[0] == "row12":
            return irow(items, step[1], x + 12, y, x + width, what)
        if step[0] == "under":
            put(AX[id(items[step[2]])], y, items[step[1]]["text"], FONT, 7)
            return y
        if step[0] == "prep":                    # Yes. Name of Person ____ .
            it = items[step[1]]
            box(x, y, opt(it) in checked)
            ux = put(x + 12, y, it["text"]) + 4
            rule(ux, ux + 2.4*inch, y)
            put(ux + 2.4*inch + 1, y, items[step[1] + 1]["text"])
            return y
        raise bad(f"plan step {step!r}")

    def side(name, spec, plans=None, inds=None, follow=False, gap=8):
        """A block whose columns sit side by side from the same top row."""
        plans, inds = plans or {}, inds or {}
        cols = B[name]

        def fn(y0):
            return min(run(cols[cn], x, w, y0 + (xw[2] if len(xw) > 2 else 0), plans.get(cn), inds.get(cn), follow, what=name)
                       for cn, xw in spec.items() for x, w in [xw[:2]])
        ensure(measure(fn))
        Y[0] = fn(Y[0]) - LEAD - gap

    def heading(name):
        it = B[name]["main"][0]
        ensure(LEAD + 40)
        Y[0] -= 4
        if not DRY[0]:
            c.setStrokeColorRGB(0, 0, 0)
            c.setLineWidth(1.2)
            c.line(LEFT, Y[0] + 12, RIGHT, Y[0] + 12)
        put(LEFT, Y[0], it["text"], BOLD, 10)
        Y[0] -= LEAD + 10

    LDM = {"label": (LEFT, LW), "d1": (D1X, DW1), "d2": (D2X, DW2)}
    LM = {"label": (LEFT, LW), "main": (MX, MW)}
    LC = {"label": (LEFT, LW), "c1": (MX, CW), "c2": (MX + CW, CW), "c3": (MX + 2*CW, CW)}

    def about(name):
        cols = B[name]
        ensure(2 * LEAD + 6)
        put(D1X, Y[0], cols["d1"][0]["text"], BOLD, 8)
        put(D2X, Y[0], cols["d2"][0]["text"], BOLD, 8)
        Y[0] -= LEAD + 6

    def signatures(name, left_plan_extra=False):
        """Signature underlines, the labels beneath, date underline and MM / DD / YYYY. All left empty."""
        cols = B[name]

        def fn(y0):
            bottoms = []
            for side_name, x in (("left", LEFT), ("right", SIGR)):
                its = cols[side_name]
                y = y0 - 14
                rule(x, x + 3.1*inch, y + 2)
                put(x, y - 10, its[0]["text"])                    # Signature of ...
                y -= 34
                dx = put(x, y, its[1]["text"]) + 4                # Executed on / Date
                rule(dx, dx + 1.1*inch, y)
                put(dx, y - 10, its[2]["text"], FONT, 7)          # MM / DD / YYYY
                y -= 10
                for it in its[3:]:                                # contact lines (pro se page)
                    y -= LEAD + 6
                    draw_item(it, x, SIGR - LEFT - 20, y)
                bottoms.append(y)
            return min(bottoms)
        ensure(measure(fn))
        Y[0] = fn(Y[0]) - LEAD - 10

    # ---- the whole form; run once dry (every check, nothing drawn), then for real
    def layout():
        page[0] = 1
        # caption (page 1)
        bl, br, bt, bb = LEFT, 4.4*inch, 10.7*inch, 8.6*inch
        if not DRY[0]:
            c.setStrokeColorRGB(0, 0, 0)
            c.setLineWidth(0.8)
            c.rect(bl, bb, br - bl, bt - bb)
            c.setFillColorRGB(0, 0, 0)
            c.rect(bl, bt - 0.28*inch, br - bl, 0.28*inch, fill=1, stroke=0)
            c.setFillColorRGB(1, 1, 1)
        put(bl + 6, bt - 0.28*inch + 6, cap_left[0]["text"], BOLD, 8)
        if not DRY[0]:
            c.setFillColorRGB(0, 0, 0)
        put(bl + 6, 10.1*inch, cap_left[1]["text"], FONT, 9)
        answer(bl + 6, 9.85*inch, V[id(cap_left[1])], br - 6, "court")
        put(bl + 6, 9.3*inch, cap_left[2]["text"], FONT, 9)
        rule(bl + 6, br - 6, 9.05*inch)
        if case:
            answer(bl + 8, 9.05*inch, case, br - 8, "meta.case_number")
        put(4.6*inch, 10.2*inch, cap_mid[0]["text"])
        for k, it in enumerate(cap_mid[1:]):
            draw_item(it, 4.6*inch, 1.5*inch, (9.95 - 0.2 * k)*inch)
        am = cap_right[0]
        w = c.stringWidth(" ".join(am["text"].split()[:5]), FONT, SIZE) + 13
        draw_item(am, 6.3*inch, w, 10.2*inch)
        # title
        tl = B["title"]["main"]
        put(LEFT, 8.2*inch, tl[0]["text"], BOLD, 12)
        put(LEFT, 7.9*inch, tl[1]["text"], BOLD, 10)
        w6 = c.stringWidth(tl[2]["text"], FONT, 8)
        put(RIGHT - w6, 7.9*inch, tl[2]["text"])
        y, _ = para(LEFT, 7.62*inch, tl[3]["text"], RIGHT - LEFT)
        y, _ = para(LEFT, y - LEAD - 4, tl[4]["text"], RIGHT - LEFT, BOLD)
        Y[0] = y - LEAD - 14

        heading("part1_heading")
        about("part1_about")
        side("line1", LDM)
        # Lines 2 and 4 repeat a caption on consecutive rows ("Business name (if applicable)",
        # "EIN"). The test finds the next free copy in reading order, so Debtor 2's column starts
        # one row lower: each Debtor 1 caption then comes before the Debtor 2 copy beside it.
        LDM_LOW = dict(LDM, d2=(D2X, DW2, -(LEAD + GAP)))
        side("line2", LDM_LOW)
        side("line3", LDM)
        # Keep page2_about with line4 (do not leave the About heading stranded)
        def _line4_drop(yy):
            return min(run(B["line4"][cn], x, w, yy + (xw[2] if len(xw) > 2 else 0), what="line4")
                       for cn, xw in LDM_LOW.items() for x, w in [xw[:2]])
        ensure((2 * LEAD + 6) + measure(_line4_drop) + LEAD + 8)
        about("page2_about")
        side("line4", LDM_LOW)
        side("line5", LDM)
        side("line6", LDM)
        heading("part2_heading")
        side("line7", LM)
        side("line8", LM)
        side("line9", LM, plans={"main": [0, ("optrow", 1, [(2, 110), (3, 52), (4, 78)]), ("under", 5, 3),
                                          ("row", [(6, 110), (7, 52), (8, 78)]), ("under", 9, 7),
                                          ("row", [(10, 110), (11, 52), (12, 78)]), ("under", 13, 11)]})
        side("line10", LM, plans={"main": [0, ("optrow", 1, [(2, 130), (3, 110)]),
                                           ("row", [(4, 105), (5, 52), (6, 62)]), ("under", 7, 5),
                                           ("row", [(8, 130), (9, 110)]),
                                           ("row", [(10, 105), (11, 52), (12, 62)]), ("under", 13, 11)]})
        side("line11", LM, inds={"main": {"eviction_no": 14, "eviction_yes": 14}})
        heading("part3_heading")
        side("line12", LM, plans={"main": [0, 1, 2, 3, ("row12", [(4, 120), (5, 30), (6, 55)]), 7, 8, 9, 10, 11, 12]},
             inds={"main": {2: 12, 3: 12, 7: 12, "biz_health_care": 12, "biz_single_asset_real_estate": 12,
                            "biz_stockbroker": 12, "biz_commodity_broker": 12, "biz_none": 12}})
        side("line13", LM)
        # Keep part4 heading with line14
        def _line14_drop(yy):
            return min(run(B["line14"][cn], x, w, yy, {"main": [0, 1, 2, 3, 4, ("row12", [(5, 120), (6, 30), (7, 55)])]}.get(cn),
                           {"main": {2: 12, 3: 12, 4: 12}}.get(cn), what="line14")
                       for cn, xw in LM.items() for x, w in [xw[:2]])
        ensure((LEAD + 40) + measure(_line14_drop) + LEAD + 8)
        heading("part4_heading")
        side("line14", LM, plans={"main": [0, 1, 2, 3, 4, ("row12", [(5, 120), (6, 30), (7, 55)])]},
             inds={"main": {2: 12, 3: 12, 4: 12}})
        heading("part5_heading")
        # line 15: Debtor 1 and Debtor 2 choices drawn pair by pair, so a page can break between choices
        L15 = B["line15"]
        if [it["text"] for it in L15["d1"]] != [it["text"] for it in L15["d2"]]:
            raise bad("line 15 Debtor 1 and Debtor 2 columns differ")
        nest = {"counseling_d1_incapacity": 14, "counseling_d1_disability": 14, "counseling_d1_active_duty": 14,
                "counseling_d2_incapacity": 14, "counseling_d2_disability": 14, "counseling_d2_active_duty": 14}
        lab_h = measure(lambda yy: run(L15["label"], LEFT, LW, yy, what="line15"))
        ensure(LEAD + 6 + lab_h)
        about("part5_about")
        run(L15["label"], LEFT, LW, Y[0], what="line15")
        last_d = {"d1": None, "d2": None}
        n15 = len(L15["d1"])
        for i in range(n15):
            def pair(yy, i=i, record=False):
                bottoms = []
                for cn, (x, w) in (("d1", (D1X, DW1)), ("d2", (D2X, DW2))):
                    it = L15[cn][i]
                    k = nest.get(opt(it), 0)
                    if "option" not in it and last_d[cn] is not None:
                        k = 12 if i == n15 - 1 else last_d[cn] + 12
                    bottoms.append(draw_item(it, x, w, yy, k))
                    if record and "option" in it:
                        last_d[cn] = nest.get(opt(it), 0)
                return min(bottoms)
            ensure(measure(pair))
            Y[0] = pair(Y[0], record=True) - LEAD - GAP
        Y[0] -= 8
        heading("part6_heading")
        side("line16", LM, inds={"main": {"debts_16a_no": 18, "debts_16a_yes": 18, "debts_16b_no": 18, "debts_16b_yes": 18}})
        side("line17", LM, inds={"main": {"funds_no": 14, "funds_yes": 14}})
        side("line18", LC)
        side("line19", LC)
        side("line20", LC)
        # Part 7 and the debtor signatures stay together; keep the heading with the sign block
        sb = B["sign_below"]
        sb_h = measure(lambda yy: min(run(sb["label"], LEFT, LW, yy), run(sb["main"], MX, MW, yy)))
        ensure((LEAD + 40) + sb_h + 90)
        heading("part7_heading")
        side("sign_below", LM)
        signatures("signatures")

        if status == "attorney":
            Y[0] = new_page()
            side("attorney", LM)
            ab = B["attorney_signature"]

            def asig(y0):
                y = y0 - 14
                rule(LEFT, LEFT + 3.4*inch, y + 2)
                put(LEFT, y - 10, ab["left"][0]["text"])
                dx = put(SIGR + 0.6*inch, y, ab["right"][0]["text"]) + 4
                rule(dx, dx + 1.1*inch, y)
                put(dx, y - 10, ab["right"][1]["text"], FONT, 7)
                return y - 10
            ensure(measure(asig))
            Y[0] = asig(Y[0]) - LEAD - 12
            side("attorney_details", {"main": (MX, MW)},
                 plans={"main": [0, 1, 2, ("row0", [(3, 140), (4, 30), (5, 70)]),
                                 ("row0", [(6, 100), (7, 170)]), ("row0", [(8, 100), (9, 40)])]})
        else:
            Y[0] = new_page()
            ps = B["pro_se"]
            run(ps["label"], LEFT, LW, Y[0])
            plan = list(range(i_prep_yes)) + [("prep", i_prep_yes), i_prep_yes + 2, i_prep_yes + 3]
            Y[0] = run(ps["main"], MX, MW, Y[0], plan, {"preparer_yes": 0, i_prep_yes + 2: 12}, flow=True) - LEAD - 10
            signatures("pro_se_signatures")
        footer()

    layout()              # dry run: every fit and layout check, nothing drawn
    DRY[0] = False
    AX.clear()
    layout()

DRAWERS = {
    "101": draw_form_101,
    "106AB": draw_form_106AB,
    "106C": draw_form_106C,
    "106D": draw_form_106D,
    "106EF": draw_form_106EF,
    "106G": draw_form_106G,
    "106H": draw_form_106H,
    "106I": draw_form_106I,
    "106J": draw_form_106J,
    "106Sum": draw_form_106Sum,
    "106Dec": draw_form_106Dec,
    "107": draw_form_107,
    "108": draw_form_108,
    "122A1": draw_form_122A1,
}

def generate(form, answers_path, out_path):
    """Draw one form from a questionnaire answers file.

    Gate first (structured walk, on the questionnaire shape). Then the
    join translates into the drawer's shape. For 106I and 106J the
    I/J key rename runs after the gate and before the join.
    """
    answers = load_answers(answers_path)
    problems = completeness_problems(form, answers)
    if problems:
        print(f"Completeness failed for {form}:", file=sys.stderr)
        for p in problems:
            print(f"  - {p}", file=sys.stderr)
        return 1
    if form in ("106I", "106J"):
        if adapt_ij is None:
            raise RuntimeError("ij_answer_adapter not importable")
        answers, unmapped = adapt_ij(answers)
        if unmapped:
            print("Unmapped (not drawn): " + ", ".join(unmapped), file=sys.stderr)
    from questionnaire_join import adapt_for_drawer
    answers = adapt_for_drawer(form, answers)
    c = canvas.Canvas(str(out_path), pagesize=letter)
    DRAWERS[form](c, answers)
    c.save()
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 4:
        print("Usage: render_9009.py FORM answers.json out.pdf", file=sys.stderr)
        sys.exit(2)
    form, answers_path, out_path = sys.argv[1:]
    if form not in DRAWERS:
        print(f"Unknown form: {form}", file=sys.stderr)
        sys.exit(2)
    sys.exit(generate(form, answers_path, out_path))
