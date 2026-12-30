"""Failure-recovery drill on a small synthetic manuscript. No network access."""

import contextlib
import csv
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
COMPLIANCE = ROOT / "agents" / "nmi-compliance-editor" / "scripts"
sys.dont_write_bytecode = True
sys.path[:0] = [str(SCRIPTS), str(COMPLIANCE)]

import count_manuscript  # noqa: E402
import verify_citations  # noqa: E402

END = "<!-- END OF REPORT -->"
MAIN = r"""\documentclass{article}
\begin{document}
\begin{abstract}We study a small model.\end{abstract}
\section{Introduction}
\input{intro}
\section{Methods}
The hidden size is 768.
\bibliography{refs}
\end{document}
"""
INTRO = r"""Prior work \citep[see][p.~3]{a2020,b2021} and \citet{c2022} motivate this.
\begin{figure}\caption{Overview}\label{fig:one}\end{figure}
"""
BIB = "".join(
    f"@article{{{k}, title={{A study of topic {k}}}, author={{Smith, Jane}}, year={{2020}}, journal={{J}}}}\n"
    for k in ("a2020", "b2021", "c2022")
)


def header(status="complete", extra=""):
    return (f"# Report\n\n## Status\n- status: {status}\n- coverage:\n  - citations checked: 2/3\n"
            f"- top_blockers: none\n\n{extra}")


def report(extra=""):
    return header(extra=extra) + f"\n{END}\n"


def concern(cid, source, text="issue", severity="major", blocking="yes"):
    return (f"### CONCERN {cid}\n- **id**: {cid}\n- **source**: {source}\n- **severity**: {severity}\n"
            f"- **blocking**: {blocking}\n- **status**: open\n- **concern**: {text}\n")


def found(client, ref):
    return [{"source": "openalex", "title": ref["title"], "alt_title": "", "authors": ["Smith"],
             "year": 2020, "venue": "J", "url": "https://example.org/x"}]


def empty(client, ref):
    return []


def offline(client, ref):
    raise verify_citations.LookupError_("openalex: HTTP 429")


class Drill(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        cwd = os.getcwd()
        os.chdir(self.dir)
        self.addCleanup(os.chdir, cwd)
        self.write("main.tex", MAIN)
        self.write("intro.tex", INTRO)
        self.write("refs.bib", BIB)
        self.write("src/model.py", "hidden = 1024  # a@example.org a@example.org\n")
        self.write("src/data/dump.py", "x = 1\n")
        self.write("src/results.json", "{}")
        self.write("src/config.json", "{}")
        self.out = self.dir / "review_outputs"

    def write(self, name, text):
        path = self.dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def run_script(self, script, *args, code=0):
        path = script if isinstance(script, Path) else SCRIPTS / script
        r = subprocess.run([sys.executable, "-B", str(path), *args], capture_output=True, text=True)
        self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        return r.stdout + r.stderr

    def rs(self, *args, code=0):
        return self.run_script("run_state.py", *args, code=code)

    def state(self):
        return json.loads((self.out / "run_state.json").read_text())

    def unit(self, uid):
        return next(u for u in self.state()["units"] if u["id"] == uid)

    def start(self, *args):
        self.rs("init", *args)
        self.run_script("prepare_inputs.py", "main.tex", "--code", "src")
        self.rs("update", "precheck/scripts", "--status", "done")

    def finish(self, uid, text=None, *flags):
        self.rs("update", uid, "--status", "running", *flags)
        output = self.unit(uid)["output"]
        self.write(f"review_outputs/{output}.tmp", text or (report() if "/" not in output else "## Part\nok\n"))
        self.rs("update", uid, "--status", "done")

    def cite(self, *args, sources=None):
        sources = sources or {"openalex": found, "crossref": found, "arxiv": found}
        argv = ["verify_citations.py", *args]
        with mock.patch.object(sys, "argv", argv), mock.patch.dict(verify_citations.SOURCES, sources), \
                contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
            verify_citations.main()
        return out.getvalue()

    def records(self):
        return verify_citations.read_records(self.out / "work/rigor/citations.jsonl")

    def test_scripts_expand_includes_and_filter_code(self):
        counts = count_manuscript.count(count_manuscript.load_document(Path("main.tex")))
        self.assertEqual((counts["references"], counts["display_items"]), (3, 1))
        self.assertTrue(any("main text has only" in w for w in counts["warnings"]))
        self.start()
        self.assertEqual((self.out / "inputs/code_files.txt").read_text().split(), ["src/config.json", "src/model.py"])
        anon = json.loads((self.out / "work/precheck/anonymization.json").read_text())
        self.assertEqual((anon["leak_count"], anon["distinct_findings"]), (2, 1))

    def test_interrupt_during_citations(self):
        self.start()
        self.finish("rigor/evidence", "## Evidence\n" + concern("RIGOR-C01", "nmi-rigor-code-auditor"))
        refs = "review_outputs/inputs/references.json"
        self.rs("update", "rigor/citations", "--status", "running")
        self.cite(refs, "--limit", "1")
        self.assertIn("RETRY 1/2", self.rs("update", "rigor/citations", "--status", "interrupted", "--error", "[resource_exhausted] Error"))

        self.run_script("export_concerns_csv.py", "--run-state", "review_outputs/run_state.json")
        self.assertIn("RIGOR-C01", (self.out / "concerns_table.csv").read_text())

        self.assertIn("next: rigor/citations", self.rs("resume"))
        self.assertEqual(self.unit("rigor/evidence")["status"], "done")
        self.rs("update", "rigor/evidence", "--status", "running", code=2)

        calls = []
        spy = lambda c, r: calls.append(r["key"]) or found(c, r)
        self.assertIn("citations checked: 3/3", self.cite(refs, sources={"openalex": spy, "crossref": spy, "arxiv": spy}))
        self.assertEqual(calls, ["b2021", "c2022"])

    def test_lookup_failure_stays_unchecked(self):
        down = {"openalex": offline, "crossref": offline, "arxiv": offline}
        self.cite("refs.bib", sources=down)
        self.assertEqual({r["status"] for r in self.records().values()}, {"unchecked"})
        self.cite("refs.bib", sources={"openalex": empty, "crossref": offline, "arxiv": empty})
        self.assertEqual({r["status"] for r in self.records().values()}, {"unchecked"})
        self.cite("refs.bib", sources={"openalex": empty, "crossref": empty, "arxiv": empty})
        self.assertEqual({r["status"] for r in self.records().values()}, {"not-found"})

    def test_interrupt_after_r2(self):
        self.rs("init", "--workflow", "single", "--skills", "nmi-blind-committee")
        self.finish("committee/r1", None, "--subagent")
        self.finish("committee/r2", None, "--subagent")
        self.rs("update", "committee/r3", "--status", "running", "--subagent")
        self.write("review_outputs/review_r3.md.tmp", header())  # cut off mid-write
        self.assertIn("truncated", self.rs("update", "committee/r3", "--status", "done", code=2))
        self.write("review_outputs/blind_committee.md", report())
        self.rs("update", "committee/summary", "--status", "done", code=2)

        self.assertIn("next: committee/r3", self.rs("resume"))
        self.finish("committee/r3", None, "--subagent")
        self.finish("committee/summary")
        self.finish("committee/meta")
        self.rs("check")
        self.assertEqual(self.unit("committee/r1")["attempts"], 1)
        self.assertEqual(self.state()["subagents"]["used"], 4)

    def test_retry_and_quota_limits(self):
        self.rs("init", "--budget", "light")
        self.assertFalse(any(u["id"].startswith("committee") for u in self.state()["units"]))
        for expected in ("RETRY 1/2", "RETRY 2/2", "STOP"):
            self.rs("update", "rigor/evidence", "--status", "running")
            self.assertIn(expected, self.rs("update", "rigor/evidence", "--status", "interrupted", "--error", "429"))
        self.assertEqual(self.unit("rigor/evidence")["status"], "failed")
        self.assertTrue(self.state()["subagents"]["disabled"])
        self.assertIn("STOP", self.rs("update", "fit/report", "--status", "interrupted", "--error", "quota exceeded"))
        self.rs("update", "fit/report", "--status", "running", code=2)

    def test_validation_and_assembly(self):
        self.rs("init")
        self.write("cut.md", header())
        self.rs("check", "--file", "cut.md", code=1)
        self.rs("check", "--file", str(ROOT / "templates/report_template.md"), code=1)
        self.finish("rigor/evidence", "## Evidence\n" + concern("RIGOR-C01", "nmi-rigor-code-auditor"))
        self.write("review_outputs/work/rigor/header.md", header())
        args = ("assemble", "--group", "rigor", "--header", "review_outputs/work/rigor/header.md")
        self.rs(*args, code=2)
        self.rs(*args, "--partial")
        text = (self.out / "rigor_code_audit.md").read_text()
        self.assertIn("status: partial", text)
        self.assertIn("- rigor/code", text)
        self.finish("rigor/citations", concern("RIGOR-C01", "nmi-rigor-code-auditor", "other"))
        self.rs("update", "rigor/code", "--status", "skipped", "--reason", "no code")
        self.rs(*args)
        self.assertIn("RIGOR-C02", (self.out / "rigor_code_audit.md").read_text())
        self.rs("check", "--group", "rigor")

    def test_changed_inputs_invalidate_only_dependents(self):
        self.start()
        self.cite("review_outputs/inputs/references.json")
        self.finish("rigor/evidence")
        self.finish("rigor/code")
        self.write("src/model.py", "hidden = 768\n")
        self.rs("resume")
        self.assertEqual(self.unit("rigor/evidence")["status"], "done")
        self.assertEqual(self.unit("rigor/code")["status"], "pending")
        self.assertTrue(self.records())
        self.write("refs.bib", BIB.replace("2020}", "2019}"))
        self.rs("resume")
        self.assertEqual(self.unit("rigor/evidence")["status"], "done")
        self.assertFalse(self.records())

    def test_export_and_recheck(self):
        self.rs("init")
        self.finish("fit/report", report(concern("RIGOR-C01", "nmi-rigor-code-auditor", "copy")))
        self.write("review_outputs/rigor_code_audit.md", report(concern("RIGOR-C01", "nmi-rigor-code-auditor", "original")))
        self.write("review_outputs/old.md", report(concern("OLD-C01", "old")))
        self.run_script("export_concerns_csv.py", "--run-state", "review_outputs/run_state.json", "--blockers-only")
        with (self.out / "blockers.csv").open() as f:
            rows = list(csv.DictReader(f))
        self.assertEqual([(r["id"], r["concern"]) for r in rows], [("RIGOR-C01", "original")])
        self.run_script("export_concerns_csv.py", "--run-state", "review_outputs/run_state.json")
        self.rs("init", "--workflow", "revision-recheck")
        self.assertEqual({u["id"].split("/")[0] for u in self.state()["units"]}, {"precheck", "rigor"})
        self.assertIn("nmi_fit.md", self.state()["carried_reports"])


if __name__ == "__main__":
    unittest.main()
