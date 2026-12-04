import math, time, os, hashlib
from common import *

def mc_worker(job):
    worker_id, samples = job
    seed = stable_seed(worker_id, "task1")
    rng = random.Random(seed)
    inside = 0
    # A reproducible Monte Carlo estimate of the unit-circle area.
    for _ in range(samples):
        x = rng.random() * 2.0 - 1.0
        y = rng.random() * 2.0 - 1.0
        if x*x + y*y <= 1.0:
            inside += 1
    return worker_id, os.getpid(), samples, inside

def calibrate(target_s=190):
    n = 100_000
    while True:
        t0 = time.perf_counter()
        mc_worker((0, n))
        elapsed = time.perf_counter() - t0
        if 180 <= elapsed <= 210:
            return n, elapsed
        scale = target_s / max(elapsed, 0.01)
        n = max(10_000, int(n * min(max(scale, 0.5), 4.0)))

def main():
    print_platform()
    n1, calibration_s = calibrate()
    print(f"Calibrated N1={n1:,}; calibration={calibration_s:.2f}s")
    records = []
    for p in (1, 2, 4, 8):
        for trial in range(1, 4):
            setup0 = time.perf_counter()
            jobs = [(i, n1) for i in range(p)]
            setup_s = time.perf_counter() - setup0
            t0 = time.perf_counter()
            results = run_pool(mc_worker, jobs, p)
            parallel_s = time.perf_counter() - t0
            tr0 = time.perf_counter()
            total_samples = sum(x[2] for x in results)
            inside = sum(x[3] for x in results)
            estimate = 4.0 * inside / total_samples
            digest = sha256_obj((total_samples, inside, round(estimate, 12)))
            reduce_s = time.perf_counter() - tr0
            rec = timing_record("task1", p, p*n1, setup_s, parallel_s, reduce_s,
                                digest, [x[1] for x in results],
                                {"trial": trial, "N1": n1, "pi_estimate": estimate,
                                 "calibration_seconds": calibration_s})
            records.append(rec)
            append_jsonl(LOGS / "task1.jsonl", rec)
            print(f"p={p} trial={trial}: Tp={rec['Tp']:.2f}s pi={estimate:.8f}")
    print("Task 1 complete. Commit logs/task1.jsonl now.")

if __name__ == "__main__":
    main()
