# Gap list — packet_spec_v1 — accepted Claude rewrite (28 Sep 2026 evening)

Grok’s first draft is **replaced**. These four files are Claude’s targeted rewrite, checked into this project:

- answers.schema.json
- questions.yaml
- form_line_map.json
- completeness.yaml

## Fixes accepted

- Schedule I lines match the official blank (1 employment, 2 wages, 3 overtime, 4 gross, 5a–5h deductions, 6–7 computed).
- 122A-1 wages = line 2, alimony = line 3; I and 122A-1 are separate periods.
- Form 107: one sworn answer per Q1–Q28.
- Optional strings use entered | none | not-yet-reviewed.
- Completeness requires what each form prints, not only the first name.
- ssn_or_itin_last4 is exactly four digits.

## Still blocking a just-works packet

1. Official Form 122A-1 **12/19** is now pinned (`form_122A1_official_1219.pdf` / `form_122A1_blank.pdf`, sha256 555618ee…). The old B 22A1 12/14 file is retired as `form_122A1_blank_SUPERSEDED_B22A1_1214.pdf`.
2. Form 106Dec — no official blank in the project; caption still UNVERIFIED.
3. 122A-2 / 122A-1Supp / 103A / 103B / 101A–B / Form 119 — not in v1; completeness BLOCKs those branches.
4. No Rule 9009 renderer or verifier yet.
5. Official Forms 101 and 106C change December 1, 2026.

## Product rules still in force

Rule 9009 redraw. Missing ≠ No. No full SSN stored. Line 16 / exemptions / subsidy / LLC-character stay judgment. Tool does not file.
