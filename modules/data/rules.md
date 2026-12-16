## Module: data

- Keep tabular data as CSV files in `data/` (one table per file), not as large Markdown tables. `just build-db` builds `outputs/dataset.sqlite` from them.
- Every row needs `source_url` and `last_verified` (date, `YYYY-MM-DD`).
- Write `N/A` when a field does not apply, and `UNVERIFIED` when the value exists but is not confirmed yet.
