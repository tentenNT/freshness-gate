# freshness-gate

`freshness-gate` is a small deterministic checker for dated claims produced by
search-and-compression pipelines.

Search results and model-written summaries can mix recent changes with older
entries from the same changelog page. This tool does not ask another model
whether an item is recent. It classifies each dated claim against an explicit,
inclusive date window and reports why.

## What it does

Input is a JSON object with these arrays:

- `important_changes`
- `current_limits_or_prices`
- `duplicates`
- `stale_or_undated`
- `verify_on_official_page`
- `uncertainties`

Each `important_changes` item is placed in exactly one bucket:

- `accepted`: dated within the requested window
- `stale`: dated before the window
- `future_scheduled`: dated after the window but within the future allowance
- `future_out_of_range`: dated after the future allowance
- `undated`: no date supplied
- `invalid_date`: date is present but cannot be parsed as a real calendar date

`current_limits_or_prices` items are kept as current snapshots. Undated items
receive an `undated_current` flag instead of being treated as recent changes.

The original items are preserved. The output adds a normalized date, a reason,
bucketed changes, and summary counts.

## Usage

Without installing:

```bash
PYTHONPATH=src python3 -m freshness_gate examples/input.json \
  --from 2026-11-30 \
  --to 2026-12-30 \
  --future-days 60
```

After installing the package:

```bash
freshness-gate examples/input.json \
  --from 2026-11-30 \
  --to 2026-12-30 \
  --future-days 60
```

Use stdin by omitting the input path or passing `-`.

Add `--strict` to exit with status 2 when stale or invalid-dated changes are
present. Invalid input or an invalid window exits with status 1.

## Date rules

- Accepted formats are `YYYY-MM-DD` and ISO 8601 datetimes.
- Datetimes are classified by their written calendar date.
- No timezone conversion is performed. A source date is treated as the date
  named by the source, not shifted into another timezone.
- The start and end dates are inclusive.
- The future allowance is also inclusive.

See [SPEC.md](SPEC.md) for the complete contract.

## Development

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

## License

MIT. See [LICENSE](LICENSE).
