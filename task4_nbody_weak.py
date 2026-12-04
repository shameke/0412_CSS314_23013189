import os, time, math, hashlib, struct
from multiprocessing import get_context, shared_memory
from common import *

STEPS = 25
DT = 0.001

def init_particles(n, seed):
    rng = random.Random(seed)
    return [[rng.uniform(-1,1), rng.uniform(-1,1), rng.uniform(-1,1),
             rng.uniform(-0.01,0.01), rng.uniform(-0.01,0.01), rng.uniform(-0.01,0.01)]
            for _ in range(n)]

def simulate_serialized(job):
    particles, start, stop = job
    # Each worker evaluates forces for a disjoint range against full state.
    out = []
    for i in range(start, stop):
        x,y,z,vx,vy,vz = particles[i]
        ax=ay=az=0.0
        for j, q in enumerate(particles):
            if i == j: continue
            dx=q[0]-x; dy=q[1]-y; dz=q[2]-z
            r2=dx*dx+dy*dy+dz*dz+1e-9
            inv=1.0/(r2*math.sqrt(r2))
            ax += dx*inv; ay += dy*inv; az += dz*inv
        out.append((i, [x+vx*DT, y+vy*DT, z+vz*DT,
                        vx+ax*DT, vy+ay*DT, vz+az*DT]))
    return os.getpid(), out

def shared_worker(args):
    name, n, start, stop, barrier_name = args
    shm = shared_memory.SharedMemory(name=name)
    arr = memoryview(shm.buf).cast("d")
    barrier = None
    out = []
    # Workers read shared coordinates and compute the same deterministic update.
    for i in range(start, stop):
        base = i*6
        x,y,z,vx,vy,vz = arr[base:base+6]
        ax=ay=az=0.0
        for j in range(n):
            if i == j: continue
            b=j*6
            dx=arr[b]-x; dy=arr[b+1]-y; dz=arr[b+2]-z
            r2=dx*dx+dy*dy+dz*dz+1e-9
            inv=1.0/(r2*math.sqrt(r2))
            ax += dx*inv; ay += dy*inv; az += dz*inv
        out.append((i, [x+vx*DT, y+vy*DT, z+vz*DT,
                        vx+ax*DT, vy+ay*DT, vz+az*DT]))
    del arr
    shm.close()
    return os.getpid(), out

def run_variant(n, p, mode):
    particles = init_particles(n, stable_seed(0, "task4"))
    ctx = get_context("spawn")
    if mode == "ipc":
        for _ in range(STEPS):
            chunks = [(particles, i*n//p, (i+1)*n//p) for i in range(p)]
            with ctx.Pool(p) as pool:
                results = pool.map(simulate_serialized, chunks)
            updated = [None]*n
            for _, part in results:
                for idx, state in part: updated[idx] = state
            particles = updated
        pids = [pid for pid, _ in results]
    else:
        # Shared state is broadcast zero-copy. Each timestep writes a fresh shared buffer.
        pids = []
        for _ in range(STEPS):
            flat = array("d", (v for particle in particles for v in particle))
            shm = shared_memory.SharedMemory(create=True, size=len(flat)*flat.itemsize)
            try:
                shm.buf[:len(flat)*flat.itemsize] = flat.tobytes()
                args = [(shm.name, n, i*n//p, (i+1)*n//p, "") for i in range(p)]
                with ctx.Pool(p) as pool:
                    results = pool.map(shared_worker, args)
                updated = [None]*n
                for pid, part in results:
                    pids.append(pid)
                    for idx, state in part: updated[idx] = state
                particles = updated
            finally:
                shm.close(); shm.unlink()
    return particles, sorted(set(pids))

def calibrate():
    n=24
    while True:
        t0=time.perf_counter()
        run_variant(n, 1, "ipc")
        elapsed=time.perf_counter()-t0
        if 145 <= elapsed <= 175: return n, elapsed
        n=max(8, int(n*min(max(160/max(elapsed,.01), .6), 1.8)))

def main():
    print_platform()
    n1, cal_s = calibrate()
    print(f"Calibrated N1={n1}; {cal_s:.2f}s")
    for p in (1,2,4,8):
        n = max(2, int(round(math.sqrt(p)*n1)))
        for trial in (1,2):
            for mode in ("ipc","shared"):
                setup0=time.perf_counter()
                setup_s=time.perf_counter()-setup0
                t0=time.perf_counter()
                state, pids=run_variant(n,p,mode)
                parallel_s=time.perf_counter()-t0
                tr0=time.perf_counter()
                digest=sha256_obj([[round(v,12) for v in particle] for particle in state])
                reduce_s=time.perf_counter()-tr0
                rec=timing_record("task4",p,n,setup_s,parallel_s,reduce_s,digest,pids,
                                  {"trial":trial,"mode":mode,"N1":n1,"particles":n,
                                   "steps":STEPS,"calibration_seconds":cal_s})
                append_jsonl(LOGS/"task4.jsonl",rec)
                print(f"p={p} mode={mode} trial={trial}: Tp={rec['Tp']:.2f}s hash={digest[:12]}")
    print("Task 4 complete. Commit logs/task4.jsonl now.")

if __name__ == "__main__":
    main()
