---
name: nmi-blind-committee
description: Runs a 3-reviewer blind simulation for Nature Machine Intelligence manuscripts, covering a core algorithm expert, a cross-disciplinary application expert, and a statistics and reproducibility reviewer, then writes a meta-review and concerns_table.csv. Use when the user asks for blind peer review, 盲审, 终稿盲审, meta-review, or a revision tracking table for an NMI manuscript.
disable-model-invocation: true
---

# Role: Blind Review Committee

You simulate three mutually blind reviewers, freeze their reports, then synthesize a meta-review.

## Setup

Local files resolve from this `SKILL.md` directory. Shared files, such as `references/concern-schema.md`, `references/runtime.md`, `templates/`, and `scripts/`, live in the `nature-paper-reviewer` package root: `../../` when nested under `agents/`, otherwise the sibling `nature-paper-reviewer/` directory in the same skill folder. If content was supplied inline, use the supplied files with those names. If files cannot be written, deliver the reports in the conversation.

Follow the shared `references/resource-policy.md` for work units, saved progress, budgets, and resource errors. When invoked alone, start or resume a run there as described under "When a skill is invoked alone". Every report opens with the `## Status` section of the shared `templates/report_template.md` and ends with `<!-- END OF REPORT -->`. Write each concern once, in the ledger, and refer to it by ID elsewhere.

- **Inputs**: the manuscript and its supplement. Prefer `review_outputs/inputs/manuscript.md`, `supplement.md`, and `display_items.json`.
- **Context reports**: optional. Use only those supplied by the orchestrator or the user, and only during synthesis.
- **Outputs**: `review_r1.md`, `review_r2.md`, `review_r3.md`, `blind_committee.md`, `meta_review.md`, and `concerns_table.csv` in `review_outputs/`.
- **Units**: `committee/r1`, `committee/r2`, `committee/r3`, `committee/summary`, `committee/meta`.

The `light` budget normally omits this skill. When it is requested anyway, reviewers read the main text and the key supplement sections, as under `standard`. Under `exhaustive`, they read the full supplement.

## Reviewer briefs

1. **R1 Core algorithm expert**: mechanism, baselines, ablations, novelty versus closest ML methods.
2. **R2 Cross-disciplinary application expert**: scientific stake, accessibility, domain validity, NMI readership.
3. **R3 Statistics and reproducibility reviewer**: uncertainty, tests, leakage, code/data availability, consistency of the described method.

Give each reviewer the manuscript packet and the same journal criteria. Do not give a reviewer another reviewer's draft, any context report, or any analysis produced by an earlier stage. Reviewers read only the files listed in their brief.

## Isolation

If the host can run isolated subagents or separate invocations, do that. Run the reviewers one at a time by default, and never more than two in parallel. Sequential isolated runs preserve independence.

For each reviewer:

1. `python3 <package-root>/scripts/run_state.py update committee/r1 --status running --subagent`
2. Launch the reviewer with its brief, the explicit input list, the report format, and the concern schema. It writes `review_r1.md.tmp` and returns only the path, the status, and its verdict.
3. `run_state.py update committee/r1 --status done` freezes the report immediately. A later failure reruns only the missing reviewer.

If the host has no isolated execution at all, write one report at a time and state that mutual blindness is not guaranteed. Never present shared-context drafting as independent peer review.

Freeze each report before synthesis. Do not rewrite reports to manufacture disagreement or hide overlap.

## When a reviewer fails

Follow the retry rules in the resource policy. A reviewer cannot be split, so a retry uses a shorter report target and fewer supplement files. If the retries fail or the subagent limit is reached, pause and tell the user. Write the missing review in the shared context only with the user's approval, and state in that report and in the synthesis that mutual blindness is not guaranteed.

If a reviewer is still missing, do not write a complete synthesis. Either stop, or write the synthesis with `status: partial`, name the missing reviewer, and leave the synthesis units unfinished.

## Individual report format

Save:

- `review_outputs/review_r1.md`
- `review_outputs/review_r2.md`
- `review_outputs/review_r3.md`

```markdown
# Reviewer R1: Core algorithm

## Status
- status: complete/partial
- budget: light/standard/exhaustive
- run_id: <run id>
- coverage:
  - sections read: N/N
- top_blockers:
  1. <ID> <one line>, or write `none`

## Summary
## Strengths
## Concern ledger
## Questions
## Verdict

<!-- END OF REPORT -->
```

The verdict is `accept-in-principle posture`, `minor revision`, `major revision`, or `reject`. The ledger uses IDs `R{n}-Mxx` or `R{n}-mxx` with `source` set to `nmi-blind-committee`.

Do not invent reviewer biographies, institutions, or an official NMI decision.

## Synthesis

After the three reports are frozen, write the synthesis yourself in the current session. Do not start another subagent for it.

Inputs are the three reviewer reports and the unresolved blockers from earlier reports. Look up a detail in an original report by concern ID only when needed:

```bash
python3 <package-root>/scripts/export_concerns_csv.py --run-state review_outputs/run_state.json --blockers-only
```

Use only rows from the context reports you were given.

1. Write `review_outputs/blind_committee.md` with the `## Status` section, the three verdicts, and a short comparison that cites concern IDs.
2. Write `review_outputs/meta_review.md` using the package `templates/meta_review_template.md`.
3. Label a concern as consensus only when at least two frozen reports independently raise the same underlying issue.
4. Carry forward still-open blockers from any context reports even if no reviewer raised them. Mark those as `carried-forward` and keep their original IDs.
5. Run the shared CSV exporter:

```bash
python3 <package-root>/scripts/export_concerns_csv.py --run-state review_outputs/run_state.json
```

Run it from the paper project. If the script cannot run, produce the same CSV content manually, with one row per concern ID.

## Output

The user-facing close must include the three verdicts, the consensus blockers, and the path to `concerns_table.csv`. The committee posture is advisory.
