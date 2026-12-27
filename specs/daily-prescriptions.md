# Prescriptions in daily use

**Gate: the error report on five real prescriptions, two of them handwritten, shows zero silent errors and zero missed medicines (`spec.md`, step 1).** Steps 2 to 5 can be built before that. Real prescriptions must not feed the current list before that. There are no tests for this part yet: write them first.

## More ways of writing a frequency

Real papers use forms that `parse_frequency` does not know, so correct readings are flagged. Add these to the table in `specs/validation.md`. Test group 1 does not change.

| Text | Meaning |
|---|---|
| `N times a day`, `N times daily`, N = 1 to 6 as a digit | daily N, no slots |
| three or four slots joined by an em dash, with or without spaces | as for a hyphen |
| known words followed by slots in brackets: `once daily (1-0-0)`, `BD (1-0-1)` | the slots, **only if both give the same times a day**. Otherwise unknown. |

`12-10-14` stays unknown on purpose: numbers above one digit are amounts, not counts. A person types them.

## Spot checks

One in five unflagged entries, chosen at random when the reading is stored, is typed blind as if it were flagged. The page does not say why. The report counts how often blind typing disagreed with an unflagged reading. This is the only measure of silent errors in daily use.

OPEN: the rate of one in five. Change it after 100 entries.
