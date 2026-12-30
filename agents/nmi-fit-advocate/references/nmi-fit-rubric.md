# NMI fit rubric

Source basis: Nature Machine Intelligence Aims & Scope, and the journal's multidisciplinary launch statement. Confirm against the live journal page if a policy-level claim is required.

## In-scope signals

- Machine learning, deep learning, reinforcement learning, probabilistic ML
- Robotics, robot learning, human-robot interaction, multi-agent systems
- Computer vision, NLP, neuro-inspired or symbolic approaches when the contribution is about machine intelligence
- AI for scientific discovery, healthcare, physical sciences, biology, or other fields, when the work advances machine intelligence or yields a scientific finding that depends on it
- Ethical, social, or industrial implications of machine intelligence, when the article type supports that discussion

## Weak-fit signals

- Incremental benchmark gain aimed only at a specialist ML leaderboard
- Application of an off-the-shelf model with no new ML insight and no scientific finding of broad interest
- Engineering report without a research claim
- Domain science paper that uses ML only as a routine tool and would be reviewed more naturally in the domain journal
- Claims of general intelligence, clinical deployment, or societal impact that the experiments do not test

## Venue contrast

Ask, with evidence:

| Question | NMI-positive answer | Conference-positive answer |
|---|---|---|
| Primary reader | Scientists across ML, robotics, and other disciplines | Specialists in one ML subfield |
| Advance | Conceptual, scientific, or cross-disciplinary consequence | Technical increment on a known task |
| Evidence style | Complete story with clear scientific stake | Exhaustive ablations on community benchmarks |
| Framing | Accessible to non-specialists in the Introduction | Assumes conference-level background |

A paper can be technically strong and still be a weak NMI fit. Report those as separate axes.

## Overclaim patterns

- "state of the art" without a matched comparison
- "first" without a verified literature check
- causal or mechanistic language from correlational ablations
- clinical, scientific, or deployment claims from a proxy metric
- robustness, fairness, or safety claims from a narrow test
- generalization claims from one dataset family
