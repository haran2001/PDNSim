#!/usr/bin/env python3
"""
Evaluation harness for PDNSim autoresearch.
READ-ONLY — the agent must NOT modify this file.

Usage:
    python evaluate.py              # Run evaluation, print metrics + composite score
    python evaluate.py --baseline   # Run evaluation and freeze baseline metrics
"""

import argparse
import csv
import json
import os
import re
import subprocess
import sys
import time

# ----- Configuration -----

PDNSIM_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD_DIR = os.path.join(PDNSIM_ROOT, "build")
APP_PATH = os.path.join(BUILD_DIR, "pdnsim")
BASELINE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "baseline")

TESTS = {
    "gcd": {
        "tcl": os.path.join(PDNSIM_ROOT, "test", "gcd", "gcd_test.tcl"),
        "timeout": 30,
    },
    "aes": {
        "tcl": os.path.join(PDNSIM_ROOT, "test", "aes", "aes_test.tcl"),
        "timeout": 300,
    },
}

BUILD_TIMEOUT = 120

# Composite score weights
W_ACCURACY = 0.6
W_SPEED = 0.3
W_MEMORY = 0.1

# Hard gate: accuracy must be >= this or score = 0
ACCURACY_FLOOR = 0.95


# ----- Metric Parsing -----

def parse_stdout(stdout: str) -> dict:
    metrics = {}
    patterns = {
        "wc_voltage": r"Worstcase Voltage:\s+([\d.eE+-]+)",
        "avg_ir_drop": r"Average IR drop\s*:\s+([\d.eE+-]+)",
        "wc_ir_drop": r"Worstcase IR drop:\s+([\d.eE+-]+)",
        "node_count": r"Number of nodes:\s+(\d+)",
    }
    for key, pattern in patterns.items():
        match = re.search(pattern, stdout)
        if match:
            metrics[key] = float(match.group(1))
    return metrics


def compute_kcl_residual(j_csv_path: str) -> float:
    if not os.path.exists(j_csv_path):
        return float("inf")
    total = 0.0
    with open(j_csv_path) as f:
        reader = csv.reader(f)
        for row in reader:
            if len(row) >= 3:
                try:
                    total += float(row[2])
                except ValueError:
                    continue
    return abs(total)


# ----- Build -----

def build(jobs: int = 4) -> tuple:
    """Returns (success, build_time_s, error_msg)."""
    if not os.path.exists(BUILD_DIR):
        os.makedirs(BUILD_DIR, exist_ok=True)
        cmake_result = subprocess.run(
            ["cmake", ".."],
            cwd=BUILD_DIR,
            timeout=BUILD_TIMEOUT,
            capture_output=True,
        )
        if cmake_result.returncode != 0:
            return False, 0.0, cmake_result.stderr.decode()[-1000:]

    t0 = time.time()
    try:
        result = subprocess.run(
            ["make", f"-j{jobs}", "pdnsim"],
            cwd=BUILD_DIR,
            timeout=BUILD_TIMEOUT,
            capture_output=True,
        )
        elapsed = time.time() - t0
        if result.returncode != 0:
            return False, elapsed, result.stderr.decode()[-1000:]
        return True, elapsed, ""
    except subprocess.TimeoutExpired:
        return False, BUILD_TIMEOUT, "Build timed out"


# ----- Run Test -----

def run_test(test_name: str) -> dict | None:
    """Run a single test case. Returns metrics dict or None on failure."""
    cfg = TESTS[test_name]
    # Run from parent of PDNSim so that ./PDNSim/test/... paths resolve
    run_dir = os.path.dirname(PDNSIM_ROOT)

    t0 = time.time()
    try:
        result = subprocess.run(
            [APP_PATH, cfg["tcl"]],
            timeout=cfg["timeout"],
            capture_output=True,
            cwd=run_dir,
        )
        runtime = time.time() - t0

        if result.returncode != 0:
            stderr = result.stderr.decode()[-500:]
            print(f"  {test_name}: CRASHED (rc={result.returncode})", file=sys.stderr)
            print(f"  stderr: {stderr}", file=sys.stderr)
            return None

        stdout = result.stdout.decode()
        metrics = parse_stdout(stdout)
        if not metrics:
            print(f"  {test_name}: no metrics parsed from stdout", file=sys.stderr)
            return None

        for key in ["wc_voltage", "avg_ir_drop", "wc_ir_drop"]:
            if key in metrics and not (0 <= metrics[key] < 1e6):
                print(f"  {test_name}: suspicious {key}={metrics[key]}", file=sys.stderr)
                return None

        metrics["runtime_s"] = round(runtime, 3)

        j_csv = os.path.join(run_dir, "J.csv")
        v_csv = os.path.join(run_dir, "V.csv")
        metrics["kcl_residual"] = compute_kcl_residual(j_csv)

        for fpath in [j_csv, v_csv]:
            if os.path.exists(fpath) and os.path.getsize(fpath) > 100 * 1024 * 1024:
                print(f"  {test_name}: {fpath} exceeds 100MB — suspicious", file=sys.stderr)
                return None

        metrics["stdout"] = stdout
        return metrics

    except subprocess.TimeoutExpired:
        print(f"  {test_name}: TIMED OUT ({cfg['timeout']}s)", file=sys.stderr)
        return None


# ----- Scoring -----

def compute_accuracy(metrics: dict, baseline: dict) -> float:
    diffs = []
    for key in ["wc_voltage", "avg_ir_drop", "wc_ir_drop"]:
        if key in metrics and key in baseline:
            base_val = baseline[key]
            diff = abs(metrics[key] - base_val)
            rel_diff = diff / max(abs(base_val), 1e-12)
            diffs.append(rel_diff)
    if not diffs:
        return 0.0
    max_diff = max(diffs)
    return max(0.0, 1.0 - max_diff * 10)


def compute_composite_score(all_metrics: dict, baselines: dict) -> float:
    scores = []
    for test_name in ["gcd", "aes"]:
        if test_name not in all_metrics or all_metrics[test_name] is None:
            return 0.0
        m = all_metrics[test_name]
        b = baselines[test_name]

        accuracy = compute_accuracy(m, b)
        if accuracy < ACCURACY_FLOOR:
            return 0.0

        speed = min(b["runtime_s"] / max(m["runtime_s"], 0.001), 10.0)
        mem = min(b.get("node_count", 1) / max(m.get("node_count", 1), 1), 10.0)

        score = W_ACCURACY * accuracy + W_SPEED * speed + W_MEMORY * mem
        scores.append(score)

    # Weight aes 2x since it's the real benchmark
    return (scores[0] + 2 * scores[1]) / 3


# ----- Baseline -----

def save_baseline(test_name: str, metrics: dict):
    os.makedirs(BASELINE_DIR, exist_ok=True)
    save = {k: v for k, v in metrics.items() if k != "stdout"}
    path = os.path.join(BASELINE_DIR, f"{test_name}_baseline.json")
    with open(path, "w") as f:
        json.dump(save, f, indent=2)
    print(f"  Saved baseline: {path}")


def load_baselines() -> dict:
    baselines = {}
    for test_name in TESTS:
        path = os.path.join(BASELINE_DIR, f"{test_name}_baseline.json")
        if not os.path.exists(path):
            print(f"ERROR: baseline not found: {path}", file=sys.stderr)
            print(f"Run: python evaluate.py --baseline", file=sys.stderr)
            sys.exit(1)
        with open(path) as f:
            baselines[test_name] = json.load(f)
    return baselines


# ----- Main -----

def main():
    parser = argparse.ArgumentParser(description="PDNSim autoresearch evaluation harness")
    parser.add_argument("--baseline", action="store_true", help="Freeze current output as baseline")
    parser.add_argument("--skip-build", action="store_true", help="Skip the build step")
    args = parser.parse_args()

    # Build
    if not args.skip_build:
        print("Building...")
        ok, build_time, err = build()
        if not ok:
            print(f"BUILD FAILED ({build_time:.1f}s)")
            print(err)
            print("---")
            print("composite_score:    0.000")
            print("status:             build_fail")
            sys.exit(1)
        print(f"  Build OK ({build_time:.1f}s)")
    else:
        build_time = 0.0

    # Run tests
    all_metrics = {}
    for test_name in TESTS:
        print(f"Running {test_name}...")
        metrics = run_test(test_name)
        all_metrics[test_name] = metrics
        if metrics is None:
            print(f"  {test_name}: FAILED")
        else:
            print(f"  {test_name}: OK ({metrics['runtime_s']:.1f}s, {metrics.get('node_count', '?')} nodes)")

    # Baseline mode
    if args.baseline:
        print("\nFreezing baselines...")
        for test_name, metrics in all_metrics.items():
            if metrics:
                save_baseline(test_name, metrics)
            else:
                print(f"  SKIP {test_name} (failed)")
        print("Done. Re-run without --baseline to evaluate.")
        return

    # Score
    baselines = load_baselines()

    any_failed = any(m is None for m in all_metrics.values())
    if any_failed:
        score = 0.0
        status = "crash"
    else:
        score = compute_composite_score(all_metrics, baselines)
        status = "ok"

    # Print summary
    print("\n---")
    print(f"composite_score:    {score:.4f}")
    print(f"build_time_s:       {build_time:.1f}")
    for test_name in TESTS:
        m = all_metrics.get(test_name)
        if m:
            print(f"{test_name}_wc_voltage:     {m.get('wc_voltage', 0):.5f}")
            print(f"{test_name}_avg_ir_drop:    {m.get('avg_ir_drop', 0):.5f}")
            print(f"{test_name}_wc_ir_drop:     {m.get('wc_ir_drop', 0):.5f}")
            print(f"{test_name}_nodes:          {int(m.get('node_count', 0))}")
            print(f"{test_name}_runtime_s:      {m['runtime_s']:.1f}")
            print(f"{test_name}_kcl_residual:   {m.get('kcl_residual', 0):.2e}")
        else:
            print(f"{test_name}:               FAILED")
    print(f"status:             {status}")


if __name__ == "__main__":
    main()
