# Changelog

## 0.1.3

- New `llamer update [--check]`: fetches the llamer repo and fast-forwards it. Refuses when the checkout has uncommitted changes or unpushed commits, so local work on llamer is never lost.

## 0.1.2

- `install.sh` makes `llamer` available in new terminals with no manual step. It links into a directory already on `PATH`, or adds `~/.local/bin` to the shell startup file (zsh, bash, fish). Added `--uninstall`, a Python version check, and a warning for cloud-synced folders.
- New projects get `AGENTS.md` instead of `CLAUDE.md`. Claude Code reads `AGENTS.md` when there is no `CLAUDE.md`; Zed and other agents read it too.
- Rewrote README, `.rules`, templates, module rules and CLI help in plain language. Module headings are now `## Module: <name>`.

## 0.1.1

Fixes to the first draft:

- `runner/llamer.py` did not start: a regex had a quote that ended its raw string early (SyntaxError).
- `audit`: the marker regex `[(UNVERIFIED|ASSUMPTION)]` was a character class and matched almost every line, so `--strict` always failed. Now `\[(?:UNVERIFIED|ASSUMPTION)\]|\bTODO:`.
- `audit`: checked links inside downloaded pages in `sources/` and inside `.venv`/`node_modules`, which produced false dead-link errors. These are skipped now. Links with `%20` and links starting with `/` resolve correctly.
- `init`: overwrote an existing `README.md` and other control files. Now it stops unless `--force`. It also no longer creates a git repo inside another one.
- `grab`: overwrote files in `sources/` and mixed up two links with the same title; now adds `_2`, `_3`. Handles dropped connections, uses the page charset, detects PDFs by content.
- `unpack` and `grab`: crashed when the output path was outside the project.
- `data` module `build-db`: needed Python 3.12+, broke on column names with spaces, did not check row length. Rewritten.
- Tests: the file was cut off. Rewritten, 8 tests.
- `sync` format: the reply goes in one code block so chat UIs show the tags; no "... rest unchanged ..." placeholders; never sync `.rules`.
- Merge step: compare with the current file and keep content the LLM dropped without a reason; run `llamer audit` after.
- HTML converter: skips `<head>`, separates table cells.
