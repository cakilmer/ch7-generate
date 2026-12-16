# Form 101 edge-case provisions (6 Nov 2026)

These three checks stay in force while Form 101 is completed (including low-frequency conditionals) and while every later form is added. They prevent the schema-grain, conditional-coupling, and completeness-gate risks of finishing one form fully before the next.

Load this file with packet_spec_v1 on any questionnaire work.

## Check 1 — Stable and extensible answer_ids

- Once an `answer_id` appears in `answers.schema.json` and `questions.yaml`, it is permanent. Never rename it.
- When a later form needs more detail on the same fact, add a sibling field under the same parent (example: `prior_cases.items[].sofa_detail`). Do not create a new root id for the same fact.
- One `answer_id` may list multiple `{form, line}` targets in `form_line_map.json`. Adding a later form is an append.
- Schema stays `additionalProperties: false`. New fields must be declared; nothing is invented at runtime.

## Check 2 — Conditionals are “show when relevant,” not “Form 101 owns this”

- The controlling question is a fact with its own `answer_id` (example: `debtor.other_names.answer`).
- Every dependent field uses a `when:` expression on that fact (`when: debtor.other_names.answer == yes`), never a form name.
- The same `when:` may be reused by any later form that needs the list.
- If a later form can introduce the fact independently, give it its own controlling `answer_id` that can also satisfy the same `when:`. Do not make Form 101 the only door.
- In the HTML, conditionals are show/hide on the controlling answer (the existing `CONDITIONALS` array). No form-specific ownership is encoded.

## Check 3 — Completeness gate is per-form

- `completeness.yaml` already has `per_form:`. Keep it.
- A form’s `required` and `conditional` lists contain only the answer_ids that form itself prints.
- A “not-yet-reviewed” state on a Form 101-only edge case does not appear in another form’s list and therefore does not block that form.
- Global rules (missing ≠ No, sworn_yn not-yet-reviewed blocks the form it is required for, etc.) are applied per form against that form’s own sets.
- Generation of any single form checks only that form’s completeness entry. A failed form produces no PDF; other forms are unaffected.

## Practical gate before adding any new edge-case field

1. Does an `answer_id` for this fact already exist? If yes, reuse it and only add a `targets` entry or a sibling field.
2. Is the `when:` written against a fact, not a form name?
3. Does the new field appear only in the forms’ `per_form` entries that actually print it?

If any answer is no, stop and fix the spec before touching the HTML.

## Current Form 101 edge-case status (6 Nov 2026)

HTML `ch7_private_questionnaire_form101_v1.html` already embeds the 66-question core (names, addresses, other names, EINs, prior/related cases, sole prop, hazard, counseling, pro se declarations, etc.).

Remaining asked low-frequency / judgment fields not yet in the HTML (already in questions.yaml and completeness.yaml Form 101):

- `judgments.debt_character` (Form 101 line 16 — primarily consumer / business / neither)
- `judgments.debt_character_16c_text` (conditional on 16c)
- `judgments.funds_available` (Form 101 line 17)
- `preparer.paid_non_attorney` (sworn; also targets Form 107 and Form 106Dec — ask once)

Headers, line 13, line 18–20 buckets, and `counseling.within_180_days` are math/copy, not asked.
