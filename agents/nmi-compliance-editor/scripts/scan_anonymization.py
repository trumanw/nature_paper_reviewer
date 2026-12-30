#!/usr/bin/env python3
"""Scan manuscript and code files for double-anonymized review leaks."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path


TEXT_SUFFIXES = {
    ".tex", ".md", ".txt", ".py", ".yml", ".yaml", ".toml", ".cfg", ".ini",
    ".json", ".r", ".jl", ".sh", ".ipynb", ".rst", ".c", ".cpp", ".h",
}
EXCLUDED_DIRS = {
    "venv", "env", "site-packages", "node_modules", "__pycache__", "data", "datasets",
    "checkpoints", "ckpt", "ckpts", "weights", "wandb", "mlruns", "logs", "backup", "backups",
    "archive", "archives", "old", "old_runs", "deprecated", "review_outputs", "review_archive", "paper_reviews", "build", "dist",
}
INCLUDE_RE = re.compile(r"\\(?:input|include|subfile)\s*\{([^}]+)\}")

PATTERNS = [
    ("email", re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.I)),
    ("orcid", re.compile(r"\b\d{4}-\d{4}-\d{4}-\d{3}[\dX]\b")),
    ("github_url", re.compile(r"https?://(?:www\.)?github\.com/[A-Za-z0-9_.-]+", re.I)),
    ("gitlab_url", re.compile(r"https?://(?:www\.)?gitlab\.com/[A-Za-z0-9_.-]+", re.I)),
    ("huggingface_url", re.compile(r"https?://(?:www\.)?huggingface\.co/[A-Za-z0-9_.-]+", re.I)),
    ("home_path", re.compile(r"(?:/home/|/Users/|[A-Z]:\\Users\\)[A-Za-z0-9_.-]+")),
    ("acknowledgements", re.compile(r"\backnowledge?ments?\b", re.I)),
    ("affiliation_cue", re.compile(r"\b(University|Institute|Department of|College of|Laboratory)\b")),
    ("self_citation", re.compile(r"\b(as we (?:have )?shown|in our (?:previous|prior|earlier) (?:work|paper|study)|our (?:previous|prior|earlier) (?:work|paper|study))\b", re.I)),
    ("grant_id", re.compile(r"\b(?:grant|award)\s*(?:no\.|number|#)?\s*(?=[A-Z0-9-]*\d)[A-Z0-9-]{4,}\b", re.I)),
    ("author_field", re.compile(r"__author__\s*=\s*\S+|\\author\s*\{[^}]{2,}", re.I)),
]
PRIORITY = ["author_term", "author_field", "email", "orcid", "home_path", "grant_id", "self_citation",
            "acknowledgements", "github_url", "gitlab_url", "huggingface_url", "affiliation_cue"]


def tex_includes(path: Path) -> list[Path]:
    files: list[Path] = []

    def walk(current: Path) -> None:
        if current in files:
            return
        files.append(current)
        text = re.sub(r"(?<!\\)%.*", "", current.read_text(encoding="utf-8", errors="replace"))
        for name in INCLUDE_RE.findall(text):
            for base in (path.parent, current.parent):
                target = next((c for c in (base / name.strip(), base / f"{name.strip()}.tex") if c.is_file()), None)
                if target:
                    walk(target)
                    break

    walk(path)
    return files


def iter_files(paths: list[Path], excluded: set[str]) -> tuple[list[Path], list[str]]:
    files: list[Path] = []
    missing: list[str] = []
    for path in paths:
        if path.is_file():
            files.extend(tex_includes(path) if path.suffix.lower() == ".tex" else [path])
        elif path.is_dir():
            for folder, dirs, names in os.walk(path):
                dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d.lower() not in excluded)
                files.extend(Path(folder) / n for n in sorted(names) if Path(n).suffix.lower() in TEXT_SUFFIXES)
        else:
            missing.append(str(path))
    return list(dict.fromkeys(files)), missing


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="*", type=Path)
    parser.add_argument("--also", action="append", default=[], type=Path)
    parser.add_argument("--files-from", type=Path, help="File listing one path per line to scan")
    parser.add_argument("--term", action="append", default=[], help="Author name, lab, or institution to flag")
    parser.add_argument("--exclude", action="append", default=[], help="Additional directory name to skip")
    parser.add_argument("--max-file-kb", type=int, default=512, help="Skip larger files found inside directories")
    parser.add_argument("--max-findings", type=int, default=50, help="Maximum distinct findings shown (0 = all)")
    parser.add_argument("--output", type=Path, help="Write every finding to this file as JSON")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    paths = list(args.paths) + list(args.also)
    if args.files_from:
        if not args.files_from.is_file():
            print(f"File list not found: {args.files_from}", file=sys.stderr)
            return 1
        paths += [Path(line.strip()) for line in args.files_from.read_text(encoding="utf-8").splitlines() if line.strip()]
    explicit = {p for p in paths if p.is_file()}
    files, missing = iter_files(paths, EXCLUDED_DIRS | {e.lower() for e in args.exclude})
    if not files:
        print("No readable files found.", file=sys.stderr)
        return 1

    patterns = PATTERNS + [("author_term", re.compile(re.escape(t.strip()), re.I)) for t in args.term if t.strip()]
    grouped: dict[tuple[str, str], dict] = {}
    skipped: list[str] = []
    scanned = total = 0
    for path in files:
        try:
            if path not in explicit and path.suffix.lower() != ".tex" and path.stat().st_size > args.max_file_kb * 1024:
                skipped.append(str(path))
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            skipped.append(str(path))
            continue
        scanned += 1
        for line_no, line in enumerate(text.splitlines(), start=1):
            for kind, pattern in patterns:
                for match in pattern.finditer(line[:5000]):
                    total += 1
                    value = match.group(0)
                    entry = grouped.setdefault((kind, value.lower()), {
                        "kind": kind, "match": value, "count": 0, "file": str(path), "line": line_no,
                        "context": line.strip()[:160],
                    })
                    entry["count"] += 1

    findings = sorted(grouped.values(), key=lambda f: (PRIORITY.index(f["kind"]), -f["count"]))
    payload = {
        "files_scanned": scanned, "files_skipped": skipped, "paths_missing": missing,
        "leak_count": total, "distinct_findings": len(findings),
        "by_kind": dict(Counter(f["kind"] for f in findings)), "findings": findings,
    }
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    shown = findings[: args.max_findings] if args.max_findings > 0 else findings
    if args.json:
        print(json.dumps({**payload, "findings": shown, "truncated": len(findings) - len(shown)}, indent=2, ensure_ascii=False))
        return 0
    print(f"files_scanned: {scanned}")
    print(f"leak_count: {total} ({len(findings)} distinct)")
    if skipped:
        print(f"files_skipped: {len(skipped)} (too large or unreadable)")
    for path in missing:
        print(f"WARNING: path not found: {path}")
    if findings:
        print("by_kind: " + ", ".join(f"{k}={v}" for k, v in payload["by_kind"].items()))
    for f in shown:
        print(f"{f['file']}:{f['line']}: [{f['kind']}] {f['match']} (x{f['count']})")
    if len(shown) < len(findings):
        where = f"see {args.output}" if args.output else "use --output or --max-findings 0"
        print(f"... {len(findings) - len(shown)} more distinct findings; {where}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
