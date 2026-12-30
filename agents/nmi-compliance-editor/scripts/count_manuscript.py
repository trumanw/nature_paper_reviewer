#!/usr/bin/env python3
"""Estimate NMI Article word, display-item, and reference counts.

Supports TeX (with recursive \\input/\\include expansion), Markdown, and plain text.
The parsing helpers are also used by the shared scripts in the package root.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path


WORD_RE = re.compile(r"[A-Za-z0-9]+(?:['’-][A-Za-z0-9]+)*")
SUPPORTED = {".tex", ".md", ".markdown", ".txt"}
LOW_WORD_WARNING = 500

LIMITS = {"main_text_words": 3500, "abstract_words": 150, "display_items": 6, "references_guideline": 50}

INCLUDE_RE = re.compile(r"\\(?:input|include|subfile)\s*\{([^}]+)\}|\\input\s+([^\s{}\\]+)")
CITE_RE = re.compile(
    r"\\(?:[a-zA-Z]*cite[a-zA-Z]*|nocite)\*?\s*(?:\[[^\]]*\]\s*){0,2}\{([^}]*)\}"
)
BIB_RE = re.compile(r"\\(?:bibliography|addbibresource)\s*(?:\[[^\]]*\])?\s*\{([^}]+)\}")
FLOAT_RE = re.compile(r"\\begin\{(figure|table|wrapfigure|wraptable|sidewaysfigure|sidewaystable)(\*?)\}.*?\\end\{\1\2\}", re.S)
DROP_ENV_RE = re.compile(
    r"\\begin\{(equation|align|alignat|gather|multline|eqnarray|displaymath|math|lstlisting|verbatim|minted|algorithm|algorithmic|tikzpicture|tabular|tabularx|longtable|thebibliography)\*?\}.*?\\end\{\1\*?\}",
    re.S,
)

ABSTRACT_RE = re.compile(r"^abstract$", re.I)
METHODS_RE = re.compile(r"^(online\s+)?methods?$|^materials\s+and\s+methods$|^methods\s+and\s+materials$", re.I)
REFS_RE = re.compile(r"^(references|bibliography|literature cited|works cited)$", re.I)
BACK_RE = re.compile(
    r"^(acknowledge?ments?|author contributions?|competing interests?|conflicts? of interests?|data availability|code availability|data and code availability|funding|ethics declarations?)$",
    re.I,
)
SUPP_RE = re.compile(r"^(appendix|appendices|supplementary|supplemental|extended data)\b(?!\s+\S+\s+(?:proves|shows|gives|provides|contains|describes))", re.I)
METHOD_LIKE_RE = re.compile(r"method|approach|experimental setup|implementation", re.I)


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def strip_tex_comments(text: str) -> str:
    return re.sub(r"(?<!\\)((?:\\\\)*)%.*", r"\1", text)


# ---------------------------------------------------------------- expansion

def resolve_include(name: str, root: Path, current: Path) -> Path | None:
    name = name.strip()
    for base in (root, current):
        for candidate in (base / name, base / f"{name}.tex"):
            if candidate.is_file():
                return candidate
    return None


def expand_tex(path: Path) -> tuple[str, list[Path], list[str]]:
    """Return (text, included files, warnings) with includes expanded."""
    root = path.parent
    files: list[Path] = []
    warnings: list[str] = []

    def expand(current: Path, stack: tuple[Path, ...]) -> str:
        resolved = current.resolve()
        if resolved in stack:
            warnings.append(f"circular include skipped: {current}")
            return ""
        if current not in files:
            files.append(current)
        text = strip_tex_comments(read_text(current))

        def replace(match: re.Match) -> str:
            name = match.group(1) or match.group(2)
            target = resolve_include(name, root, current.parent)
            if target is None:
                warnings.append(f"included file not found: {name} (in {current.name})")
                return ""
            return expand(target, stack + (resolved,))

        return INCLUDE_RE.sub(replace, text)

    return expand(path, ()), files, warnings


def braced(text: str, start: int) -> tuple[str, int]:
    """Read a balanced {...} group whose opening brace is at `start`."""
    depth = 0
    for index in range(start, len(text)):
        char = text[index]
        if char == "{" and text[index - 1:index] != "\\":
            depth += 1
        elif char == "}" and text[index - 1:index] != "\\":
            depth -= 1
            if depth == 0:
                return text[start + 1:index], index + 1
    return text[start + 1:], len(text)


def command_args(text: str, command: str) -> list[str]:
    args = []
    for match in re.finditer(rf"\\{command}\*?\s*(?:\[[^\]]*\])?\s*\{{", text):
        args.append(braced(text, match.end() - 1)[0])
    return args


def drop_command(text: str, commands: str, groups: int = 1) -> str:
    pattern = re.compile(rf"\\(?:{commands})\*?\s*(?:\[[^\]]*\])?\s*\{{")
    out, pos = [], 0
    while True:
        match = pattern.search(text, pos)
        if not match:
            out.append(text[pos:])
            return "".join(out)
        out.append(text[pos:match.start()])
        _, pos = braced(text, match.end() - 1)
        for _ in range(groups - 1):
            while pos < len(text) and text[pos].isspace():
                pos += 1
            if pos < len(text) and text[pos] == "{":
                _, pos = braced(text, pos)
        out.append(" ")


# ---------------------------------------------------------------- plain text

def tex_to_plain(text: str) -> str:
    text = FLOAT_RE.sub(" ", text)
    text = DROP_ENV_RE.sub(" ", text)
    text = re.sub(r"\$\$.*?\$\$|\\\[.*?\\\]", " ", text, flags=re.S)
    text = re.sub(r"(?<!\\)\$(?:\\.|[^$\\])+\$|\\\(.*?\\\)", " X ", text, flags=re.S)
    text = CITE_RE.sub(" ", text)
    text = drop_command(text, r"ref|eqref|autoref|cref|Cref|label|includegraphics|url|bibliography|bibliographystyle|addbibresource|vspace|hspace|vskip|title|author|date|affil|affiliation|thanks|caption")
    text = drop_command(text, r"href|textcolor|color")
    text = drop_command(text, r"setlength|addtolength", 2)
    text = drop_command(text, r"rule", 2)
    text = re.sub(r"\\(?:begin|end)\{[^}]*\}(?:\[[^\]]*\])?", " ", text)
    text = re.sub(r"\\\\\s*(?:\[[^\]]*\])?", " ", text)
    text = re.sub(r"\\([%&_#$])", r"\1", text)
    text = re.sub(r"\\[a-zA-Z@]+\*?(?:\[[^\]]*\])?", " ", text)
    return re.sub(r"[{}~]", " ", text)


def md_to_plain(text: str) -> str:
    text = re.sub(r"```.*?```|<!--.*?-->|\$\$.*?\$\$", " ", text, flags=re.S)
    text = re.sub(r"^\s*\|.*\|\s*$", " ", text, flags=re.M)
    text = re.sub(r"^\s*(?:\*\*)?(?:Fig(?:ure)?\.?|Table)\s*\d+[.:|].*$", " ", text, flags=re.M | re.I)
    text = re.sub(r"!\[[^\]]*\]\([^)]+\)", " ", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"\[@?[^\]]*@[^\]]*\]|\[\d+(?:[,–-]\s*\d+)*\]", " ", text)
    return re.sub(r"^#+\s*", "", text, flags=re.M)


def word_count(text: str) -> int:
    return len(WORD_RE.findall(text))


def clean_title(title: str, fmt: str) -> str:
    if fmt == "tex":
        title = tex_to_plain(title)
    title = re.sub(r"[*_`]", "", title)
    title = re.sub(r"^\s*(?:\d+(?:\.\d+)*\.?|[IVX]+\.)\s+", "", title.strip())
    return " ".join(title.split()).rstrip(".:")


# ---------------------------------------------------------------- sections

def classify(title: str) -> str:
    if ABSTRACT_RE.match(title):
        return "abstract"
    if METHODS_RE.match(title):
        return "methods"
    if REFS_RE.match(title):
        return "references"
    if BACK_RE.match(title):
        return "back"
    if SUPP_RE.match(title):
        return "supplement"
    return "main"


def tex_sections(text: str) -> tuple[str, list[dict]]:
    """Split a TeX document into (abstract, sections)."""
    body_match = re.search(r"\\begin\{document\}(.*?)(?:\\end\{document\}|$)", text, re.S)
    body = body_match.group(1) if body_match else text

    abstract = ""
    env = re.search(r"\\begin\{abstract\}(.*?)\\end\{abstract\}", body, re.S)
    if env:
        abstract = env.group(1)
        body = body[:env.start()] + "\n" + body[env.end():]
    else:
        cmd = re.search(r"\\abstract\s*\{", text)
        if cmd:
            abstract = braced(text, cmd.end() - 1)[0]
            body = drop_command(body, "abstract")

    # (start, content_start, title, forced kind)
    marks: list[tuple[int, int, str, str | None]] = []
    for match in re.finditer(r"\\section\*?\s*(?:\[[^\]]*\])?\s*\{", body):
        title, end = braced(body, match.end() - 1)
        marks.append((match.start(), end, clean_title(title, "tex"), None))
    for match in re.finditer(r"\\appendix\b|\\begin\{appendices\}", body):
        marks.append((match.start(), match.end(), "Appendix", "supplement"))
    for match in re.finditer(r"\\begin\{thebibliography\}|\\bibliography\s*\{|\\printbibliography", body):
        marks.append((match.start(), match.start(), "References", "references"))
    for match in re.finditer(r"\\(?:acks|acknowledgments|acknowledgements)\b", body):
        marks.append((match.start(), match.end(), "Acknowledgements", "back"))
    marks.sort(key=lambda mark: mark[0])

    sections = []
    first = marks[0][0] if marks else len(body)
    front = body[:first]
    # NMI introductions carry no heading, so text before the first section is main text.
    front = re.sub(r"\\begin\{(?:center|titlepage)\}.*?\\end\{(?:center|titlepage)\}", " ", front, flags=re.S)
    front = re.sub(r"\\maketitle|\\tableofcontents", " ", front)
    if word_count(tex_to_plain(front)) or FLOAT_RE.search(front):
        sections.append({"title": "Introduction (unheaded)" if marks else "Body", "kind": "main", "text": front})

    in_supplement = False
    for index, (start, content, title, forced) in enumerate(marks):
        end = marks[index + 1][0] if index + 1 < len(marks) else len(body)
        kind = forced or classify(title)
        if kind == "supplement":
            in_supplement = True
        elif in_supplement and kind != "references":
            kind = "supplement"
        chunk = body[content:end]
        if kind == "abstract":
            abstract = abstract or chunk
            continue
        if not chunk.strip():
            continue
        sections.append({"title": title, "kind": kind, "text": chunk})
    return abstract, sections


def md_sections(text: str) -> tuple[str, list[dict]]:
    text = re.sub(r"\A---\n.*?\n---\n", "", text, flags=re.S)
    headings = list(re.finditer(r"^(#{1,6})\s+(.+?)\s*#*\s*$", text, re.M))
    if headings:
        levels = [len(h.group(1)) for h in headings]
        top = min(levels)
        if levels.count(top) == 1 and levels[0] == top and len(set(levels)) > 1:
            text_start = headings[0].end()
            headings = headings[1:]
            top = min(len(h.group(1)) for h in headings)
        else:
            text_start = 0
        marks = [(h.start(), h.end(), clean_title(h.group(2), "md")) for h in headings if len(h.group(1)) <= top]
    else:
        text_start = 0
        known = r"Abstract|Introduction|Background|Related [Ww]orks?|Results|Discussion|Conclusions?|Methods?|Online Methods|Materials and [Mm]ethods|References|Bibliography|Acknowledge?ments?|Data [Aa]vailability|Code [Aa]vailability|(?:Appendix|Appendices|Supplementary (?:Information|Materials?|Data))(?: [A-Z0-9])?"
        marks = [(m.start(), m.end(), m.group(1)) for m in re.finditer(rf"^\s*({known})\s*:?\s*$", text, re.M)]

    abstract, sections = "", []
    front = text[text_start: marks[0][0] if marks else len(text)]
    inline = re.search(r"^\s*\**Abstract\**\s*[:.—-]\s*(.+?)(?:\n\s*\n|\Z)", front, re.M | re.S | re.I)
    if inline:
        abstract = inline.group(1)
        front = front[:inline.start()] + front[inline.end():]
    if front.strip():
        sections.append({"title": "Introduction (unheaded)" if marks else "Body", "kind": "main", "text": front})
    in_supplement = False
    for index, (_, content, title) in enumerate(marks):
        end = marks[index + 1][0] if index + 1 < len(marks) else len(text)
        kind = classify(title)
        chunk = text[content:end]
        if kind == "supplement":
            in_supplement = True
        elif in_supplement and kind != "references":
            kind = "supplement"
        if kind == "abstract":
            abstract = abstract or chunk
            continue
        sections.append({"title": title, "kind": kind, "text": chunk})
    return abstract, sections


# ---------------------------------------------------------------- display items and references

def display_items(section: dict, fmt: str) -> list[dict]:
    items = []
    where = "supplement" if section["kind"] == "supplement" else "main"
    text = section["text"]
    if fmt == "tex":
        for match in FLOAT_RE.finditer(text):
            block = match.group(0)
            captions = command_args(block, "caption")
            caption = " ".join(captions[0].split()) if captions else ""
            labels = command_args(block, "label")
            place = where
            if re.match(r"\W*(?:\\textbf\{)?extended data", caption, re.I) or any(re.search(r"extended|^ed[_:-]", l, re.I) for l in labels):
                place = "supplement"
            items.append({
                "type": "figure" if "figure" in match.group(1) else "table",
                "label": labels[0] if labels else "",
                "files": command_args(block, "includegraphics"),
                "caption": caption,
                "section": section["title"],
                "placement": place,
            })
        return items

    seen = set()
    for match in re.finditer(r"^\s*(?:#+\s*)?(?:\*\*|__)?(Extended Data |Supplementary )?(Fig(?:ure)?\.?|Table)\s*(S?\d+)[.:|\s*]*(.*)$", text, re.M | re.I):
        line = match.group(0)
        if not re.match(r"^\s*(?:#+\s*|\*\*|__)?(?:Extended Data |Supplementary )?(?:Fig(?:ure)?\.?|Table)\s*S?\d+\s*(?:[.:|]|\*\*|$)", line, re.I) and not line.lstrip().startswith("#"):
            continue
        kind = "table" if match.group(2).lower() == "table" else "figure"
        key = (match.group(1) or "", kind, match.group(3))
        if key in seen:
            continue
        seen.add(key)
        place = "supplement" if match.group(1) or match.group(3).upper().startswith("S") else where
        items.append({"type": kind, "label": f"{match.group(2)} {match.group(3)}", "files": [], "caption": match.group(4).strip(), "section": section["title"], "placement": place})
    images = re.findall(r"!\[([^\]]*)\]\(([^)\s]+)", text)
    figures = [item for item in items if item["type"] == "figure"]
    if figures:
        for item, (_, src) in zip(figures, images):
            item["files"] = [src]
    else:
        for alt, src in images:
            items.append({"type": "figure", "label": "", "files": [src], "caption": alt, "section": section["title"], "placement": where})
    if not any(item["type"] == "table" for item in items):
        for _ in re.finditer(r"^\s*\|?\s*:?-{3,}:?\s*\|[\s:|-]*$", text, re.M):
            items.append({"type": "table", "label": "", "files": [], "caption": "", "section": section["title"], "placement": where})
    return items


def cite_keys(text: str) -> list[str]:
    keys: list[str] = []
    for match in CITE_RE.finditer(text):
        for key in match.group(1).split(","):
            key = key.strip()
            if key and key not in keys:
                keys.append(key)
    return keys


def bib_files(text: str, root: Path) -> tuple[list[Path], list[str]]:
    found, warnings = [], []
    for group in BIB_RE.findall(text):
        for name in group.split(","):
            name = name.strip()
            candidate = root / (name if name.endswith(".bib") else f"{name}.bib")
            if candidate.is_file():
                found.append(candidate)
            else:
                warnings.append(f"bibliography file not found: {name}")
    return found, warnings


def split_reference_list(text: str) -> list[str]:
    text = text.strip()
    if not text:
        return []
    numbered = re.split(r"^\s*(?:\[\d+\]|\d+[.)])\s+", text, flags=re.M)
    if len(numbered) > 1:
        parts = numbered[1:]
    else:
        bullets = re.split(r"^\s*[-*]\s+", text, flags=re.M)
        parts = bullets[1:] if len(bullets) > 1 else re.split(r"\n\s*\n", text)
        if len(parts) == 1:
            parts = text.splitlines()
    return [" ".join(part.split()) for part in parts if part.strip()]


# ---------------------------------------------------------------- document

def load_document(path: Path) -> dict:
    """Parse a manuscript into sections, display items, and reference pointers."""
    fmt = "tex" if path.suffix.lower() == ".tex" else "md"
    if fmt == "tex":
        text, files, warnings = expand_tex(path)
        abstract, sections = tex_sections(text)
        bibs, bib_warnings = bib_files(text, path.parent)
        warnings += bib_warnings
        keys = cite_keys(text)
        bibitems = re.findall(r"\\bibitem\s*(?:\[(?:[^\[\]]|\[[^\]]*\])*\])?\s*\{([^}]+)\}(.*?)(?=\\bibitem|\\end\{thebibliography\}|\Z)", text, re.S)
        references = [{"key": key.strip(), "raw": " ".join(raw.split())} for key, raw in bibitems]
        if references:
            ref_count = len(references)
        elif "*" in keys:
            ref_count = sum(len(re.findall(r"^\s*@(?!comment|string|preamble)\w+\s*[{(]", read_text(b), re.M | re.I)) for b in bibs)
        else:
            ref_count = len(keys)
    else:
        text, files, warnings, bibs = read_text(path), [path], [], []
        abstract, sections = md_sections(text)
        keys = list(dict.fromkeys(re.findall(r"(?<![\w.])@([A-Za-z][\w:.-]*\w)", " ".join(re.findall(r"\[[^\]]*@[^\]]*\]", text)))))
        ref_text = "\n\n".join(s["text"] for s in sections if s["kind"] == "references")
        references = [{"key": str(i), "raw": raw} for i, raw in enumerate(split_reference_list(ref_text), 1)]
        ref_count = len(references) or len(keys)
    items = [item for section in sections for item in display_items(section, fmt)]
    return {"path": path, "format": fmt, "text": text, "files": files, "warnings": warnings,
            "abstract": abstract, "sections": sections, "display_items": items,
            "bib_files": bibs, "cite_keys": keys, "references": references, "reference_count": ref_count}


def to_plain(text: str, fmt: str) -> str:
    return tex_to_plain(text) if fmt == "tex" else md_to_plain(text)


def count(doc: dict) -> dict:
    fmt = doc["format"]
    per_section = [{"title": s["title"], "kind": s["kind"], "words": word_count(to_plain(s["text"], fmt))} for s in doc["sections"]]
    total = lambda kind: sum(s["words"] for s in per_section if s["kind"] == kind)
    main_items = [i for i in doc["display_items"] if i["placement"] == "main"]
    figures = sum(i["type"] == "figure" for i in main_items)
    result = {
        "file": str(doc["path"]),
        "files_read": len(doc["files"]),
        "abstract_words": word_count(to_plain(doc["abstract"], fmt)),
        "main_text_words": total("main"),
        "methods_words": total("methods"),
        "supplement_words": total("supplement"),
        "references": doc["reference_count"],
        "figures": figures,
        "tables": len(main_items) - figures,
        "display_items": len(main_items),
        "supplement_display_items": len(doc["display_items"]) - len(main_items),
        "sections": per_section,
        "limits": LIMITS,
    }
    result["flags"] = {
        "main_text_over_limit": result["main_text_words"] > LIMITS["main_text_words"],
        "abstract_over_limit": result["abstract_words"] > LIMITS["abstract_words"],
        "display_items_over_limit": result["display_items"] > LIMITS["display_items"],
        "references_over_guideline": result["references"] > LIMITS["references_guideline"],
    }
    warnings = list(doc["warnings"])
    if result["main_text_words"] < LOW_WORD_WARNING:
        warnings.append(f"main text has only {result['main_text_words']} words; check that this is the full manuscript and that its sections were parsed")
    if not result["abstract_words"]:
        warnings.append("no abstract found")
    if not result["references"]:
        warnings.append("no references found")
    if not any(s["kind"] == "methods" for s in per_section):
        like = [f"{s['title']} ({s['words']})" for s in per_section if s["kind"] == "main" and METHOD_LIKE_RE.search(s["title"])]
        note = "no section titled 'Methods'; nothing was excluded as Methods"
        if like:
            note += ". Counted as main text: " + "; ".join(like)
        warnings.append(note)
    result["warnings"] = warnings
    return result


def render(result: dict) -> str:
    lines = [
        f"file: {result['file']} ({result['files_read']} file(s) read)",
        f"abstract_words: {result['abstract_words']} / 150",
        f"main_text_words: {result['main_text_words']} / 3500",
        f"methods_words: {result['methods_words']} (excluded from main-text cap)",
        f"display_items: {result['display_items']} / 6  (figures={result['figures']}, tables={result['tables']}; {result['supplement_display_items']} in supplement or Extended Data excluded)",
        f"references: {result['references']} / ~50 guideline",
    ]
    lines += [f"FLAG: {key}" for key, flagged in result["flags"].items() if flagged]
    lines += [f"WARNING: {warning}" for warning in result["warnings"]]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manuscript", type=Path)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--sections", action="store_true", help="Also print per-section word counts")
    parser.add_argument("--output", type=Path, help="Write the result to this file as well")
    args = parser.parse_args()

    if not args.manuscript.is_file():
        print(f"File not found: {args.manuscript}", file=sys.stderr)
        return 1
    if args.manuscript.suffix.lower() not in SUPPORTED:
        print("Supported inputs: .tex, .md, .markdown, .txt", file=sys.stderr)
        return 1

    result = count(load_document(args.manuscript))
    output = json.dumps(result, indent=2, ensure_ascii=False) if args.json else render(result)
    if args.sections and not args.json:
        output += "\n" + "\n".join(f"  [{s['kind']}] {s['title']}: {s['words']}" for s in result["sections"])
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(output + "\n", encoding="utf-8")
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
