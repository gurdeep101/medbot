# Validation (layers 1 and 2)

## Parsing

Each function returns `None` for text it does not know. **Unknown is the safe answer.** Do not add a notation that is not listed here. Ignore case and extra spaces.

**Frequency**

| Text | Meaning |
|---|---|
| Three or four numbers with `-`, `+` or an en dash | daily, slots morning-noon-night (or four times). `times_per_day` counts the slots above zero. `1/2` and `½` are 0.5. |
| OD, once a day, once daily / BD, BID, twice a day / TDS, TID, three times a day / QID, QDS | daily 1 / 2 / 3 / 4, no slots. Full stops are allowed. |
| every N hours, N hourly (N = 4, 6, 8, 12, 24) | daily, 24 / N |
| HS | same as 0-0-1 |
| once a week, once weekly, weekly | every 7 days. **Never daily.** |
| alternate days | every 2 days |
| SOS, PRN / STAT | as needed / once |

Unknown on purpose: `1-1`, `0-0-0`, QD and QOD (easily confused with each other), and mixed text such as `1-0-1 SOS`.

**Strength:** a number and a unit (mg, g, gm, mcg, µg, IU, %), or several joined by `+` or `/`, or "per N ml". Unknown on purpose: no unit, `40/12.5 mg` (one unit is missing), `.5 mg` (easily read as 5), `U` (easily read as 0), and an amount in ml only.

**Duration:** N days, weeks or months (30 days), with optional `x` or `for`, or continue, to continue, ongoing. Unknown on purpose: `5/7`, `1/12`.

**Date:** day first, always. Two-digit years are 20xx. `03/25/2026` is unknown, not 25 March.

**`same_value(field, a, b)`:** both `None` is the same, one `None` is different. For strength, frequency and duration, compare parsed values if both parse. Otherwise compare text without case and extra spaces. `BD` and `1-0-1` are different.

## Unclear values

`blank_unclear` returns a copy in which every field in `unclear_fields` is `None`, even if the AI gave a value. An unclear frequency also blanks `times_per_day`.

## Flags on a medicine

| Field | Code | When |
|---|---|---|
| any of the four | `unclear` | listed in `unclear_fields`. Replaces `missing`. |
| name, strength, frequency | `missing` | not written. A missing duration is normal and not flagged. |
| any of the four | `not_in_line` | the value is not in `line_text`, ignoring case and spaces |
| strength, frequency, duration | `not_understood` | the parser returns `None` |
| name | `duplicate` | same name twice on the prescription. Flag both. |
| strength | `implausible` | zero, or more than 2000 mg, 10 g or 2000 mcg |
| frequency | `implausible` | more than 6 times a day, or more than 4 in one slot |
| frequency | `times_per_day_disagrees` | parsed `times_per_day` and the AI's differ, including `None` |
| frequency | `od_may_mean_right_eye` | OD on an eye medicine |
| action | `not_take` | `stop` or `unclear` |

The limits find reading mistakes. They are not dose limits, and the interface must not suggest that they are.

## Flags on a document

`date`: `unclear`, `missing`, `not_understood` or `in_future`. `document`: `no_medicines`.

## Messages

Each message says what to look at, in plain words, and **never contains the value that was read**. "Check the strength: the unit may be missing" is right. "500 has no unit" is wrong.
