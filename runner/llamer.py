#!/usr/bin/env python3
"""
llamer: command-line tool for git-based projects worked on with LLMs.
Python 3.10+, standard library only.
Commands: init, pack, unpack, grab, audit, update
"""

from __future__ import annotations

import argparse
import datetime as dt
import http.client
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
import urllib.error
import urllib.parse
import urllib.request

VERSION = "0.1.3"
FRAMEWORK_ROOT = Path(__file__).resolve().parent.parent
CORE_DIR = FRAMEWORK_ROOT / "core"
MODULES_DIR = FRAMEWORK_ROOT / "modules"

CONTROL_FILES = [".rules", "README.md", "INDEX.md", "STATE.md", "DECISIONS.md"]
# Agent entry point read by Claude Code, Zed, Codex and others: copied on init, never overwritten, not packed.
AGENT_FILES = ["AGENTS.md"]
# Directories never scanned by audit.
SKIP_SCAN_DIRS = {"node_modules", "__pycache__", "venv"}
# Claim markers reported by audit. (Original "[(UNVERIFIED|ASSUMPTION)]" was a character class
# that matched any single letter like U, N, A, S... i.e. almost every line.)
TAG_RE = re.compile(r"\[(?:UNVERIFIED|ASSUMPTION)\]|\bTODO:")
DATA_DIRS = ["sources", "work", "outputs"]
DEFAULT_MAX_WORK_LINES = 350


@dataclass
class ParsedSession:
    sources_raw: str = ""
    files: list[tuple[str, str]] = field(default_factory=list)


class HtmlToMarkdown(HTMLParser):
    """Lightweight stdlib HTML-to-Markdown converter for offline/zero-dep fallback."""

    SKIP_TAGS = {"head", "script", "style", "noscript", "svg", "nav", "footer", "aside", "form"}
    BLOCK_TAGS = {"p", "div", "section", "article", "blockquote", "tr"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.skip_depth = 0
        self.in_pre = False
        self.in_code = False
        self.href_stack: list[str] = []
        self.link_text: list[str] = []
        self.out: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        if tag in self.SKIP_TAGS:
            self.skip_depth += 1
            return
        if self.skip_depth > 0:
            return

        attr_map = dict(attrs)
        if tag in {"h1", "h2", "h3", "h4", "h5", "h6"}:
            level = int(tag[1])
            self.out.append(f"\n\n{'#' * level} ")
        elif tag == "li":
            self.out.append("\n- ")
        elif tag == "br":
            self.out.append("\n")
        elif tag in self.BLOCK_TAGS:
            self.out.append("\n\n")
        elif tag in {"td", "th"}:
            self.out.append(" ")
        elif tag == "pre":
            self.in_pre = True
            self.out.append("\n\n```\n")
        elif tag == "code" and not self.in_pre:
            self.in_code = True
            self.out.append("`")
        elif tag == "a":
            href = (attr_map.get("href") or "").strip()
            self.href_stack.append(href)
            self.link_text = []

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in self.SKIP_TAGS:
            if self.skip_depth > 0:
                self.skip_depth -= 1
            return
        if self.skip_depth > 0:
            return

        if tag in {"h1", "h2", "h3", "h4", "h5", "h6"}:
            self.out.append("\n\n")
        elif tag == "pre":
            self.in_pre = False
            self.out.append("\n```\n\n")
        elif tag == "code" and self.in_code:
            self.in_code = False
            self.out.append("`")
        elif tag == "a" and self.href_stack:
            href = self.href_stack.pop()
            label = re.sub(r"\s+", " ", "".join(self.link_text)).strip()
            if href and label and not href.startswith(("javascript:", "#")):
                self.out.append(f"[{label}]({href})")
            elif label:
                self.out.append(label)
            self.link_text = []

    def handle_data(self, data: str) -> None:
        if self.skip_depth > 0:
            return
        if self.href_stack:
            self.link_text.append(data)
            return
        if self.in_pre:
            self.out.append(data)
        else:
            cleaned = re.sub(r"[ \t\r\n]+", " ", data)
            self.out.append(cleaned)

    def get_markdown(self) -> str:
        raw = "".join(self.out)
        lines = [line.rstrip() for line in raw.splitlines()]
        collapsed = "\n".join(lines)
        collapsed = re.sub(r"\n{3,}", "\n\n", collapsed)
        return collapsed.strip() + "\n"


# --- Clipboard Utilities ---


def write_clipboard(text: str) -> bool:
    system = platform.system()
    candidates: list[list[str]] = []
    if system == "Darwin":
        candidates = [["pbcopy"]]
    elif system == "Windows":
        candidates = [["clip"]]
    else:
        candidates = [["wl-copy"], ["xclip", "-selection", "clipboard"], ["xsel", "--clipboard", "--input"]]

    for cmd in candidates:
        if shutil.which(cmd[0]):
            try:
                subprocess.run(cmd, input=text.encode("utf-8"), check=True)
                return True
            except subprocess.SubprocessError:
                continue
    return False


def read_clipboard() -> str:
    system = platform.system()
    candidates: list[list[str]] = []
    if system == "Darwin":
        candidates = [["pbpaste"]]
    elif system == "Windows":
        candidates = [["powershell", "-NoProfile", "-Command", "Get-Clipboard"]]
    else:
        candidates = [["wl-paste"], ["xclip", "-selection", "clipboard", "-o"], ["xsel", "--clipboard", "--output"]]

    for cmd in candidates:
        if shutil.which(cmd[0]):
            try:
                res = subprocess.run(cmd, capture_output=True, check=True)
                return res.stdout.decode("utf-8", errors="replace")
            except subprocess.SubprocessError:
                continue
    raise RuntimeError("No supported clipboard utility found (pbpaste, wl-paste, xclip, xsel, or powershell).")


# --- Repository Discovery ---


def find_project_root(start: Path | None = None) -> Path:
    current = (start or Path.cwd()).resolve()
    for candidate in [current, *current.parents]:
        if (candidate / ".llamer.json").is_file() or (
            (candidate / ".rules").is_file() and (candidate / "INDEX.md").is_file()
        ):
            return candidate
    raise FileNotFoundError(
        "Not inside a llamer project (missing .llamer.json or .rules + INDEX.md). Run 'llamer init' first."
    )


def load_manifest(root: Path) -> dict:
    manifest_path = root / ".llamer.json"
    if manifest_path.is_file():
        try:
            return json.loads(manifest_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            print(f"Warning: invalid .llamer.json ({exc}), using defaults.", file=sys.stderr)
    return {"version": VERSION, "name": root.name, "modules": [], "max_work_lines": DEFAULT_MAX_WORK_LINES}


def available_modules() -> list[str]:
    if not MODULES_DIR.is_dir():
        return []
    return sorted(p.name for p in MODULES_DIR.iterdir() if p.is_dir() and not p.name.startswith("."))


# --- Session Sync & Source Parsing ---


def strip_outer_markdown_fence(text: str) -> str:
    stripped = text.strip()
    lines = stripped.splitlines()
    if len(lines) >= 2 and lines[0].startswith("```") and lines[-1].strip() == "```":
        return "\n".join(lines[1:-1]).strip()
    return stripped


def parse_session_sync(raw_text: str) -> ParsedSession:
    """
    Line-oriented state machine parser for <session_sync> output.
    Immune to raw '<', '>', '&', or code blocks inside <file> bodies.
    """
    text = strip_outer_markdown_fence(raw_text)
    lines = text.splitlines()

    parsed = ParsedSession()
    state = "OUTSIDE"
    current_path = ""
    buffer: list[str] = []

    file_open_re = re.compile(r"""^\s*<file\s+path=["']([^"']+)["']\s*>\s*$""")
    file_close_re = re.compile(r"^\s*</file>\s*$")
    sources_open_re = re.compile(r"^\s*<sources>\s*$")
    sources_close_re = re.compile(r"^\s*</sources>\s*$")

    for line in lines:
        if state == "OUTSIDE":
            if sources_open_re.match(line):
                state = "IN_SOURCES"
                buffer = []
                continue
            m = file_open_re.match(line)
            if m:
                state = "IN_FILE"
                current_path = m.group(1).strip()
                buffer = []
                continue
        elif state == "IN_SOURCES":
            if sources_close_re.match(line):
                parsed.sources_raw = "\n".join(buffer).strip()
                state = "OUTSIDE"
                buffer = []
            else:
                buffer.append(line)
        elif state == "IN_FILE":
            if file_close_re.match(line):
                parsed.files.append((current_path, "\n".join(buffer).strip() + "\n"))
                state = "OUTSIDE"
                current_path = ""
                buffer = []
            else:
                buffer.append(line)

    if state != "OUTSIDE":
        raise ValueError(f"Malformed <session_sync>: unclosed tag in state '{state}' (file: '{current_path}').")

    return parsed


def extract_urls_from_sources(sources_text: str) -> list[tuple[str, str]]:
    """
    Extracts (title, url) pairs from a <sources> block.
    Supports '- [Title](https://...)' and bare URLs per line. Safely preserves commas in URLs.
    """
    results: list[tuple[str, str]] = []
    seen_urls: set[str] = set()
    md_link_re = re.compile(r"\[([^\]]+)\]\((https?://[^\s)]+)\)")
    bare_url_re = re.compile(r"(https?://\S+)")

    for line in sources_text.splitlines():
        line = line.strip()
        if not line:
            continue
        md_matches = md_link_re.findall(line)
        if md_matches:
            for title, url in md_matches:
                if url not in seen_urls:
                    seen_urls.add(url)
                    results.append((title.strip(), url.strip()))
            continue

        bare_matches = bare_url_re.findall(line)
        for url in bare_matches:
            cleaned = url.rstrip(".,;>")
            if cleaned not in seen_urls:
                seen_urls.add(cleaned)
                results.append(("", cleaned))

    return results


def slugify(text: str, fallback: str = "source") -> str:
    slug = re.sub(r"[^a-zA-Z0-9._-]+", "_", text.strip().lower()).strip("_.-")
    return slug[:80] if slug else fallback


def display_path(path: Path, root: Path) -> str:
    """Path relative to root when possible, absolute otherwise (never raises)."""
    try:
        return path.resolve().relative_to(root).as_posix()
    except ValueError:
        return str(path)


def unique_path(directory: Path, stem: str, suffix: str, taken: set[Path]) -> Path:
    """Return directory/stem+suffix, adding _2, _3... so existing or already-used files are never overwritten."""
    candidate = directory / f"{stem}{suffix}"
    n = 2
    while candidate.exists() or candidate in taken:
        candidate = directory / f"{stem}_{n}{suffix}"
        n += 1
    taken.add(candidate)
    return candidate


def charset_from_content_type(content_type: str) -> str:
    m = re.search(r"charset=([\w.-]+)", content_type)
    return m.group(1) if m else "utf-8"


# --- Grabber Conversion Pipeline ---


def convert_pdf_to_markdown(pdf_path: Path) -> tuple[str | None, str]:
    """Tries pymupdf4llm -> pdftotext -> None (keeps raw PDF)."""
    try:
        import pymupdf4llm  # type: ignore

        md_text = pymupdf4llm.to_markdown(str(pdf_path))
        if md_text and md_text.strip():
            return md_text.strip() + "\n", "pymupdf4llm"
    except Exception:
        pass

    if shutil.which("pdftotext"):
        try:
            res = subprocess.run(
                ["pdftotext", "-layout", str(pdf_path), "-"],
                capture_output=True,
                check=True,
            )
            text = res.stdout.decode("utf-8", errors="replace").strip()
            if text:
                return text + "\n", "pdftotext"
        except subprocess.SubprocessError:
            pass

    return None, "raw-pdf"


def convert_html_to_markdown(raw_html: str, url: str) -> tuple[str, str]:
    """Tries trafilatura -> stdlib HtmlToMarkdown fallback."""
    try:
        import trafilatura  # type: ignore

        extracted = trafilatura.extract(raw_html, url=url, output_format="markdown", include_links=True)
        if extracted and extracted.strip():
            return extracted.strip() + "\n", "trafilatura"
    except Exception:
        pass

    parser = HtmlToMarkdown()
    parser.feed(raw_html)
    return parser.get_markdown(), "stdlib-html"


# --- Subcommands ---


def cmd_init(args: argparse.Namespace) -> int:
    target = Path(args.path).resolve()
    target.mkdir(parents=True, exist_ok=True)

    if (target / ".llamer.json").exists() and not args.force:
        print(f"Error: {target} is already initialized. Use --force to overwrite.", file=sys.stderr)
        return 1

    existing = [f for f in CONTROL_FILES if (target / f).exists()]
    if existing and not args.force:
        print(
            f"Error: {target} already has {', '.join(existing)}. Refusing to overwrite. "
            "Move them away or use --force.",
            file=sys.stderr,
        )
        return 1

    requested_modules: list[str] = []
    if args.modules:
        requested_modules = [m.strip() for m in args.modules.split(",") if m.strip()]
        valid = set(available_modules())
        unknown = [m for m in requested_modules if m not in valid]
        if unknown:
            print(f"Error: unknown module(s): {', '.join(unknown)}. Available: {', '.join(sorted(valid))}", file=sys.stderr)
            return 1

    project_name = args.name or target.name
    today = dt.date.today().isoformat()

    # 1. Copy core files
    for fname in CONTROL_FILES:
        src = CORE_DIR / fname
        content = src.read_text(encoding="utf-8")
        content = content.replace("{{PROJECT_NAME}}", project_name).replace("{{DATE}}", today)
        (target / fname).write_text(content, encoding="utf-8")

    # 1b. Agent entry point (AGENTS.md). Never overwrite a user's own file.
    for fname in AGENT_FILES:
        src = CORE_DIR / fname
        if src.is_file() and not (target / fname).exists():
            (target / fname).write_text(src.read_text(encoding="utf-8"), encoding="utf-8")

    # 2. Create data directories
    for dname in DATA_DIRS:
        dpath = target / dname
        dpath.mkdir(exist_ok=True)
        (dpath / ".gitkeep").touch()

    # 3. Apply modules
    rules_path = target / ".rules"
    rules_content = rules_path.read_text(encoding="utf-8")

    for mod in requested_modules:
        mod_dir = MODULES_DIR / mod
        mod_rules = mod_dir / "rules.md"
        if mod_rules.is_file():
            rules_content += f"\n\n---\n\n{mod_rules.read_text(encoding='utf-8').strip()}\n"

        for extra in sorted(mod_dir.iterdir()):
            if extra.name == "rules.md" or extra.name.startswith("."):
                continue
            if extra.name == "work_template.md":
                dest = target / "work" / f"_template_{mod}.md"
                shutil.copy2(extra, dest)
            elif extra.name == "justfile":
                shutil.copy2(extra, target / "justfile")
                (target / "data").mkdir(exist_ok=True)
                (target / "data" / ".gitkeep").touch()
            else:
                shutil.copy2(extra, target / extra.name)

    rules_path.write_text(rules_content, encoding="utf-8")

    # 4. Write manifest
    manifest = {
        "version": VERSION,
        "name": project_name,
        "created_at": today,
        "modules": requested_modules,
        "max_work_lines": DEFAULT_MAX_WORK_LINES,
    }
    (target / ".llamer.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    # 5. Initialize Git if needed
    inside_repo = False
    if shutil.which("git"):
        probe = subprocess.run(
            ["git", "rev-parse", "--is-inside-work-tree"], cwd=target, capture_output=True, check=False
        )
        inside_repo = probe.returncode == 0
    if not inside_repo and shutil.which("git"):
        subprocess.run(["git", "init", "-q"], cwd=target, check=False)
        subprocess.run(["git", "add", "-A"], cwd=target, check=False)
        commit_res = subprocess.run(
            ["git", "commit", "-q", "-m", f"chore: initialize llamer project ({project_name})"],
            cwd=target,
            capture_output=True,
            check=False,
        )
        if commit_res.returncode != 0:
            print("Note: git repo initialized, but initial commit skipped (configure git user.name/email).")

    print(f"Initialized llamer project '{project_name}' in {target}")
    print(f"Modules enabled: {', '.join(requested_modules) if requested_modules else 'none (core only)'}")
    return 0


def cmd_pack(args: argparse.Namespace) -> int:
    root = find_project_root()
    ordered_paths: list[Path] = []
    seen: set[Path] = set()

    def add_file(rel_or_abs: str) -> None:
        p = Path(rel_or_abs)
        resolved = p.resolve() if p.is_absolute() else (root / p).resolve()
        if not resolved.is_file():
            print(f"Warning: skipping missing file '{rel_or_abs}'", file=sys.stderr)
            return
        if resolved not in seen:
            seen.add(resolved)
            ordered_paths.append(resolved)

    if not args.no_core:
        for cf in CONTROL_FILES:
            add_file(cf)

    for target in args.files:
        add_file(target)

    if not ordered_paths:
        print("Error: no valid files to pack.", file=sys.stderr)
        return 1

    blocks: list[str] = []
    total_lines = 0
    for fpath in ordered_paths:
        try:
            rel_str = fpath.relative_to(root).as_posix()
        except ValueError:
            rel_str = fpath.name
        content = fpath.read_text(encoding="utf-8", errors="replace").rstrip()
        total_lines += len(content.splitlines())
        blocks.append(f'<file path="{rel_str}">\n{content}\n</file>')

    payload = "\n\n".join(blocks) + "\n"
    approx_tokens = len(payload) // 4

    if args.stdout:
        sys.stdout.write(payload)
        return 0

    copied = write_clipboard(payload)
    print(f"Packed {len(ordered_paths)} file(s) | {total_lines} lines | ~{approx_tokens:,} tokens")
    for fpath in ordered_paths:
        try:
            print(f"  - {fpath.relative_to(root).as_posix()}")
        except ValueError:
            print(f"  - {fpath}")

    if approx_tokens > 60_000:
        print("Warning: more than ~60k tokens. Pack fewer or smaller files.", file=sys.stderr)

    if copied:
        print("Copied to clipboard. Paste it into the chat; send 'sync' when you want the results back.")
    else:
        print("Warning: clipboard tool unavailable. Re-run with '--stdout > context.txt'.", file=sys.stderr)
        return 1
    return 0


def cmd_unpack(args: argparse.Namespace) -> int:
    root = find_project_root()

    if args.input:
        raw_text = Path(args.input).read_text(encoding="utf-8")
    else:
        raw_text = read_clipboard()

    if not raw_text.strip():
        print("Error: input/clipboard is empty.", file=sys.stderr)
        return 1

    try:
        parsed = parse_session_sync(raw_text)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if not parsed.files and not parsed.sources_raw:
        print(
            "Error: no <file path=\"...\"> or <sources> blocks found in input.\n"
            "Make sure you copied the Web LLM response generated after the 'sync' command.",
            file=sys.stderr,
        )
        return 1

    timestamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    out_path = Path(args.out) if args.out else (root / "work" / f"session_{timestamp}.md")
    if not out_path.is_absolute():
        out_path = root / out_path
    out_path.parent.mkdir(parents=True, exist_ok=True)

    urls = extract_urls_from_sources(parsed.sources_raw)
    file_list_md = "\n".join(f"- `{p}`" for p, _ in parsed.files) or "- *(none)*"

    sections: list[str] = [
        f"# Session Sync Staging ({timestamp})",
        "",
        "## Staged File Updates",
        file_list_md,
        "",
    ]

    if parsed.sources_raw:
        sections.extend(["<sources>", parsed.sources_raw, "</sources>", ""])

    for fpath, body in parsed.files:
        sections.extend([f'<file path="{fpath}">', body.rstrip(), "</file>", ""])

    out_path.write_text("\n".join(sections).rstrip() + "\n", encoding="utf-8")
    rel_out = display_path(out_path, root)

    print(f"Unpacked {len(parsed.files)} file update(s) and {len(urls)} source URL(s) -> {rel_out}")
    print("\nNext steps:")
    if urls:
        print(f"  1. Fetch sources: llamer grab {rel_out}")
    print(f"  2. Ask your agent: apply {rel_out} as described in .rules section 4")
    return 0


def cmd_grab(args: argparse.Namespace) -> int:
    root = find_project_root()
    src_file = Path(args.session_file)
    if not src_file.is_absolute():
        src_file = (root / src_file).resolve()

    if not src_file.is_file():
        print(f"Error: file not found: {src_file}", file=sys.stderr)
        return 1

    raw_text = src_file.read_text(encoding="utf-8")
    try:
        parsed = parse_session_sync(raw_text)
        sources_block = parsed.sources_raw if parsed.sources_raw else raw_text
    except ValueError:
        sources_block = raw_text

    urls = extract_urls_from_sources(sources_block)
    if not urls:
        print("No URLs found to grab.")
        return 0

    out_dir = (root / args.dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    fetched_date = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    ok_count = 0
    fail_list: list[tuple[str, str]] = []
    taken: set[Path] = set()

    for idx, (title, url) in enumerate(urls, start=1):
        parsed_url = urllib.parse.urlparse(url)
        url_stem = Path(parsed_url.path).stem
        base_name = slugify(title or url_stem or f"source_{idx}", fallback=f"source_{idx}")

        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0 Safari/537.36",
                "Accept": "text/html,application/pdf,text/plain,application/xhtml+xml,*/*;q=0.8",
            },
        )

        try:
            with urllib.request.urlopen(req, timeout=args.timeout) as resp:
                content_type = (resp.headers.get("Content-Type") or "").lower()
                raw_bytes = resp.read()
        except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError) as exc:
            fail_list.append((url, str(exc)))
            print(f"[FAIL] {url} -> {exc}")
            continue

        is_pdf = (
            "application/pdf" in content_type
            or parsed_url.path.lower().endswith(".pdf")
            or raw_bytes[:5] == b"%PDF-"
        )

        if is_pdf:
            md_target = unique_path(out_dir, base_name, ".md", taken)
            pdf_target = unique_path(out_dir, md_target.stem, ".pdf", taken)
            pdf_target.write_bytes(raw_bytes)
            md_text, engine = convert_pdf_to_markdown(pdf_target)
            if md_text:
                header = (
                    f"---\nsource_url: {url}\nfetched_at: {fetched_date}\n"
                    f"converter: {engine}\nraw_pdf: {pdf_target.name}\n---\n\n"
                )
                md_target.write_text(header + md_text, encoding="utf-8")
                if not args.keep_pdf:
                    pdf_target.unlink(missing_ok=True)
                print(f"[OK]   {url} -> {display_path(md_target, root)} ({engine})")
            else:
                print(
                    f"[WARN] {url} -> saved raw {display_path(pdf_target, root)} "
                    "(install pdftotext or pymupdf4llm for Markdown extraction)"
                )
            ok_count += 1
            continue

        try:
            decoded = raw_bytes.decode(charset_from_content_type(content_type), errors="replace")
        except LookupError:
            decoded = raw_bytes.decode("utf-8", errors="replace")
        if "text/html" in content_type or "<html" in decoded[:500].lower():
            md_text, engine = convert_html_to_markdown(decoded, url)
        else:
            md_text, engine = decoded.strip() + "\n", "plain-text"

        md_target = unique_path(out_dir, base_name, ".md", taken)
        header = f"---\nsource_url: {url}\nfetched_at: {fetched_date}\nconverter: {engine}\n---\n\n"
        md_target.write_text(header + md_text, encoding="utf-8")
        print(f"[OK]   {url} -> {display_path(md_target, root)} ({engine})")
        ok_count += 1

    print(f"\nGrab complete: {ok_count}/{len(urls)} succeeded, {len(fail_list)} failed.")
    if ok_count:
        print("Register the new files in INDEX.md (llamer audit lists them as orphans until you do).")
    if fail_list:
        print("Download these by hand into sources/:")
        for bad_url, reason in fail_list:
            print(f"  - {bad_url} ({reason})")
    return 0


def cmd_audit(args: argparse.Namespace) -> int:
    root = find_project_root()
    manifest = load_manifest(root)
    max_lines = int(manifest.get("max_work_lines", DEFAULT_MAX_WORK_LINES))

    errors: list[str] = []
    warnings: list[str] = []

    # 1. Control plane existence
    for cf in CONTROL_FILES:
        p = root / cf
        if not p.is_file() or p.stat().st_size == 0:
            errors.append(f"Missing or empty control file: {cf}")

    index_path = root / "INDEX.md"
    index_text = index_path.read_text(encoding="utf-8") if index_path.is_file() else ""

    # 2. Orphan files & staging session check
    for dname in DATA_DIRS:
        ddir = root / dname
        if not ddir.is_dir():
            errors.append(f"Missing directory: {dname}/")
            continue
        for fpath in sorted(ddir.rglob("*")):
            if not fpath.is_file():
                continue
            if fpath.name in {".gitkeep", ".DS_Store"} or fpath.name.startswith("_template_"):
                continue
            rel = fpath.relative_to(root).as_posix()
            if any(part.startswith(".") or part in SKIP_SCAN_DIRS for part in fpath.relative_to(root).parts):
                continue
            if dname == "work" and fpath.name.startswith("session_"):
                warnings.append(f"Unmerged session staging file present: {rel}")
                continue
            if rel not in index_text and fpath.name not in index_text:
                errors.append(f"Orphan file not listed in INDEX.md: {rel}")

    # 3. Dead relative Markdown links & work/ bloat check
    md_link_re = re.compile(r"\[[^\]]+\]\(([^)#\s]+)")
    tag_hits: list[str] = []

    for md_file in sorted(root.rglob("*.md")):
        rel_parts = md_file.relative_to(root).parts
        # Skip hidden dirs (.git, .venv...), vendored dirs, and sources/: fetched third-party pages
        # contain their own relative links and words like "TODO:" that are not ours to fix.
        if any(part.startswith(".") or part in SKIP_SCAN_DIRS for part in rel_parts[:-1]):
            continue
        if rel_parts[0] == "sources":
            continue
        rel_md = md_file.relative_to(root).as_posix()
        lines = md_file.read_text(encoding="utf-8", errors="replace").splitlines()

        if md_file.parent == (root / "work") and not md_file.name.startswith(("session_", "_template_")):
            if len(lines) > max_lines:
                warnings.append(f"Long file ({len(lines)} > {max_lines} lines): {rel_md}, split it")

        in_fence = False
        for lineno, line in enumerate(lines, start=1):
            if line.strip().startswith("```"):
                in_fence = not in_fence
                continue
            if in_fence:
                continue

            for target in md_link_re.findall(line):
                if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", target):  # http:, https:, mailto:, ...
                    continue
                target = urllib.parse.unquote(target)
                if target.startswith("/"):
                    target_path = (root / target.lstrip("/")).resolve()
                else:
                    target_path = (md_file.parent / target).resolve()
                if not target_path.exists():
                    errors.append(f"Dead link in {rel_md}:{lineno} -> {target}")

            if md_file.name not in AGENT_FILES and not md_file.name.startswith("_template_"):
                if TAG_RE.search(line):
                    tag_hits.append(f"  - {rel_md}:{lineno}: {line.strip()[:100]}")

    print(f"=== llamer audit: {manifest.get('name', root.name)} ===")
    print(f"Errors: {len(errors)} | Warnings: {len(warnings)} | Unverified/Assumption markers: {len(tag_hits)}")

    if errors:
        print("\n[ERRORS]")
        for e in errors:
            print(f"  x {e}")

    if warnings:
        print("\n[WARNINGS]")
        for w in warnings:
            print(f"  ! {w}")

    if tag_hits:
        print("\n[MARKERS]")
        for hit in tag_hits:
            print(hit)

    if errors:
        return 1
    if args.strict and (warnings or tag_hits):
        return 1
    return 0


def run_git(args: list[str], cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=False)


def cmd_update(args: argparse.Namespace) -> int:
    """Update the llamer checkout this command runs from, with a fast-forward git pull."""
    repo = FRAMEWORK_ROOT
    if not shutil.which("git"):
        print("Error: git not found.", file=sys.stderr)
        return 1
    if run_git(["rev-parse", "--is-inside-work-tree"], repo).returncode != 0:
        print(f"Error: {repo} is not a git checkout. Reinstall with git clone.", file=sys.stderr)
        return 1

    upstream = run_git(["rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}"], repo)
    if upstream.returncode != 0:
        print("Error: the current branch has no upstream. Run: git branch --set-upstream-to origin/main", file=sys.stderr)
        return 1
    upstream_name = upstream.stdout.strip()

    fetch = run_git(["fetch", "--quiet"], repo)
    if fetch.returncode != 0:
        print(f"Error: git fetch failed:\n{fetch.stderr.strip()}", file=sys.stderr)
        return 1

    counts = run_git(["rev-list", "--left-right", "--count", f"HEAD...{upstream_name}"], repo)
    ahead, behind = (int(x) for x in counts.stdout.split())

    if behind == 0:
        print(f"llamer {VERSION} is up to date ({upstream_name}).")
        if ahead:
            print(f"Note: {ahead} local commit(s) not pushed.")
        return 0

    log = run_git(["log", "--oneline", f"HEAD..{upstream_name}"], repo).stdout.strip()
    print(f"{behind} new commit(s) on {upstream_name}:")
    for line in log.splitlines()[:20]:
        print(f"  {line}")

    if args.check:
        print("Run 'llamer update' to install them.")
        return 0

    if ahead:
        print(
            f"Error: {ahead} local commit(s) are not on {upstream_name}. Update by hand in {repo}: git pull --rebase",
            file=sys.stderr,
        )
        return 1

    dirty = run_git(["status", "--porcelain", "--untracked-files=no"], repo).stdout.strip()
    if dirty:
        print(f"Error: uncommitted changes in {repo}. Commit or stash them first:\n{dirty}", file=sys.stderr)
        return 1

    pull = run_git(["merge", "--ff-only", "--quiet", upstream_name], repo)
    if pull.returncode != 0:
        print(f"Error: update failed:\n{pull.stderr.strip()}", file=sys.stderr)
        return 1

    new_version = VERSION
    m = re.search(r'^VERSION = "([^"]+)"', (repo / "runner" / "llamer.py").read_text(encoding="utf-8"), re.M)
    if m:
        new_version = m.group(1)
    print(f"Updated llamer {VERSION} -> {new_version}.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="llamer",
        description="Manage git-based projects worked on with LLMs.",
    )
    parser.add_argument("--version", action="version", version=f"llamer {VERSION}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="Create a new project")
    p_init.add_argument("path", nargs="?", default=".", help="Target directory (default: current directory)")
    p_init.add_argument("-m", "--modules", default="", help=f"Comma-separated modules ({','.join(available_modules())})")
    p_init.add_argument("-n", "--name", default="", help="Project name")
    p_init.add_argument("-f", "--force", action="store_true", help="Overwrite existing control files")
    p_init.set_defaults(func=cmd_init)

    p_pack = sub.add_parser("pack", help="Copy control files and given files to the clipboard for a web chat")
    p_pack.add_argument("files", nargs="*", help="Extra files to include")
    p_pack.add_argument("--no-core", action="store_true", help="Do not include the control files")
    p_pack.add_argument("--stdout", action="store_true", help="Print to stdout instead of the clipboard")
    p_pack.set_defaults(func=cmd_pack)

    p_unpack = sub.add_parser("unpack", help="Save a <session_sync> reply (clipboard or file) to work/session_*.md")
    p_unpack.add_argument("input", nargs="?", default="", help="Input file (default: clipboard)")
    p_unpack.add_argument("-o", "--out", default="", help="Output file")
    p_unpack.set_defaults(func=cmd_unpack)

    p_grab = sub.add_parser("grab", help="Download links from a <sources> block into sources/*.md")
    p_grab.add_argument("session_file", help="Session file or any Markdown file with links")
    p_grab.add_argument("-d", "--dir", default="sources", help="Destination directory (default: sources)")
    p_grab.add_argument("--timeout", type=int, default=20, help="HTTP request timeout in seconds")
    p_grab.add_argument("--keep-pdf", action="store_true", help="Keep the PDF next to the extracted Markdown")
    p_grab.set_defaults(func=cmd_grab)

    p_audit = sub.add_parser("audit", help="Check INDEX.md, links, file sizes and [UNVERIFIED] markers")
    p_audit.add_argument("--strict", action="store_true", help="Fail on warnings and markers too")
    p_audit.set_defaults(func=cmd_audit)

    p_update = sub.add_parser("update", help="Update llamer itself from its git remote")
    p_update.add_argument("--check", action="store_true", help="Only show whether an update is available")
    p_update.set_defaults(func=cmd_update)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
