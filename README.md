# llamer

A small command-line tool and a set of templates for projects you work on with LLMs: hardware, software, research, study, data. All project state lives in plain files in a git repository, so it does not depend on any chat history.

Python 3.10+ and git. No other dependencies.

## Install

```bash
git clone https://github.com/imtable/llamer.git ~/Projects/llamer
cd ~/Projects/llamer
./install.sh
```

`install.sh` links `llamer` into a directory on your `PATH`. If none fits, it uses `~/.local/bin` and adds it to your shell startup file (`.zshrc`, `.bashrc`/`.bash_profile`, or fish `conf.d`), so new terminals find the command. Remove it with `./install.sh --uninstall`. Update later with `llamer update`.

Check:

```bash
llamer --help
python3 -m unittest discover -s runner/tests
```

Optional tools: `pdftotext` (Poppler) or `pymupdf4llm` for PDFs and `trafilatura` for web pages, used by `grab`; `just` for the `data` module.

## Project layout

`llamer init` creates:

| Path | Purpose |
| :--- | :--- |
| `.rules` | Rules for any LLM or agent: claim tags, file layout, the `sync` format. Zed reads it directly. |
| `AGENTS.md` | Entry point for Claude Code, Codex and other agents. Points to `.rules`. |
| `README.md` | Goal, scope, constraints, definition of done. |
| `INDEX.md` | List of every file in `sources/`, `work/`, `outputs/` with its status. |
| `STATE.md` | Current phase, blockers, next step. |
| `DECISIONS.md` | Settled decisions and rejected options. |
| `sources/` | Primary material: datasheets, fetched pages, raw data. Not edited. |
| `work/` | Notes, one topic per file, under about 350 lines. |
| `outputs/` | Deliverables: code, schematics, reports, datasets. |

Modules add rules to `.rules` and a template to `work/`: `hardware`, `software`, `research`, `study`, `data`.

## Use with Zed and Claude Code

```bash
mkdir -p ~/Projects/mesh-node && cd ~/Projects/mesh-node
llamer init --name "Mesh node" --modules hardware,software
zed .
```

In Zed's terminal run `claude`. Claude Code reads `AGENTS.md` (version 2.1.277 or later, when the project has no `CLAUDE.md`), and `AGENTS.md` points it to `.rules`. Then ask for work directly, for example "Read STATE.md and do the next step". Before each commit:

```bash
llamer audit
git add -A && git commit -m "docs(lora): add 3 LoRa presets"
```

## Use with a web chat

For a chat that cannot see your files (ChatGPT, Gemini, claude.ai):

1. `llamer pack work/lora_modes.md sources/sx1262.md` copies the control files and the given files to the clipboard. Paste them into the chat.
2. Work in the chat. When done, send `sync`. The reply is one code block with a `<session_sync>` block. Copy it.
3. `llamer unpack` saves it to `work/session_YYYYMMDD_HHMMSS.md`.
4. `llamer grab work/session_YYYYMMDD_HHMMSS.md` downloads the listed sources into `sources/`.
5. Ask your agent to apply the session file (see `.rules`, section 4). Then run `llamer audit` and commit.

## Commands

| Command | What it does |
| :--- | :--- |
| `llamer init [path] -n NAME -m mod1,mod2` | Create a project and a git repo. Does not overwrite existing control files unless `--force`. |
| `llamer pack [files...] [--no-core] [--stdout]` | Copy control files and given files to the clipboard as `<file path="...">` blocks. |
| `llamer unpack [file] [-o out]` | Save a `<session_sync>` reply (from the clipboard or a file) to `work/session_*.md`. |
| `llamer grab FILE [-d sources] [--timeout 20] [--keep-pdf]` | Download the links in a file into `sources/*.md`. Never overwrites existing files. |
| `llamer update [--check]` | Update llamer itself: `git pull --ff-only` in the llamer checkout. Stops if you have local changes or unpushed commits there. `--check` only lists new commits. |
| `llamer audit [--strict]` | Check control files, files missing from `INDEX.md`, dead relative links, long `work/` files and `[UNVERIFIED]`, `[ASSUMPTION]`, `TODO:` markers. `--strict` also fails on warnings and markers. |

## Limits

- Clipboard: works with `pbcopy`/`pbpaste` (macOS) and `wl-copy`, `xclip`, `xsel` (Linux). Not tested on Windows; use `--stdout` or an input file there.
- In a `sync` reply, a file body must not contain a line that is exactly `</file>`.
- `grab` cannot get past logins, paywalls or pages that need JavaScript. Save those by hand.
- Keep repositories out of iCloud Drive, Dropbox and similar folders. Sync can create conflicting copies inside `.git`.
