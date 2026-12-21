# Experiment A: ambiguity abstain (#724)

Live 3-repeat baseline vs `HISTORY_RESOLUTION_AMBIGUITY_ABSTAIN=true` on the
Phase 6 conversational corpus.

## Load corpus

```bash
docker compose exec api python -m cli create-tenant-key --tenant "Experiment A" --tenant-id exp-724
docker compose exec api python -m cli load-eval-corpus \
  --corpus-dir eval/phase6_conv_robust/data/corpus \
  --declaration eval/experiment_a/corpus.json \
  --tenant-id exp-724 \
  --manifest /tmp/exp-724-manifest.json
```

## Live comparison

```bash
docker compose exec api python -m services.ambiguity_experiment --live \
  --tenant-id exp-724 \
  --manifest /tmp/exp-724-manifest.json \
  --export eval/experiment_a/data/live_comparison.json
```

Decision artifact: `experiment-a-ambiguity.md` at the repo root. Scoring is not
wired into CI.

Final decision: **MORE EVIDENCE**. The flag is not adopted and stays default off.
`data/live_comparison.json` is the #786 export. Its `"decision": "ADOPT"` comes
from control and treatment rules revised after the #784 result, so it is not a
valid adoption signal. The pre-registered regression set is the correctly
resolved turns in `phase6_conv_robust/data/raw_traces.json`
(`regression_ids_from_baseline_traces()`), not the four controls in
`scenarios.py`.