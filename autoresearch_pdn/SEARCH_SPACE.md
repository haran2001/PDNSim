# PDNSim Search Space

Documented tunable areas for the autoresearch agent. Each entry has file location, current value, safe range, and expected effect.

## Parameters

| Parameter | File | Line | Current | Range / Options | Effect |
|-----------|------|------|---------|-----------------|--------|
| node_density | ir_solver.h | 111 | 2800 | 500–10000 | Mesh resolution. Lower value = more nodes = slower + more accurate |
| ColPerm strategy | ir_solver.cpp | 121 | COLAMD | NATURAL, MMD_ATA, MMD_AT_PLUS_A, COLAMD | SuperLU column permutation. Affects fill-in and factorization speed |
| Current source layer | ir_solver.cpp | 281 | layer 1 only | 1–N layers | Which layers receive current injection. Multi-layer may improve accuracy |
| Via resistance fallback | ir_solver.cpp | 487-492 | File-based default | Geometric calc, interpolation | How via R is estimated when DB lacks it |

## Data Structures

| Component | File | Current | Alternative | Effect |
|-----------|------|---------|-------------|--------|
| DOK matrix storage | gmat.h (DokMatrix) | `std::map<GMatLoc, double>` | `std::unordered_map`, flat vector | Matrix assembly speed |
| Node lookup | gmat.cpp:63-108 (NodeMap) | Nested `std::map` (layer→x→y→Node*) | `std::unordered_map` with composite key | Node access speed |
| CSC conversion | gmat.cpp:414-434 | Map iteration → vectors | Pre-allocated vectors with known nnz | Conversion speed |
| Node storage | gmat.h | `std::vector<Node*>` | Contiguous `std::vector<Node>` | Cache locality |

## Algorithms

| Area | File:Line | Current Approach | Alternatives | Effect |
|------|-----------|-----------------|--------------|--------|
| Nearest node snap | gmat.cpp:63-108 | Manhattan distance | Euclidean, weighted by connectivity | Current source placement accuracy |
| Conductance formula | gmat.cpp:527-533 | G = w/(ρ·l) | Add contact resistance, temperature effects | Accuracy of R model |
| Midpoint discretization | gmat.cpp:284,305 | (min+max)/2 | Weighted by current density, adaptive | Mesh quality |
| Solver | ir_solver.cpp:121-134 | SuperLU direct (LU factorization) | Iterative (CG+preconditioner), symbolic reuse | Speed for large matrices |
| Power extraction | get_power.cpp | Per-instance via OpenSTA | Cached/approximated for speed | Setup time |

## Constraints

- **Accuracy floor**: composite score = 0 if any metric drifts >5% from baseline
- **KCL conservation**: sum of J.csv currents must ≈ 0 (physics sanity check)
- **No module edits**: SuperLU, OpenDB, OpenSTA source is off-limits
- **C++11 only**: project uses `-std=c++11` (no C++14/17 features)
- **Thread safety**: `-pthread` is linked but solver is currently single-threaded. Parallelism is possible but must not break determinism
