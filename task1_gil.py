#!/usr/bin/env python3
"""
Task 1: GIL vs Process Isolation — Windows-compatible implementation.

Windows note:
- Python's resource.getrusage() is unavailable on native Windows.
- This script records process CPU time, wall time, PIDs and SHA-256.
- Voluntary/involuntary context-switch counters are recorded as null because
  the standard Windows Python API does not expose Linux-equivalent counters.
  Do not present null values as measured zeroes.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import math
import os
import platform
import statistics
import time
from pathlib import Path

LOG_PATH = Path("logs") / "task1.jsonl"
WORKER_COUNTS = (1, 2, 4, 8)
TRIALS = 3
TARGET_SECONDS = 780.0  # midpoint of the required 720–900 second interval
MODULUS = 1_000_000_007


def machine_seed() -> int:
    identity = f"{platform.node()}:{os.getlogin()}".encode("utf-8")
    return int(hashlib.sha256(identity).hexdigest(), 16)


def is_prime(value: int) -> bool:
    if value < 2:
        return False
    if value % 2 == 0:
        return value == 2
    divisor = 3
    limit = math.isqrt(value)
    while divisor <= limit:
        if value % divisor == 0:
            return False
        divisor += 2
    return True


def compute_chunk(args: tuple[int, int, int]) -> dict:
    """Pure-Python deterministic modular arithmetic + prime-gap work."""
    seed, start, count = args
    cpu_start = time.process_time_ns()
    digest = hashlib.sha256()
    prime_values = []
    checksum = 0

    for offset in range(count):
        i = start + offset
        base = (seed + i * 104729) % MODULUS
        exponent = 700 + (i % 301)
        value = pow(base, exponent, MODULUS)
        checksum = (checksum + value) % MODULUS

        candidate = 100_003 + ((seed >> (i % 128)) + i * 2) % 20_000
        if candidate % 2 == 0:
            candidate += 1
        if is_prime(candidate):
            prime_values.append(candidate)

        # Feed every iteration into a deterministic per-chunk digest.
        digest.update(value.to_bytes(8, "little"))
        digest.update(candidate.to_bytes(8, "little"))

    prime_values.sort()
    prime_gap_sum = sum(b - a for a, b in zip(prime_values, prime_values[1:]))
    digest.update(checksum.to_bytes(8, "little"))
    digest.update(prime_gap_sum.to_bytes(8, "little"))

    return {
        "pid": os.getpid(),
        "cpu_time_ns": time.process_time_ns() - cpu_start,
        "sha256": digest.hexdigest(),
        "checksum": checksum,
        "prime_count": len(prime_values),
        "prime_gap_sum": prime_gap_sum,
        # Native Windows does not expose these via Python's standard library.
        "voluntary_context_switches": None,
        "involuntary_context_switches": None,
    }

def split_work(total: int, workers: int, seed: int):
    logical_chunk_size = 4096

    return [
        (seed, start, min(logical_chunk_size, total - start))
        for start in range(0, total, logical_chunk_size)
    ]

def combine_results(results: list[dict]) -> str:
    combined = hashlib.sha256()
    for result in results:  # preserve chunk order
        combined.update(result["sha256"].encode("ascii"))
    return combined.hexdigest()


def run_trial(mode: str, workers: int, total_work: int, seed: int) -> dict:
    chunks = split_work(total_work, workers, seed)
    wall_start = time.perf_counter_ns()
    cpu_start = time.process_time_ns()

    if mode == "sequential" or workers == 1:
        results = [compute_chunk(chunk) for chunk in chunks]
    elif mode == "thread":
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
            results = list(pool.map(compute_chunk, chunks))
    elif mode == "process":
        with concurrent.futures.ProcessPoolExecutor(max_workers=workers) as pool:
            results = list(pool.map(compute_chunk, chunks))
    else:
        raise ValueError(f"Unknown mode: {mode}")

    wall_ns = time.perf_counter_ns() - wall_start
    parent_cpu_ns = time.process_time_ns() - cpu_start
    worker_pids = sorted({item["pid"] for item in results})
    digest = combine_results(results)

    return {
        "task": 1,
        "mode": mode,
        "workers": workers,
        "N": total_work,
        "pid": os.getpid(),
        "worker_pids": worker_pids,
        "wall_time_ns": wall_ns,
        "process_time_ns": parent_cpu_ns,
        "worker_process_time_ns": sum(x["cpu_time_ns"] for x in results),
        "voluntary_context_switches": None,
        "involuntary_context_switches": None,
        "sha256": digest,
        "prime_count": sum(x["prime_count"] for x in results),
        "prime_gap_sum": sum(x["prime_gap_sum"] for x in results),
        "timestamp_ns": time.time_ns(),
        "platform": platform.platform(),
        "context_switch_note": (
            "Not exposed as Linux-equivalent voluntary/involuntary counters "
            "by the Python standard library on native Windows."
        ),
    }


def append_log(record: dict) -> None:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with LOG_PATH.open("a", encoding="utf-8") as file:
        file.write(json.dumps(record, sort_keys=True) + "\n")


def calibrate(seed: int, pilot_seconds: float = 2.0) -> int:
    """Estimate N so the single-worker baseline approaches 13 minutes."""
    n = 1000
    for attempt in range(6):
        started = time.perf_counter()
        compute_chunk((seed, 0, n))
        elapsed = time.perf_counter() - started
        if elapsed <= 0:
            n *= 10
            continue
        estimated = max(1, int(n * TARGET_SECONDS / elapsed))
        print(
            f"Calibration {attempt + 1}: N={n:,}, "
            f"time={elapsed:.2f}s, estimated N={estimated:,}"
        )
        if 720 <= elapsed <= 900:
            return n
        n = estimated
        # Keep each calibration pass short; the final benchmark is the long run.
        if elapsed > pilot_seconds * 4:
            n = max(1, int(n * pilot_seconds / elapsed))
    return n


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--quick", action="store_true",
                        help="Run a short smoke test; not for final submission.")
    parser.add_argument("--N", type=int, default=0,
                        help="Use a previously calibrated workload size.")
    parser.add_argument("--calibrate", action="store_true",
                        help="Estimate N for a 12–15 minute single-worker baseline.")
    parser.add_argument("--run", action="store_true",
                        help="Run all benchmark configurations and 3 trials.")
    args = parser.parse_args()

    seed = machine_seed()
    print(f"Host: {platform.node()} | User: {os.getlogin()}")
    print(f"CPU count: {os.cpu_count()} | Seed SHA-256: "
          f"{hashlib.sha256(str(seed).encode()).hexdigest()}")

    if args.quick:
        record = run_trial("sequential", 1, 2000, seed)
        append_log(record)
        print(json.dumps(record, indent=2))
        print("QUICK TEST COMPLETE — this is not a final benchmark.")
        return

    if args.calibrate:
        n = calibrate(seed)
        Path("calibrated_N.txt").write_text(str(n), encoding="utf-8")
        print(f"Suggested N saved to calibrated_N.txt: {n:,}")
        print("Run the baseline once and confirm its time is between 720 and 900 s.")
        return

    if args.run:
        n = args.N
        if n <= 0:
            n_file = Path("calibrated_N.txt")
            if not n_file.exists():
                raise SystemExit("Run with --calibrate first, or provide --N.")
            n = int(n_file.read_text(encoding="utf-8").strip())

        records = []
        # Sequential p=1 baseline, then thread/process sweeps.
        configurations = [("sequential", 1)]
        configurations += [("thread", p) for p in (2, 4, 8)]
        configurations += [("process", p) for p in (2, 4, 8)]

        baseline_hash = None
        for mode, workers in configurations:
            for trial in range(1, TRIALS + 1):
                print(f"Running {mode}, p={workers}, trial={trial}/{TRIALS}...")
                record = run_trial(mode, workers, n, seed)
                record["trial"] = trial
                if baseline_hash is None:
                    baseline_hash = record["sha256"]
                record["baseline_sha256"] = baseline_hash
                record["hash_matches_baseline"] = record["sha256"] == baseline_hash
                append_log(record)
                records.append(record)
                print(
                    f"  T={record['wall_time_ns'] / 1e9:.3f}s "
                    f"SHA256={record['sha256']} "
                    f"match={record['hash_matches_baseline']}"
                )

        baseline_times = [
            r["wall_time_ns"] / 1e9 for r in records
            if r["mode"] == "sequential"
        ]
        t1 = statistics.mean(baseline_times)
        print("\nKARP-FLATT SUMMARY (using mean trial times)")
        print(f"Baseline T1: {t1:.3f} s")
        for mode in ("thread", "process"):
            for p in (2, 4, 8):
                times = [
                    r["wall_time_ns"] / 1e9 for r in records
                    if r["mode"] == mode and r["workers"] == p
                ]
                tp = statistics.mean(times)
                speedup = t1 / tp
                efficiency = speedup / p
                e = (1 / speedup - 1 / p) / (1 - 1 / p)
                print(
                    f"{mode:9s} p={p}: Tp={tp:.3f}s "
                    f"S={speedup:.4f} E={efficiency:.4f} e={e:.6f}"
                )


if __name__ == "__main__":
    # Required for safe multiprocessing startup on Windows.
    main()
