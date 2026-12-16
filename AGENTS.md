# Working on llamer

- Python 3.10+ standard library only. Optional packages (`pymupdf4llm`, `trafilatura`) are imported inside `try` blocks, never at module level.
- CLI: `runner/llamer.py`. `llamer init` copies `core/` (control files and `AGENTS.md`) and `modules/<name>/`: `rules.md` is appended to `.rules`, `work_template.md` becomes `work/_template_<name>.md`, other files go to the project root.
- Run the tests after every change: `python3 -m unittest discover -s runner/tests -v`
- Keep commands and flags backward compatible. Add a test for each bug fix.
- No command may overwrite user files without an explicit flag (see the `init` guard and `unique_path` in `grab`).
