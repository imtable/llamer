import contextlib
import io
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import llamer  # noqa: E402

SAMPLE_SYNC = """Here is the sync:

````text
<session_sync>
<sources>
- [SX1262 Datasheet](https://example.com/sx1262.pdf?rev=2,1)
- https://example.com/reticulum/manual.
</sources>

<file path="work/lora_modes.md">
# LoRa Modes

Check voltage: `V < 3.3V` and `I > 10mA`.

```c
#include <stdint.h>
if (a < b && c > d) { return 1; }
```
</file>

<file path='STATE.md'>
# State
</file>
</session_sync>
````
"""


def run_quiet(argv: list[str]) -> int:
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        return llamer.main(argv)


class TestParser(unittest.TestCase):
    def test_parse_session_sync_with_code_and_inequalities(self) -> None:
        parsed = llamer.parse_session_sync(SAMPLE_SYNC)
        self.assertEqual([p for p, _ in parsed.files], ["work/lora_modes.md", "STATE.md"])
        body = parsed.files[0][1]
        self.assertIn("`V < 3.3V` and `I > 10mA`", body)
        self.assertIn("#include <stdint.h>", body)
        self.assertIn("if (a < b && c > d) { return 1; }", body)
        self.assertTrue(body.rstrip().endswith("```"))

        urls = llamer.extract_urls_from_sources(parsed.sources_raw)
        self.assertEqual(
            urls,
            [
                ("SX1262 Datasheet", "https://example.com/sx1262.pdf?rev=2,1"),
                ("", "https://example.com/reticulum/manual"),
            ],
        )

    def test_unclosed_file_raises(self) -> None:
        with self.assertRaises(ValueError):
            llamer.parse_session_sync('<file path="work/a.md">\nno close\n')


class TestHtml(unittest.TestCase):
    def test_html_to_markdown(self) -> None:
        html_doc = """
        <html>
          <head><title>Ignored</title><script>var x = 1;</script></head>
          <body>
            <nav><a href="/home">Home</a></nav>
            <main>
              <h1>Specification</h1>
              <p>Operating voltage is <code>3.3V</code>. See <a href="https://example.com/spec">Docs</a>.</p>
              <ul><li>Item A</li><li>Item B</li></ul>
            </main>
          </body>
        </html>
        """
        parser = llamer.HtmlToMarkdown()
        parser.feed(html_doc)
        md = parser.get_markdown()
        self.assertIn("# Specification", md)
        self.assertIn("`3.3V`", md)
        self.assertIn("[Docs](https://example.com/spec)", md)
        self.assertIn("- Item A", md)
        self.assertNotIn("var x = 1", md)
        self.assertNotIn("Home", md)
        self.assertNotIn("Ignored", md)


class TestHelpers(unittest.TestCase):
    def test_unique_path_never_overwrites(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "spec.md").write_text("old", encoding="utf-8")
            taken: set[Path] = set()
            first = llamer.unique_path(d, "spec", ".md", taken)
            second = llamer.unique_path(d, "spec", ".md", taken)
            self.assertEqual(first.name, "spec_2.md")
            self.assertEqual(second.name, "spec_3.md")

    def test_charset(self) -> None:
        self.assertEqual(llamer.charset_from_content_type("text/html; charset=windows-1251"), "windows-1251")
        self.assertEqual(llamer.charset_from_content_type("text/html"), "utf-8")

    def test_tag_regex_only_matches_real_markers(self) -> None:
        # Regression: the original "[(UNVERIFIED|ASSUMPTION)]" was a character class.
        self.assertEqual(llamer.TAG_RE.search("Normal sentence with letters."), None)
        self.assertIsNotNone(llamer.TAG_RE.search("Rated 3.3V [UNVERIFIED]"))
        self.assertIsNotNone(llamer.TAG_RE.search("Use 2 cells [ASSUMPTION]"))
        self.assertIsNotNone(llamer.TAG_RE.search("TODO: measure"))


class TestLifecycle(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.prev_cwd = Path.cwd()

    def tearDown(self) -> None:
        os.chdir(self.prev_cwd)
        self._tmp.cleanup()

    def test_init_refuses_to_overwrite_existing_readme(self) -> None:
        proj = self.tmp / "existing"
        proj.mkdir()
        (proj / "README.md").write_text("my notes\n", encoding="utf-8")
        self.assertEqual(run_quiet(["init", str(proj)]), 1)
        self.assertEqual((proj / "README.md").read_text(encoding="utf-8"), "my notes\n")

    def test_init_pack_unpack_audit_lifecycle(self) -> None:
        proj = self.tmp / "demo_proj"
        rc = run_quiet(["init", str(proj), "--name", "Demo Project", "--modules", "hardware,data"])
        self.assertEqual(rc, 0)
        self.assertTrue((proj / ".rules").is_file())
        self.assertTrue((proj / "AGENTS.md").is_file())
        self.assertTrue((proj / "justfile").is_file())
        self.assertTrue((proj / "work" / "_template_hardware.md").is_file())
        self.assertIn("Demo Project", (proj / "README.md").read_text(encoding="utf-8"))

        rules_text = (proj / ".rules").read_text(encoding="utf-8")
        self.assertIn("## Module: hardware", rules_text)
        self.assertIn("## Module: data", rules_text)

        os.chdir(proj)
        # A fresh project must pass a strict audit (the old tag regex flagged every line).
        self.assertEqual(run_quiet(["audit", "--strict"]), 0)

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(llamer.main(["pack", "--stdout"]), 0)
        self.assertIn('<file path="STATE.md">', buf.getvalue())

        sync_file = self.tmp / "sync.txt"
        sync_file.write_text(SAMPLE_SYNC, encoding="utf-8")
        self.assertEqual(run_quiet(["unpack", str(sync_file), "-o", "work/session_test.md"]), 0)
        staged = (proj / "work" / "session_test.md").read_text(encoding="utf-8")
        self.assertIn('<file path="work/lora_modes.md">', staged)
        self.assertEqual(len(llamer.parse_session_sync(staged).files), 2)
        (proj / "work" / "session_test.md").unlink()

        # Orphan file is an error
        orphan = proj / "work" / "unregistered.md"
        orphan.write_text("# Orphan\nClaim [UNVERIFIED]\n", encoding="utf-8")
        self.assertEqual(run_quiet(["audit"]), 1)

        # Registered: normal audit passes, strict fails on the [UNVERIFIED] marker
        idx = proj / "INDEX.md"
        idx.write_text(
            idx.read_text(encoding="utf-8") + "\n| `work/unregistered.md` | `[DRAFT]` | Test |\n", encoding="utf-8"
        )
        self.assertEqual(run_quiet(["audit"]), 0)
        self.assertEqual(run_quiet(["audit", "--strict"]), 1)

        # Dead relative link is an error; valid relative and web links are fine
        orphan.write_text("# Ok\nSee [missing](missing.md)\n", encoding="utf-8")
        self.assertEqual(run_quiet(["audit"]), 1)
        orphan.write_text("# Ok\nSee [index](../INDEX.md) and [web](https://example.com)\n", encoding="utf-8")
        self.assertEqual(run_quiet(["audit", "--strict"]), 0)

        # Links and TODOs inside fetched third-party pages in sources/ are ignored
        fetched = proj / "sources" / "page.md"
        fetched.write_text("[home](/nowhere/x) TODO: theirs\n", encoding="utf-8")
        idx.write_text(idx.read_text(encoding="utf-8") + "| `sources/page.md` | `[DRAFT]` | Page |\n", encoding="utf-8")
        self.assertEqual(run_quiet(["audit", "--strict"]), 0)


@unittest.skipUnless(shutil.which("git"), "git not installed")
class TestUpdate(unittest.TestCase):
    def git(self, cwd: Path, *args: str) -> str:
        env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
               "GIT_COMMITTER_EMAIL": "t@t"}
        return subprocess.run(["git", *args], cwd=cwd, env=env, check=True, capture_output=True, text=True).stdout

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        tmp = Path(self._tmp.name)
        self.remote = tmp / "remote.git"
        self.dev = tmp / "dev"
        self.user = tmp / "user"
        self.git(tmp, "init", "-q", "--bare", "-b", "main", str(self.remote))
        self.git(tmp, "clone", "-q", str(self.remote), str(self.dev))
        (self.dev / "runner").mkdir()
        (self.dev / "runner" / "llamer.py").write_text('VERSION = "1.0"\n', encoding="utf-8")
        self.git(self.dev, "add", "-A")
        self.git(self.dev, "commit", "-qm", "v1")
        self.git(self.dev, "push", "-q", "origin", "HEAD:main")
        self.git(tmp, "clone", "-q", str(self.remote), str(self.user))
        self.saved_root = llamer.FRAMEWORK_ROOT
        llamer.FRAMEWORK_ROOT = self.user

    def tearDown(self) -> None:
        llamer.FRAMEWORK_ROOT = self.saved_root
        self._tmp.cleanup()

    def push_new_version(self) -> None:
        (self.dev / "runner" / "llamer.py").write_text('VERSION = "2.0"\n', encoding="utf-8")
        self.git(self.dev, "commit", "-qam", "v2")
        self.git(self.dev, "push", "-q", "origin", "HEAD:main")

    def version(self) -> str:
        return (self.user / "runner" / "llamer.py").read_text(encoding="utf-8")

    def test_up_to_date(self) -> None:
        self.assertEqual(run_quiet(["update"]), 0)

    def test_check_does_not_change_files(self) -> None:
        self.push_new_version()
        self.assertEqual(run_quiet(["update", "--check"]), 0)
        self.assertIn("1.0", self.version())

    def test_update_fast_forwards(self) -> None:
        self.push_new_version()
        self.assertEqual(run_quiet(["update"]), 0)
        self.assertIn("2.0", self.version())

    def test_refuses_with_local_changes(self) -> None:
        self.push_new_version()
        (self.user / "runner" / "llamer.py").write_text('VERSION = "local"\n', encoding="utf-8")
        self.assertEqual(run_quiet(["update"]), 1)
        self.assertIn("local", self.version())


if __name__ == "__main__":
    unittest.main()
