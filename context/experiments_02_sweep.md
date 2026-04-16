# Experiment 02 — Input Sensitivity Sweeps

## Context
Baseline build + tests now pass (gcd/aes Worst-IR numerically match `.ok`). Next: probe the physics/solver by sweeping the two input knobs PDNSim exposes — `Vsrc.loc` (C4 bump placement + Vdd) and `default_resistance.cfg` (per-layer R + via R). Goal: produce CSV + plots that show (a) IR drop vs. bump pitch, (b) collapse point as bumps → 1, (c) linearity in Vdd, (d) which layer dominates under layer-specific R inflation, (e) vertical bottleneck under via-R inflation.

## Known design dimensions (from DEF)
- **gcd**: DIEAREA 100.13 × 100.80 µm → only pitches ≤100 µm give ≥1 bump; 200 µm degenerates. Fast (~1 s/run).
- **aes**: DIEAREA 620.15 × 620.60 µm → pitches 25/50/100/200 µm all meaningful.

**Decision:** run pitch sweep on **aes** (meaningful across full range); run Vdd / resistance / via sweeps on **gcd** (10× faster, isolates the variable being swept from grid-size noise).

## Input file formats (verified)
- `Vsrc.loc` — CSV: `x_µm, y_µm, octagonal_edge_µm, Vdd_V` (`doc/Vsrc_description.md`)
- `default_resistance.cfg` — CSV w/ header: `layer, per-unit-R, via-R` for layers 1–10 (M1 = layer 1, M10 = top)

## Driver architecture
Single bash driver `sweeps/run_sweeps.sh` that:
1. Creates per-experiment working dirs under `sweeps/out/<exp>/<case>/`.
2. Generates per-case `Vsrc.loc` + `default_resistance.cfg` from Python one-liners / awk.
3. Emits a per-case TCL script (template-copy of `test/gcd/gcd_test.tcl` or `test/aes/aes_test.tcl` but with paths pointing at the case's own input files).
4. Runs `./build/pdnsim <case.tcl>`, tees stdout to `<case>.log`.
5. Greps `Worstcase Voltage`, `Average IR drop`, `Worstcase IR drop` → appends a row to `sweeps/out/<exp>/results.csv`.

TCL path quirk: the stock test tcls reference `./PDNSim/test/...` expecting cwd = parent of repo. Our generated per-case tcls will use **absolute paths** to avoid that.

## Experiments

### E1 — Bump pitch sweep (aes)
- Pitches: 25, 50, 75, 100, 150, 200 µm (added 75/150 for resolution).
- Generate regular grid: bumps at `(p/2 + i·p, p/2 + j·p)` for all (i,j) inside 0..620 µm.
- Record: pitch, n_bumps, worst_V, worst_IR.
- **Expected**: worst IR drop grows roughly quadratically with pitch (analytic R·I for a tile scales as p²).

### E2 — Bump count collapse (gcd)
- Cases: 1 bump (center), 2, 4, 9, 25, dense. (Stock file already uses 1 bump at 50,50 — reuse as the n=1 case.)
- **Expected**: worst-case voltage collapses sharply as n→1 because all cell current funnels through one octagonal RDL node. May hit a floor determined by network R.

### E3 — Vdd linearity (gcd)
- Vdd ∈ {0.8, 1.0, 1.1, 1.2} V (edit only the 4th column of `Vsrc.loc`).
- **Expected**: IR drop (V_src − V_min) scales linearly with Vdd only if cell current scales linearly with Vdd. In PDNSim the current sources come from OpenSTA power × Vdd⁻¹ approx, so the *IR drop* number may be nearly Vdd-independent while *worst voltage* tracks Vdd. This sweep checks whether the tool truly treats I as fixed or re-derives from power.

### E4 — Per-layer R inflation (gcd)
Three runs:
- baseline (stock cfg)
- M1-only × 10 (layer 1 per-unit R × 10, others unchanged)
- Top-only × 10 (layer 10 per-unit R × 10)
- **Expected**: M1 inflation dominates worst IR (local delivery); top-layer inflation smaller effect because top carries aggregated current over short distance.

### E5 — Via R × 100 (gcd)
- Multiply column 3 (via R) by 100 across all layers.
- **Expected**: creates a vertical bottleneck; worst IR climbs significantly even if lateral R unchanged.

## Output artifacts
- `sweeps/out/E1_pitch/results.csv` (cols: `pitch_um, n_bumps, worst_V, avg_IR, worst_IR`)
- Same-shape CSV per other experiment with the swept variable in col 1.
- `sweeps/plots/*.png` via `matplotlib` — one plot per sweep.
- `sweeps/SUMMARY.md` — five tables + 1-line physics interpretation each.

## Files to create (all new; no changes to source tree)
- `sweeps/run_sweeps.sh` — orchestrator
- `sweeps/gen_vsrc.py` — grid-bump generator
- `sweeps/gen_res.py` — resistance-cfg mutator
- `sweeps/make_tcl.py` — TCL template filler (writes absolute paths)
- `sweeps/plot.py` — matplotlib CSV→PNG
- `sweeps/out/...` — generated inputs + logs + CSVs
- `sweeps/SUMMARY.md` — human-readable rollup

## Reused existing assets
- `build/pdnsim` (executable, already built)
- `test/gcd/{gcd.v, gcd.def, gcd.sdc}`, `test/aes/{aes.v, aes.def, aes.sdc}` (unchanged)
- `test/nangate45/{Nangate45.lef, NangateOpenCellLibrary_typical.lib}` (unchanged)
- Output parsing keys match `src/ir_solver.cpp` (lines emitting the three metrics at solver end).

## Verification
- Each `results.csv` has one row per swept value with non-NaN numerics.
- E1 plot shows monotonic increase; E3 plot shows either flat (Vdd-independent) or linear (Vdd-linear) IR-drop trend — either is a valid physics finding, report which.
- All per-case TCL runs complete with `SuperLU finished solving`; any row missing that is a solver-diverged case and is flagged in `SUMMARY.md`.

## Scope discipline
Not modifying the tool, not plotting voltage maps (IR-map visualization requires uncommitted rpt-export code), not running Monte-Carlo — just deterministic axis sweeps with ≤ ~25 solver runs total (gcd ~1 s, aes ~30 s → entire batch <15 min).
