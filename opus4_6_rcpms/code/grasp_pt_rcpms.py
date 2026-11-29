#!/usr/bin/env python3
"""GRASP-PT/AC (Opus 4.6): parallel tempering with adaptive temperatures for RCPMS.

Replicas start from randomized mold-oriented constructions and run Metropolis chains
with block transpositions, job moves between blocks and block regrouping (move choice
adapted to temperature); replicas exchange states between neighboring temperatures,
temperatures are adjusted by acceptance rates, and block-level variable neighborhood
descent intensifies the best state. Configured with irace on the development subset.
"""

import os
import sys
import math
import random
import time
import argparse
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, as_completed

_MAX_CHAIN_THREADS = max(1, int(os.environ.get("RCPMS_CHAIN_THREADS", "8")))



def load_instance(path: str) -> dict:
    """Read an RCPMS instance file."""
    with open(path) as fh:
        raw = fh.read().split()
    idx = 0
    n, m, l = int(raw[idx]), int(raw[idx+1]), int(raw[idx+2]);  idx += 3
    p = int(raw[idx]);                                           idx += 1
    tools = [int(raw[idx + j]) for j in range(n)];              idx += n
    times = [int(raw[idx + j]) for j in range(n)]

    tool_groups: list[list[int]] = [[] for _ in range(l)]
    for j in range(n):
        tool_groups[tools[j]].append(j)

    return dict(n=n, m=m, l=l, p=p, tools=tools, times=times,
                tool_groups=tool_groups)



def evaluate(assignment: list[list[int]], inst: dict) -> int:
    """Makespan of an assignment of job sequences to machines with mold exclusivity and setups."""
    m_cnt  = inst['m']
    l      = inst['l']
    tools  = inst['tools']
    times  = inst['times']
    p      = inst['p']

    flat:      list[int] = []
    cut_start: list[int] = []
    cut_end:   list[int] = []
    pos = 0
    for i in range(m_cnt):
        cut_start.append(pos)
        flat.extend(assignment[i])
        pos += len(assignment[i])
        cut_end.append(pos)

    mSpam      = [0] * m_cnt
    magazine   = [0] * m_cnt
    ptr        = [0] * m_cnt
    fSpamStart = [0] * l
    fSpamEnd   = [0] * l
    fMachine   = [-1] * l

    exec_q: list[int] = list(range(m_cnt))
    for i in range(m_cnt):
        if cut_start[i] < cut_end[i]:
            magazine[i] = tools[flat[cut_start[i]]]

    best_ms = 0

    while exec_q:
        m = exec_q.pop(0)

        if (cut_start[m] + ptr[m]) < cut_end[m]:
            job = flat[cut_start[m] + ptr[m]]
            f   = tools[job]
            t   = times[job]

            if (fSpamStart[f] <= mSpam[m]) and (fSpamEnd[f] > mSpam[m]):
                mSpam[m] = fSpamEnd[f]
            else:
                fSpamStart[f] = mSpam[m]

            if (magazine[m] != f) or \
               ((fMachine[f] != m) and (fMachine[f] != -1)):
                mSpam[m] += p

            mSpam[m]    += t
            magazine[m]  = f
            fSpamEnd[f]  = mSpam[m]
            fMachine[f]  = m

        ptr[m] += 1

        if not exec_q:
            min_val = 10**18
            next_m  = -1
            for i in range(m_cnt):
                if mSpam[i] > best_ms:
                    best_ms = mSpam[i]
                if (min_val >= mSpam[i]) and \
                   ((cut_start[i] + ptr[i]) < cut_end[i]):
                    next_m  = i
                    min_val = mSpam[i]
            if next_m != -1:
                exec_q.append(next_m)

    return best_ms



def _get_blocks(seq: list[int], tools: list[int]) \
        -> list[tuple[int, int, int]]:
    """Return the (mold, start, end) blocks of a machine sequence."""
    if not seq:
        return []
    blocks, cur_f, start = [], tools[seq[0]], 0
    for k in range(1, len(seq)):
        f = tools[seq[k]]
        if f != cur_f:
            blocks.append((cur_f, start, k))
            cur_f, start = f, k
    blocks.append((cur_f, start, len(seq)))
    return blocks



def build_tool_oriented_solution(
        inst: dict, rng: random.Random
) -> list[list[int]]:
    """Randomized construction that keeps the jobs of a mold together."""
    n, m, l = inst['n'], inst['m'], inst['l']
    times   = inst['times']
    tg      = inst['tool_groups']

    perm_tools = list(range(l))
    rng.shuffle(perm_tools)

    sequence:         list[int] = []
    block_boundaries: list[int] = []

    for f in perm_tools:
        grp = sorted(tg[f], key=lambda j: -times[j])
        sequence.extend(grp)
        block_boundaries.append(len(sequence))

    candidates: set[int] = set()
    for b in block_boundaries[:-1]:
        candidates.add(b)
    base = n // m
    for k in range(1, m):
        c = base * k
        if 0 < c < n:
            candidates.add(c)

    best_ms   = 10**18
    best_asgn: list[list[int]] = []

    for cut in sorted(candidates):
        if cut <= 0 or cut >= n:
            continue
        rem = n - cut
        per = max(1, rem // (m - 1))
        asgn: list[list[int]] = [sequence[:cut]]
        pos2 = cut
        for i in range(1, m):
            end = pos2 + per if i < m - 1 else n
            asgn.append(sequence[pos2:end])
            pos2 = end
        if any(len(a) == 0 for a in asgn):
            continue
        ms = evaluate(asgn, inst)
        if ms < best_ms:
            best_ms   = ms
            best_asgn = [list(a) for a in asgn]

    if not best_asgn:
        chunk     = max(1, n // m)
        best_asgn = [sequence[i*chunk:(i+1)*chunk] for i in range(m - 1)]
        best_asgn.append(sequence[(m - 1)*chunk:])

    return best_asgn



def move_block_transposition(
        asgn: list[list[int]], inst: dict, rng: random.Random
) -> list[list[int]]:
    """Move a block to another position or machine."""
    m     = inst['m']
    tools = inst['tools']

    src  = rng.randint(0, m - 1)
    blks = _get_blocks(asgn[src], tools)
    if not blks:
        return asgn

    f_blk, b_s, b_e = blks[rng.randint(0, len(blks) - 1)]
    batch = asgn[src][b_s:b_e]

    dsts = [i for i in range(m) if i != src]
    if not dsts:
        return asgn
    dst = rng.choice(dsts)

    new       = [list(a) for a in asgn]
    new[src]  = new[src][:b_s] + new[src][b_e:]
    if not new[src]:
        return asgn

    ins = len(new[dst])
    for k, j in enumerate(new[dst]):
        if tools[j] == f_blk:
            ins = k
            break
    new[dst] = new[dst][:ins] + batch + new[dst][ins:]
    return new


def move_task_between_blocks(
        asgn: list[list[int]], inst: dict, rng: random.Random
) -> list[list[int]]:
    """Move a job between two blocks of the same mold."""
    m     = inst['m']
    tools = inst['tools']
    times = inst['times']

    loads = [sum(times[j] for j in asgn[i]) for i in range(m)]
    src   = loads.index(max(loads))
    dst   = loads.index(min(loads))
    if src == dst or not asgn[src]:
        return asgn

    j_idx = rng.randint(0, len(asgn[src]) - 1)
    j     = asgn[src][j_idx]
    f     = tools[j]

    new      = [list(a) for a in asgn]
    new[src].pop(j_idx)
    if not new[src]:
        return asgn

    ins = len(new[dst])
    for k, jj in enumerate(new[dst]):
        if tools[jj] == f:
            ins = k
            break
    new[dst] = new[dst][:ins] + [j] + new[dst][ins:]
    return new


def move_block_regrouping(
        asgn: list[list[int]], inst: dict, rng: random.Random
) -> list[list[int]]:
    """Merge two blocks of the same mold."""
    m     = inst['m']
    tools = inst['tools']
    times = inst['times']

    loads = [sum(times[j] for j in asgn[i]) for i in range(m)]
    crit  = loads.index(max(loads))
    seq   = asgn[crit]
    if len(seq) < 3:
        return asgn

    blks  = _get_blocks(seq, tools)
    seen:  dict[int, int] = {}
    discs: list[tuple[int,int,int]] = []
    for b_idx, (f, bs, be) in enumerate(blks):
        if f in seen:
            discs.append((f, seen[f], b_idx))
        else:
            seen[f] = b_idx

    if not discs:
        return asgn

    f, prev_i, cur_i = rng.choice(discs)
    _, ps, pe = blks[prev_i]
    _, cs, ce = blks[cur_i]

    blk     = seq[ps:pe]
    new_seq = seq[:ps] + seq[pe:]
    new_cs  = cs - (pe - ps)
    new_seq = new_seq[:new_cs] + blk + new_seq[new_cs:]

    new = [list(a) for a in asgn]
    new[crit] = new_seq
    return new


def select_move(
        asgn: list[list[int]], inst: dict,
        temperature: float, t_min: float, t_max: float,
        rng: random.Random
) -> list[list[int]]:
    """Choose a move type with probabilities that depend on the normalized temperature."""
    t_n   = (temperature - t_min) / max(t_max - t_min, 1e-9)
    p_tb  = t_n
    p_ttb = 1.0 - abs(2.0 * t_n - 1.0)
    p_rb  = 1.0 - t_n
    total = p_tb + p_ttb + p_rb + 1e-9

    r = rng.random() * total
    if r < p_tb:
        return move_block_transposition(asgn, inst, rng)
    elif r < p_tb + p_ttb:
        return move_task_between_blocks(asgn, inst, rng)
    else:
        return move_block_regrouping(asgn, inst, rng)



def vnd_job_insertion(
        asgn: list[list[int]], inst: dict
) -> tuple[list[list[int]], bool]:
    """Descent that reinserts jobs of the critical machine elsewhere."""
    m     = inst['m']
    tools = inst['tools']
    times = inst['times']

    ms_cur = evaluate(asgn, inst)
    loads  = [sum(times[j] for j in asgn[i]) for i in range(m)]
    crit   = loads.index(max(loads))
    light  = loads.index(min(loads))
    if crit == light or not asgn[crit]:
        return asgn, False

    blks = _get_blocks(asgn[crit], tools)
    if not blks:
        return asgn, False

    def lote_load(b):
        """Processing time of a block of the critical machine."""
        _, bs, be = b
        return sum(times[asgn[crit][k]] for k in range(bs, be))

    f_blk, b_s, b_e = min(blks, key=lote_load)
    batch = asgn[crit][b_s:b_e]

    new       = [list(a) for a in asgn]
    new[crit] = new[crit][:b_s] + new[crit][b_e:]
    if not new[crit]:
        return asgn, False

    ins = len(new[light])
    for k, jj in enumerate(new[light]):
        if tools[jj] == f_blk:
            ins = k
            break
    new[light] = new[light][:ins] + batch + new[light][ins:]

    ms_new = evaluate(new, inst)
    if ms_new < ms_cur:
        return new, True
    return asgn, False


def vnd_block_grouping(
        asgn: list[list[int]], inst: dict
) -> tuple[list[list[int]], bool]:
    """Descent that regroups blocks of the same mold."""
    m     = inst['m']
    tools = inst['tools']
    times = inst['times']

    ms_cur = evaluate(asgn, inst)
    loads  = [sum(times[j] for j in asgn[i]) for i in range(m)]
    crit   = loads.index(max(loads))
    seq    = asgn[crit]

    blks  = _get_blocks(seq, tools)
    seen:  dict[int, int] = {}
    discs: list[tuple[int,int,int]] = []
    for b_idx, (f, bs, be) in enumerate(blks):
        if f in seen:
            discs.append((f, seen[f], b_idx))
        else:
            seen[f] = b_idx

    best_ms   = ms_cur
    best_asgn = asgn

    for f, prev_i, cur_i in discs:
        _, ps, pe = blks[prev_i]
        _, cs, ce = blks[cur_i]

        for direction in (0, 1):
            ns = list(seq)
            if direction == 0:
                blk = ns[ps:pe];  del ns[ps:pe]
                ncs = cs - (pe - ps)
                ns  = ns[:ncs] + blk + ns[ncs:]
            else:
                blk = ns[cs:ce];  del ns[cs:ce]
                ns  = ns[:pe] + blk + ns[pe:]

            cand       = [list(a) for a in asgn]
            cand[crit] = ns
            ms_c       = evaluate(cand, inst)
            if ms_c < best_ms:
                best_ms   = ms_c
                best_asgn = cand

    return best_asgn, best_ms < ms_cur


def vnd_block(
        asgn: list[list[int]], inst: dict
) -> list[list[int]]:
    """Alternate the two descents until neither improves."""
    improved = True
    while improved:
        asgn, imp1 = vnd_job_insertion(asgn, inst)
        if imp1:
            continue
        asgn, imp2 = vnd_block_grouping(asgn, inst)
        improved   = imp2
    return asgn



def _temp_schedule(k: int, t_min: float, t_max: float) -> list[float]:
    """Geometric temperature ladder between t_min and t_max."""
    if k == 1:
        return [t_min]
    r = (t_max / t_min) ** (1.0 / (k - 1))
    return [t_min * (r ** i) for i in range(k)]


def _metropolis(delta: int, T: float, rng: random.Random) -> bool:
    """Metropolis acceptance test."""
    if delta <= 0:
        return True
    return rng.random() < math.exp(-delta / max(T, 1e-12))


def _run_chain(
        sol: list[list[int]], ms: int,
        T: float, t_min: float, t_max: float,
        inst: dict, mcl: int,
        rng_state: tuple
) -> tuple[list[list[int]], int, tuple]:
    """Run one Markov chain at a fixed temperature."""
    rng = random.Random()
    rng.setstate(rng_state)

    cur_sol, cur_ms = sol, ms
    best_sol, best_ms = sol, ms

    for _ in range(mcl):
        new_sol = select_move(cur_sol, inst, T, t_min, t_max, rng)
        new_ms  = evaluate(new_sol, inst)
        if _metropolis(new_ms - cur_ms, T, rng):
            cur_sol, cur_ms = new_sol, new_ms
        if cur_ms < best_ms:
            best_ms, best_sol = cur_ms, cur_sol

    return best_sol, best_ms, rng.getstate()


def _swap_replicas(
        sols: list, mss: list, temps: list,
        i: int, j: int, rng: random.Random
) -> None:
    """Exchange the states of two replicas with the replica-exchange acceptance rule."""
    db = 1.0 / max(temps[j], 1e-12) - 1.0 / max(temps[i], 1e-12)
    de = mss[j] - mss[i]
    
    exponent = db * de
    if exponent > 700:
        prob = 1.0
    elif exponent < -700:
        prob = 0.0
    else:
        prob = math.exp(exponent)
    if rng.random() < min(1.0, prob):
        sols[i], sols[j] = sols[j], sols[i]
        mss[i],  mss[j]  = mss[j],  mss[i]


def _adjust_temperatures(
        temps: list[float],
        acc: list[int], tot: list[int],
        target: float = 0.23
) -> list[float]:
    """Adjust intermediate temperatures towards a target exchange acceptance rate."""
    new_T = list(temps)
    for i in range(1, len(temps) - 1):
        if tot[i] == 0:
            continue
        rate = acc[i] / tot[i]
        if rate < target - 0.03:
            new_T[i] = min(temps[-1], new_T[i] * 1.1)
        elif rate > target + 0.03:
            new_T[i] = max(temps[0], new_T[i] * 0.9)
    return new_T


def parallel_tempering(
        inst: dict,
        n_replicas: int  = 20,
        mcl: int         = 500,
        ptl: int         = 400,
        temp_init: float = 0.1,
        temp_fim: float  = 0.5,
        vnd_delta: int   = 10,
        max_time: float  = 272.07,
        max_iter: int    = None,
        seed: int        = 42,
        verbose: bool    = True,
        workers: int     = 0,
) -> tuple[list[list[int]], int]:
    """Run parallel tempering within the time limit and return the best schedule."""
    t_start  = time.time()
    rng      = random.Random(seed)
    temps    = _temp_schedule(n_replicas, temp_init, temp_fim)
    vnd_int  = max(1, ptl * vnd_delta // 100)

    sols: list = []
    mss:  list[int] = []
    rep_rngs: list[random.Random] = []
    for r in range(n_replicas):
        rr = random.Random(seed + r * 1337)
        rep_rngs.append(rr)
        s  = build_tool_oriented_solution(inst, rr)
        ms = evaluate(s, inst)
        sols.append(s)
        mss.append(ms)

    best_ms  = min(mss)
    best_sol = [list(a) for a in sols[mss.index(best_ms)]]

    if verbose:
        print(f"[Init] Makespan inicial: {best_ms}", flush=True)

    acc_cnt   = [0] * n_replicas
    tot_cnt   = [0] * n_replicas
    n_swaps   = 0
    parity    = 0
    no_imp    = 0
    early_lim = 999999
    iteration = 0
    n_workers = min(n_replicas, workers if workers > 0 else _MAX_CHAIN_THREADS)

    executor_cls = ProcessPoolExecutor if n_workers > 1 else ThreadPoolExecutor

    with executor_cls(max_workers=n_workers) as pool:

        while True:
            if time.time() - t_start >= max_time:
                if verbose:
                    print("[Parada] Tempo máximo atingido.", flush=True)
                break
            if max_iter is not None and iteration >= max_iter:
                if verbose:
                    print(f"[Parada] Limite de iterações ({max_iter}).", flush=True)
                break
            if no_imp >= early_lim:
                if verbose:
                    print(f"[Parada antecipada] {no_imp} iter. sem melhora.",
                          flush=True)
                break

            iteration += 1

            futs = {
                pool.submit(
                    _run_chain,
                    sols[r], mss[r], temps[r],
                    temp_init, temp_fim,
                    inst, mcl, rep_rngs[r].getstate()
                ): r
                for r in range(n_replicas)
            }
            for fut in as_completed(futs):
                r        = futs[fut]
                new_s, nm, rng_state = fut.result()
                rep_rngs[r].setstate(rng_state)
                if nm < mss[r]:
                    acc_cnt[r] += 1
                tot_cnt[r] += mcl
                sols[r]     = new_s
                mss[r]      = nm

            for i in range(parity, n_replicas - 1, 2):
                _swap_replicas(sols, mss, temps, i, i + 1, rng)
                n_swaps += 1
            parity = 1 - parity

            if n_swaps > 0 and (n_swaps % vnd_int) == 0:
                cold = 0
                ms_before = mss[cold]
                if verbose:
                    print(f"  [VND] troca={n_swaps:5d}  "
                          f"ms antes={ms_before}", end="", flush=True)
                sols[cold] = vnd_block(sols[cold], inst)
                mss[cold]  = evaluate(sols[cold], inst)
                if verbose:
                    print(f"  → ms depois={mss[cold]}", flush=True)

            if n_swaps > 0 and (n_swaps % 50) == 0:
                temps   = _adjust_temperatures(temps, acc_cnt, tot_cnt)
                acc_cnt = [0] * n_replicas
                tot_cnt = [0] * n_replicas

            local_best = min(range(n_replicas), key=lambda r: mss[r])
            if mss[local_best] < best_ms:
                best_ms  = mss[local_best]
                best_sol = [list(a) for a in sols[local_best]]
                no_imp   = 0
                if verbose:
                    elapsed = time.time() - t_start
                    print(f"  [Melhor] iter={iteration:4d}  "
                          f"makespan={best_ms}  t={elapsed:.1f}s", flush=True)
            else:
                no_imp += 1

    elapsed = time.time() - t_start
    if verbose:
        print(f"\n[Fim] Makespan={best_ms}  "
              f"iter={iteration}  trocas={n_swaps}  t={elapsed:.2f}s",
              flush=True)

    return best_sol, best_ms



def write_solution(
        assignment: list[list[int]],
        makespan: int,
        inst: dict,
        path: str
) -> None:
    """Write the best schedule in the PT result format."""
    tools = inst['tools']
    m     = inst['m']

    flat:       list[int] = []
    cut_start:  list[int] = []
    cut_end:    list[int] = []
    block_pos:  list[tuple[int, int]] = []

    pos = 0
    for i in range(m):
        cut_start.append(pos)
        seq = assignment[i]
        flat.extend(seq)

        prev_f = -1
        for k, j in enumerate(seq):
            f = tools[j]
            if f != prev_f:
                block_pos.append((pos + k, f))
                prev_f = f

        pos += len(seq)
        cut_end.append(pos)

    sol_str = "[" + ", ".join(str(j) for j in flat) + "]"
    cs_str  = "[" + ", ".join(str(c) for c in cut_start) + "]"
    ce_str  = "[" + ", ".join(str(c) for c in cut_end) + "]"
    bp_str  = "[" + ", ".join(f"{p}={f}" for p, f in block_pos) + "]"

    with open(path, "w") as fh:
        fh.write(f"simulation_run makespan : {makespan} bestS : {sol_str}\n")
        fh.write(f"cut start set: {cs_str}\n")
        fh.write(f"cut end set: {ce_str}\n")
        fh.write(f"block pos set: {bp_str}\n")


def parse_args() -> argparse.Namespace:
    """Parse the command-line arguments."""
    ap = argparse.ArgumentParser(
        description="GRASP-PT/AC – Parallel Tempering acoplado ao RCPMS",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter
    )
    ap.add_argument("instance",
                    help="Caminho para o arquivo de instância RCPMS")
    ap.add_argument("--output",       default="resultado.txt",
                    help="Arquivo de saída compatível com mainRCPMS.cpp")
    ap.add_argument("--max_time",     type=float, default=327.04,
                    help="Limite de tempo em segundos")
    ap.add_argument("--max_iter",     type=int,   default=None,
                    help="Limite de iterações externas (None = sem limite)")
    ap.add_argument("--n_replicas",   type=int,   default=20,
                    help="κ: número de réplicas")
    ap.add_argument("--mcl",          type=int,   default=500,
                    help="L: comprimento da cadeia de Markov por réplica")
    ap.add_argument("--ptl",          type=int,   default=400,
                    help="Total alvo de propostas de troca de temperatura")
    ap.add_argument("--temp_init",    type=float, default=0.1,
                    help="T_min: temperatura mínima (réplica mais fria)")
    ap.add_argument("--temp_fim",     type=float, default=0.5,
                    help="T_max: temperatura máxima (réplica mais quente)")
    ap.add_argument("--vnd_delta",    type=int,   default=10,
                    help="%% de ptl entre aplicações periódicas do VND")
    ap.add_argument("--seed",         type=int,   default=42,
                    help="Semente aleatória para reprodutibilidade")
    ap.add_argument("--verbose",      type=int,   default=1,
                    help="Nível de verbosidade (0=silencioso, 1=detalhado)")
    return ap.parse_args()



def main() -> None:
    """Command-line entry point."""
    args = parse_args()

    inst = load_instance(args.instance)
    if args.verbose:
        print(f"Instância: n={inst['n']}  m={inst['m']}  "
              f"l={inst['l']}  p={inst['p']}", flush=True)

    best_sol, best_ms = parallel_tempering(
        inst       = inst,
        n_replicas = args.n_replicas,
        mcl        = args.mcl,
        ptl        = args.ptl,
        temp_init  = args.temp_init,
        temp_fim   = args.temp_fim,
        vnd_delta  = args.vnd_delta,
        max_time   = args.max_time,
        max_iter   = args.max_iter,
        seed       = args.seed,
        verbose    = bool(args.verbose),
    )

    write_solution(best_sol, best_ms, inst, args.output)

    print(f"\n{'='*54}")
    print(f"  MELHOR MAKESPAN ENCONTRADO : {best_ms}")
    print(f"  Resultado salvo em         : {args.output}")
    print(f"{'='*54}")

    if args.verbose:
        tools = inst['tools']
        times = inst['times']
        print("\nDistribuição por máquina:")
        for i, seq in enumerate(best_sol):
            load   = sum(times[j] for j in seq)
            n_f    = len({tools[j] for j in seq})
            blks   = _get_blocks(seq, tools)
            print(f"  M{i+1:02d}: {len(seq):3d} tarefas | "
                  f"carga={load:5d} | {n_f:2d} ferramentas | "
                  f"{len(blks):2d} blocos")


if __name__ == "__main__":
    main()
