"""Cooperative parallel driver of BS-EO and BS-EO+CEM.

Each worker process runs its own search with a private random stream and shares the
best solution (and, for CEM, elites and the model) through a Manager dictionary.
The returned solution is the best published by any worker, re-evaluated.
"""
import os, sys, time, random, pickle
from multiprocessing import Process, Manager

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

RESTART_P = {"incumbent": 0.20, "pool": 0.30}
BETA = 0.70
POOL_CAP = 24
ELITE_CAP = 60
RHO = 0.01
MODEL_UPDATE_EVERY = 25

DEFAULTS = {
    "tau": 1.15,
    "stall": 18,
    "lpt_noise": 0.25,
    "restart_incumbent": RESTART_P["incumbent"],
    "restart_pool": RESTART_P["pool"],
    "pool_cap": POOL_CAP,
    "beta": BETA,
    "elite_cap": ELITE_CAP,
    "rho": RHO,
    "model_update_every": MODEL_UPDATE_EVERY,
}


def _serialize(st):
    """Convert a solution into plain Python containers for the shared dictionary."""
    return {"tool": dict(st.tool), "work": dict(st.work),
            "jobs": {b: list(j) for b, j in st.jobs.items()},
            "mseq": [list(x) for x in st.mseq]}


def _restore(data, inst):
    """Rebuild a solution object from its serialized form."""
    from solver_v2 import S
    st = S(inst)
    st.tool = dict(data["tool"]); st.work = dict(data["work"])
    st.jobs = {b: list(j) for b, j in data["jobs"].items()}
    st.mseq = [list(x) for x in data["mseq"]]
    return st


def walker(method, inst_path, deadline_ts, seed, shared, lock, wid, cfg=None,
           status=None):
    """Worker entry point: run the search and report success or the exception through the status queue.
    """
    try:
        _walker_body(method, inst_path, deadline_ts, seed, shared, lock, wid, cfg)
        if status is not None:
            status.put((wid, True, ""))
    except BaseException:
        import traceback
        if status is not None:
            status.put((wid, False, traceback.format_exc()))
        raise


def _walker_body(method, inst_path, deadline_ts, seed, shared, lock, wid, cfg=None):
    """Search loop of one worker: descent, extremal kicks and restarts, publishing improvements to the
    shared state.
    """
    import solver_v3 as v3
    import bseo
    from solver_v2 import build, exact_packing, randomized_packing
    from rcpms_core import load_instance
    from bseo_cem import signature, extract_stats, Model, sample_structure

    cfg = dict(DEFAULTS) if not cfg else dict(DEFAULTS, **cfg)
    pool_cap = int(cfg["pool_cap"])
    elite_cap = int(cfg["elite_cap"])
    rho = float(cfg["rho"])
    beta = float(cfg["beta"])
    model_every = int(cfg["model_update_every"])
    p_incumbent = float(cfg["restart_incumbent"])
    p_pool = float(cfg["restart_pool"])
    lpt_noise = float(cfg["lpt_noise"])

    inst = load_instance(inst_path)
    rng = random.Random(seed)
    counter = [0]
    stall_limit = int(cfg["stall"])
    tau = float(cfg["tau"])

    model = Model(inst)
    model_version = -1
    local_elites = []

    def publish_if_best(st, mk):
        """Publish the solution to the shared state if it improves the shared best makespan."""
        if mk < shared["best_mk"]:
            with lock:
                if mk < shared["best_mk"]:
                    shared["best_mk"] = mk
                    shared["best"] = _serialize(st)
                    shared["best_walker"] = wid
        sig = signature(st)
        if sig not in shared["pool_sigs"]:
            with lock:
                sigs = shared["pool_sigs"]
                if sig not in sigs and mk <= shared["best_mk"] * (1 + 3 * rho):
                    pool = shared["pool"]
                    pool.append(_serialize(st))
                    sigs.append(sig)
                    while len(pool) > pool_cap:
                        pool.pop(0); sigs.pop(0)

    def flush_elites():
        """Send the locally collected elites to the shared elite archive."""
        nonlocal local_elites
        if not local_elites:
            return
        with lock:
            edata = shared["elites"]
            esigs = shared["elite_sigs"]
            cut = shared["best_mk"] * (1 + rho)
            for e in local_elites:
                if e[0] <= cut and e[1] not in esigs:
                    edata.append(e)
                    esigs.append(e[1])
            if len(edata) > elite_cap:
                order = sorted(range(len(edata)), key=lambda i: edata[i][0])[:elite_cap]
                keep = [edata[i] for i in order]
                ksig = [edata[i][1] for i in order]
                edata[:] = keep
                esigs[:] = ksig
            shared["elite_count"] = shared.get("elite_count", 0) + len(local_elites)
        local_elites = []

    def maybe_update_model():
        """Load the latest shared cross-entropy model if a newer version exists."""
        nonlocal model_version
        if shared["model_version"] > model_version and shared.get("model_blob"):
            model.A, model.q, model.s = pickle.loads(shared["model_blob"])
            model_version = shared["model_version"]
            return
        if (shared.get("elite_count", 0) - shared.get("model_at", 0)) >= model_every:
            with lock:
                if (shared.get("elite_count", 0) - shared.get("model_at", 0)) >= model_every:
                    elites = list(shared["elites"])
                    shared["model_at"] = shared.get("elite_count", 0)
                else:
                    elites = None
            if elites:
                model.update(elites)
                blob = pickle.dumps((model.A, model.q, model.s))
                with lock:
                    shared["model_blob"] = blob
                    shared["model_version"] += 1
                model_version = shared["model_version"]

    def restart_source():
        """Choose the restart point: shared best, elite pool, model sample or a new packing."""
        z = rng.random()
        if method == "cem":
            maybe_update_model()
            if shared.get("elite_count", 0) > 0 and z < beta:
                return sample_structure(inst, model, rng, max(shared["best_mk"] - 1, 1))
            z = rng.random()
        if z < p_incumbent and shared.get("best") is not None:
            return _restore(shared["best"], inst)
        if z < p_incumbent + p_pool and len(shared["pool"]) > 0:
            with lock:
                pool = list(shared["pool"])
            if pool:
                return _restore(rng.choice(pool), inst)
        return build(inst, randomized_packing(inst, rng, noise=lpt_noise))

    if wid == 0:
        cur = build(inst, exact_packing(inst, 1.5))
    else:
        cur = build(inst, randomized_packing(inst, rng, noise=0.10 + 0.02 * (wid % 5)))
    mk = cur.eval_mk()
    publish_if_best(cur, mk)
    stall = 0
    while time.time() < deadline_ts:
        cur, mk = v3.descend(cur, mk, time.perf_counter() + max(0.0, deadline_ts - time.time()), counter)
        if method == "cem":
            local_elites.append((mk, signature(cur)) + extract_stats(cur))
            if len(local_elites) >= 8:
                flush_elites()
        if mk < shared["best_mk"]:
            publish_if_best(cur, mk)
            stall = 0
        else:
            stall += 1
        if time.time() >= deadline_ts:
            break
        if stall >= stall_limit:
            flush_elites()
            cur = restart_source()
            mk = cur.eval_mk()
            stall = 0
        else:
            cur, mk = v3.eo_kick(cur, rng, tau, counter)
    flush_elites()
    with lock:
        shared["evals"] = shared.get("evals", 0) + counter[0]


def solve_parallel(inst_path, budget, run_seed, workers=None, method="bseo",
                   verbose=True, config=None):
    """Run the cooperative solver on one instance with the given budget, seed and worker count; return
    the best schedule and makespan.
    """
    from rcpms_core import load_instance, evaluate
    workers = workers or os.cpu_count()
    mgr = Manager()
    shared = mgr.dict()
    shared["best_mk"] = float("inf")
    shared["best"] = None
    shared["pool"] = mgr.list()
    shared["pool_sigs"] = mgr.list()
    shared["elites"] = mgr.list()
    shared["elite_sigs"] = mgr.list()
    shared["elite_count"] = 0
    shared["model_at"] = 0
    shared["model_version"] = 0
    shared["model_blob"] = None
    shared["evals"] = 0
    lock = mgr.Lock()
    status = mgr.Queue()
    deadline_ts = time.time() + budget
    procs = []
    for w in range(workers):
        p = Process(target=walker, args=(method, inst_path, deadline_ts,
                                         run_seed * 10 ** 4 + w, shared, lock, w,
                                         config, status))
        p.start()
        procs.append(p)
    for p in procs:
        p.join(budget + 120)
        if p.is_alive():
            p.terminate()
            p.join()
            raise RuntimeError(f"walker {p.name} exceeded the join timeout")

    replies = []
    while len(replies) < workers:
        try:
            replies.append(status.get(timeout=30))
        except Exception as exc:
            raise RuntimeError(
                f"only {len(replies)} of {workers} walkers reported: {exc}")
    failed = [(wid, tb) for wid, ok, tb in replies if not ok]
    if failed:
        raise RuntimeError(f"{len(failed)} of {workers} walkers failed; "
                           f"first traceback:\n{failed[0][1]}")
    bad = [p.exitcode for p in procs if p.exitcode not in (0, None)]
    if bad:
        raise RuntimeError(f"walker exit codes {bad}")

    inst = load_instance(inst_path)
    best = _restore(shared["best"], inst)
    perm, cs, ce = best.compose()
    assert sorted(perm) == list(range(inst["n"])), "cobertura violada"
    mk = evaluate(perm, cs, ce, inst)
    if verbose:
        print(f"  parallel {method} P={workers}: mk={mk} evals={shared['evals']} "
              f"(walker {shared.get('best_walker')})")
    return best, mk


if __name__ == "__main__":
    path = sys.argv[1]
    budget = float(sys.argv[2]) if len(sys.argv) > 2 else 30.0
    run_seed = int(sys.argv[3]) if len(sys.argv) > 3 else 1
    workers = int(sys.argv[4]) if len(sys.argv) > 4 else None
    method = sys.argv[5] if len(sys.argv) > 5 else "bseo"
    best, mk = solve_parallel(path, budget, run_seed, workers, method)
    print("MAKESPAN", mk)
