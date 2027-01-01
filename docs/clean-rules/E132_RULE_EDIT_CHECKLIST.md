# E132 rule edit checklist: rules 58 and 69 (Increment 18)

Date 2027-01-01. **Nothing here has been applied.** Owner decisions: the 5 mixed oil+cheese lines are planned 40/60 by the split; the edit is applied by the owner in the rule editor.
Background: `E132_RULE_IDS_RESOLUTION.md`. Local ids shown (split = 58, standalone PKO = 69, standalone CHEESE = 39); on production use the rules with the same meaning.

## The two edits
**Rule 69 (standalone PALM KERNEL OIL)**: first clause operator `OR` -> `AND` (so it is the exact complement of the split's 0406 trigger).
**Rule 58 (VEG OIL split)**: third clause `description NOT CONTAINS CHEESE` -> `HSN NOT STARTS WITH 0406 OR description NOT CONTAINS CHEESE`
(a mixed oil+cheese line with a non-0406 HSN now goes to the split; lines the CHEESE rule owns, HSN 0406 + CHEESE, stay out of it).
Rule 39 (standalone CHEESE) is unchanged. Both new expressions pass the rule editor's own validator (no contradictory leaf pairs: the split's CHEESE
test had to be expressed through the HSN because "contains 0406" and "not contains 0406" may not appear together).

### Rule 69, new expression
```json
{
  "operator": "AND",
  "conditions": [
    {
      "operator": "AND",
      "conditions": [
        {
          "field": "HSN",
          "value": "0406",
          "comparator": "NOT_STARTS_WITH"
        },
        {
          "field": "PRODUCT_DESCRIPTION",
          "value": "0406",
          "comparator": "NOT_CONTAINS"
        }
      ]
    },
    {
      "operator": "OR",
      "conditions": [
        {
          "field": "HSN",
          "value": "1513",
          "comparator": "STARTS_WITH"
        },
        {
          "field": "PRODUCT_DESCRIPTION",
          "value": "1513",
          "comparator": "CONTAINS"
        }
      ]
    }
  ]
}
```
### Rule 58, new expression
```json
{
  "operator": "AND",
  "conditions": [
    {
      "operator": "OR",
      "conditions": [
        {
          "field": "HSN",
          "value": "0406",
          "comparator": "STARTS_WITH"
        },
        {
          "field": "PRODUCT_DESCRIPTION",
          "value": "0406",
          "comparator": "CONTAINS"
        }
      ]
    },
    {
      "operator": "OR",
      "conditions": [
        {
          "field": "HSN",
          "value": "1513",
          "comparator": "STARTS_WITH"
        },
        {
          "field": "PRODUCT_DESCRIPTION",
          "value": "1513",
          "comparator": "CONTAINS"
        }
      ]
    },
    {
      "operator": "OR",
      "conditions": [
        {
          "field": "HSN",
          "value": "0406",
          "comparator": "NOT_STARTS_WITH"
        },
        {
          "field": "PRODUCT_DESCRIPTION",
          "value": "CHEESE",
          "comparator": "NOT_CONTAINS"
        }
      ]
    }
  ]
}
```
### Rollback (current expressions)
Rule 69:
```json
{
  "operator": "AND",
  "conditions": [
    {
      "operator": "OR",
      "conditions": [
        {
          "field": "HSN",
          "value": "0406",
          "comparator": "NOT_STARTS_WITH"
        },
        {
          "field": "PRODUCT_DESCRIPTION",
          "value": "0406",
          "comparator": "NOT_CONTAINS"
        }
      ]
    },
    {
      "operator": "OR",
      "conditions": [
        {
          "field": "HSN",
          "value": "1513",
          "comparator": "STARTS_WITH"
        },
        {
          "field": "PRODUCT_DESCRIPTION",
          "value": "1513",
          "comparator": "CONTAINS"
        }
      ]
    }
  ]
}
```
Rule 58:
```json
{
  "operator": "AND",
  "conditions": [
    {
      "operator": "OR",
      "conditions": [
        {
          "field": "HSN",
          "value": "0406",
          "comparator": "STARTS_WITH"
        },
        {
          "field": "PRODUCT_DESCRIPTION",
          "value": "0406",
          "comparator": "CONTAINS"
        }
      ]
    },
    {
      "operator": "OR",
      "conditions": [
        {
          "field": "HSN",
          "value": "1513",
          "comparator": "STARTS_WITH"
        },
        {
          "field": "PRODUCT_DESCRIPTION",
          "value": "1513",
          "comparator": "CONTAINS"
        }
      ]
    },
    {
      "field": "PRODUCT_DESCRIPTION",
      "value": "CHEESE",
      "comparator": "NOT_CONTAINS"
    }
  ]
}
```

## Verified before applying (read-only; `evidence/e132_rule_edit_design.py`, `evidence/e132_rule_edit_planner_preview.py`)
All 814 real E132 import lines, classified by which of rules 58/39/69 match:
| | before | after |
|---|---|---|
| no rule | 682 | 682 |
| 69 only | 104 | 99 |
| 58 only | 0 | 33 |
| 58 and 69 (overlap) | **28** | **0** |
33 lines change class: 28 stop matching the redundant rule 69 (still planned by the split) and 5 (HSN 15132110, "... Fats - Cheese (04069000", licences 0311052393/4/5)
move from rule 69 (100% PKO) to the split (40/60). Rule 39 matches no local E132 line before or after.

Planner effect, E132 preview run twice inside a rolled-back transaction (`QuerySet.update`, no signals; rule rows and plan count verified identical afterwards):
plan lines 237 -> 238; rule 69 -1 line (1.000 kg); rule 58 +2 lines (0.000 and 1.100 kg at 1.80); rule 58 planned quantity 1,194,566.590 -> 1,194,567.690.
The effect is tiny because the affected licences have little remaining balance; CIF-short flooring (50% of rule price) still applies to the split lines.

## How to apply
1. In the rule editor open rule 69 (E132, PALM KERNEL OIL), paste the new expression, save (the editor validates and audits the change).
2. Open rule 58 (E132, VEG OIL), paste the new expression, save. Do 69 first so the rules are never both matching a line in between.
3. Run `python manage.py check_e132_rule_invariants`. It must print "E132 rule invariants hold" (it currently fails with 28 real overlaps).
4. Replan the affected E132 licences in the UI (0311052393, 0311052394, 0311052395 first; saving a rule may queue replans itself).
5. If anything looks wrong, paste the rollback expressions back (58 first, then 69) and re-run the check.
