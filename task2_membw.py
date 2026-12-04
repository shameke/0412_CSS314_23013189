import time, os, random
from array import array
from common import *

def memory_worker(job):
    worker_id, elements, passes = job
    rng = random.Random(stable_seed(worker_id, "task2"))
    buf = array("Q", (rng.getrandbits(32) for _ in range(elements)))
    n = len(buf)
    checksum = 0
    # Pseudo-random read-modify-write sweeps, bounded to the allocated buffer.
    for sweep in range(passes):
        start = (sweep * 104729 + worker_id * 8191) % n
        stride = max(1, n // 4093)
        for k in range(4093):
            idx = (start + k * stride) % n
            buf[idx] = (buf[idx] * 2862933555777941757 + 3037000493) & 0xFFFFFFFFFFFFFFFF
            checksum ^= buf[idx]
    return os.getpid(), checksum, len(buf)

def calibrate():
    # Select a practical per-worker buffer and increase passes until about 150s.
    elements = 1_000_000
    passes = 40
    while True:
        t0 = time.perf_counter()
        memory_worker((0, elements, passes))
        elapsed = time.perf_counter() - t0
        if 140 <= elapsed <= 165:
            return elements, passes, elapsed
        if elapsed < 140:
            if elements < 8_000_000:
                elements = min(elements * 2, 8_000_000)
            else:
                passes = max(passes + 10, int(passes * 150 / max(elapsed, .1)))
        else:
            passes = max(1, int(passes * 150 / elapsed))

def main():
    print_platform()
    m1, passes, cal_s = calibrate()
    print(f"Calibrated M1={m1:,} elements; passes={passes}; {cal_s:.2f}s")
    for p in (1, 2, 4, 8):
        for trial in (1, 2):
            setup0 = time.perf_counter()
            jobs = [(i, m1, passes) for i in range(p)]
            setup_s = time.perf_counter() - setup0
            t0 = time.perf_counter()
            results = run_pool(memory_worker, jobs, p)
            parallel_s = time.perf_counter() - t0
            tr0 = time.perf_counter()
            digest = sha256_obj(sorted((x[1], x[2]) for x in results))
            reduce_s = time.perf_counter() - tr0
            rec = timing_record("task2", p, p*m1, setup_s, parallel_s, reduce_s,
                                digest, [x[0] for x in results],
                                {"trial": trial, "M1": m1, "passes": passes,
                                 "calibration_seconds": cal_s})
            append_jsonl(LOGS / "task2.jsonl", rec)
            print(f"p={p} trial={trial}: Tp={rec['Tp']:.2f}s")
    print("Task 2 complete. Commit logs/task2.jsonl now.")

if __name__ == "__main__":
    main()
