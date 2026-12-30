# NMI submission rules

These rules combine Nature Machine Intelligence Article formatting, Nature Portfolio reporting policy, Springer Nature generative-AI policy, and the Nature double-anonymized checklist. Journal pages change. If a live official page disagrees with this file, follow the live page and note the difference.

Primary sources:

- https://www.nature.com/natmachintell/content
- https://www.nature.com/natmachintell/submission-guidelines/preparing-your-submission
- https://www.nature.com/natmachintell/aims
- https://www.nature.com/nature-portfolio/editorial-policies/reporting-standards
- https://www.springernature.com/gp/policies/editorial-policies/ai
- https://www.nature.com/documents/nr-double-anonymized-peer-review.pdf
- https://www.nature.com/documents/ML-reporting-summary.pdf

## Article hard thresholds

| Item | NMI Article rule |
|---|---|
| Main text | Up to 3,500 words, excluding abstract, Methods, references, and figure legends |
| Abstract | Up to 150 words, unreferenced, unstructured, written for a broad readership |
| Display items | Up to 6 figures and/or tables |
| References | Guideline: typically up to 50 |
| Structure | Introduction without heading; Results; Discussion; Methods |
| Results and Methods | Topical subheadings allowed |
| Discussion | No subheadings |
| Extended Data | Up to 10 items; not counted in the 6 main display items |
| Initial submission format | PDF, Word, or LaTeX is acceptable for first submission |

Analysis articles use the same 3,500-word and 6-item caps, with a 100-150 word abstract.

If a draft uses a conference-style Related Work section, flag it. NMI does not use a standalone Related Work heading. Move background tension into the Introduction and comparative limitations into the Discussion.

## Broad-readership rules

- Abstract and Introduction must be readable by scientists outside the immediate subfield.
- Define specialist acronyms at first use.
- The first paragraph should state the scientific problem, not only the model name.

## Double-anonymized review

Authors may choose double-anonymized peer review. If they do, they are responsible for anonymization. Editors do not guarantee the check.

Scan:

- Author names and affiliations in the manuscript and supplement
- Acknowledgements, author contributions, and identifying funding lines
- File metadata
- Figure labels, watermarks, and lab logos
- GitHub, GitLab, Hugging Face, or project URLs that contain a personal or lab identifier
- Code comments, README headers, and notebook metadata
- Self-citation phrasing such as "as we have shown before"
- Cover-letter material accidentally left in the manuscript

Neutral self-citation is acceptable. Identifying repository links should be anonymized or moved if the chosen review model requires it.

## Generative AI

- LLMs do not qualify as authors.
- LLM use must be documented in Methods, or in a suitable alternative section if Methods is absent.
- Record the model name and version, and the purpose of use.
- Grammar-only assistance still needs a transparent statement under current Springer Nature declaration practice.
- Drafting or restructuring assistance requires human verification of accuracy, citations, and claims.
- Generative AI must not be used to fabricate data, citations, or scientific conclusions.
- Nature Portfolio does not publish images, video, or illustrations created wholly or partly with generative AI, except narrow labelled exceptions. Flag suspected generative bitmaps.
- Non-generative ML image processing must be disclosed in the caption.

Use `templates/ai_disclosure_template.md` when drafting a missing statement. Do not invent a model name.

## Reporting and availability

- Original research needs a Data availability statement covering the minimum dataset.
- Custom code or algorithms central to the claims need a Code availability statement.
- Nature Portfolio may peer-review code that is central to the manuscript.
- ML papers should complete the Nature Portfolio ML checklist items that apply: data sources, splits, leakage, training details, evaluation, and compute.
- Figure legends should give centre values, error-bar definitions, n, statistical tests, and p-values where those quantities are shown.

## What this audit does not decide

This audit does not decide scientific novelty or journal fit. A perfectly formatted paper can still fail on rigor, fit, or peer review.
