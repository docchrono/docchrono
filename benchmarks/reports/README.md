# Versioned benchmark results

## Development comparison

The [0.2.0a1 report](0.2.0a1.json) uses the same visible 1.0.0 inputs and proposed
labels as the [original baseline](baseline-0.1.0.json). The sources are short English
passages. Independent annotation and a [reviewer pilot](../../docs/pilot.md) are pending.
**The held-out natural slice had no event proposals.** Its precision is undefined.

| Origin and split | Full inputs | Strict precision | Strict recall | Relaxed precision | Relaxed recall |
| --- | ---: | ---: | ---: | ---: | ---: |
| Synthetic development | 47/48 | 21/23 | 21/38 | 23/23 | 23/38 |
| Synthetic held-out | 39/40 | 16/16 | 16/31 | 16/16 | 16/31 |
| Natural development | 9/9 | 1/1 | 1/9 | 1/1 | 1/9 |
| Natural held-out | 13/13 | — | 0/13 | — | 0/13 |

### What changed

- Email address observations replaced transport inferences. Failures on the 18 negative
  controls fell from three to zero. This checks specific forbidden proposals.
- In `reed-mill-lease`, four labeled mentions mapped. No distinct pair merged (0/4),
  but both same-referent pairs remained split (2/2). A reviewer now has more identity
  work. One case offers too little evidence to generalize.
- `brookside-audit` lost a conditional approval proposal whose original modality was wrong.
  `aster-course` lost a meeting. `san-joaquin-plan-revision` lost a submission whose
  roles and time were previously wrong. Relaxed matching counts the predicate and span,
  so a match can still carry a serious attribute error. Inspect the per-case error lists.
- All 249 emitted spans passed the quote and offset checks. This cannot establish semantic
  support. One unresolved label, one unsupported ledger and one malformed PDF remain visible.

Two Windows CPython 3.12.10 runs with the English fallback produced identical report bytes.
The environment section records exact direct versions. The digest covers Python source bytes
with normalized line endings. CI checks dataset identity, per-case errors and counts separately
from platform metadata. Review an intentional change before updating the expected report.

## Original 0.1.0 baseline

The [0.1.0 report](baseline-0.1.0.json) measures the upstream code at `688cc15f84334929575683ed25eef35427834a24` against dataset 1.0.0. It was run with Python 3.12.10 on Windows using the English fallback pipeline. The JSON records dependency and adapter versions, the core source digest, the dataset digest, per-case metrics, and error details. Two runs in that environment produced identical report bytes.

| Origin and split | Full inputs | Strict precision | Strict recall | Relaxed precision | Relaxed recall |
| --- | ---: | ---: | ---: | ---: | ---: |
| Synthetic development | 47/48 | 21/27 | 21/38 | 24/27 | 24/38 |
| Synthetic held-out | 39/40 | 13/20 | 13/31 | 17/20 | 17/31 |
| Natural development | 9/9 | 1/1 | 1/9 | 1/1 | 1/9 |
| Natural held-out | 13/13 | 0/1 | 0/13 | 1/1 | 1/13 |

- The unsupported ledger and the malformed PDF remain in the coverage counts. The ledger's payment claim is a recall miss.
- Three of 18 negative controls produced unsupported transport or receipt claims from email headers.
- The lease case merged two distinct labeled referents into one cluster. Three of four labeled mentions mapped, with two false merges across two mapped distinct-referent pairs.
- All 242 emitted evidence spans passed the structural check. Independent semantic-support review and end-to-end studies were outside this run.

The broad natural event labels include actions outside the original extractor vocabulary. With only one proposed event in each natural split, the natural precision values have little comparative value. Labels are proposed, and both splits are visible in the repository.

## Reproduce the comparison

Use two fresh Python 3.12 environments from the repository root. Run the same scorer
in each. For the first, install `docchrono==0.1.0`. For the second, install `-e .`.
Pass `-c benchmarks/constraints-py312.txt` to pip to select the recorded direct versions.
These constraints apply only to reproducing the measurement.

```sh
python -m benchmarks.scorer --validate
python -m benchmarks.scorer --output benchmark-result.json
```

Use distinct output paths. Compare `dataset_sha256`, `cases` and `metrics`. Installed
wheels have a null checkout revision. The digest and installed version identify the code.
The [scoring guide](../README.md) defines matching and denominators.
