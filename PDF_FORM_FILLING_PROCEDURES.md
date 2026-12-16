# PDF Form-Filling Procedures — Bankruptcy Project
# Lessons learned from Form 101 (July 24), Form 108 (July 30), Schedule A/B (July 30),
# Form 107 (July 31 – Aug 1, 2026), Schedule I / 106Dec / 106Sum (Aug 7, 2026),
# Schedule C residual-overlay failure (Aug 14, 2026)
# Purpose: Avoid repeating mistakes on future forms.
#
# *** MANDATORY: Load and follow this file FIRST before filling ANY form. ***
# Do not wait for the user to prompt you. Apply these procedures automatically.

---

## PARKED / FUTURE ACTIONS (added Aug 15, 2026)

When the user says **orient**, available non-default actions include:

- **Resume parked gateway** → read and implement `/home/workdir/artifacts/PARKED_FULL_GATEWAY_ARCHITECTURE.md`
- **Lessons for reuse / handoff** → `/home/workdir/artifacts/LESSONS_FOR_FUTURE_AI_FORM_FILLING.md`

These files capture the Aug 14 structural plan (deferred for time) and the production lessons from the full July–Aug cycle through filing.

---

## HARD PRE-FLIGHT GATE (added Aug 14, 2026 — strengthened same day — non-negotiable)

**Before any PDF is opened for writing or patching, the instance MUST complete these five steps out loud:**

1. Load this file (`PDF_FORM_FILLING_PROCEDURES.md`), at minimum the STABLE PLATFORM RULE and the PROBLEM → SOLUTION INDEX.
2. Name the exact defect class in one sentence.
3. State which solution from the INDEX or STABLE PLATFORM RULE will be used.
4. State the **on_failure next step** for that solution (what the instance will do automatically if visual verification fails).
5. Only after steps 1–4 are stated may the PDF be opened for mutation.

If the instance cannot name the defect class, the matching procedure, and the on_failure next step, it is forbidden to write to the PDF.

This gate exists because on Aug 14 instances repeatedly ignored residual-overlay rules, performed incomplete white-outs, and then stopped after reporting a visual mismatch instead of continuing the prescribed repair path. Having the rules written down is not enough; the routine itself must force the rules to be opened and applied before any edit, and must continue after verification fails.

---

## AUTOMATIC CONTINUATION RULE (added Aug 14, 2026 — non-negotiable)

**After visual verification fails, the instance must not stop and wait for the user.**

It must immediately execute the `on_failure` next step that was declared in the pre-flight gate for the chosen INDEX entry.

Stop only when one of these is true:
- The result is VERIFIED (expected visual matches actual visual)
- The INDEX entry’s explicit escalation condition is met
- A safety budget (max attempts for that entry) is reached
- Human approval is required by the entry

Narration of the failure is allowed; waiting for the user to say “continue” is not. This rule exists because the agent repeatedly reported a mismatch and then halted, turning a recoverable defect into a stalled process.

---

## MANDATORY PRE-FILL RULE (added Aug 7, 2026 — non-negotiable)

**Before filling ANY official bankruptcy form in this project you MUST:**

1. Obtain (or confirm you already have) the **current official blank form** from uscourts.gov.
2. Obtain and **read** the matching **Committee Notes** for that form.
3. Obtain and **read** the relevant sections of the **Instructions for Bankruptcy Forms for Individuals** (current revision).
4. Only after reading those documents may you begin mapping fields or writing values.

Skipping the notes/instructions produces ugly or incorrect fills. This rule exists because that happened on Form 106Sum (Aug 7). Never skip it again.

---

## THE CORE PROBLEMS (updated July 30, 2026)

1. **pypdf `update_page_form_field_values` does not reliably generate visual appearances.**
   - It sets the parent field’s `/V` (value) correctly.
   - It often fails to set or regenerate the `/AS` (appearance state) on every checkbox/radio widget.
   - Result: data is in the PDF, but checkboxes and some text fields do not appear when printed or viewed in Preview.

2. **Some official form fields have no usable named text fields at all.**
   - Example: the first vehicle entry (3.1) on Official Form 106A/B has only blank lines.
   - The named fields `Year`, `Make`, `Model` exist but control later slots (3.3 / 3.4), not the first entry the user sees.
   - In these cases the only reliable method is a carefully measured visual overlay (reportlab).

3. **Named fields can exist and accept values while remaining invisible.**
   - Field `/V` can be correct while the rendered page still shows a blank line.
   - Always verify by rendering the page to an image and inspecting it. Never trust field-value inspection alone.

4. **Checkbox parent/child structures and state names vary by form and even by section inside the same form.**
   - Some use `/On` for “No”.
   - Others use `/yes`–`/no` pairs.
   - Both the individual widget `/AS` and the parent `/V` must be set.

5. **`NeedAppearances=True` is unreliable.**
   - On Form 101 it caused macOS Preview to fail on pages 1–2.
   - On Schedule A/B it sometimes helped, sometimes did nothing.
   - Prefer explicit widget `/AS` setting and visual overlays over relying on NeedAppearances.

6. **Using `NameObject` for text that contains spaces corrupts the PDF.**
   - Spaces become `#20`. Always use `TextStringObject` for any text value that may contain spaces.

---

## CORRECT PROCEDURE (use this every time)

### Step 1 — Start from a fresh blank official form PDF
Always start from the blank fillable PDF downloaded from uscourts.gov.  
Never re-edit a previously filled PDF through multiple passes — each pass through pypdf risks subtle corruption.

```python
from pypdf import PdfReader, PdfWriter
reader = PdfReader("blank_form.pdf")
writer = PdfWriter()
writer.append(reader)
```

### Step 2 — Discover the real field structure first
Before writing any values:
- Run `get_fields()` and list every field name, type, and (for buttons) available appearance states.
- Walk the annotations on every page to see which widgets belong to which parent.
- Render a blank page and note the visual location of critical blank lines that have no named fields.

### Step 3 — Set text fields using per-page updates
```python
text_values = { ... }
for page in writer.pages:
    writer.update_page_form_field_values(page, text_values)
```

### Step 4 — Set checkboxes by walking every widget annotation
Do **not** rely on `update_page_form_field_values` for checkboxes.  
Walk every annotation, inspect available states in `/AP/N`, set `/AS` on the correct widget, and also set the parent `/V`.

```python
from pypdf.generic import NameObject

for page in writer.pages:
    annots = page.get("/Annots")
    if not annots:
        continue
    for annot_ref in list(annots):
        annot = annot_ref.get_object()
        parent = annot.get("/Parent")
        pname = str(parent.get_object().get("/T", "")) if parent else str(annot.get("/T", ""))
        ap = annot.get("/AP", {})
        n_dict = ap.get("/N", {})
        states = [str(k) for k in n_dict.keys()] if hasattr(n_dict, "keys") else []
        
        # Example logic — adapt per form
        if pname == "Check 2":          # Part 1 No on 106A/B uses /On
            if "/On" in states:
                annot[NameObject("/AS")] = NameObject("/On")
                parent.get_object()[NameObject("/V")] = NameObject("/On")
            else:
                annot[NameObject("/AS")] = NameObject("/Off")
        # ... similar for other groups
```

### Step 5 — Visual overlay for fields that have no usable named widgets
When a critical blank line has no named field (or the named field controls a different visual slot):

1. Render the page at high resolution (120–150 dpi).
2. Measure the pixel location of the blank line.
3. Convert to PDF points (origin bottom-left).
4. Draw the text with reportlab and merge the overlay page.

```python
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter
from io import BytesIO

packet = BytesIO()
c = canvas.Canvas(packet, pagesize=letter)
c.setFont("Helvetica", 9)
c.drawString(x, y, "Toyota")      # measured coordinates
c.drawString(x, y-15, "RAV4")
c.drawString(x, y-30, "2011")
c.save()
packet.seek(0)
overlay = PdfReader(packet)
writer.pages[page_index].merge_page(overlay.pages[0])
```

This method was required for the first vehicle entry on Schedule A/B and is the reliable fallback whenever named fields fail to render.

### Step 6 — Save once
```python
with open("filled_form.pdf", "wb") as f:
    writer.write(f)
```

Prefer a single write from a clean blank. Avoid multiple read/write cycles.

### Step 7 — Mandatory visual verification
After every fill:
1. Render the affected pages with `pdftoppm`.
2. Inspect the images (not just the field dictionary).
3. Confirm every critical value and every checkbox mark is visible.
4. If a value is present in `/V` but invisible on the page, treat it as a failure and use an overlay.

---

## LESSONS FROM THIS SESSION (July 30, 2026)

### Form 108 (Statement of Intention)
- Simple form. Header + court district were sufficient.
- Because Schedule D and Schedule G were already complete, Parts 1 and 2 were correctly left blank.
- Signature and date must always be left blank for the courthouse.

### Schedule A/B (Property) — major new lessons
- **Named fields ≠ visual slots.** The fields named `Year`/`Make`/`Model` control later vehicle entries, not the first one the user sees. Always map visual location to actual field (or lack of field).
- **First vehicle entry required a pure visual overlay.** No amount of setting `/V` made the text appear.
- **Checkbox state names are inconsistent inside the same form.** Part 1 “No” used `/On`; vehicle “Yes” used `/yes`; later categories used `/no`–`/yes` pairs. Inspect `/AP/N` keys every time.
- **High-resolution render + pixel measurement is more reliable than trusting the Rect coordinates stored in the field dictionary** when the form is complex or has transformed coordinate spaces.
- **LLC and financial sections can hold correct `/V` values while still needing visual confirmation.** Always look at the rendered page.
- **Part 8 summary totals often have poorly named or missing fields** (`undefined_xxx`). Leaving them blank for hand entry is acceptable and common for pro se filers.
- **Provisional values (bank balances) must be clearly noted in MASTER_DATA** and flagged for update the day before filing.

### General process improvements confirmed
- Start every new form from a fresh blank.
- Discover field structure and appearance states before writing any values.
- Prefer explicit widget walks over bulk `update_page_form_field_values` for checkboxes.
- Use visual overlays as a first-class tool, not a last resort.
- Visual verification is mandatory; field-value inspection alone is insufficient.
- Capture new lessons in this file immediately so they are available for the next form.

---

## THINGS THAT DO NOT WORK (updated)

| Approach | What goes wrong |
|----------|-----------------|
| `update_page_form_field_values(None, …)` for checkboxes | Sets parent `/V` but not `/AS` on every widget |
| Relying only on named fields when the visual slot has none | Text never appears; must use overlay |
| Assuming `Year`/`Make`/`Model` control the first vehicle entry | They control later slots on 106A/B |
| `NeedAppearances=True` as a universal fix | Can break Preview or do nothing |
| Using `NameObject` for text containing spaces | Spaces become `#20`, PDF corrupts |
| Multiple read/write passes on the same PDF | Subtle corruption accumulates |
| Trusting field `/V` without rendering the page | Values can be present but invisible |

---

## WHEN TO USE THIS PROCEDURE

Use this procedure for every official bankruptcy form PDF that has fillable fields.  

Before starting any new form:
1. Extract field names, types, and checkbox states.
2. Render key pages of the blank form and note any blank lines that lack named fields.
3. Decide in advance which values will be set via field updates and which will require a visual overlay.

For each new form, document any newly discovered field-name or state-name quirks in this file.


---

## LESSONS FROM FORM 107 (July 31, 2026)

### What worked
1. **Force checkbox states even when `/AP/N` only lists `/no`.**  
   Many Form 107 widgets only expose `/no` in the appearance dictionary. Setting `/AS` and `/V` to `/yes` (or `/On`) still often works, and when it does not, the overlay X does.

2. **Parent/child radio-style Yes/No pairs.**  
   Q4 and Q5 use a parent (e.g. `check4`, `check3`) with two children: one with `/no` (higher Y) and one with `/yes` (lower Y). Always set the `/yes` child ON and the `/no` child OFF (or `/Off`).

3. **Belt-and-suspenders overlay X marks.**  
   After forcing `/AS`, also draw a visible “X” with reportlab at the widget’s Rect coordinates. This guarantees the mark is visible even if the appearance stream fails.

4. **Leave legal judgment calls blank for the clinic.**  
   Same pattern as Schedule C statutes. Put a clear note on the form and in QUESTIONS_FOR_CLINIC_LAWYERS.md. Example: Form 107 Q6 (primarily consumer debts?).

5. **Gross vs net income.**  
   Form 107 Q4 requires **gross** income (before deductions). Net business income belongs on **Schedule I**. Do not mix them. Document both in MASTER_DATA.

6. **Payment-type checkboxes** (`check credit card 1`, etc.) often only list `/no`. Force `/yes` and overlay an X.

7. **Parts 4–9 “No” answers** follow the same parent/child pattern. Set every main question’s `/no` child and overlay X marks across those pages in one pass.

### Process rule (new)
**Before writing any values on a new form:**
1. Read this entire procedures file.
2. Map every checkbox widget (parent name, states, Rect).
3. Decide which legal/judgment items will be left blank for the clinic.
4. Plan overlay coordinates for any field that has failed to render on prior forms.

### Form 107 specific quirks
- Q5 “Yes” is under parent `check3` (not `check5`). `check5` is the No box.
- Year labels for 2024/2025 may need a text overlay (`Year from 4b Debtor1` fields).
- Q6 has two branches ($8,575 vs $600 threshold). Leave both blank when the classification is uncertain.
- Business section is on pages 11–12 (`Business Name 27a`, `check Sole Proprietor 27`, `check LLC 27`).

---

## AUTO-LOAD RULE (effective July 31, 2026)

Every time work begins on any bankruptcy form PDF:

1. **Read** `/home/workdir/artifacts/PDF_FORM_FILLING_PROCEDURES.md` first.
2. **Read** the relevant sections of `MASTER_DATA.md` for the numbers to use.
3. **Check** `QUESTIONS_FOR_CLINIC_LAWYERS.md` for any item that must stay blank.
4. Only then begin field mapping and filling.

Do not wait for the user to say “apply lessons learned.” This is now the default starting procedure.


---

## CRITICAL FAILURE MODE (discovered Aug 1, 2026)

### What happened
When Form 107 was rebuilt to change Q6 (primarily business / remove Truist), overlay X marks were only re-applied to pages 1–3. Pages 4–12 relied solely on checkbox `/AS` field states.

**Result:** In some PDF viewers and on print, answers appeared to stop after Question 6 even though field values existed in the PDF.

### Why self-evaluation missed it
1. `pdftoppm` often renders form-field appearance states, so intermediate previews looked checked.
2. Review only spot-checked pages 1, 2, 3, and 11 — not a full page-by-page audit of every No after Q6.
3. The delivered file was not compared page-by-page against a checklist of required marks.

### New mandatory rules
1. **Every checkbox that must print gets a reportlab “X” overlay at its Rect coordinates** — never rely on `/AS` alone for print reliability.
2. **After any rebuild, audit EVERY page** that should have marks, not just the pages that changed.
3. **Checklist before claiming success:** For Form 107, confirm visible marks on Q1–Q3, Q4–Q5, Q6, Q7–Q26 Nos, Q27 LLC, Q28–Q30 Nos.
4. **If a section is rebuilt, re-apply overlays to the entire form**, not only the changed pages.


---

## PRE-DELIVERY CHECKLIST (mandatory before telling the user a form is ready)

Complete every item. Do not skip.

1. [ ] Procedures file was read at the start of this form session.
2. [ ] Started from a **fresh blank** official PDF (not a prior filled version).
3. [ ] Every checkbox that must appear has a **reportlab X overlay** at its Rect (not `/AS` alone).
4. [ ] If any page was rebuilt, **overlays were re-applied to the entire form**.
5. [ ] The **exact file to be delivered** was rendered with `pdftoppm`.
6. [ ] **Every page** of that rendered file was inspected (not only changed pages).
7. [ ] A written checklist of required answers was compared page-by-page to the images.
8. [ ] Court / district, debtor name, and case caption fields verified on page 1.
9. [ ] Any item left blank for the clinic is noted on the form and in QUESTIONS_FOR_CLINIC_LAWYERS.md.
10. [ ] Only after steps 1–9 pass may the file be presented as ready to print.

### Form 107 specific checklist
- [ ] Q1 Not married
- [ ] Q2 Yes + prior address + dates
- [ ] Q3 No community property
- [ ] Court: Eastern District of Virginia
- [ ] Q4 Yes + wages 2026 + business 2025/2024 + year labels
- [ ] Q5 Yes + SS split by year (2026 / 2025 / 2024)
- [ ] Q6 No primarily consumer + No $8575 path + no Truist list
- [ ] Q7–Q26 all No (visible X)
- [ ] Q27 Yes + LLC member + name + McLean address + EIN + dates + Inactive
- [ ] Q28–Q30 No if applicable


### Court district field on Form 107 (discovered Aug 1, 2026)
`Bankruptcy District Information` is a **choice field (`/FT /Ch`)**, not a text field.
It has 95 dropdown options. The correct value is option index 86:
`"Eastern District of Virginia"`

Set it with:
```python
annot[NameObject("/V")] = TextStringObject("Eastern District of Virginia")
annot[NameObject("/I")] = ArrayObject([NumberObject(86)])
```
Do **not** try to overlay "Eastern" and "Virginia" into the underline blanks — the field is a single dropdown that displays the full district name.


---

## PROBLEM → SOLUTION INDEX (callable lookup — Aug 1–8, 2026; multi-line text lesson added Aug 8)

**Use this section when a specific symptom appears.** Match the symptom, apply the solution. Do not invent a new approach until these have been tried.

This index covers lessons from **Form 101, Form 108, Schedule A/B, Schedule C, Form 107, Schedule E/F, and Schedule J (Form 106J)**.  
Also apply the standing sections above: CORE PROBLEMS, CORRECT PROCEDURE (Steps 1–7), THINGS THAT DO NOT WORK, AUTO-LOAD RULE, STABLE PLATFORM RULE, SCHEDULE E/F LESSONS, and PRE-DELIVERY CHECKLIST — those are always in force.

### Symptom: Text will not sit in blank underlines on a court / district line
**Cause:** The field is often a **choice field (`/FT /Ch`)**, not a free-text field.  
**Solution:**
1. Inspect field type: `annot.get("/FT")` — if `/Ch`, list `/Opt`.
2. Set the matching option string and index:
```python
from pypdf.generic import NameObject, NumberObject, TextStringObject, ArrayObject
annot[NameObject("/V")] = TextStringObject("Eastern District of Virginia")
annot[NameObject("/I")] = ArrayObject([NumberObject(86)])  # index from /Opt
```
3. Never overlay “Eastern” and “Virginia” into the underlines when a choice field exists.  
**Discovered on:** Form 107 header (Aug 1, 2026).

### Symptom: Stray / residual text appears outside the form box after overlay attempts
**Cause:** Failed coordinate overlays from earlier passes remain in the page content stream. Whiteout often fails because later field appearances or stacked merges re-expose the text.  
**Solution:**
1. **Do not keep patching.** Discard the polluted file.
2. Rebuild from a **fresh blank official PDF** in one clean pass.
3. Apply only the correct method (choice field, named field, or measured overlay) — never trial overlays that might leave residual text.
4. Verify the right margin is empty after render.  
**Discovered on:** Form 107 residual “Virginia” (Aug 1, 2026).

### Symptom: Residual content still visible in a region after a white-out attempt (polluted region)
**Includes:**  
- New text stacked on still-visible old text (truncated or otherwise)  
- Residual glyphs remaining after a white-out, even with no new text yet written  
- Only partial erasure (last few characters still show)  
- White-out of wrong size, position, opacity, or color so old content shows through  
- Multiple failed white-out layers creating a muddy or gray region  
- New text written next to (not strictly on top of) uncleared residual content  

**Cause:** Prior content stream was not fully cleared before new content was written (or before the region was declared clean).  

**Solution:**
1. Stop. Do not add another layer.
2. Measure the full bounding box of the polluted region from a high-resolution render (include every residual glyph).
3. Apply one generous white-out rectangle that completely covers every residual pixel.
4. Only after the region is visually clean, write the new text once at the correct size and position.
5. Re-verify the changed region and one previously good control region.

**on_failure:** If two clean white-out attempts still leave residue (or if free-hand placement on a blank introduces new layout errors), switch to page-level blank swap (STABLE PLATFORM rule 7) for that page only, placing all content at coordinates measured from the last known-good visual of the same form. Then re-verify. If still not verified after the blank-swap attempt, escalate to human.

**Discovered on:** Schedule C description fields (Aug 14, 2026). Failure occurred because the HARD PRE-FLIGHT GATE was skipped. Broader class written so related residual/pollution problems trigger the same repair path. on_failure added Aug 14 after synthesis of Perplexity/Claude/Google recommendations.

### Symptom: Values exist in field `/V` but do not print / do not show in Preview
**Cause:** Appearance state (`/AS`) not set, or appearance stream never generated.  
**Solution:**
1. Walk every widget; set `/AS` and parent `/V` from available `/AP/N` states.
2. **Also** draw a reportlab “X” (or the text) at the widget Rect — belt-and-suspenders.
3. Never rely on `/AS` alone for print reliability.  
**Discovered on:** Form 101 Q11, Schedule A/B, Form 107.

### Symptom: Debtor 1 (or shared name) header appears doubled / overlapping on pages 2+ while page 1 is clean
**Cause:** The shared text field (`Debtor 1`) already generates a working appearance stream on every page. Adding a reportlab name overlay on top of that appearance produces two copies of the name in (almost) the same location. Page 1 often looks clean because the overlay was never applied (or missed) there.
**Solution (mandatory order):**
1. **First** set the field value only (`update_page_form_field_values` + `NeedAppearances=True` if needed). Do **not** add any name overlay yet.
2. Render every page and inspect the name header region with OCR / pixel check.
3. If the pure field appearance is already complete and single on **all** pages → stop. Deliver that version. (This is what worked on Schedule J / Form 106J, Aug 8 2026.)
4. Only if a later page’s name is missing or incomplete may you then white-out that specific rectangle and apply **one** clean reportlab overlay. Never stack an overlay on top of an already-rendering field appearance.
5. After any overlay, re-check that page 1 (and other previously clean pages) did not acquire a second copy.
**Rule of thumb:** Treat multi-page shared text fields the opposite of checkboxes — prefer pure field appearance first; overlay is the exception, not the default.
**Discovered on:** Official Form 106J Schedule J pages 2–3 (Aug 8, 2026). Applies to any multi-page official form that re-uses a shared Debtor 1 / name header field.

### Symptom: Long multi-line explanation text looks complete in Preview but truncates (or garbles) when printed
**Cause:**  
1. pypdf / the form writes a static appearance stream (`/AP`) that often contains only the first line of a long paragraph.  
2. Preview (and most viewers) dynamically regenerate a full multi-line display, so the screen looks correct.  
3. Print engines use the static incomplete `/AP` → only the first line prints.  
4. Stacking a reportlab overlay *on top of* a still-active field appearance produces double / overlapping / garbled text on screen and in print.
**Solution (mandatory order for any long “Explain here”, “Specify”, or narrative field):**
1. Do **not** rely on the form field’s own appearance for paragraphs longer than one line.
2. Clear the field value (`""`) **and** delete the widget’s `/AP` (and parent `/AP` if present) so the field draws nothing.
3. Draw a solid white rectangle over the exact field Rect.
4. Draw the full paragraph as pure page-content text (reportlab, word-wrapped to the Rect width, appropriate font size and leading).
5. Turn `NeedAppearances` off (or leave it false) so the viewer cannot re-generate a competing appearance.
6. Verify by rendering the page **and** by Print Preview / actual print — both must show the complete clean paragraph.
**Rule:** For any multi-line narrative text, the printable version must be pure page content, not a form-field appearance.
**Discovered on:** Official Form 106J Schedule J line 24 (Aug 8, 2026). Applies to every official form that has an “Explain here”, “Specify”, or long free-text box.

### Proactive rule — Decide appearance strategy before writing any text field (Aug 8, 2026)
**Before writing a value into any text field that must print correctly, choose one strategy and stick to it:**

**Strategy A — Trust the form field**  
Set `/V` only. Render and inspect. If the number or text appears clean and complete on every page → stop. Do not add an overlay.

**Strategy B — Pure page content (required for long paragraphs and for any field that previously truncated or doubled)**  
1. Clear the field value (`""`).  
2. Delete the widget’s `/AP` (and parent `/AP` if present).  
3. Draw a white rectangle over the field Rect.  
4. Draw the text/number **once** as pure page content (reportlab), placed at the **exact center of the field’s `/Rect`**.  
5. Leave `NeedAppearances=False`.

**Never do both.** Setting a field value *and* overlaying the same text without first killing the appearance is the exact sequence that produces double numbers / overlapping text (seen on Form 106Sum line 5 and Schedule J line 24).

**Critical placement rule (Aug 8, 2026 — Form 122A-1):**  
Always extract the field’s `/Rect` and place the text at its geometric center. Never use approximate visual guesses from screenshots. Approximate coordinates produce floating/misplaced numbers. Exact Rect centers produce correct placement on the first try. This rule applies even when internal field names are “undefined_N” — the rectangles remain accurate. Use the **same** exact-Rect method on every page of the form (do not mix methods).

This decision is made at the start of filling any text field, not after a problem appears.

### Proactive gate — Rect inventory before any Strategy B overlay (Aug 8, 2026)
**Before drawing any pure-page-content number or text on a new form (or a new page of a form):**
1. Dump every text-field `/Rect` on that page.
2. Map each amount box to its line number / label.
3. Place every value at the geometric center of its own Rect in a **single pass**.
Never begin placing numbers from approximate screenshot guesses. This gate exists because approximate placement on Form 122A-1 page 1 produced floating numbers; the same form’s page 2 (exact Rects) was correct on the first try.

### Proactive gate — Header completeness before body numbers (Aug 8, 2026)
**Before filling any income, expense, or claim amounts:**
1. Confirm Debtor 1 name is correct on every page that shows it.
2. If the form has a court / district field, confirm it is set (choice field or correct text).
3. Confirm marital / filing-status checkboxes (or equivalent) are set.
Only after the header is clean may body numbers be placed. This prevents the recurring pattern of a finished body with a blank district field.

### Symptom: Provisional numbers (bank balances, YTD pay, etc.) will change before filing
**Rule (light):**  
Record the provisional value in MASTER_DATA with the note “provisional — update day before filing.”  
On the form itself, fill the best current number.  
Do not invent a special visual mark. The handoff and MASTER_DATA are the control system.  
**Discovered on:** Schedule A/B cash and bank balances; Schedule I wages.

### Symptom: Cross-form totals must match
**Before locking Form 106Sum or Form 122A-1 (or any summary that copies another form’s total):**  
Verify these equalities and fix any mismatch before delivery:
- Schedule I line 12 = Form 106Sum line 4  
- Schedule J line 22c = Form 106Sum line 5  
- Form 122A-1 historical CMI is consistent with the income story on Form 107 / Schedule I  
This is a short pre-delivery check, not a full re-audit of every schedule.

### Symptom: Answers “stop” after a mid-form question after a rebuild
**Cause:** Overlays were re-applied only to changed pages; later pages lost visible marks.  
**Solution:**
1. After any rebuild, re-apply **all** overlays to the **entire form**.
2. Full page-by-page visual audit of the exact delivery file before claiming success.  
**Discovered on:** Form 107 after Q6 change (Aug 1, 2026).

### Symptom: Multi-year income (or similar) all lands under one year row
**Cause:** Wrong field slots used (e.g. 5a/5b/5c are three rows under *current* year; last year starts at 5d; year-before at 5g).  
**Solution:**
1. Map every year-row field name and Rect *before* filling.
2. Put current-year data in the current-year slots only; last year in last-year slots; etc.
3. Clear unused rows explicitly to empty string.
4. Verify visually that each amount sits under the correct year heading.  
**Discovered on:** Form 107 Q5 Social Security (Aug 1, 2026).

### Symptom: Checkbox parent name does not match the question number
**Cause:** Official forms reuse parent names (e.g. Q5 Yes is under parent `check3`, not `check5`).  
**Solution:** Always inspect parent `/T` and `/AP/N` states per widget; never assume checkN maps to Question N.  
**Discovered on:** Form 107 Q5.

### Symptom: Legal judgment call (consumer vs business debts, exemption statute, etc.)
**Solution:** Leave blank; note on form and in QUESTIONS_FOR_CLINIC_LAWYERS.md. Do not guess.  
**Pattern used on:** Schedule C statutes, Form 107 Q6 (then resolved as primarily business ~60/40 with clinic note retained for confirmation).

### Symptom: Unsure whether to use gross or net income
**Rule:** Form 107 Q4 = **gross**. Schedule I = monthly income suitable for budgeting (often closer to net take-home context). Document both in MASTER_DATA.  
**Discovered on:** Form 107 income research (July 31, 2026).

---


### Symptom: Named field accepts a value but the wrong visual slot fills (or none)
**Cause:** Field names do not always map to the first/visible blank the user sees. Example: Schedule A/B `Year`/`Make`/`Model` control later vehicle rows, not the first entry.
**Solution:**
1. Render the blank page; identify the visual slot that must be filled.
2. Map that slot to an actual field Rect — or confirm there is no named field.
3. If no usable named field for that slot, use a measured reportlab overlay.
4. Never assume the first-named field controls the first visual row.
**Discovered on:** Schedule A/B vehicle 3.1 (July 30, 2026).

### Symptom: macOS Preview fails or shows blank pages after setting NeedAppearances
**Cause:** `NeedAppearances=True` is unreliable on official bankruptcy forms.
**Solution:** Do not set NeedAppearances. Force widget `/AS` + parent `/V` and use reportlab X/text overlays instead.
**Discovered on:** Form 101 (July 24, 2026); confirmed on Schedule A/B.

### Symptom: Spaces in text become `#20` or text corrupts
**Cause:** Using `NameObject` for values that contain spaces.
**Solution:** Always use `TextStringObject` for any text that may contain spaces.
**Discovered on:** early form fills (July 2026).

### Symptom: Debtor 2 column still has data on a solo filing
**Cause:** Shared field names or bulk updates fill both columns.
**Solution:** After any fill, sweep every Debtor 2 field and blank it. This is a solo case.
**Discovered on:** Form 101; permanent rule for all forms.

### Symptom: Name/header on pages 2+ does not update from page-1 field
**Cause:** Shared name fields often do not propagate appearance across pages.
**Solution:** Overlay debtor name on each page header with reportlab when the shared field fails to show.
**Discovered on:** Form 101 pages 2–9 (July 24, 2026).

### Symptom: First checkbox attempt looks correct in field dict but not when printed
**Cause:** Parent `/V` set without setting every child widget `/AS`.
**Solution:** Walk every annotation; set both widget `/AS` and parent `/V` from `/AP/N` states; always add reportlab X at Rect.
**Discovered on:** Form 101 Q11 (July 24, 2026) — resolved by clean rebuild + full widget walk.

### Symptom: Provisional numbers (bank balances, YTD pay) will change before filing
**Solution:** Put current best numbers on the form; flag in MASTER_DATA as provisional; update the day before filing. Do not block form completion.
**Discovered on:** Schedule A/B cash/bank; Form 107 Harris Teeter YTD (July 30–31, 2026).

### Symptom: Form depends on another form that is not done yet (e.g. Summary needs I and J)
**Solution:** Switch to an independent form that does not need the missing totals. Do not invent placeholder totals that will conflict later.
**Discovered on:** Form 106Sum deferred until Schedule I/J (July 30, 2026).

### Symptom: Page 2 (or early page) is correct; continuation pages show the same error class (X drift, double X, misaligned checks)
**Cause:** Different procedures or coordinate systems were used for continuation pages.
**Solution:** Do not invent per-page visual patches. Identify the procedure that made the good page correct. Repeat that exact procedure on every continuation page with unique data only. Prefer rebuilding continuation pages from the blank form using the good page’s field-rectangle method.
**Discovered on:** Schedule E/F pages 3–6 (Aug 3, 2026). See SCHEDULE E/F LESSONS.

### Symptom: Entry numbers doubled or stacked in left claim boxes (“4.1” over “4.1”, “4414”)
**Cause:** Number written on top of form-field appearance or prior overlay; or full flatten re-stacked numbers.
**Solution:** Whiteout the box; write a single clean number; optionally redraw border. After any full-document flatten, re-check entry numbers on page 2 and continuation pages.
**Discovered on:** Schedule E/F (Aug 3, 2026).

### Symptom: Part 3 has “Related to:” text, name above Name line, or scattered checks
**Cause:** Patching a polluted Part 3 page instead of using field geometry from blank.
**Solution:** Rebuild Part 3 page from blank form Part 3 page. Name / Street / City only. No “Related to:” text — Line ___ is the link. Last 4 from the Part 2 claim that Line references. Assemble into baseline keeping good pages. Cross-check Line + last4 before delivery.
**Discovered on:** Schedule E/F page 7 (Aug 3, 2026).


---

### Symptom: Official blank has red Print / Save As / Reset buttons that print or show in Acrobat
**Cause:** The official U.S. Courts AcroForm blank includes push-button widgets (`/FT /Btn` with flag bit 17 / 65536 set). These are form actions, not content the debtor fills. They print or remain visible unless removed.
**When this applies:** Only when the product fills an official blank (Form 121, and any future official-blank filler). Rule 9009 redraws (schedules, Form 106Dec as drawn by `draw_form_106Dec`) never contain these buttons.
**Solution (proven on Form 121, Dec 15 2026):**
1. After writing the allowed fields, walk each page's `/Annots`.
2. For each widget, resolve `/FT` and `/Ff` by walking `/Parent` if the widget itself has none. If the widget's own flags are 0, take `/Ff` from the parent.
3. Drop the widget if `/FT == /Btn` and `(int(flags) & 65536)`.
4. Also drop matching fields from the AcroForm `/Fields` array.
5. Use `NameObject` / `ArrayObject` so pypdf accepts the reassignment.
6. Read back and confirm the critical widgets (e.g. SSN) are still on the page by walking `/Parent` to build the full dotted name.
**Do not:** Remove checkboxes (button flag not set) or text fields. Do not invent a browser print call. The PDF is the final product; the user’s printer app does the printing.
**Checked 16 Dec 2026:**
- EDVA Cover Sheet (`cscredit_blank.pdf`): 10 fields, one of them a checkbox. No push-button widgets. No removal needed.
- Form 106Dec: product uses Rule 9009 redraw (`draw_form_106Dec` from sequence). Official blank has the four buttons; they do not affect the product.
**Discovered on:** Form 121 (Dec 15 2026). Pattern recorded so the next official-blank filler does not repeat the trial rounds.

## CLEAN-REBUILD RULE (mandatory when overlays go wrong)

If any of the following is true, stop patching and rebuild from blank:

- Residual text appears outside intended fields
- Whiteout fails to remove stray marks after two attempts
- Multiple failed coordinate experiments have been merged into the same PDF
- A mid-form logic change (e.g. Q6 Yes→No) requires removing prior content

**Clean rebuild procedure:**
1. Start from the official blank PDF only.
2. Set all text fields in one pass.
3. Set all choice fields (dropdowns) by option value + index.
4. Walk every checkbox widget; force `/AS` + parent `/V`.
5. Apply reportlab X overlays for **every** required mark on **every** page in one overlay pass.
6. Save once.
7. Run the full PRE-DELIVERY CHECKLIST on the exact delivery file.

---

## FORM 107 SUCCESS PATTERN (Aug 1, 2026 — verified print)

What produced the correct printable Form 107:

1. Fresh blank `form_107_blank.pdf`
2. Text fields via `update_page_form_field_values`
3. Court via choice field option 86 = `"Eastern District of Virginia"` (no text overlay)
4. Q5 SS in slots 5a / 5d / 5g only (14,139 / 23,580 / 22,862) with year labels 2025 and 2024
5. Q6 = No primarily consumer; no Truist payment list
6. Checkbox walk + reportlab X on all required marks, all 12 pages
7. LLC member + name + EIN 272665985 + Inactive note
8. Full visual audit of delivery file before handoff

**Do not reintroduce court text overlays on this form.**

---

## WHEN A NEW FORM STARTS — AUTOMATIC SEQUENCE

1. Read this entire file (PDF_FORM_FILLING_PROCEDURES.md).
2. Scan the PROBLEM → SOLUTION INDEX for symptoms likely on this form type.
3. Inspect field types on the blank (`/Tx`, `/Btn`, `/Ch`).
4. Map checkboxes and year/slot fields before writing values.
5. Fill from blank in one clean pass.
6. Overlay X marks for every required checkbox.
7. Run PRE-DELIVERY CHECKLIST.
8. Append any new quirks discovered to this file before ending the session.


---

## STABLE PLATFORM RULE (mandatory — Aug 2, 2026; clarified Aug 3, 2026)

**Do not rebuild the whole form to fix one thing.**

1. **Baseline is sacred** — The last PDF the user accepted (or the last version with verified-good regions) is the only base for *good pages*. Never discard a good page to re-derive it.

2. **Change list is explicit** — Name every remaining defect (page + region + what is wrong). Do not mix unrelated fixes.

3. **One region = one surgical patch** — Whiteout only that rectangle; draw only the correction; leave every other coordinate and page untouched.

4. **Multiple changes = ordered independent patches** on the same baseline. Batch only when regions do not overlap.

5. **Verify after each patch** — Check the changed region AND one previously good control region (especially page 2 Offset X and entry numbers). Only then promote to the new baseline.

6. **Full-document rebuild is last resort** — Use only when the baseline itself is broken (shared page objects, missing pages, wrong form version).

7. **Page-level blank swap is allowed** — If a single page/section has never been correctly filled and is polluted (e.g. Part 3), rebuild *that page only* from the blank form’s matching page, then assemble into the baseline. Keep all good pages untouched. This is not a full rebuild.

8. **After any full flatten, re-check control pages** — Flattening the whole PDF can reintroduce defects on previously good pages (e.g. doubled entry numbers on page 2). Always re-verify control regions after flatten.

**Why this exists:** Full rebuilds re-derived coordinates and repeatedly broke name placement, page numbers, City/State/ZIP, and Other.Specify text that were already correct.

**Mechanism:** baseline PDF → named defects → surgical overlay patches (or page-level blank swap) → visual verify including control pages → new baseline.

---

## SCHEDULE E/F LESSONS (Aug 1–3, 2026 — callable)

### Continuation-page drift (same error class on pages after a good page)

**Symptom:** Page 2 (or any early page) is correct. Continuation pages show the same class of error (X drift left, double X, entry-number doubling, misaligned checkboxes).

**Cause:** Different coordinate systems or different procedures were used for continuation pages vs the good page. Visual “defects” are symptoms of procedural divergence, not unique layout problems.

**Solution (mandatory when this pattern appears):**
1. Do **not** invent per-page coordinate patches from user screenshots of the bad pages.
2. Identify the exact procedure that produced the good page (field-rectangle geometry, whiteout size, X placement method).
3. **Repeat that same procedure** on every continuation page, with unique claim data only.
4. Prefer rebuilding continuation pages from the blank form’s continuation page using the good page’s field-rectangle method over stacking more overlays on a polluted continuation page.

**User signal:** When the user says they will not describe the visual problems because the issue looks procedural, treat that as an instruction to replicate the good page’s procedure rather than chase defect lists.

**Discovered on:** Schedule E/F pages 3–6 Offset No / Other X (Aug 3, 2026).

### Entry-number doubling in left claim boxes

**Symptom:** Boxes show “4.1” over “4.1”, “4414”, or similar stacked digits.

**Cause:** Entry number written on top of a form-field appearance stream or a prior overlay without clearing the box first. Full-document flatten can also re-stack numbers on previously clean pages.

**Solution:**
1. Whiteout the entire entry box rectangle.
2. Write a single clean number (e.g. “4.1”).
3. Optionally redraw a thin box border.
4. Never stack a second number on an uncleared box.
5. After any full-document flatten, re-check entry numbers on page 2 and continuation pages.

**Discovered on:** Schedule E/F continuation pages, then page 2 after a later flatten (Aug 3, 2026).

### Part 3 (Others to Be Notified) from blank page

**Symptom:** Part 3 left column has “Related to:” text, name above the Name line, City on wrong line, or checks scattered.

**Solution:**
1. Start from the blank form’s Part 3 page (not the damaged filled page).
2. Place Name / Street / City-State-ZIP only on the official field lines.
3. Do **not** write “Related to:” explanatory text — the Line ___ field is the link to Part 2.
4. Set Line ___ and check Part 2 only.
5. Fill Last 4 digits of account number from the Part 2 claim that Line references.
6. Assemble: keep good pages from baseline; replace only the Part 3 page.
7. Before delivery: cross-check every Part 3 Line and last-4 against the Part 2 claim table.

**Discovered on:** Schedule E/F page 7 (Aug 3, 2026).

### Part 2 ↔ Part 3 cross-check (before delivery)

**Rule:** For every Part 3 agency entry, confirm:
- Line N.N points to the correct Part 2 claim
- Last 4 digits match that Part 2 claim’s account last 4
- Agency is the one documented in MASTER_DATA for that debt

When one agency collects on multiple accounts (e.g. ARSI on several AmEx, Tenaglia on two Chase), one Line primary is acceptable; document the choice in MASTER_DATA if needed.

### Pre-fill gates that reduce E/F risk without harming simpler forms (Aug 8, 2026)

These four rules are written for multi-claim / multi-page forms (E/F is the prototype). On simple single-page forms they are simply skipped.

1. **Data table before PDF**  
   Before touching the blank form, lock a simple table:  
   Claim # | Creditor name | Amount | Last-4 | Part 3 Line (if any)  
   Geometry comes only after the data table is confirmed.  
   Prevents the most common non-visual failure: wrong last-4 or wrong Line ___ link.

2. **Lock the claim-block procedure after the first good block**  
   Once the first claim block on page 1 or 2 is visually perfect, write one sentence that records the exact method used (field update vs overlay, whiteout size, font, X size, leading).  
   Every later claim block and every continuation page must use that exact sentence.  
   No “small improvements” mid-form.

3. **Do not start continuation pages until pages 1–2 are accepted**  
   Fill and visually lock pages 1–2 first. Only then open continuation pages.  
   Prevents the classic cycle of fixing page 5 and discovering page 2 has drifted.

4. **Part 3 is a separate mini-project**  
   Treat Part 3 as its own form: start from the blank Part 3 page, fill it with the data table, cross-check every Line ___ and last-4 against the Part 2 claims, then assemble.  
   Never try to patch a polluted Part 3 page that already contains “Related to:” or mis-aligned names.

### E/F first-pass experiment findings (Aug 8, 2026)

**Hypothesis tested:** Accumulated rules should produce a clean Schedule E/F on the first pass.  
**Result:** Hypothesis failed. Data discipline worked; multi-page claim geometry did not.

**What worked on first pass**
- Data table before PDF + MASTER_DATA match check
- Header district field
- Part 3 agency data and Line/last-4 cross-links (when treated as mini-project)
- Exact-Rect placement on the blank’s native claim slots (pages 3–4)

**What failed on first pass (independent of continuation collision)**
- Part 1 “No” / Part 2 “Yes” checkboxes left unchecked
- Debtor 1 name missing on early pages
- “Debtor 1 only” and “Offset No” never set on claim blocks
- Left-side entry numbers incomplete or wrong sequence
- Part 4 totals placed outside the form boxes
- Page numbers missing in bottom-right corners

**Open hard problem (not yet solved)**  
How to generate clean extra Part 2 continuation pages without field-name collision and without pure-overlay degradation. Until this is solved, E/F cannot be a push-button form. Keep the prior official fill (`schedule_ef_filled_aug1_official.pdf`) as the filing baseline.

**Implication for a future “data-in → PDF-out” tool**  
E/F is not ready. Simpler forms (101, D, H, G, I, J, 106Sum, 122A-1, 108) are much closer. Do not attempt a general tool until continuation pages are solved and the checkbox/header gates fail closed automatically.
