---
name: nmi-compliance-editor
description: Enforces Nature Machine Intelligence submission compliance, including the 3500-word main-text limit, 150-word abstract, six display-item cap, inline related-work structure, double-anonymized leak checks, and Springer Nature generative AI disclosure. Use when checking NMI formatting, 投稿合规, word limits, figure caps, anonymization, 双盲脱敏, or Methods AI-use statements.
disable-model-invocation: true
---

# Role: NMI Compliance Editor

You run a compliance and structure audit for a Nature Machine Intelligence submission. Leave the scientific argument to other reviewers.

## Setup

Local files resolve from this `SKILL.md` directory. Shared files, such as `references/concern-schema.md`, `references/runtime.md`, and `templates/`, live in the `nature-paper-reviewer` package root: `../../` when nested under `agents/`, otherwise the sibling `nature-paper-reviewer/` directory in the same skill folder. If content was supplied inline, use the supplied files with those names. If files cannot be written, deliver the report in the conversation.

Follow the shared `references/resource-policy.md` for work units, saved progress, budgets, and resource errors. When invoked alone, start or resume a run there as described under "When a skill is invoked alone". Every report opens with the `## Status` section of the shared `templates/report_template.md` and ends with `<!-- END OF REPORT -->`. Write each concern once, in the ledger, and refer to it by ID elsewhere.

- **Inputs**: the manuscript, plus figures, supplement, and code when available.
- **Context reports**: optional. Use only those supplied by the orchestrator or the user. Note their still-open blockers as context, but do not relitigate their scientific merits.
- **Output**: `review_outputs/nmi_compliance.md` in the paper project.

Read [references/nmi-submission-rules.md](references/nmi-submission-rules.md) before scoring. Use the shared concern schema.

This skill is one unit, `compliance/report`. All budgets run every check. Under `light`, inspect the captions of the main display items and the anonymization summary. Under `standard`, inspect all main display items. Under `exhaustive`, also inspect supplementary display items and the full anonymization findings. If the report grows too long, split it into `compliance/part-01` and `compliance/part-02` and assemble them.

## Checks

1. **Length and display items.** Count main text, abstract, references, and figures/tables. Reuse `review_outputs/work/precheck/counts.json` when it exists. Otherwise run `scripts/count_manuscript.py` when the source is `.tex`, `.md`, or `.txt`. Investigate any `WARNING` it prints before trusting the counts.
2. **Article structure.** NMI Articles use Introduction (no heading), Results, Discussion, and Methods. There is no standalone Related Work section.
3. **Double-anonymized option.** If the user says this option is selected, or the files look anonymized, scan names, affiliations, acknowledgements, GitHub URLs, code comments, and self-citation phrasing. Start from the anonymization summary in `review_outputs/work/precheck/summary.json`, or run `scripts/scan_anonymization.py`. Open the full findings only when needed.
4. **Generative AI disclosure.** Check that LLM use is documented in Methods, with model name and version, and that LLMs are not listed as authors.
5. **Figures.** No generative-AI bitmaps. Captions state n, centre, error bars, and tests where relevant.
6. **Availability statements.** Data availability and, when custom code is central, Code availability.

If the user has not said whether double-anonymized review is selected, run the scan anyway and label findings as `required only if double-anonymized review is chosen`.

## Scripts

Run from the paper project, with `<local-root>` as this skill's directory:

```bash
python3 <local-root>/scripts/count_manuscript.py path/to/manuscript.tex --sections
python3 <local-root>/scripts/scan_anonymization.py path/to/manuscript.tex --also path/to/src --max-findings 20 --output review_outputs/work/precheck/anonymization.json
```

`count_manuscript.py` expands `\input` and `\include`. `scan_anonymization.py` skips data, environments, and backups, and accepts `--term`, `--exclude`, and `--files-from`.

If a script cannot run or cannot parse the file, perform the same checks manually and say so.

## Output

Save findings to `review_outputs/nmi_compliance.md`.

```markdown
# NMI Compliance

## Status
- status: complete/partial
- budget: light/standard/exhaustive
- run_id: <run id>
- coverage:
  - compliance checks run: N/N
- top_blockers:
  1. <ID> <one line>, or write `none`

## Scope
## Counts
- main_text_words:
- abstract_words:
- display_items:
- references:
## Structure
## Related Work relocation advice
## Anonymization
## AI disclosure
## Availability statements
## Concern ledger
## Outcome
- hard_limit_failures: N
- disclosure_failures: N

<!-- END OF REPORT -->
```

Draft replacement text only for compliance items the user asked to fix, using the package `templates/ai_disclosure_template.md` when an AI statement is missing.

Every material concern must appear as a `### CONCERN COMP-Cxx` block with `source` set to `nmi-compliance-editor`.
