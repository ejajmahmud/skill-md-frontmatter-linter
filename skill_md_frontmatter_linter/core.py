"""Core linter for SKILL.md frontmatter, trigger specificity, asset links, size, and secrets."""
import os
import posixpath
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple


SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
MD_LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
BACKTICK_ASSET_RE = re.compile(r"`((?:scripts|references|assets)/[A-Za-z0-9_./-]+)`")
FENCE_RE = re.compile(r"^\s*(```+|~~~+)")
TRIGGER_HINT_RE = re.compile(
    r"\b(use when|when the user|trigger|use for|use this when|invoke when|whenever)\b",
    re.I,
)
VAGUE_DESC_RE = re.compile(
    r"\b(helps with stuff|general helper|misc tools|various tasks|do things)\b",
    re.I,
)
SECRET_PATTERNS: Tuple[Tuple[str, re.Pattern], ...] = (
    ("AWS_ACCESS_KEY", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("GITHUB_TOKEN", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b")),
    ("GENERIC_SK_KEY", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b")),
    ("PRIVATE_KEY_PEM", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
    ("SLACK_TOKEN", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
    ("HARDCODED_SECRET_ASSIGN", re.compile(r"(?i)\b(?:api_key|secret_key|auth_token)\s*=\s*['\"][A-Za-z0-9_/+=-]{16,}['\"]")),
)
SEVERITY_PENALTY = {"error": 30, "warning": 10, "info": 2}


class LintError(ValueError):
    """Raised when linter input cannot be processed."""


@dataclass(frozen=True)
class LintPolicy:
    """Validation thresholds for SKILL.md manifests."""

    max_name_length: int = 64
    min_description_words: int = 8
    max_description_chars: int = 1024
    require_trigger_hint: bool = True
    max_body_lines_warn: int = 400
    max_body_lines_error: int = 900
    check_secrets: bool = True


@dataclass(frozen=True)
class ParsedFrontmatter:
    """Parsed YAML-like frontmatter metadata and body text."""

    fields: Dict[str, Any]
    body: str
    body_start_line: int
    raw_frontmatter: str


@dataclass(frozen=True)
class LintFinding:
    """Individual validation finding with line location and severity."""

    code: str
    severity: str  # "error" | "warning" | "info"
    line: int
    message: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "code": self.code,
            "severity": self.severity,
            "line": self.line,
            "message": self.message,
        }


@dataclass(frozen=True)
class LintReport:
    """Complete SKILL.md lint outcome."""

    valid: bool
    score: int
    frontmatter: Dict[str, Any]
    findings: Tuple[LintFinding, ...]
    stats: Dict[str, Any]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "valid": self.valid,
            "score": self.score,
            "frontmatter": dict(self.frontmatter),
            "findings": [f.to_dict() for f in self.findings],
            "stats": dict(self.stats),
        }


def _strip_quotes(val: str) -> str:
    val = val.strip()
    if len(val) >= 2 and ((val[0] == '"' and val[-1] == '"') or (val[0] == "'" and val[-1] == "'")):
        return val[1:-1]
    return val


def parse_frontmatter(content: str) -> ParsedFrontmatter:
    """Parse leading YAML-like frontmatter delimited by --- lines."""
    lines = content.splitlines()
    if not lines or lines[0].strip() != "---":
        raise LintError("Missing opening '---' YAML frontmatter delimiter on line 1")

    end_idx: Optional[int] = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end_idx = idx
            break
    if end_idx is None:
        raise LintError("Missing closing '---' YAML frontmatter delimiter")

    fm_lines = lines[1:end_idx]
    body = "\n".join(lines[end_idx + 1 :])
    fields: Dict[str, Any] = {}

    i = 0
    while i < len(fm_lines):
        raw_line = fm_lines[i]
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            i += 1
            continue
        if ":" not in raw_line:
            raise LintError(f"Malformed frontmatter line {i + 2}: expected 'key: value'")
        key, rest = raw_line.split(":", 1)
        key = key.strip()
        if not key:
            raise LintError(f"Empty frontmatter key on line {i + 2}")
        rest_stripped = rest.strip()

        if rest_stripped in ("|", ">", "|-", ">-"):
            block_lines: List[str] = []
            j = i + 1
            while j < len(fm_lines):
                nxt = fm_lines[j]
                if nxt.strip() == "" or nxt.startswith(" ") or nxt.startswith("\t"):
                    block_lines.append(nxt.lstrip())
                    j += 1
                else:
                    break
            joiner = "\n" if rest_stripped.startswith("|") else " "
            fields[key] = joiner.join(ln for ln in block_lines if ln != "").strip()
            i = j
            continue

        if rest_stripped == "":
            # Possible list block (- item) or nested map
            items: List[str] = []
            j = i + 1
            while j < len(fm_lines):
                nxt = fm_lines[j]
                nxt_s = nxt.strip()
                if nxt_s.startswith("- "):
                    items.append(_strip_quotes(nxt_s[2:]))
                    j += 1
                elif nxt.startswith("  ") and nxt_s:
                    items.append(nxt_s)
                    j += 1
                else:
                    break
            fields[key] = items if items else ""
            i = j
            continue

        if rest_stripped.startswith("[") and rest_stripped.endswith("]"):
            inner = rest_stripped[1:-1].strip()
            fields[key] = [_strip_quotes(part) for part in inner.split(",") if part.strip()] if inner else []
        else:
            fields[key] = _strip_quotes(rest_stripped)
        i += 1

    return ParsedFrontmatter(
        fields=fields,
        body=body,
        body_start_line=end_idx + 2,
        raw_frontmatter="\n".join(fm_lines),
    )


def _is_external_or_anchor(target: str) -> bool:
    lowered = target.lower()
    return (
        target.startswith("#")
        or lowered.startswith("http://")
        or lowered.startswith("https://")
        or lowered.startswith("mailto:")
        or lowered.startswith("file://")
    )


def lint_skill_markdown(
    content: str,
    existing_files: Optional[Iterable[str]] = None,
    expected_skill_name: Optional[str] = None,
    policy: Optional[LintPolicy] = None,
) -> LintReport:
    """Lint a SKILL.md string against frontmatter, trigger, asset, size, and secret rules."""
    cfg = policy or LintPolicy()
    findings: List[LintFinding] = []
    normalized_existing: Optional[Set[str]] = None
    if existing_files is not None:
        normalized_existing = {
            posixpath.normpath(str(p).replace("\\", "/")).removeprefix("./")
            for p in existing_files
        }

    try:
        parsed = parse_frontmatter(content)
    except LintError as exc:
        findings.append(LintFinding("FRONTMATTER_SYNTAX_ERROR", "error", 1, str(exc)))
        return LintReport(
            valid=False,
            score=0,
            frontmatter={},
            findings=tuple(findings),
            stats={"total_lines": len(content.splitlines()), "body_lines": 0},
        )

    fm = parsed.fields
    name = str(fm.get("name", "") or "").strip()
    description = str(fm.get("description", "") or "").strip()

    # 1. Name validation
    if not name:
        findings.append(LintFinding("MISSING_NAME", "error", 2, "Frontmatter 'name' field is required"))
    else:
        if len(name) > cfg.max_name_length:
            findings.append(LintFinding("NAME_TOO_LONG", "error", 2, f"Skill name exceeds {cfg.max_name_length} chars"))
        if not SLUG_RE.match(name):
            findings.append(LintFinding("INVALID_NAME_SLUG", "error", 2, f"Skill name '{name}' must be lowercase kebab-case"))
        if expected_skill_name and name != expected_skill_name:
            findings.append(
                LintFinding(
                    "NAME_DIRECTORY_MISMATCH",
                    "warning",
                    2,
                    f"Skill name '{name}' does not match directory '{expected_skill_name}'",
                )
            )

    # 2. Description & trigger specificity
    if not description:
        findings.append(LintFinding("MISSING_DESCRIPTION", "error", 2, "Frontmatter 'description' field is required"))
    else:
        words = [w for w in re.split(r"\s+", description) if w]
        if len(words) < cfg.min_description_words:
            findings.append(
                LintFinding(
                    "DESCRIPTION_TOO_SHORT",
                    "warning",
                    2,
                    f"Description has {len(words)} words; recommend >= {cfg.min_description_words} for reliable triggering",
                )
            )
        if len(description) > cfg.max_description_chars:
            findings.append(
                LintFinding(
                    "DESCRIPTION_TOO_LONG",
                    "warning",
                    2,
                    f"Description is {len(description)} chars (limit {cfg.max_description_chars})",
                )
            )
        if VAGUE_DESC_RE.search(description):
            findings.append(
                LintFinding("VAGUE_DESCRIPTION", "warning", 2, "Description contains vague non-actionable phrasing")
            )
        if cfg.require_trigger_hint and not TRIGGER_HINT_RE.search(description):
            findings.append(
                LintFinding(
                    "MISSING_TRIGGER_CONTEXT",
                    "warning",
                    2,
                    "Description lacks explicit trigger cues (e.g. 'Use when ...')",
                )
            )

    # 3. Body size & unclosed code fences
    body_lines = parsed.body.splitlines()
    if not parsed.body.strip():
        findings.append(LintFinding("EMPTY_BODY", "error", parsed.body_start_line, "SKILL.md body has no instructions"))
    elif len(body_lines) > cfg.max_body_lines_error:
        findings.append(
            LintFinding(
                "BODY_OVERSIZED",
                "error",
                parsed.body_start_line,
                f"Body is {len(body_lines)} lines (exceeds hard limit {cfg.max_body_lines_error}); split into references/",
            )
        )
    elif len(body_lines) > cfg.max_body_lines_warn:
        findings.append(
            LintFinding(
                "BODY_LARGE",
                "warning",
                parsed.body_start_line,
                f"Body is {len(body_lines)} lines (exceeds recommended {cfg.max_body_lines_warn})",
            )
        )

    open_fence: Optional[Tuple[str, int]] = None
    for offset, line in enumerate(body_lines):
        lineno = parsed.body_start_line + offset
        m = FENCE_RE.match(line)
        if m:
            marker = m.group(1)[0]
            if open_fence is None:
                open_fence = (marker, lineno)
            elif open_fence[0] == marker:
                open_fence = None
    if open_fence is not None:
        findings.append(
            LintFinding("UNCLOSED_CODE_FENCE", "error", open_fence[1], "Unclosed markdown code fence in body")
        )

    # 4. Relative asset links and path traversal checks
    seen_targets: Set[Tuple[int, str]] = set()
    for offset, line in enumerate(body_lines):
        lineno = parsed.body_start_line + offset
        targets = [m.group(1) for m in MD_LINK_RE.finditer(line)]
        targets.extend(m.group(1) for m in BACKTICK_ASSET_RE.finditer(line))
        for raw_target in targets:
            target = raw_target.split("#", 1)[0].split("?", 1)[0].strip()
            if not target or _is_external_or_anchor(raw_target):
                continue
            if (lineno, target) in seen_targets:
                continue
            seen_targets.add((lineno, target))
            norm = posixpath.normpath(target.replace("\\", "/"))
            if norm.startswith("..") or norm.startswith("/"):
                findings.append(
                    LintFinding(
                        "ASSET_PATH_TRAVERSAL",
                        "error",
                        lineno,
                        f"Relative asset link '{target}' escapes skill directory",
                    )
                )
            elif normalized_existing is not None and norm.removeprefix("./") not in normalized_existing:
                findings.append(
                    LintFinding(
                        "BROKEN_ASSET_LINK",
                        "error",
                        lineno,
                        f"Referenced local asset '{target}' does not exist in skill package",
                    )
                )

    # 5. Secret patterns across full document
    if cfg.check_secrets:
        for idx, line in enumerate(content.splitlines(), start=1):
            for code, pattern in SECRET_PATTERNS:
                if pattern.search(line):
                    findings.append(
                        LintFinding(
                            "SECRET_EXPOSED",
                            "error",
                            idx,
                            f"Potential credential detected ({code})",
                        )
                    )

    penalty = sum(SEVERITY_PENALTY.get(f.severity, 5) for f in findings)
    score = max(0, 100 - penalty)
    has_errors = any(f.severity == "error" for f in findings)

    return LintReport(
        valid=not has_errors,
        score=score,
        frontmatter=fm,
        findings=tuple(findings),
        stats={
            "total_lines": len(content.splitlines()),
            "body_lines": len(body_lines),
            "estimated_tokens": max(1, len(content) // 4),
            "finding_count": len(findings),
        },
    )


def lint_skill_directory(
    skill_dir: str,
    policy: Optional[LintPolicy] = None,
) -> LintReport:
    """Load SKILL.md from a directory and lint links against actual relative files."""
    root = Path(skill_dir)
    skill_file = root / "SKILL.md"
    if not skill_file.is_file():
        raise LintError(f"SKILL.md not found in {skill_dir}")
    existing: Set[str] = set()
    for p in root.rglob("*"):
        if p.is_file():
            existing.add(p.relative_to(root).as_posix())
    content = skill_file.read_text(encoding="utf-8")
    return lint_skill_markdown(
        content=content,
        existing_files=existing,
        expected_skill_name=root.name,
        policy=policy,
    )
