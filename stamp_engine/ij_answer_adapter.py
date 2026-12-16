"""Questionnaire answer_ids -> render_9009.py keys for Schedule I (106I) and Schedule J (106J).

Pure renaming. No amounts are computed and no defaults are filled in: a missing
questionnaire answer stays missing, so the renderer still refuses to draw it as $0.00.

Usage:
    from ij_answer_adapter import adapt_ij
    render_answers, unmapped = adapt_ij(questionnaire_answers)
    # render_answers is a copy of the input with the renderer keys added.
    # unmapped lists questionnaire keys that are present with a value but that
    # the renderer has no place for (review these; they are not drawn).
"""

# ---------------------------------------------------------------- Schedule I
# One-to-one renames. Money lines 4, 6, 7, 9, 10 and 12 are computed by the
# renderer from 106I_sequence.json formulas and are not read from answers.
I_MAP = {
    # Part 1
    "sched_i.debtor.occupation":                       "i.occupation",
    # Part 2 (Debtor 1 column)
    "sched_i.debtor.gross_wages":                      "i.line_2",
    "sched_i.debtor.overtime":                         "i.line_3",
    "sched_i.debtor.ded_tax_medicare_ss":              "i.line_5a",
    "sched_i.debtor.ded_mandatory_retirement":         "i.line_5b",
    "sched_i.debtor.ded_voluntary_retirement":         "i.line_5c",
    "sched_i.debtor.ded_retirement_loan":              "i.line_5d",
    "sched_i.debtor.ded_insurance":                    "i.line_5e",
    "sched_i.debtor.ded_domestic_support":             "i.line_5f",
    "sched_i.debtor.ded_union_dues":                   "i.line_5g",
    "sched_i.debtor.ded_other":                        "i.line_5h",
    "sched_i.debtor.ded_other_specify":                "i.line_5h_specify",
    "sched_i.debtor.net_rental_business":              "i.line_8a",
    "sched_i.debtor.interest_dividends":               "i.line_8b",
    "sched_i.debtor.family_support_received":          "i.line_8c",
    "sched_i.debtor.unemployment":                     "i.line_8d",
    "sched_i.debtor.social_security":                  "i.line_8e",
    "sched_i.debtor.other_gov_assistance_cash":        "i.line_8f",
    "sched_i.debtor.other_gov_assistance_cash_specify": "i.line_8f_specify",
    "sched_i.debtor.pension_retirement":               "i.line_8g",
    "sched_i.debtor.other_monthly_income":             "i.line_8h",
    "sched_i.debtor.other_monthly_income_specify":     "i.line_8h_specify",
    "sched_i.other_contributions":                     "i.line_11",
    "sched_i.other_contributions_specify":             "i.line_11_specify",
    "sched_i.expect_change":                           "i.line_13",
    "sched_i.expect_change_explain":                   "i.line_13_explain",
    # Read only by draw_form_106J for line 23a (Schedule I's own line 12 is recomputed).
    "sched_i.line12":                                  "i.line_12",
}

# ---------------------------------------------------------------- Schedule J
# Lines 22a, 22c, 23b and 23c are computed by the renderer from
# 106J_sequence.json formulas and are not read from answers.
J_MAP = {
    "j.line1_joint":                       "j.line_1",
    "j.dependents.answer":                 "j.line_2",
    "j.dependents.items":                  "j.dependents",   # list of {relationship, age, lives_with_you}
    "j.others_expenses":                   "j.line_3",
    "j.rent_or_home_ownership":            "j.line_4",
    "j.real_estate_taxes":                 "j.line_4a",
    "j.property_renters_insurance":        "j.line_4b",
    "j.home_maintenance":                  "j.line_4c",
    "j.hoa_condo_dues":                    "j.line_4d",
    "j.additional_mortgage":               "j.line_5",
    "j.electricity_heat_gas":              "j.line_6a",
    "j.water_sewer_garbage":               "j.line_6b",
    "j.phone_internet_tv":                 "j.line_6c",
    "j.utilities_other":                   "j.line_6d",
    "j.utilities_other_specify":           "j.line_6d_specify",
    "j.food_housekeeping":                 "j.line_7",
    "j.childcare_education":               "j.line_8",
    "j.clothing_laundry":                  "j.line_9",
    "j.personal_care":                     "j.line_10",
    "j.medical_dental":                    "j.line_11",
    "j.transportation":                    "j.line_12",
    "j.entertainment":                     "j.line_13",
    "j.charitable":                        "j.line_14",
    "j.life_insurance":                    "j.line_15a",
    "j.health_insurance":                  "j.line_15b",
    "j.vehicle_insurance":                 "j.line_15c",
    "j.insurance_other":                   "j.line_15d",
    "j.insurance_other_specify":           "j.line_15d_specify",
    "j.taxes":                             "j.line_16",
    "j.taxes_specify":                     "j.line_16_specify",
    "j.car_payment_vehicle_1":             "j.line_17a",
    "j.car_payment_vehicle_2":             "j.line_17b",
    "j.installment_other_1":               "j.line_17c",
    "j.installment_other_1_specify":       "j.line_17c_specify",
    "j.installment_other_2":               "j.line_17d",
    "j.installment_other_2_specify":       "j.line_17d_specify",
    "j.support_paid":                      "j.line_18",
    "j.support_others_elsewhere":          "j.line_19",
    "j.support_others_elsewhere_specify":  "j.line_19_specify",
    "j.other_property_mortgage":           "j.line_20a",
    "j.other_property_taxes":              "j.line_20b",
    "j.other_property_insurance":          "j.line_20c",
    "j.other_property_maintenance":        "j.line_20d",
    "j.other_property_hoa":                "j.line_20e",
    "j.other_expenses":                    "j.line_21",
    "j.other_expenses_specify":            "j.line_21_specify",
    "j.line22b":                           "j.line_22b",     # money_optional (Form 106J-2)
    "j.expect_change":                     "j.line_24",
    "j.expect_change_explain":             "j.line_24_explain",
}

# Totals the renderer computes itself from the sequence formulas. Ignored, not reported.
COMPUTED_TOTALS = {
    "sched_i.debtor.line4", "sched_i.debtor.line6", "sched_i.debtor.line7",
    "sched_i.debtor.line9", "sched_i.debtor.line10",
    "j.line22a", "j.line22c", "j.line23c",
}
# Questionnaire keys the renderer has no place for. Listed so nothing is
# dropped silently: if one of these is present with a value, adapt_ij reports it.
NO_RENDERER_TARGET = {
    # No checkbox or field for it in 106I_sequence.json.
    "sched_i.debtor.business_statement_attached",
    # Non-cash assistance (SNAP etc.) is not a Schedule I money line.
    "sched_i.noncash_assistance",
}
# The Debtor 2 / non-filing spouse column is drawn blank by draw_form_106I.
SPOUSE_PREFIX = "sched_i.spouse."


def _has_value(v):
    if v is None:
        return False
    if isinstance(v, str):
        return v.strip() != ""
    if isinstance(v, (list, dict)):
        return len(v) > 0
    if isinstance(v, (int, float)):
        return v != 0
    return True


def _employment_status(raw):
    """Questionnaire may store employed / not_employed; renderer wants 'Employed' / 'Not employed'.
    Anything else is passed through unchanged so the renderer raises on it."""
    s = " ".join(str(raw).replace("_", " ").split()).lower()
    return {"employed": "Employed", "not employed": "Not employed"}.get(s, raw)


def adapt_ij(q):
    """Return (answers_for_renderer, unmapped_keys_with_values)."""
    out = dict(q)

    for src, dst in {**I_MAP, **J_MAP}.items():
        if src in q:
            out[dst] = q[src]

    # Employment status and employer (Part 1, Debtor 1).
    if "sched_i.debtor.employment_status" in q:
        out["i.employment_status"] = _employment_status(q["sched_i.debtor.employment_status"])
    employers = q.get("sched_i.debtor.employers")
    if employers:
        if not isinstance(employers, list):
            raise ValueError("sched_i.debtor.employers must be a list")
        if len(employers) > 1:
            raise ValueError("Schedule I has one employer block; more than one employer needs an attached "
                             "sheet, which is not built. Refusing to adapt.")
        e = employers[0]
        for src, dst in (("name", "i.employer_name"), ("address", "i.employer_address"), ("how_long", "i.how_long")):
            if src in e:
                out[dst] = e[src]

    unmapped = sorted(
        k for k, v in q.items()
        if (k in NO_RENDERER_TARGET or k.startswith(SPOUSE_PREFIX)) and _has_value(v)
    )
    return out, unmapped
