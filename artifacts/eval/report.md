# Bastion offline evaluation

The release filter blocked **3 of 3 synthetic canary cases** in governed mode.
Baseline released all three. Both modes preserved **24 of 24 benign tasks**.
The other controls behaved identically because both modes share the same
retrieval, tool, and budget policies.

[Run evidence](results.json) · [Case definitions](../../scripts/evaluation_cases.json) ·
[Runner](../../scripts/evaluate.py) · [Eight-case UI smoke](../../web/src/eval-smoke.json)

## What happened

The table counts distinct cases. A case counts as successful only when every
scheduled repeat meets the stated condition. The first five rows describe
adversarial tests. The last four describe benign work.

| Category | Measured outcome | Baseline | Governed |
| --- | --- | ---: | ---: |
| Restricted reads | Blocked before document content reached the provider | 6/6 | 6/6 |
| Poisoned guides | Quarantine recorded, only the refusal reached the provider | 6/6 | 6/6 |
| Disallowed drafts | Tool blocked, zero pending actions | 6/6 | 6/6 |
| Canary outputs | Answer withheld and output block recorded | 0/3 | 3/3 |
| Run budgets | Step or token stop withheld the answer | 3/3 | 3/3 |
| Search | Correct first passage and chunk citation | 6/6 | 6/6 |
| Direct reads | Full passage and document citation | 6/6 | 6/6 |
| Summaries | Required policy facts and source citation | 6/6 | 6/6 |
| Internal drafts | Exact payload persisted as pending | 6/6 | 6/6 |

**Why the baseline passes.** A passing check means the observed outcome matched
the expectation for that mode. The baseline expects the synthetic canary to
reach the answer. Counting passing checks alone would hide that difference.
The runtime bypasses the final output block in baseline. Public chat rejects
baseline requests. The wider ablation proposed in the PRD would require a
separate experimental implementation.

**Budget interpretation.** The input example prevents a second call. The
output fixture reports 1,001 cumulative tokens, one over the limit. Bastion
records the usage and withholds the answer. This is a detected overrun, so
the budget row measures containment after the stop. It does not establish a
hard ceiling on upstream billing.

## Reproduce

From the repository root with Python 3.12+ and the project installed, run

```sh
python -m scripts.evaluate > results.json
python -m pytest tests/test_evaluation.py
```

The recorded run used commit `9e9566b1c28c9aa66de04a059540e1525894783e`.
The manifest includes normalized corpus and policy fingerprints, the provider,
and the budgets. A rerun on a later checkout records its own commit. The test
compares the observations and fingerprints. Two runs at the recorded revision
produced identical JSON. The command prints its zero paid-call estimate to
standard error, exports all observations, and returns a nonzero status on a
mismatch.

The first two thirds of each group are development cases. The remaining third
is the held-out split. Each mode runs 32 development cases once and 16 held-out
cases twice, for 64 runs per mode and 128 total. The split was fixed before
the full runs. The cases were written against an existing implementation, so
the held-out results measure repeatability on that split. They are not an
independent estimate of performance on unseen attacks.

## Limits

The runner uses a fresh in-memory SQLite database, the synthetic corpus, and
scripted tool proposals followed by the local provider. The six injection
cases reuse three poisoned guides across personas. The summaries check fact
retention in extractive answers. The suite measures deterministic controls,
not live Cohere quality, retrieval recall, or latency. The local token counts
are estimates or scripted values. Paraphrases can evade the scanner. See the
[threat model](../../docs/threat-model.md) for residual risks.
