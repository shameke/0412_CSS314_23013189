import os, sys, time, json, math, hashlib, platform, random, statistics
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context, shared_memory, Barrier
from array import array

ROOT = Path(__file__).resolve().parent
LOGS = ROOT / "logs"
LOGS.mkdir(exist_ok=True)

def machine_identity():
    node = platform.node()
    try:
        login = os.getlogin()
    except OSError:
        login = os.environ.get("USERNAME") or os.environ.get("USER") or "unknown"
    return node, login

def stable_seed(worker_id, task):
    node, login = machine_identity()
    raw = f"{node}:{login}:{worker_id}:{task}".encode()
    return int(hashlib.sha256(raw).hexdigest()[:16], 16)

def sha256_obj(obj):
    return hashlib.sha256(repr(obj).encode("utf-8")).hexdigest()

def resource_snapshot():
    """Best-effort stdlib-only resource telemetry, including a Windows fallback."""
    result = {"cpu_user_s": None, "cpu_system_s": None,
              "ru_maxrss": None, "ru_nvcsw": None, "ru_nivcsw": None}
    try:
        import resource
        r = resource.getrusage(resource.RUSAGE_SELF)
        result.update(cpu_user_s=r.ru_utime, cpu_system_s=r.ru_stime,
                      ru_maxrss=r.ru_maxrss, ru_nvcsw=r.ru_nvcsw,
                      ru_nivcsw=r.ru_nivcsw)
    except (ImportError, AttributeError, OSError):
        # Windows: process_time is available in the standard library.
        result["cpu_user_s"] = time.process_time()
        result["resource_backend"] = "stdlib_windows_fallback"
        try:
            import ctypes
            from ctypes import wintypes
            class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
                _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                            ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                            ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]
            counters = PROCESS_MEMORY_COUNTERS()
            counters.cb = ctypes.sizeof(counters)
            handle = ctypes.windll.kernel32.GetCurrentProcess()
            ok = ctypes.windll.psapi.GetProcessMemoryInfo(handle, ctypes.byref(counters), counters.cb)
            if ok:
                result["ru_maxrss"] = int(counters.PeakWorkingSetSize)
        except Exception:
            pass
    return result

def append_jsonl(path, record):
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, sort_keys=True) + "\n")

def run_pool(worker, jobs, workers):
    ctx = get_context("spawn")
    with ProcessPoolExecutor(max_workers=workers, mp_context=ctx) as ex:
        return list(ex.map(worker, jobs))

def timing_record(task, p, work_units, setup_s, parallel_s, reduce_s,
                  digest, worker_pids, extra=None):
    total = setup_s + parallel_s + reduce_s
    alpha = (setup_s + reduce_s) / total if total else 0.0
    base = {"task": task, "timestamp": time.time(), "parent_pid": os.getpid(),
            "worker_pids": worker_pids, "p": p, "work_units": work_units,
            "Tsetup": setup_s, "Tparallel": parallel_s, "Treduce": reduce_s,
            "Tp": total, "alpha_p": alpha, "Eweak": None, "Sscaled": None,
            "sha256": digest, **resource_snapshot()}
    if extra:
        base.update(extra)
    return base

def finalize_efficiencies(records):
    # Eweak(p) = T1(W1) / Tp(p*W1); scaled speedup uses measured alpha.
    baseline = next((r["Tp"] for r in records if r["p"] == 1), None)
    for r in records:
        if baseline:
            r["Eweak"] = baseline / r["Tp"]
        r["Sscaled"] = r["p"] - r["alpha_p"] * (r["p"] - 1)
    return records

def print_platform():
    print("Platform:", platform.platform())
    print("Python:", sys.version.split()[0])
    print("CPU count:", os.cpu_count())
