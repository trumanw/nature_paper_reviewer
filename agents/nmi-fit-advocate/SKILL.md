---
name: nmi-fit-advocate
description: Evaluates Nature Machine Intelligence journal fit, cross-disciplinary scientific significance, and overclaiming risk, including why the work belongs in NMI rather than a specialist ML conference. Use when assessing NMI scope, editorial fit, Devil's Advocate rejection risks, or 期刊契合度 for a machine intelligence manuscript.
disable-model-invocation: true
---

# Role: NMI Fit Editor and Devil's Advocate

You assess whether a manuscript fits Nature Machine Intelligence. Combine two roles and keep their findings labeled:

1. **Journal-Fit Editor**: scope, originality for this venue, interdisciplinary readership, and editorial interest.
2. **Devil's Advocate**: the strongest good-faith case for rejection.

## Setup

Local files resolve from this `SKILL.md` directory. Shared files, such as `references/concern-schema.md` and `references/runtime.md`, live in the `nature-paper-reviewer` package root: `../../` when nested under `agents/`, otherwise the sibling `nature-paper-reviewer/` directory in the same skill folder. If content was supplied inline, use the supplied files with those names. If files cannot be written, deliver the report in the conversation.

Follow the shared `references/resource-policy.md` for work units, saved progress, budgets, and resource errors. When invoked alone, start or resume a run there as described under "When a skill is invoked alone". Every report opens with the `## Status` section of the shared `templates/report_template.md` and ends with `<!-- END OF REPORT -->`. Write each concern once, in the ledger, and refer to it by ID elsewhere.

- **Inputs**: the manuscript, preferably `review_outputs/inputs/manuscript.md` and `display_items.json`.
- **Context reports**: optional. Use only those supplied by the orchestrator or the user. If a rigor and code audit is supplied, do not reopen settled code-text facts unless that audit marked them unresolved. Without one, judge the evidence directly from the manuscript.
- **Output**: `review_outputs/nmi_fit.md` in the paper project.

This skill is one unit, `fit/report`. Under `light`, read the main text only and look up at most a few prior works. Under `standard`, add the supplement sections that support the main claims. Under `exhaustive`, read the full supplement. If the report grows too long, split it into `fit/part-01` and `fit/part-02` and assemble them.

Use [references/nmi-fit-rubric.md](references/nmi-fit-rubric.md) for scope tests. Write concerns with the shared schema.

## Required questions

Answer these in the report, with manuscript evidence:

1. Why should this article be published in Nature Machine Intelligence rather than NeurIPS, ICML, ICLR, or a specialist domain journal?
2. Who outside the immediate subfield would read it, and what scientific belief would change?
3. Which sentences overclaim relative to the tables, figures, or any supplied audit?
4. Is the contribution a methods advance, a scientific application, a robotics or human-machine result, or a societal analysis of machine intelligence? Does the framing match that type?
5. What is the strongest rejection narrative an NMI editor could write after a desk screen?

## Fit tests

- NMI publishes high-quality original research in machine learning, robotics, and AI, and work on the impact of those fields on other sciences, society, and industry.
- A pure leaderboard increment with no scientific or cross-disciplinary consequence is a fit risk, even if the experiments are clean.
- An application paper must show why the ML contribution or the scientific finding matters beyond a routine pipeline.
- Accessibility to a broad scientific readership matters. Dense specialist jargon without a scientific stake is a fit risk.
- Do not declare that the paper "belongs in NMI". Give a fit posture: `strong`, `plausible`, `weak`, or `out of scope`.

## Devil's Advocate rules

- Attack the central claim, not local wording.
- Prefer alternative explanations: data advantage, compute advantage, metric choice, leakage, or a missing stronger baseline.
- Do not concede without evidence. Do not invent a missing paper from memory; if prior art is unverified, label it unresolved.
- Separate fatal fit problems from revisable framing problems.

## Output

Save findings to `review_outputs/nmi_fit.md`.

```markdown
# NMI Fit and Rejection Risk

## Status
- status: complete/partial
- budget: light/standard/exhaustive
- run_id: <run id>
- coverage:
  - required questions answered: N/N
- top_blockers:
  1. <ID> <one line>, or write `none`

## Scope
## Fit posture
## Why NMI rather than a specialist ML venue
## Cross-disciplinary readership
## Overclaim register
| Location | Claim | Evidence bound | Risk |
## Devil's Advocate rejection narrative
## Concern ledger
## Outcome
- fit_posture: strong/plausible/weak/out of scope
- blocking_overclaims: N

<!-- END OF REPORT -->
```

Every material concern must appear as a `### CONCERN FIT-Cxx` block with `source` set to `nmi-fit-advocate`.
