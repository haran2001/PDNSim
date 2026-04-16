# Experiments to Master PDNSim

## 1. Baseline runs (get it working)
- Run `test/gcd` end-to-end. Diff your `V.csv`/`J.csv` against `*.ok` golden files.
- Repeat for `aes` and `nangate45`. Note runtime vs. node count.

## 2. Input sensitivity (understand the physics)
- **Vsrc.loc sweep**: vary C4 bump pitch (25, 50, 100, 200 µm). Plot worst IR drop vs. pitch.
- **Bump count**: 1 bump vs. dense grid — see where the solver diverges / voltage collapses.
- **Vdd sweep**: 0.8 / 1.0 / 1.2 V — confirm linearity of IR drop.
- **default_resistance.cfg**: 10× per-layer R on M1 only, then on top metal only. Compare dominant drop layers.
- **Via resistance**: inflate via R 100× — observe vertical bottleneck effect.

## 3. Power/current injection
- Strip SDC / swap `.lib` corners (fast vs. slow) — see current change flow through to V.
- Force uniform current (bypass OpenSTA) vs. activity-weighted — compare hotspot location.
- Hand-craft a single high-power instance in one corner — verify localized drop.

## 4. Matrix/solver internals
- Instrument `GMat::GenerateCSCMatrix()` — log nnz, matrix dimension, condition number.
- Dump G and J to MATLAB/SciPy; re-solve with CG, GMRES, direct — compare to SuperLU.
- Disable COLAMD ordering — measure fill-in and solve time regression.
- Replace SuperLU with Eigen SparseLU as an ablation.

## 5. Grid topology
- Remove a stripe in DEF — check if solver detects disconnected nodes.
- Missing via between two layers — confirm floating subgraph handling.
- Non-uniform stripe widths — validate conductance scaling `G = w/(l·ρ)`.

## 6. Scaling
- Synthesize progressively larger DEFs (10K, 100K, 1M nodes). Plot solve time, memory.
- Profile with `perf` / Instruments — identify whether matrix build or solve dominates.

## 7. Integration with ORFS
- Run ORFS through `floorplan` + `pdn` stages on a design, feed the DEF to PDNSim.
- Compare PDNSim output vs. OpenROAD's in-tree `psm` module on the same DEF.

## 8. Correctness sanity checks
- 2-node hand calculation (one bump, one load): verify V = Vdd − I·R analytically.
- Symmetric design → expect symmetric voltage map. Asymmetry = bug.
- Sum of currents at bumps ≈ total injected current (KCL conservation).

## 9. Code reading path (in this order)
1. `main.cpp` → `pdnsim_external.cpp` (entry + TCL glue)
2. `ir_solver.cpp::SolveIR()` (top-level algorithm)
3. `gmat.cpp::GenerateStripeConductance()` + `AddC4Bump()` (matrix build)
4. `get_power.cpp` (OpenSTA interface)
5. `node.cpp` (data model — read last, it's small)

Start with experiment 1 and 8 together — they lock in your mental model before you touch anything else.
