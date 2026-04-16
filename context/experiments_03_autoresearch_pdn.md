# Experiment 03 — Autoresearch PDN (Autonomous Solver Optimization)

## Context
Adapted the `autoresearch/` GPT training loop into `autoresearch_pdn/` — an autonomous agent loop that systematically improves PDNSim's IR drop solver by editing C++ source, building, benchmarking, and keeping improvements.

## How it works
1. Agent reads `program.md` (protocol) + `SEARCH_SPACE.md` (tunable parameters)
2. Edits files under `src/` (ir_solver.cpp, gmat.cpp, node.cpp, etc.)
3. `git commit` → `python autoresearch_pdn/evaluate.py > run.log 2>&1`
4. Extracts composite score from stdout
5. If improved → keep commit; else → `git reset --hard HEAD~1`
6. Logs to `results.tsv` (untracked)
7. Repeats (~30 experiments/hour)

## Scoring
```
composite_score = 0.6 * accuracy + 0.3 * speed_ratio + 0.1 * node_ratio
```
- accuracy: similarity to frozen baseline metrics (hard gate: <0.95 → score = 0)
- speed_ratio: baseline_runtime / current_runtime (capped at 10x)
- node_ratio: baseline_nodes / current_nodes (capped at 10x)
- aes weighted 2x over gcd in final average

## Baseline (frozen 2026-04-16)
| Metric | gcd | aes |
|--------|-----|-----|
| Worstcase Voltage | 0.99946 | 0.99674 |
| Avg IR drop | 0.00048 | 0.00249 |
| Worst IR drop | 0.00054 | 0.00326 |
| Nodes | 1988 | 106414 |
| Runtime | 0.14s | 0.95s |

## Files
- `autoresearch_pdn/evaluate.py` — evaluation harness (read-only to agent)
- `autoresearch_pdn/program.md` — agent protocol
- `autoresearch_pdn/SEARCH_SPACE.md` — tunable parameter reference
- `autoresearch_pdn/baseline/` — frozen baseline JSON files

## To run
```bash
git checkout -b autoresearch-pdn/<tag>
python autoresearch_pdn/evaluate.py --baseline  # only if re-baselining
# then start the agent loop with program.md
```
