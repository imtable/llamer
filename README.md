# llamer (v0.1.1)

**llamer** is a zero-dependency, Git-native framework and CLI runner for structured engineering, software, academic, and analytical research projects assisted by LLMs.

It solves context drift and dual-place project fragmentation by keeping **100% of project state in a local Git repository** (edited in Zed/Terminal) while using Web LLMs as stateless research and synthesis workers via a deterministic `pack` -> `sync` -> `unpack` -> `grab` -> `audit` pipeline.

## Architecture

Every initialized project consists of two isolated planes:

1. **Control Plane (5 files in project root):**
   - `.rules` — System contract for Zed Agent and Web LLMs (epistemic tags, scope rules, `sync` output format).
   - `README.md` — Project charter: objective, scope/non-goals, hard constraints, Definition of Done.
   - `INDEX.md` — Single source of topology: registry of all files and their verification status.
   - `STATE.md` — Execution pointer: current phase, active blockers, and a single `Next Optimal Step`.
   - `DECISIONS.md` — Decision log (ADR): settled choices, rationale, and rejected alternatives.

2. **Data Plane (3 directories):**
   - `sources/` — Read-only primary sources (datasheets, statutes, fetched articles, raw measurements).
   - `work/` — Atomic synthesis files (1 topic = 1 file, target under 350 lines).
   - `outputs/` — Final deliverables (schematics, firmware, code, reports, SQLite/CSV datasets).

Agent entry point: `init` also writes `CLAUDE.md`, which imports `.rules` so Claude Code follows the same contract as Zed (Zed reads `.rules` directly).

## Installation

Requirements: Python 3.10+ and Git. Optional enhancers for `grab`: `pdftotext` (Poppler) or `pymupdf4llm`, and `trafilatura`. Optional for the `data` module: `just`.

```bash
git clone https://github.com/imtable/llamer.git ~/Projects/llamer
cd ~/Projects/llamer
./install.sh
```

Verify installation:
```bash
llamer --help
python3 -m unittest discover -s runner/tests
```

## Workflow A: Zed + Claude Code (direct, recommended)

Claude Code reads and edits the repo itself and can search the web, so the copy-paste bridge is not needed.

```bash
mkdir -p ~/Projects/mesh-node && cd ~/Projects/mesh-node
llamer init --name "Resilient Mesh Node" --modules hardware,software
zed .        # open the project in Zed
claude       # in Zed's terminal: start Claude Code (it loads CLAUDE.md -> .rules)
```

Ask Claude Code for work in plain words, for example: `Read STATE.md and do the Next Optimal Step.` Before each commit:

```bash
llamer audit
git add -A && git commit -m "docs(lora): define 3 manual LoRa presets"
```

## Workflow B: Web LLM Bridge (pack -> sync -> unpack)

1. **Initialize a project:**
   ```bash
   mkdir mesh-node && cd mesh-node
   llamer init --name "Resilient Mesh Node" --modules hardware,software
   ```
2. **Pack context for Web LLM:**
   ```bash
   llamer pack work/lora_modes.md sources/sx1262_specs.md
   ```
   Paste (`Cmd+V` / `Ctrl+V`) into your Web LLM session.
3. **Research & Sync:**
   Conduct web searches, upload PDFs, and challenge assumptions in the browser. When ready to save results, send a single message:
   ```text
   sync
   ```
   Copy the `<session_sync>` response (it comes in one code block; use the copy button).
4. **Unpack & Grab Sources:**
   ```bash
   llamer unpack
   llamer grab work/session_YYYYMMDD_HHMMSS.md
   ```
5. **Merge in Zed & Commit:**
   In Zed's Agent Panel (or Claude Code), reference the staged session file:
   ```text
   @work/session_YYYYMMDD_HHMMSS.md Apply all file updates and delete this staging file.
   ```
   Run integrity checks and commit:
   ```bash
   llamer audit
   git add -A && git commit -m "docs(lora): define 3 manual LoRa presets"
   ```

## Commands

| Command | What it does |
| :--- | :--- |
| `llamer init [path] -n NAME -m mod1,mod2` | Create control files, `sources/ work/ outputs/`, `CLAUDE.md`, git repo. Refuses to overwrite existing control files without `--force`. |
| `llamer pack [files...] [--no-core] [--stdout]` | Copy control files + given files to the clipboard as `<file path="...">` blocks. |
| `llamer unpack [file] [-o out]` | Parse a `<session_sync>` reply (clipboard or file) into `work/session_*.md`. |
| `llamer grab FILE [-d sources] [--timeout 20] [--keep-pdf]` | Download links from a `<sources>` block (or any Markdown file) into `sources/*.md`. Never overwrites existing files. |
| `llamer audit [--strict]` | Check control files, orphan files vs `INDEX.md`, dead relative links, `work/` file size, `[UNVERIFIED]`/`[ASSUMPTION]`/`TODO:` markers. |

Modules: `hardware`, `software`, `research`, `study`, `data`.

## Known limits

- Clipboard support is tested on Linux/macOS tools (`pbcopy`, `wl-copy`, `xclip`, `xsel`); on Windows non-ASCII text may break — use `--stdout` / an input file.
- `sync` file bodies must not contain a line that is exactly `</file>`.
- `grab` cannot pass logins, paywalls or JavaScript-only pages: save those manually into `sources/`.

