#!/usr/bin/env python3
"""Scan manuscript and code files for double-anonymized review leaks."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path


TEXT_SUFFIXES = {
    ".tex",
    ".md",
    ".txt",
    ".py",
    ".yml",
    ".yaml",
    ".json",
    ".bib",
    ".r",
    ".ipynb",
}

PATTERNS = [
    ("email", re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.I)),
    ("orcid", re.compile(r"\b\d{4}-\d{4}-\d{4}-\d{3}[\dX]\b")),
    ("github_url", re.compile(r"https?://(?:www\.)?github\.com/[A-Za-z0-9_.-]+", re.I)),
    ("gitlab_url", re.compile(r"https?://(?:www\.)?gitlab\.com/[A-Za-z0-9_.-]+", re.I)),
    ("huggingface_url", re.compile(r"https?://(?:www\.)?huggingface\.co/[A-Za-z0-9_.-]+", re.I)),
    ("acknowledgements", re.compile(r"\backnowledgements?\b", re.I)),
    ("affiliation_cue", re.compile(r"\b(University|Institute|Department of|College of|Laboratory)\b")),
    ("self_citation", re.compile(r"\b(as we have shown|in our previous work|our earlier paper)\b", re.I)),
    ("grant_id", re.compile(r"\b(grant|award)\s*(no\.|number|#)?\s*[A-Z0-9-]{4,}\b", re.I)),
]


def iter_files(paths: list[Path]) -> list[Path]:
    files: list[Path] = []
    for path in paths:
        if path.is_file():
            files.append(path)
        elif path.is_dir():
            for child in path.rglob("*"):
                if child.is_file() and child.suffix.lower() in TEXT_SUFFIXES:
                    files.append(child)
    return files


def scan_file(path: Path, extra_terms: list[str]) -> list[dict[str, str | int]]:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return [{"file": str(path), "line": 0, "kind": "read-error", "match": str(exc)}]

    findings: list[dict[str, str | int]] = []
    compiled_terms = [
        ("author_term", re.compile(re.escape(term), re.I))
        for term in extra_terms
        if term.strip()
    ]
    for line_no, line in enumerate(text.splitlines(), start=1):
        for kind, pattern in PATTERNS + compiled_terms:
            for match in pattern.finditer(line):
                findings.append(
                    {
                        "file": str(path),
                        "line": line_no,
                        "kind": kind,
                        "match": match.group(0),
                    }
                )
    return findings


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+", type=Path)
    parser.add_argument("--also", action="append", default=[], type=Path)
    parser.add_argument("--term", action="append", default=[], help="Author name, lab, or institution to flag")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    files = iter_files(list(args.paths) + list(args.also))
    if not files:
        print("No readable files found.", file=sys.stderr)
        return 1

    findings: list[dict[str, str | int]] = []
    for path in files:
        findings.extend(scan_file(path, args.term))

    payload = {"files_scanned": len(files), "findings": findings, "leak_count": len(findings)}
    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        print(f"files_scanned: {payload['files_scanned']}")
        print(f"leak_count: {payload['leak_count']}")
        for item in findings:
            print(f"{item['file']}:{item['line']}: [{item['kind']}] {item['match']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
