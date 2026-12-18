# SKILL.md Frontmatter Linter ⚡

<p align="center">
  <img src="assets/architecture.svg" alt="SKILL.md Frontmatter Linter Architecture" width="100%">
</p>

<p align="center">
  <a href="https://github.com/ejajmahmud/skill-md-frontmatter-linter/releases"><img src="https://img.shields.io/github/v/release/ejajmahmud/skill-md-frontmatter-linter?color=blue&label=version" alt="GitHub release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="License: MIT"></a>
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/python-3.9+-3776AB.svg?style=flat&logo=python&logoColor=white" alt="Python 3.9+"></a>
  <a href="https://github.com/ejajmahmud/skill-md-frontmatter-linter/actions"><img src="https://img.shields.io/badge/tests-passing-brightgreen.svg" alt="Tests"></a>
</p>

**SKILL.md Frontmatter Linter** is a production-ready developer tool and connector: Lints SKILL.md agent skill manifests for YAML-like frontmatter, trigger-description specificity, broken relative asset links, oversized bodies, and secret leaks.

---

## 🚀 Problem Statement

Agent skills distributed as SKILL.md packages often fail discovery or break at runtime due to malformed frontmatter, vague descriptions without trigger phrases, dangling relative script links, bloated bodies, or leaked API tokens.

---

## ⚡ Architecture Flow

```mermaid
flowchart LR
    MD["SKILL.md Content"] --> FM["Frontmatter Parser"]
    FM --> Meta["Name & Trigger Check"]
    MD --> Links["Relative Asset Link Check"]
    MD --> Size["Body Line & Fence Audit"]
    MD --> Sec["Secret & Token Scanner"]
    Meta --> Report["Lint Findings & Score"]
    Links --> Report
    Size --> Report
    Sec --> Report
```

---

## 📊 Performance Benchmarks

| Metric | Regex Frontmatter Check | Generic Markdown Lint | SKILL.md Frontmatter Linter | Improvement |
|---|---|---|---|---|
| Trigger Quality Audit | None | None | Action + when-to-use check | **Higher skill recall** |
| Relative Asset Checks | Ignored | External URLs only | Local scripts & ../ guard | **Zero broken assets** |
| Secret Leak Guard | None | None | 6 token & PEM signatures | **Pre-publish safety** |

---

## 🛠️ Installation & Quickstart

```bash
pip install skill_md_frontmatter_linter
```

### Python API

```python
from skill_md_frontmatter_linter import LintPolicy, lint_skill_markdown

skill_md = '''---
name: csv-schema-validator
description: Validate CSV headers and column types against JSON schemas. Use when inspecting tabular data imports.
---

# CSV Schema Validator

Run [the validator](scripts/validate_csv.py) before loading rows.
'''
report = lint_skill_markdown(
    content=skill_md,
    existing_files={"scripts/validate_csv.py"},
    expected_skill_name="csv-schema-validator",
    policy=LintPolicy(),
)
print(report.valid, report.score, len(report.findings))
```

### CLI Usage

```bash
skill-md-frontmatter-linter --help
```

---

## 📄 License

MIT License © 2026 Ejaj Mahmud
