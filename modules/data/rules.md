## Tabular Data & Knowledge Atlas Overlay

- **Single Normalized Schema:** Store structured multi-variable datasets as normalized CSV or SQLite in `data/`, never as giant unparseable Markdown tables. Generate Markdown/XLSX views into `outputs/`.
- **Provenance Columns:** Every record must include `source_url` and `last_verified` (ISO date `YYYY-MM-DD`).
- **Missing Data Policy:** Use `N/A` when a field is inapplicable to an entity, and `UNVERIFIED` when data exists in principle but has not yet been confirmed.
