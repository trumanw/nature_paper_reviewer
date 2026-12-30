#!/usr/bin/env python3
"""Estimate NMI Article word counts from TeX, Markdown, or plain text."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path


WORD_RE = re.compile(r"[A-Za-z0-9]+(?:['-][A-Za-z0-9]+)?")


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def strip_tex_comments(text: str) -> str:
    lines = []
    for line in text.splitlines():
        stripped = []
        escaped = False
        for char in line:
            if char == "\\" and not escaped:
                escaped = True
                stripped.append(char)
                continue
            if char == "%" and not escaped:
                break
            escaped = False
            stripped.append(char)
        lines.append("".join(stripped))
    return "\n".join(lines)


def tex_to_plain(text: str) -> str:
    text = strip_tex_comments(text)
    text = re.sub(r"\\begin\{(figure|table|equation|align|lstlisting|verbatim)\*?\}.*?\\end\{\1\*?\}", " ", text, flags=re.S)
    text = re.sub(r"\\(cite|citep|citet|ref|eqref|label|includegraphics|url|href)(\[[^\]]*\])?\{[^{}]*\}", " ", text)
    text = re.sub(r"\\[a-zA-Z]+\*?(?:\[[^\]]*\])?", " ", text)
    text = re.sub(r"[{}$]", " ", text)
    return text


def md_to_plain(text: str) -> str:
    text = re.sub(r"```.*?```", " ", text, flags=re.S)
    text = re.sub(r"`[^`]+`", " ", text)
    text = re.sub(r"!\[[^\]]*\]\([^)]+\)", " ", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"^#+\s*", "", text, flags=re.M)
    return text


def word_count(text: str) -> int:
    return len(WORD_RE.findall(text))


def extract_between(text: str, start_pat: str, end_pats: list[str]) -> str | None:
    start = re.search(start_pat, text, flags=re.I | re.M)
    if not start:
        return None
    rest = text[start.end() :]
    end_idx = len(rest)
    for pat in end_pats:
        match = re.search(pat, rest, flags=re.I | re.M)
        if match:
            end_idx = min(end_idx, match.start())
    return rest[:end_idx]


def split_sections(raw: str, suffix: str) -> dict[str, str]:
    if suffix == ".tex":
        abstract = extract_between(
            raw,
            r"\\begin\{abstract\}",
            [r"\\end\{abstract\}"],
        ) or ""
        body = extract_between(raw, r"\\begin\{document\}", [r"\\end\{document\}"]) or raw
        methods = extract_between(
            body,
            r"\\section\*?\{Methods\}",
            [r"\\section\*?\{", r"\\bibliography", r"\\begin\{thebibliography\}"],
        ) or extract_between(
            body,
            r"\\section\*?\{Online Methods\}",
            [r"\\section\*?\{", r"\\bibliography", r"\\begin\{thebibliography\}"],
        ) or ""
        references = ""
        bib = re.search(r"\\bibliography\{|\\begin\{thebibliography\}", body)
        if bib:
            references = body[bib.start() :]
        main = body
        main = re.sub(r"\\begin\{abstract\}.*?\\end\{abstract\}", " ", main, flags=re.S)
        main = re.sub(r"\\section\*?\{Methods\}.*", " ", main, flags=re.S)
        main = re.sub(r"\\section\*?\{Online Methods\}.*", " ", main, flags=re.S)
        main = re.sub(r"\\bibliography\{.*", " ", main, flags=re.S)
        main = re.sub(r"\\begin\{thebibliography\}.*", " ", main, flags=re.S)
        return {
            "abstract": tex_to_plain(abstract),
            "main": tex_to_plain(main),
            "methods": tex_to_plain(methods),
            "references": references,
        }

    plain_src = raw
    abstract = extract_between(
        plain_src,
        r"^#+\s*Abstract\s*$",
        [r"^#+\s+\S"],
    ) or extract_between(plain_src, r"^Abstract\s*$", [r"^[A-Z][A-Za-z ]+$"]) or ""
    methods = extract_between(
        plain_src,
        r"^#+\s*(Methods|Online Methods)\s*$",
        [r"^#+\s+\S"],
    ) or ""
    references = extract_between(
        plain_src,
        r"^#+\s*(References|Bibliography)\s*$",
        [r"^#+\s+\S"],
    ) or ""
    main = plain_src
    main = re.sub(r"^#+\s*Abstract\s*$.*?(?=^#+\s+\S)", " ", main, flags=re.I | re.M | re.S)
    main = re.sub(r"^#+\s*(Methods|Online Methods)\s*$.*", " ", main, flags=re.I | re.M | re.S)
    converter = md_to_plain if suffix in {".md", ".markdown"} else (lambda x: x)
    return {
        "abstract": converter(abstract),
        "main": converter(main),
        "methods": converter(methods),
        "references": references,
    }


def count_display_items(raw: str, suffix: str) -> dict[str, int]:
    if suffix == ".tex":
        figures = len(re.findall(r"\\begin\{figure\*?\}", raw))
        tables = len(re.findall(r"\\begin\{table\*?\}", raw))
    else:
        figures = len(re.findall(r"!\[[^\]]*\]\([^)]+\)", raw)) + len(
            re.findall(r"^#+\s*Fig(?:ure)?\.?\s*\d+", raw, flags=re.I | re.M)
        )
        tables = len(re.findall(r"^#+\s*Table\s*\d+", raw, flags=re.I | re.M))
    return {"figures": figures, "tables": tables, "display_items": figures + tables}


def count_references(raw: str, suffix: str, references_text: str) -> int:
    if suffix == ".tex":
        bibitems = len(re.findall(r"\\bibitem\b", raw))
        if bibitems:
            return bibitems
        cites = set(re.findall(r"\\cite[tp]?\*?\{([^}]+)\}", raw))
        keys = []
        for group in cites:
            keys.extend(k.strip() for k in group.split(",") if k.strip())
        return len(set(keys))
    numbered = re.findall(r"^\s*(?:\[\d+\]|\d+\.)\s+\S+", references_text, flags=re.M)
    return len(numbered)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manuscript", type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    path = args.manuscript
    if not path.is_file():
        print(f"File not found: {path}", file=sys.stderr)
        return 1

    suffix = path.suffix.lower()
    if suffix not in {".tex", ".md", ".markdown", ".txt"}:
        print("Supported inputs: .tex, .md, .markdown, .txt", file=sys.stderr)
        return 1

    raw = read_text(path)
    sections = split_sections(raw, suffix)
    displays = count_display_items(raw, suffix)
    result = {
        "file": str(path),
        "abstract_words": word_count(sections["abstract"]),
        "main_text_words": word_count(sections["main"]),
        "methods_words": word_count(sections["methods"]),
        "references": count_references(raw, suffix, sections["references"]),
        **displays,
        "limits": {
            "main_text_words": 3500,
            "abstract_words": 150,
            "display_items": 6,
            "references_guideline": 50,
        },
    }
    result["flags"] = {
        "main_text_over_limit": result["main_text_words"] > 3500,
        "abstract_over_limit": result["abstract_words"] > 150,
        "display_items_over_limit": result["display_items"] > 6,
        "references_over_guideline": result["references"] > 50,
    }

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(f"file: {result['file']}")
        print(f"abstract_words: {result['abstract_words']} / 150")
        print(f"main_text_words: {result['main_text_words']} / 3500")
        print(f"methods_words: {result['methods_words']} (excluded from main-text cap)")
        print(f"display_items: {result['display_items']} / 6  (figures={result['figures']}, tables={result['tables']})")
        print(f"references: {result['references']} / ~50 guideline")
        for key, flagged in result["flags"].items():
            if flagged:
                print(f"FLAG: {key}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
