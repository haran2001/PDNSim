# autoresearch-pdn

Autonomous experimentation on the PDNSim IR drop solver. The goal: make the solver faster and/or more accurate through systematic code changes, evaluated automatically.

## Setup

To set up a new experiment, work with the user to:

1. **Agree on a run tag**: propose a tag based on today's date (e.g. `apr16`). The branch `autoresearch-pdn/<tag>` must not already exist.
2. **Create the branch**: `git checkout -b autoresearch-pdn/<tag>` from current master.
3. **Read all source files for full context**:
   - `src/ir_solver.h`, `src/ir_solver.cpp` — solver core, SuperLU integration, node density
   - `src/gmat.h`, `src/gmat.cpp` — G matrix construction, DOK→CSC conversion
   - `src/node.h`, `src/node.cpp` — node data structure
   - `src/get_power.h`, `src/get_power.cpp` — OpenSTA power extraction
   - `src/pdnsim_external.h`, `src/pdnsim_external.cpp` — entry point, output formatting
   - `CMakeLists.txt` — build configuration
   - `autoresearch_pdn/SEARCH_SPACE.md` — documented tunable areas
4. **Verify build**: run `cd build && make -j4` and confirm it succeeds.
5. **Run baseline**: `python autoresearch_pdn/evaluate.py --baseline` to freeze baseline metrics.
6. **Initialize results.tsv**: create `autoresearch_pdn/results.tsv` with just the header row.
7. **Confirm and go**: confirm setup looks good.

Once you get confirmation, kick off the experimentation.

## Experimentation

Each experiment edits the C++ solver, rebuilds, and runs two test designs (gcd ~1s, aes ~30s). You evaluate with: `python autoresearch_pdn/evaluate.py`.

**What you CAN do:**
- Modify any file under `src/` — ir_solver.cpp, gmat.cpp, node.cpp, get_power.cpp, and their headers.
- Add new `.cpp`/`.h` files under `src/` and update `CMakeLists.txt` accordingly.
- Change algorithmic approaches, data structures, solver strategies, heuristics, constants.

**What you CANNOT do:**
- Modify `autoresearch_pdn/evaluate.py`. It is the fixed evaluation harness.
- Modify files under `test/` (test inputs and golden references).
- Modify files under `modules/` (OpenDB, OpenSTA, SuperLU source code).
- Add external dependencies beyond what's already linked.

**The goal: maximize the composite score.** The score combines accuracy (60%), speed (30%), and memory efficiency (10%). The primary benchmark is `aes` (106K nodes, realistic scale). The `gcd` test (2K nodes) serves as a fast sanity check.

**Hard accuracy gate**: if any metric drifts more than ~5% from baseline, the composite score drops to 0. You cannot "optimize" by skipping computation.

**Simplicity criterion**: all else being equal, simpler is better. Removing code for equal performance is a win. A marginal improvement that adds ugly complexity is not worth it.

**The first run**: your very first run establishes the baseline — run evaluate.py on unmodified code.

## Output format

After `python autoresearch_pdn/evaluate.py` finishes, it prints:

```
---
composite_score:    0.8500
build_time_s:       15.2
gcd_wc_voltage:     0.99946
gcd_avg_ir_drop:    0.00048
gcd_wc_ir_drop:     0.00054
gcd_nodes:          1988
gcd_runtime_s:      1.2
gcd_kcl_residual:   1.20e-10
aes_wc_voltage:     0.99674
aes_avg_ir_drop:    0.00249
aes_wc_ir_drop:     0.00326
aes_nodes:          106414
aes_runtime_s:      28.5
aes_kcl_residual:   3.40e-09
status:             ok
```

Extract the key metric:
```
grep "^composite_score:" run.log
```

## Logging results

Log every experiment to `autoresearch_pdn/results.tsv` (tab-separated, NOT comma-separated).

Header row and 7 columns:

```
commit	score	gcd_runtime	aes_runtime	accuracy	status	description
```

1. git commit hash (short, 7 chars)
2. composite score (e.g. 1.0000) — use 0.0000 for crashes/build failures
3. gcd runtime in seconds — use 0.0 for failures
4. aes runtime in seconds — use 0.0 for failures
5. accuracy component (0.0–1.0) — use 0.0 for failures
6. status: `keep`, `discard`, `crash`, or `build_fail`
7. short text description of what this experiment tried

Example:

```
commit	score	gcd_runtime	aes_runtime	accuracy	status	description
a1b2c3d	1.0000	1.2	28.5	1.000	keep	baseline
b2c3d4e	1.1500	1.1	22.3	1.000	keep	ColPerm MMD_ATA
c3d4e5f	0.0000	0.0	0.0	0.000	build_fail	syntax error in gmat.cpp
d4e5f6g	0.0000	0.8	15.1	0.820	discard	node_density 5600 (accuracy too low)
```

Do NOT commit results.tsv — leave it untracked by git.

## The experiment loop

The experiment runs on a dedicated branch (e.g. `autoresearch-pdn/apr16`).

LOOP FOREVER:

1. Look at the git state: current branch/commit
2. Edit source file(s) under `src/` with an experimental idea
3. `git commit`
4. Run: `python autoresearch_pdn/evaluate.py > run.log 2>&1`
5. Extract: `grep "^composite_score:\|^status:" run.log`
6. If grep empty or status is crash/build_fail: `tail -50 run.log` to diagnose
7. Record results in results.tsv
8. If composite_score improved, keep the commit ("advance")
9. If composite_score is equal or worse, `git reset --hard HEAD~1`
10. Repeat

## Build failures

C++ edits often cause compilation errors. When `make` fails:
- Read the error message (evaluate.py prints the last 1000 chars of stderr)
- Fix the issue (typo, type mismatch, missing include, etc.)
- Retry up to 3 times per experimental idea
- After 3 failed builds, abandon the idea, revert, and move on

## Suggested experiment order

**Phase 1 — Parameter tuning (experiments 1–5)**:
- Baseline run (unmodified code)
- ColPerm strategy sweep: NATURAL, MMD_ATA, MMD_AT_PLUS_A, COLAMD
- node_density sweep: 1400, 2800, 5600 — observe accuracy/speed tradeoff

**Phase 2 — Data structure optimization (experiments 6–10)**:
- Replace `std::map` in DokMatrix with `std::unordered_map`
- Pre-reserve capacity in CSC vectors
- Batch node creation with vector-based assembly

**Phase 3 — Algorithm improvements (experiments 11–20)**:
- Multi-layer current injection (beyond just layer 1)
- Better node snapping (Euclidean vs Manhattan distance)
- Adaptive node density (denser near bumps, sparser elsewhere)

**Phase 4 — Solver improvements (experiments 20+)**:
- Iterative refinement after direct solve
- Reuse symbolic factorization across test cases
- Preconditioned conjugate gradient as alternative to direct solve

## Timeouts

- **Build**: 120 seconds. If cmake/make hangs, kill and treat as build_fail.
- **gcd run**: 30 seconds. If exceeded, kill and treat as crash.
- **aes run**: 300 seconds. If exceeded, kill and treat as crash.

## Crashes

If a run crashes (segfault, assertion, etc.), use judgment:
- Trivial fix (missing nullptr check, off-by-one): fix and retry
- Fundamental issue (approach is broken): revert, log "crash", move on

## NEVER STOP

Once the loop has begun, do NOT pause to ask the human if you should continue. The human might be asleep or away. You are autonomous. If you run out of ideas, re-read the source files, re-read SEARCH_SPACE.md, try combining near-misses, try more radical algorithmic changes. The loop runs until you are manually interrupted.

Each experiment takes ~1–2 minutes (build + gcd + aes), so you can run ~30 experiments per hour, or ~240 overnight.
