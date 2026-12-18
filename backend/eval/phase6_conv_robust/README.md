# Phase 6 conversational robustness runner (P6-W4-00 / #723)

Deterministic 63-turn conversational audit pack: live runner, offline scorer, and
regenerated baseline traces. Not wired into CI.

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

## Baseline v2

The Nov 2025 audit figures (58/63 gate, 26/33 resolution, 0/26 standalone) referred
to a lost `/tmp/phase6_conv/raw_traces.json` snapshot at SHA `54bec5ac…`. After
regeneration, record the new fractions in `data/baseline.json` and use the scorer
to verify reproducibility on that file.

Phase 6 exit criteria and experiment decisions: [ROADMAP.md](../../ROADMAP.md) (Phase 6). Preserved audit narrative may also live under local `docs/evals/phase-6/` when present.
