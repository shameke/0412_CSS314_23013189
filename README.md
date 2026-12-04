# Gustafson Scaling Practice Lab

Python 3.13, standard-library-only benchmark project.

## Important
Run the experiments on your own computer. The logs and timings are generated from real runs; do not edit or fabricate them. The assignment requires at least 5,700 seconds (95 minutes) of cumulative recorded execution and at least six chronological Git commits.

The assignment requests `resource.getrusage()`. That module is Unix-only. `common.py` uses it where available and provides a standard-library Windows fallback using `time.process_time()` and the Windows process-memory API through `ctypes`. Windows cannot provide all Unix `ru_*` counters through `resource`.

## Setup
```powershell
cd gustafson-scaling-lab
py -3.13 task1_mc.py
```

After each task completes, inspect the JSONL file and immediately commit:
```powershell
git add logs/task1.jsonl
git commit -m "Complete Task 1 benchmark"
```

Then run, in order:
```powershell
py -3.13 task2_membw.py
git add logs/task2.jsonl
git commit -m "Complete Task 2 benchmark"

py -3.13 task3_serial_dom.py
git add logs/task3.jsonl
git commit -m "Complete Task 3 benchmark"

py -3.13 task4_nbody_weak.py
git add logs/task4.jsonl
git commit -m "Complete Task 4 benchmark"

py -3.13 verify_gustafson.py | Tee-Object -FilePath RESULTS.txt
git add RESULTS.txt
git commit -m "Add verification results"
```

Initialize Git once:
```powershell
git init
git branch -M main
git add .
git commit -m "Initialize Gustafson scaling lab"
```

Push to a remote repository you create on GitHub.

## Calibration
Each task calibrates its base workload locally. Task 1 targets 180–210 seconds. Tasks 2 and 3 target about 150 seconds. Task 4 targets about 160 seconds. Calibration is a separate run and is recorded in each task's subsequent records.

## Notes
- Process startup and OS scheduling affect measured times.
- Task 4 uses a deterministic force calculation and compares serialized IPC against shared-memory state exchange.
- Run the scripts sequentially, not simultaneously.
- Keep the machine plugged in and avoid other heavy workloads during benchmarks.
