import os, time, hashlib
from common import *

def candidate_worker(job):
    worker_id, count = job
    seed = stable_seed(worker_id, "task3")
    rng = random.Random(seed)
    out = []
    for i in range(count):
        # Deterministic candidate tuple with locally filtered values.
        a = rng.getrandbits(64)
        b = rng.getrandbits(64)
        digest = hashlib.sha256(f"{a}:{b}".encode()).hexdigest()
        if digest.startswith(("0", "1", "2", "3")):
            out.append((digest, a, b))
    return os.getpid(), out

def calibrate(target=150):
    k = 100_000
    while True:
        t0 = time.perf_counter()
        candidate_worker((0, k))
        elapsed = time.perf_counter() - t0
        if 140 <= elapsed <= 165:
            return k, elapsed
        k = max(10_000, int(k * min(max(target/max(elapsed,.01), .5), 4)))

def main():
    print_platform()
    k1, cal_s = calibrate()
    print(f"Calibrated K1={k1:,}; {cal_s:.2f}s")
    for p in (1, 2, 4, 8):
        for trial in (1, 2):
            setup0 = time.perf_counter()
            jobs = [(i, k1) for i in range(p)]
            setup_s = time.perf_counter() - setup0
            t0 = time.perf_counter()
            results = run_pool(candidate_worker, jobs, p)
            parallel_s = time.perf_counter() - t0
            tr0 = time.perf_counter()
            merged = [item for _, group in results for item in group]
            # Centralized deduplication, cross-correlation and deterministic sort.
            unique = {item[0]: item for item in merged}
            keys = sorted(unique)
            cross = sum((unique[x][1] ^ unique[x][2]) & 0xFFFF for x in keys)
            digest = sha256_obj((keys, cross))
            reduce_s = time.perf_counter() - tr0
            rec = timing_record("task3", p, p*k1, setup_s, parallel_s, reduce_s,
                                digest, [x[0] for x in results],
                                {"trial": trial, "K1": k1, "candidates": len(merged),
                                 "unique_candidates": len(unique), "cross_value": cross,
                                 "calibration_seconds": cal_s})
            append_jsonl(LOGS / "task3.jsonl", rec)
            print(f"p={p} trial={trial}: Tp={rec['Tp']:.2f}s serial={reduce_s:.2f}s")
    print("Task 3 complete. Commit logs/task3.jsonl now.")

if __name__ == "__main__":
    main()
