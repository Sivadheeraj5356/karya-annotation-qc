# karya-annotation-qc

A quality-control toolkit for human evaluation data: inter-annotator
agreement (pairwise percent agreement and Cohen's kappa), automated-judge
validation against human majority labels, label-distribution anomalies,
disagreement hotspots, and a pass/fail QC gate with a markdown report.

Built by Siva Dheeraj as a hands-on companion to his application to Karya
(Research Engineering Intern, AI Evaluations). Karya's evals team runs
evaluations with native speakers and domain experts, computes agreement and
score breakdowns, and validates automated judges against human ratings; this
tool is exactly that loop in miniature: deterministic, replayable, strict
about what trustworthy annotation looks like.

## Run it

```bash
python annotation_qc.py fixtures/ratings.json --judge judge-v3
```

Prints a markdown report. Exit codes: 0 gate pass, 1 gate fail, 2 invalid
ratings file. Gate knobs: `--min-kappa` (0.6), `--min-judge-accuracy` (0.8),
`--max-label-share` (0.7), `--hotspot-threshold` (0.34).

## Tests

```bash
python test_annotation_qc.py   # or: pytest
```

16 tests cover validation, agreement math, kappa edge cases, judge
validation, anomalies, hotspots, the gate and the CLI.

## Ratings format

A list of `{item_id, annotator, label}` records, one per rating, plain JSON
so exports from any annotation platform can be checked without an adapter.
The bundled fixture is an invented 10-item demo set with two human annotators
and an automated judge.

## Notes

- No dependencies beyond the Python standard library.
- Deterministic: same ratings in, same report out.
- A judge that disagrees with the human majority on an item is listed by
  item id, so the fix starts from evidence, not vibes.
