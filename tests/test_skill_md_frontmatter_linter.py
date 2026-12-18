"""Unit tests for skill-md-frontmatter-linter."""
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from skill_md_frontmatter_linter import (
    LintPolicy,
    lint_skill_directory,
    lint_skill_markdown,
    parse_frontmatter,
)
from skill_md_frontmatter_linter.cli import main as cli_main


class TestSkillMdFrontmatterLinter(unittest.TestCase):
    def test_valid_skill_manifest_passes(self) -> None:
        md = """---
name: api-contract-tester
description: Verify OpenAPI specs against live responses. Use when testing REST API changes.
allowed-tools: [read_file, run_command]
---

# API Contract Tester

Execute [runner](scripts/run_checks.py) and review [guide](references/spec.md).
"""
        rep = lint_skill_markdown(
            md,
            existing_files={"scripts/run_checks.py", "references/spec.md"},
            expected_skill_name="api-contract-tester",
        )
        self.assertTrue(rep.valid)
        self.assertEqual(rep.score, 100)
        self.assertEqual(rep.frontmatter["allowed-tools"], ["read_file", "run_command"])

    def test_multiline_description_and_missing_trigger_warning(self) -> None:
        md = """---
name: log-parser
description: >
  Parses structured JSON log streams and summarizes error counts cleanly.
---

# Log Parser
"""
        parsed = parse_frontmatter(md)
        self.assertIn("Parses structured JSON", parsed.fields["description"])
        rep = lint_skill_markdown(md)
        self.assertTrue(rep.valid)
        self.assertIn("MISSING_TRIGGER_CONTEXT", {f.code for f in rep.findings})

    def test_broken_links_traversal_and_unclosed_fence(self) -> None:
        md = """---
name: broken-assets
description: Checks broken asset links. Use when testing link integrity.
---

# Body

See [missing](scripts/missing.py) and [escape](../secret.txt).

```python
print("unclosed")
"""
        rep = lint_skill_markdown(md, existing_files={"scripts/other.py"})
        self.assertFalse(rep.valid)
        codes = {f.code for f in rep.findings}
        self.assertIn("BROKEN_ASSET_LINK", codes)
        self.assertIn("ASSET_PATH_TRAVERSAL", codes)
        self.assertIn("UNCLOSED_CODE_FENCE", codes)

    def test_secret_and_oversized_body_detection(self) -> None:
        body_lines = "\n".join(f"- step {i}" for i in range(450))
        md = f"""---
name: secret-leak
description: Detects embedded tokens. Use when auditing skill files.
---

# Secrets
TOKEN=ghp_1234567890abcdefghij1234567890
{body_lines}
"""
        rep = lint_skill_markdown(md, policy=LintPolicy(max_body_lines_warn=400))
        self.assertFalse(rep.valid)
        codes = {f.code for f in rep.findings}
        self.assertIn("SECRET_EXPOSED", codes)
        self.assertIn("BODY_LARGE", codes)

    def test_lint_skill_directory_on_disk(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "my-skill"
            (root / "scripts").mkdir(parents=True)
            (root / "scripts" / "helper.py").write_text("print('ok')\n", encoding="utf-8")
            (root / "SKILL.md").write_text(
                "---\nname: my-skill\ndescription: Helper utility for demos. Use when running demo checks.\n---\n\nRun [helper](scripts/helper.py).\n",
                encoding="utf-8",
            )
            rep = lint_skill_directory(str(root))
            self.assertTrue(rep.valid)
            self.assertEqual(rep.score, 100)

    def test_cli_demo_and_input_file(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli_main(["--demo"])
        self.assertEqual(rc, 0)
        parsed = json.loads(buf.getvalue())
        self.assertTrue(parsed["demo"])
        self.assertEqual(len(parsed["results"]), 2)

        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "SKILL.md"
            p.write_text(
                "---\nname: ok-skill\ndescription: Formats output payloads cleanly. Use when exporting reports.\n---\n\n# OK\n",
                encoding="utf-8",
            )
            out = io.StringIO()
            with redirect_stdout(out):
                rc2 = cli_main(["--input", str(p)])
            self.assertEqual(rc2, 0)
            self.assertTrue(json.loads(out.getvalue())["valid"])
