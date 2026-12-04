import json, sys
from pathlib import Path
from common import *

def read_jsonl(path):
    if not path.exists(): raise SystemExit(f"Missing log: {path}")
    rows=[]
    for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(),1):
        if not line.strip(): continue
        try: rows.append(json.loads(line))
        except json.JSONDecodeError as e: raise SystemExit(f"Invalid JSON {path}:{line_no}: {e}")
    if not rows: raise SystemExit(f"Empty log: {path}")
    return rows

def main():
    all_rows=[]
    for task in range(1,5):
        path=Path("logs")/f"task{task}.jsonl"
        rows=read_jsonl(path)
        for r in rows:
            required=("p","Tp","alpha_p","Sscaled","sha256","parent_pid","worker_pids")
            missing=[k for k in required if k not in r]
            if missing: raise SystemExit(f"{path}: missing fields {missing}")
        all_rows.extend(rows)

    t4={}
    for r in read_jsonl(Path("logs/task4.jsonl")):
        t4.setdefault((r["p"],r["trial"]),{})[r["mode"]]=r["sha256"]
    for key,modes in t4.items():
        if set(modes) != {"ipc","shared"}:
            raise SystemExit(f"Task 4 missing IPC/SharedMemory pair for {key}")
        if modes["ipc"] != modes["shared"]:
            raise SystemExit(f"Task 4 hash mismatch for {key}: {modes}")

    cumulative=sum(float(r["Tp"]) for r in all_rows)
    print("="*94)
    print(f"{'TASK':<8}{'P':>4}{'W/W1':>10}{'Tp(s)':>12}{'alpha':>12}{'Eweak':>12}{'Sscaled':>12}")
    print("-"*94)
    for task in range(1,5):
        rows=[r for r in all_rows if r["task"]==f"task{task}"]
        for r in rows:
            w_ratio = r["work_units"] / max(1, (r.get("N1") or r.get("M1") or r.get("K1") or r.get("particles") or r["work_units"]))
            print(f"{r['task']:<8}{r['p']:>4}{w_ratio:>10.2f}{r['Tp']:>12.3f}{r['alpha_p']:>12.4f}{(r.get('Eweak') or 0):>12.4f}{r['Sscaled']:>12.4f}")
    print("-"*94)
    print(f"Cumulative recorded execution: {cumulative:.1f} seconds ({cumulative/60:.1f} minutes)")
    print(f"Task 4 IPC/SharedMemory hashes: MATCH")
    if cumulative < 5700:
        raise SystemExit("FAIL: recorded runtime is below 5700 seconds (95 minutes).")
    print("PASS: all logs validated and runtime threshold met.")

if __name__ == "__main__":
    main()
