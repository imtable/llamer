# Changelog

## 0.1.1 — review fixes of the Gemini draft

Bugs fixed
- `runner/llamer.py` did not run at all: `file_open_re` had a quote inside a raw `'...'` string (SyntaxError).
- `audit`: marker regex `[(UNVERIFIED|ASSUMPTION)]` was a character class, so it matched almost every line and `--strict` always failed. Now `\[(?:UNVERIFIED|ASSUMPTION)\]|\bTODO:`.
- `audit`: scanned fetched pages in `sources/` and hidden/vendored dirs (`.venv`, `node_modules`), so every relative link in a downloaded web page became a "dead link" error. These are now skipped. URL-encoded links (`%20`) and root links (`/x.md`) are resolved correctly.
- `init`: silently overwrote an existing `README.md` (and other control files) in a non-empty folder. Now it refuses unless `--force`.
- `init`: created a nested git repo when the folder was already inside a git repo.
- `grab`: overwrote existing files in the read-only `sources/` and collided when two links had the same title. Now adds `_2`, `_3`.
- `grab`: crashed on dropped connections (`http.client` errors); ignored the page charset; missed PDFs served without a `.pdf` path or content type.
- `unpack`/`grab`: crashed when the output path was outside the project.
- `data` justfile `build-db`: used nested same-quote f-strings (Python 3.12+ only, but the project claims 3.10+), unquoted column names (broke on spaces) and no check for ragged rows. Rewritten as a readable Python recipe.
- Tests: the file was cut off and broken. Rewritten: 8 tests (parser, HTML, helpers, regex regression, full init/pack/unpack/audit lifecycle, no-overwrite).

Concept fixes
- `sync` reply must be inside one ```` code block, so chat UIs do not hide `<file>` tags when rendering.
- `sync` must never use "... rest unchanged ..." placeholders (they delete content on merge), never include `.rules`, and keep each tag on its own line.
- Merge step must compare with the current file and keep content that the LLM dropped without reason, then run `llamer audit`.
- Added Direct Agent Mode and `CLAUDE.md` (imports `.rules`) so Claude Code in Zed works without the copy-paste bridge.
- HTML converter now skips `<head>` (page title no longer leaks into text) and separates table cells.
