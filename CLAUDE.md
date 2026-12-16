# Developing llamer itself

- Pure Python 3.10+ stdlib. No third-party imports at module level (optional ones go inside `try` blocks, see `convert_pdf_to_markdown`).
- CLI: `runner/llamer.py`. Templates copied by `llamer init`: `core/` (control files + `CLAUDE.md`) and `modules/<name>/` (`rules.md` is appended to `.rules`, `work_template.md` -> `work/_template_<name>.md`, other files -> project root).
- Run tests after every change: `python3 -m unittest discover -s runner/tests -v`
- Keep existing commands and flags backward compatible; add a test for each bug fix.
- Never let a command overwrite user files silently (see `init` guard and `unique_path` in `grab`).
