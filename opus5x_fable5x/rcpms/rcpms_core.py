"""RCPMS instance reader and makespan evaluator.

The evaluator is a literal port of the PT authors' C++ evaluation of a solution
(permutation of jobs plus start/end cut points per machine): jobs run in order on
their machine, a mold is held by one machine at a time and a mold change costs a
setup. The campaigns use it to score every candidate.
"""
import sys

INF = float("inf")


def load_instance(path):
    """Read an RCPMS instance file and return a dict with n, m, t, the setup time and the mold and
    processing time of every job.
    """
    with open(path) as fh:
        toks = fh.read().split("\n")
    n, m, t = map(int, toks[0].split())
    change = int(toks[1])
    job_tools = list(map(int, toks[2].split()))
    job_tax = list(map(int, toks[3].split()))
    assert len(job_tools) == n and len(job_tax) == n
    return {"n": n, "m": m, "t": t, "change": change,
            "tools": job_tools, "tax": job_tax, "path": path}


def evaluate(perm, cut_start, cut_end, inst):
    """Return the makespan of a permutation cut into machine segments [cut_start[i], cut_end[i])."""
    m = inst["m"]
    t = inst["t"]
    change = inst["change"]
    JT = inst["tools"]
    TX = inst["tax"]
    sol = perm

    m_spam = [0] * m
    magazine = [0] * m
    p = [0] * m
    f_start = [0] * t
    f_end = [0] * t
    f_mach = [-1] * t

    for i in range(m):
        magazine[i] = JT[sol[cut_start[i]]]

    mx = 0
    queue = list(range(m))
    qi = 0
    while qi < len(queue):
        mm = queue[qi]
        qi += 1
        pos = cut_start[mm] + p[mm]
        if pos < cut_end[mm]:
            job = sol[pos]
            f = JT[job]
            cl = m_spam[mm]
            if f_start[f] <= cl < f_end[f]:
                cl = f_end[f]
            else:
                f_start[f] = cl
            if magazine[mm] != f or (f_mach[f] != mm and f_mach[f] != -1):
                cl += change
            cl += TX[job]
            m_spam[mm] = cl
            magazine[mm] = f
            f_end[f] = cl
            f_mach[f] = mm
        p[mm] += 1

        if qi == len(queue):
            mn = INF
            nxt = -1
            for i in range(m):
                si = m_spam[i]
                if mn >= si and (cut_start[i] + p[i]) < cut_end[i]:
                    nxt = i
                    mn = si
                if mx < si:
                    mx = si
            if nxt != -1:
                queue.append(nxt)
    return mx


def evaluate_detail(perm, cut_start, cut_end, inst):
    """Like evaluate, but also return the finishing time and idle time of every machine."""
    m = inst["m"]
    t = inst["t"]
    change = inst["change"]
    JT = inst["tools"]
    TX = inst["tax"]
    sol = perm

    m_spam = [0] * m
    magazine = [0] * m
    p = [0] * m
    busy = [0] * m
    f_start = [0] * t
    f_end = [0] * t
    f_mach = [-1] * t

    for i in range(m):
        magazine[i] = JT[sol[cut_start[i]]]

    mx = 0
    queue = list(range(m))
    qi = 0
    while qi < len(queue):
        mm = queue[qi]
        qi += 1
        pos = cut_start[mm] + p[mm]
        if pos < cut_end[mm]:
            job = sol[pos]
            f = JT[job]
            cl = m_spam[mm]
            if f_start[f] <= cl < f_end[f]:
                cl = f_end[f]
            else:
                f_start[f] = cl
            add = TX[job]
            if magazine[mm] != f or (f_mach[f] != mm and f_mach[f] != -1):
                add += change
            cl += add
            busy[mm] += add
            m_spam[mm] = cl
            magazine[mm] = f
            f_end[f] = cl
            f_mach[f] = mm
        p[mm] += 1
        if qi == len(queue):
            mn = INF
            nxt = -1
            for i in range(m):
                si = m_spam[i]
                if mn >= si and (cut_start[i] + p[i]) < cut_end[i]:
                    nxt = i
                    mn = si
                if mx < si:
                    mx = si
            if nxt != -1:
                queue.append(nxt)
    idle = [m_spam[i] - busy[i] for i in range(m)]
    return mx, m_spam, idle


def flatten(machines_jobs, n):
    """Concatenate per-machine job lists into one permutation and its start/end cut vectors."""
    perm = []
    cs, ce = [], []
    for jobs in machines_jobs:
        cs.append(len(perm))
        perm.extend(jobs)
        ce.append(len(perm))
    assert len(perm) == n and len(set(perm)) == n, "solution must cover all jobs"
    for a, b in zip(cs, ce):
        assert b > a, "empty machine segment not allowed"
    return perm, cs, ce


def write_result(path, perm, cs, ce, mk, elapsed=0, run=0):
    """Write a solution in the text format of the PT result files (permutation, cut start and end
    sets).
    """
    with open(path, "w") as fh:
        fh.write(f"simulation_run : {run} : elapsed_time : {elapsed} : makespan : {mk} : bestS : "
                 f"[{', '.join(map(str, perm))}]\n")
        fh.write(f"cut start set: [{', '.join(map(str, cs))}]\n")
        fh.write(f"cut end set: [{', '.join(map(str, ce))}]\n")
        fh.write("block pos set: [0=0]\n")


if __name__ == "__main__":
    inst = load_instance(sys.argv[1])
    print(inst["n"], inst["m"], inst["t"], inst["change"])
