# Phase 6 conversational robustness runner (P6-W4-00 / #723)

Deterministic 63-turn conversational audit pack: live runner, offline scorer, and
regenerated baseline traces. Not wired into CI. This is the canonical
conversation-eval reference going forward (see [Baseline v2](#baseline-v2-canonical-reference)).

## Layout

| Path                | Role                                                                        |
| ------------------- | --------------------------------------------------------------------------- |
| `corpus_and_run.py` | Upload corpus, run 13 scenarios + calibration, write `data/raw_traces.json` |
| `score_offline.py`  | Recompute gate / resolution / standalone metrics from traces                |
| `export_chunks.py`  | Optional: dump chunk text from Postgres via Docker                          |
| `data/`             | Generated corpus, `doc_ids.json`, `raw_traces.json`, `baseline.json`        |

## Regenerate traces

Requirements: API on `http://localhost:8000` (or set `PHASE6_CONV_API_URL`), working
LLM + embeddings in `backend/.env`, Redis/DB queue healthy.

```bash
cd backend
python eval/phase6_conv_robust/corpus_and_run.py --api http://localhost:8000
# optional chunk export for evidence checks:
python eval/phase6_conv_robust/export_chunks.py
python eval/phase6_conv_robust/score_offline.py eval/phase6_conv_robust/data/raw_traces.json
```

Re-use prior uploads:

```bash
python eval/phase6_conv_robust/corpus_and_run.py --skip-upload
```

Environment:

- `PHASE6_CONV_ROOT` — output directory (default: `data/` beside this README)
- `PHASE6_CONV_CORPUS_KEY` — metadata filter value (default: `phase6-conv-robust`)
- `PHASE6_CONV_HISTORY_WINDOW` — per-request `history.retrieval_history_window` override

## Baseline v2 (canonical reference)

This directory is the canonical in-repo conversational regression reference.
`data/baseline.json` and `data/raw_traces.json` (baseline v2, regenerated at
`e7dbda7`) are the reference set. Compare new runs with `score_offline.py`
against these files. Do not try to recreate the lost original trace outputs.

`score_offline.py data/raw_traces.json` reproduces `data/baseline.json`
exactly: gate 63/63, resolution 30/34, standalone contamination 0/26.

### Historical discovery figures

The Phase 6 discovery audit ran at SHA `54bec5ac…` against a
`/tmp/phase6_conv/raw_traces.json` pack that no longer exists. Its figures are
context, not a comparison target:

| Historical figure | Status |
| --- | --- |
| Gate accuracy 58/63 | Reproducible. The gate at `54bec5ac` depends only on question text and non-empty history, so running it over the 63 turns here gives 58/63 with the same five false skips. |
| Standalone false resolution 0/26 | Reproducible. That gate fires on none of the 26 standalone turns. |
| Resolution 26/33 | Historical only; not independently reproducible from the preserved artifacts |
| Retrieval after correct resolution 24/26 | Historical only; not independently reproducible |
| Strict answer 54/63 | Historical only; not independently reproducible |
| Acceptable answer 58/63 | Historical only; not independently reproducible |

The last four need the original resolver outputs, retrieved evidence and
answers, which were lost with the original pack. The scorer also does not
compute the retrieval or answer metrics. Do not fill them in with v2 values.

Phase 6 exit criteria and experiment decisions: [ROADMAP.md](../../ROADMAP.md) (Phase 6). Preserved audit narrative may also live under local `docs/evals/phase-6/` when present.
