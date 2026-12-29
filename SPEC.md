# Specification

## Purpose

Classify dated claims from a structured search summary against an explicit
date window. The classifier is deterministic and does not judge importance,
truth, or source quality.

## Input

The input must be a JSON object. These fields are arrays when present and
default to empty arrays when absent:

- `important_changes`
- `current_limits_or_prices`
- `duplicates`
- `stale_or_undated`
- `verify_on_official_page`
- `uncertainties`

An `important_changes` item normally contains `date`, `fact`, `source_url`,
`evidence`, and `source_type`. Only `date` is used for classification. Other
fields are preserved without interpretation.

A `current_limits_or_prices` item normally contains `fact`, `source_url`, and
`evidence`. It may also contain `date`.

## Window

The caller supplies:

- `start`: first accepted date, inclusive
- `end`: last accepted date, inclusive
- `future_days`: non-negative number of days after `end` that still count as
  scheduled future changes

`start` must not be after `end`.

## Change classification

For each `important_changes` item:

| Condition | Bucket |
| --- | --- |
| `start <= date <= end` | `accepted` |
| `date < start` | `stale` |
| `end < date <= end + future_days` | `future_scheduled` |
| `date > end + future_days` | `future_out_of_range` |
| date missing, null, or blank | `undated` |
| date present but invalid, or item is not an object | `invalid_date` |

## Current limits and prices

Current limits and prices are snapshots, not dated changes. They are always
kept in `current_limits_or_prices` output.

- Missing, null, or blank date: add `undated_current`.
- Invalid date: add `invalid_date`.
- Non-object item: add `invalid_current_item`.

## Dates

Accepted date forms:

- `YYYY-MM-DD`
- ISO 8601 datetime, such as `2026-12-30T12:00:00+09:00`

Datetimes are classified by their written calendar date. Timezone conversion
is intentionally not performed.

## Output

The output contains:

- `window`: start, end, future allowance, and computed future limit
- `important_changes`: one array per bucket
- `current_limits_or_prices`: classified snapshots
- pass-through arrays for duplicates, stale-or-undated notes, verification
  notes, and uncertainties
- `summary`: counts for every bucket and current-snapshot flags

Each classified item contains the original item, `normalized_date`, and a
human-readable `reason`. Current snapshots also contain `flags`.

Input objects are not mutated. The same input and window produce the same
output.

## Exit codes

- `0`: classification completed; in strict mode, no stale or invalid-dated
  changes were found
- `1`: input could not be read or parsed, input shape is invalid, or the
  window is invalid
- `2`: strict mode found at least one `stale` or `invalid_date` change

## Non-goals

- Deciding whether a claim is important
- Deciding whether a claim is true
- Fetching source pages
- Extracting dates from free text
- Deduplicating claims
