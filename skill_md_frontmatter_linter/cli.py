"""CLI entrypoint for skill-md-frontmatter-linter."""
import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from .core import LintError, lint_skill_directory, lint_skill_markdown


def _demo_cases() -> List[Dict[str, Any]]:
    good = """---
name: sql-migration-auditor
description: Audit SQL migration files for lock hazards and missing rollbacks. Use when reviewing database schema PRs.
---

# SQL Migration Auditor

1. Inspect changes with [audit script](scripts/audit_sql.py).
2. Read [lock matrix](references/locks.md).
"""
    bad = """---
name: Bad_Skill_Name
description: Helps with stuff
---

# Broken Skill

Run [missing tool](scripts/does_not_exist.py) or [escape](../../etc/passwd).
AWS_ACCESS_KEY=AKIAIOSFODNN7EXAMPLE1
"""
    return [
        {"label": "valid_skill_manifest", "content": good, "existing": ["scripts/audit_sql.py", "references/locks.md"], "expected": "sql-migration-auditor"},
        {"label": "invalid_links_and_secret", "content": bad, "existing": [], "expected": "bad-skill"},
    ]


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="skill-md-frontmatter-linter",
        description="Lint SKILL.md manifests for frontmatter, trigger quality, relative links, size, and secrets.",
    )
    parser.add_argument("--demo", action="store_true", help="Run built-in SKILL.md lint scenarios")
    parser.add_argument("--input", type=str, help="Path to SKILL.md file, skill directory, or JSON bundle")
    args = parser.parse_args(argv)

    if args.demo:
        results = []
        for case in _demo_cases():
            rep = lint_skill_markdown(
                content=case["content"],
                existing_files=case["existing"],
                expected_skill_name=case["expected"],
            )
            results.append({"case": case["label"], "report": rep.to_dict()})
        print(json.dumps({"demo": True, "results": results}, indent=2))
        return 0

    if not args.input:
        parser.error("Provide --input <SKILL.md|dir|bundle.json> or --demo")

    try:
        path = Path(args.input)
        if path.is_dir():
            rep = lint_skill_directory(str(path))
        elif path.suffix.lower() == ".json":
            data = json.loads(path.read_text(encoding="utf-8"))
            rep = lint_skill_markdown(
                content=data["content"],
                existing_files=data.get("existing_files"),
                expected_skill_name=data.get("expected_skill_name"),
            )
        else:
            rep = lint_skill_markdown(
                content=path.read_text(encoding="utf-8"),
                expected_skill_name=path.parent.name if path.name.upper() == "SKILL.MD" else None,
            )
    except (OSError, KeyError, json.JSONDecodeError, LintError) as exc:
        print(json.dumps({"error": str(exc)}, indent=2), file=sys.stderr)
        return 1

    print(json.dumps(rep.to_dict(), indent=2))
    return 0 if rep.valid else 1


if __name__ == "__main__":
    raise SystemExit(main())
