# Validation (layers 1 and 2)

## Parsing

Each function returns `None` for text it does not know. **Unknown is the safe answer.** Do not add a notation that is not listed here. Ignore case and extra spaces.

**Frequency**

| Text | Meaning |
|---|---|
| Three or four numbers with `-`, `+` or an en dash | daily, slots morning-noon-night (or four times). `times_per_day` counts the slots above zero. `1/2`, `½` and `0.5` are 0.5. Whole numbers are a single digit, so `10-0-10` is unknown. |
| OD, once a day, once daily / BD, BID, twice a day / TDS, TID, three times a day / QID, QDS | daily 1 / 2 / 3 / 4, no slots. In short forms, a full stop after every letter or none: `od.` and `o.d` are unknown. |
| every N hours or hrs, N hourly or hrly, qNh (N = 4, 6, 8, 12, 24). The space after N may be left out. | daily, 24 / N |
| HS, at bedtime. Full stops in HS as for OD. | same as 0-0-1 |
| once a week, once weekly, weekly, weekly once | every 7 days. **Never daily.** |
| alternate days, alternate day, every other day | every 2 days |
| SOS, PRN, as needed / STAT. SOS and PRN take full stops the same way as OD. `STAT.` is accepted. | as needed / once |

Unknown on purpose: `1-1`, `0-0-0`, QD and QOD (easily confused with each other), and mixed text such as `1-0-1 SOS`.

**Strength:** a number and a unit (mg, g, gm, mcg, µg, IU, %), or several joined by `+` or `/`, or "per N ml" (`10 mg/ml` is per 1 ml). Commas may group thousands in threes (`60,000`, not `1,00,000`). Zero is read (`0 mg`) and then flagged. One full stop at the end is allowed (`500 mg.`). Unknown on purpose: no unit, `40/12.5 mg` (one unit is missing), `.5 mg` (easily read as 5), `U` (easily read as 0), and an amount in ml only.

**Duration:** N days, weeks or months (30 days), with optional `x`, `×` or `for`, or continue, cont., to continue, ongoing. N is digits or a word from one to twelve. `d` means days. `5 day` is accepted, `1 days` is unknown. N is above zero, so `0 days` is unknown. The space after `x` and before the unit may be left out (`x5 days`, `5days`). Unknown on purpose: `5/7`, `1/12`.

**Date:** `05/03/2026`, `5-3-26`, `5.3.2026` (the same separator both times), `5 March 2026` and `5th March 2026` are all 5 March 2026. Numbers are day first, except year-month-day with a four-digit year first (`2026-03-05`). A month name may be full or short (`Sept` too), with or without a full stop. Two-digit years are 20xx. `March 5, 2026`, `March 5 2026` and `5-Mar-2026` are accepted, because a month written as a name cannot be mistaken for the day. `03/25/2026` is unknown, not 25 March.

**`same_value(field, a, b)`:** both `None` is the same, one `None` is different. For strength, frequency and duration, compare parsed values if both parse. Otherwise compare text without case and extra spaces. `BD` and `1-0-1` are different.

## Unclear values

`blank_unclear` returns a copy in which every field in `unclear_fields` is `None`, even if the AI gave a value. An unclear frequency also blanks `times_per_day`.

## Flags on a medicine

| Field | Code | When |
|---|---|---|
| any of the four, or instructions | `unclear` | listed in `unclear_fields`. Replaces `missing`. |
| name, strength, frequency | `missing` | not written. A missing duration or instruction is normal and not flagged. |
| any of the four, or instructions | `not_in_line` | the value is not in `line_text`, ignoring case and spaces. A match cut out of a longer word or number does not count: `5 mg` is not in `2.5 mg` or `25 mg`, and `1-0-1` is not in `1-0-1-1`. Nor does a match that the line continues with `+` or `/` (`500 mg` in `500 mg + 125 mg`), or, for a value that starts with a number, one that follows a `+` or `/` after other text (`125 mg` in the same line). |
| strength, frequency, duration | `not_understood` | the parser returns `None` |
| name | `duplicate` | same name twice on the prescription. Flag both. |
| strength | `implausible` | zero, or more than 2000 mg, 10 g or 2000 mcg |
| frequency | `implausible` | more than 6 times a day, or more than 4 in one slot |
| frequency | `times_per_day_disagrees` | parsed `times_per_day` and the AI's differ, including `None`. Only when the frequency is understood; otherwise `not_understood` alone. |
| frequency | `od_may_mean_right_eye` | OD on an eye medicine: the word `eye` or `E/D` is in the form, instructions or line, ignoring case |
| action | `not_take` | `stop` or `unclear` |

The limits find reading mistakes. They are not dose limits, and the interface must not suggest that they are.

## Flags on a document

`date`: `unclear`, `missing`, `not_understood` or `in_future`. `document`: `no_medicines`.

## Messages

Each message says what to look at, in plain words, and **never contains the value that was read**. "Check the strength: the unit may be missing" is right. "500 has no unit" is wrong.
