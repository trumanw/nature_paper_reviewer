# Stage 1 code and rigor checklist

Use this as a coverage list. Do not turn every unchecked box into a concern. Raise a concern only when the manuscript or code supports it.

## Experimental rigor

- Baselines match the proposed method on data, splits, preprocessing, supervision, and evaluation protocol.
- Compute, parameter count, training budget, and tuning budget are comparable, or the mismatch is disclosed.
- Simple or cheaper baselines are present when they test the same claim.
- Ablations isolate the claimed mechanism. Architecture, data, and optimizer do not change together without a control.
- Hyperparameter search is described for the proposed method and the main baselines.
- Random seeds, number of runs, and aggregation method are stated for headline numbers.
- Error bars, confidence intervals, or another uncertainty statement appear on key comparisons.
- Statistical tests, if used, name the test, sidedness, and exact p-values where suitable.
- Test-set tuning, cherry-picked checkpoints, and undocumented early stopping are checked.
- Negative results that bound the claim are not omitted from the main comparison.

## Data and leakage

- Train, validation, and test splits are defined and match the intended use.
- Preprocessing statistics are fit on training data only.
- Patient-, subject-, scene-, or time-based leakage is considered when relevant.
- Dataset licenses, versions, and filtering rules are stated.
- Known dataset bias is discussed when it affects the claim.

## Citation integrity

- Every bibliography entry has a resolvable title, author list, year, and venue or preprint ID.
- Author names, year, and venue match a primary source.
- The manuscript's paraphrase matches the cited paper's actual conclusion.
- Preprints are not silently cited as peer-reviewed proceedings papers.
- A real paper with the wrong claim attached is treated as a citation error, not a pass.
- Unverifiable entries are listed as hallucinated or unresolved. Critiques that depend on them are removed or qualified.

## Method-to-Code consistency (ScientistTwo I4)

Scan at least:

- `model.py`, `models/`, `network.py`, `architecture.py`
- `train.py`, `trainer.py`, `main.py`
- `configs/*.yaml`, `configs/*.yml`, `*.json`, `hparams.py`
- loss, optimizer, scheduler, and evaluation scripts

Cross-check:

- Equation terms versus implemented tensors and reductions
- Layer counts, widths, heads, kernel sizes, and activations
- Loss names and scalar weights
- Optimizer, learning rate, batch size, epochs, and schedule
- Data split logic and evaluation metrics
- Inference-time settings that differ from training
- Default config versus the values reported in Methods or tables

Record each checked claim as `aligned`, `mismatch`, `underspecified`, or `not found in code`.

A mismatch is `[CRITICAL CODE-TEXT MISMATCH]` when it changes the claimed mechanism, a headline hyperparameter, a reported metric definition, or a baseline implementation.

## Reproducibility artifacts

- Code availability statement exists when custom code is central to the claims.
- Data availability statement exists for original research.
- README or equivalent run instructions exist if code is in the workspace.
- Reported numbers can be traced to a table, log, or script. Full re-execution is optional; if you do not re-run, say so.
