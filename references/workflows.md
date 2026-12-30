# Review workflows

This file is the only place that defines execution order, handoffs, and stop conditions. The skills under `agents/` have no fixed order.

## Choosing a workflow

| User request | Workflow |
|---|---|
| A full review, or no workflow specified | `full-review` |
| Whether the paper suits NMI, or whether to retarget it | `fit-prescreen` |
| Rechecking a manuscript after revisions | `revision-recheck` |
| One named skill or one specific check | `single` |
| An explicit list or order of skills | `custom` |

## Handoff rules

- A skill receives only the reports produced earlier in the same run, plus any reports the user or the workflow names. Ignore other reports left in `review_outputs/`.
- Pass reports to `nmi-blind-committee` for synthesis only. Its three reviewers never see them.
- If `nmi-blind-committee` is included, run it last so that its synthesis covers every other report.

## Workflows

### full-review

The default pre-submission funnel.

1. `nmi-rigor-code-auditor`
2. `nmi-fit-advocate`
3. `nmi-compliance-editor`
4. `nmi-blind-committee`

Run all four in this order. Stop condition: if `nmi-rigor-code-auditor` reports unresolved `[CRITICAL CODE-TEXT MISMATCH]` items or hallucinated citations, finish its report and stop. Advance only if the user asks to continue.

### fit-prescreen

A low-cost check before investing in a full review or a change of venue.

1. `nmi-fit-advocate`
2. `nmi-compliance-editor`

Stop condition: if the fit posture is `weak` or `out of scope`, stop after `nmi-fit-advocate` and ask whether to continue.

### revision-recheck

1. Read the previous reports and `concerns_table.csv` in `review_outputs/`. If none exist, ask the user for them or offer `full-review`.
2. Copy the previous results to `review_outputs/archive/<YYYYMMDD_HHMMSS>/` before overwriting anything.
3. Rerun each skill that has `open` or `needs-author` concerns, in the `full-review` order, unless the user names the skills. Include `nmi-blind-committee` only when the user asks for a new blind review.
4. Give each rerun skill its previous report. Keep existing concern IDs for the same issues, set resolved ones to `fixed`, and number new ones after the highest existing ID.

### single

Run the one requested skill. Pass other reports only when the user names them.

### custom

Run the skills in the order the user gave. Apply the handoff rules and completion checks, and no other stop conditions.

## Completion checks

| Skill | Required output | Complete when |
|---|---|---|
| `nmi-rigor-code-auditor` | `rigor_code_audit.md` | All critical code-text mismatches and hallucinated citations are listed |
| `nmi-fit-advocate` | `nmi_fit.md` | Fit posture and overclaim list are present |
| `nmi-compliance-editor` | `nmi_compliance.md` | Word and display-item counts, Related Work, anonymization, and AI disclosure checks are present |
| `nmi-blind-committee` | `review_r1.md`, `review_r2.md`, `review_r3.md`, `blind_committee.md`, `meta_review.md` | Three frozen reviewer reports plus synthesis |

## Adding a skill

1. Create `agents/<skill-name>/SKILL.md`, with the frontmatter `name` identical to the folder name.
2. Describe its inputs, optional context reports, and outputs. Keep ordering and stop conditions out of it.
3. Register its `source` value and ID prefix in `concern-schema.md`.
4. Add it to the table in the root `SKILL.md` and to the completion checks above, then place it in any workflow that needs it.
