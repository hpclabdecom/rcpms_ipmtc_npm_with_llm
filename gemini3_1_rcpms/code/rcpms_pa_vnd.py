"""PA+VND (Gemini 3.1): population annealing with variable neighborhood descent for RCPMS.

A population of machine sequences is annealed with Metropolis moves (relocations and
swaps, insertion next to jobs of the same mold), resampled by Boltzmann weights as the
temperature decreases, and the best members are intensified by variable neighborhood
descent. Configured with irace on the development subset.
"""

import multiprocessing
import random
import math
import time
import os
import platform
import subprocess
import tempfile
import argparse



class RCPMSInstance:
    """RCPMS instance read from a file."""
    def __init__(self, filename):
        """Read the instance file."""
        self.filename = filename
        with open(filename, 'r') as f:
            lines = [l for l in f.read().splitlines() if l.strip()]

        header = lines[0].split()
        self.n = int(header[0])
        self.m = int(header[1])
        self.t = int(header[2])
        self.setup_time = int(lines[1].split()[0])

        self.job_tools = [int(x) for x in lines[2].split()]
        self.job_times = [int(x) for x in lines[3].split()]

        if len(self.job_tools) != self.n or len(self.job_times) != self.n:
            raise ValueError(
                f"Instancia inconsistente {filename}: n={self.n} mas "
                f"{len(self.job_tools)} ferramentas e {len(self.job_times)} tempos"
            )
        if self.m < 1 or self.n < self.m:
            raise ValueError(f"Instancia inconsistente {filename}: n={self.n}, m={self.m}")



def evaluate_makespan(solution, instance):
    """Makespan of a list of machine sequences with mold exclusivity and setups."""
    M = instance.m
    job_tools = instance.job_tools
    job_times = instance.job_times
    change_tax = instance.setup_time

    m_spam = [0] * M
    magazine = [0] * M
    p = [0] * M
    f_start = [0] * instance.t
    f_end = [0] * instance.t
    f_machine = [-1] * instance.t

    exec_q = []
    for i in range(M):
        if not solution[i]:
            raise ValueError("Maquina vazia: solucao invalida para o RCPMS")
        magazine[i] = job_tools[solution[i][0]]
        exec_q.append(i)

    head = 0
    max_span = 0
    while head < len(exec_q):
        mi = exec_q[head]
        head += 1

        seq = solution[mi]
        if p[mi] < len(seq):
            job = seq[p[mi]]
            tool = job_tools[job]

            if f_start[tool] <= m_spam[mi] < f_end[tool]:
                m_spam[mi] = f_end[tool]
            else:
                f_start[tool] = m_spam[mi]

            if magazine[mi] != tool or (f_machine[tool] != mi and f_machine[tool] != -1):
                m_spam[mi] += change_tax

            m_spam[mi] += job_times[job]

            magazine[mi] = tool
            f_end[tool] = m_spam[mi]
            f_machine[tool] = mi

        p[mi] += 1

        if head == len(exec_q):
            best = float('inf')
            nxt = -1
            for i in range(M):
                if m_spam[i] <= best and p[i] < len(solution[i]):
                    nxt = i
                    best = m_spam[i]
                if max_span < m_spam[i]:
                    max_span = m_spam[i]
            if nxt != -1:
                exec_q.append(nxt)

    return max_span



def _copy(sol):
    """Copy a solution."""
    return [list(x) for x in sol]


def construct_initial_solution(instance):
    """Group jobs by mold and distribute the groups over the machines."""
    tools_to_jobs = {}
    for j in range(instance.n):
        tools_to_jobs.setdefault(instance.job_tools[j], []).append(j)

    solution = [[] for _ in range(instance.m)]
    loads = [0] * instance.m

    groups = sorted(tools_to_jobs.values(),
                    key=lambda g: -sum(instance.job_times[j] for j in g))
    for jobs in groups:
        jobs = list(jobs)
        random.shuffle(jobs)
        i = loads.index(min(loads))
        solution[i].extend(jobs)
        loads[i] += sum(instance.job_times[j] for j in jobs)


    repair_empty_machines(solution)
    return solution


def repair_empty_machines(solution):
    """Move a job to every empty machine."""
    for i, seq in enumerate(solution):
        if seq:
            continue
        donor = max(range(len(solution)), key=lambda k: len(solution[k]))
        if len(solution[donor]) < 2:
            raise ValueError("Jobs insuficientes para preencher todas as maquinas")
        solution[i].append(solution[donor].pop())
    return solution


def _insertion_point(seq, job, instance):
    """Insertion position for a job, usually next to a job of the same mold."""
    if seq and random.random() >= 0.1:
        tool = instance.job_tools[job]
        for k, j in enumerate(seq):
            if instance.job_tools[j] == tool:
                return k
    return random.randint(0, len(seq))


def mcmc_step(args):
    """Run Metropolis steps at temperature T on one population member."""
    solution, T, steps, instance, task_seed = args
    random.seed(task_seed)
    rnd = random.random
    randint = random.randint
    M = instance.m

    curr_sol = _copy(solution)
    curr_E = evaluate_makespan(curr_sol, instance)
    best_sol = _copy(curr_sol)
    best_E = curr_E

    for _ in range(steps):
        m1 = randint(0, M - 1)
        m2 = randint(0, M - 1)

        if rnd() < 0.5 and m1 != m2:
            if len(curr_sol[m1]) < 2:
                continue
            new_sol = _copy(curr_sol)
            job = new_sol[m1].pop(randint(0, len(new_sol[m1]) - 1))
            new_sol[m2].insert(_insertion_point(new_sol[m2], job, instance), job)
        else:
            if not curr_sol[m1] or not curr_sol[m2]:
                continue
            new_sol = _copy(curr_sol)
            i1 = randint(0, len(new_sol[m1]) - 1)
            i2 = randint(0, len(new_sol[m2]) - 1)
            new_sol[m1][i1], new_sol[m2][i2] = new_sol[m2][i2], new_sol[m1][i1]

        new_E = evaluate_makespan(new_sol, instance)
        delta = new_E - curr_E
        if delta <= 0 or rnd() < math.exp(-delta / T):
            curr_sol = new_sol
            curr_E = new_E
            if curr_E < best_E:
                best_sol = _copy(curr_sol)
                best_E = curr_E

    return best_sol, best_E


def vnd_intensification(solution, instance, deadline=None):
    """Variable neighborhood descent over relocations and swaps until no move improves or the deadline
    passes.
    """
    best_sol = _copy(solution)
    best_E = evaluate_makespan(best_sol, instance)
    M = instance.m

    def expired():
        """Tell whether the deadline has passed."""
        return deadline is not None and time.time() > deadline

    improved = True
    while improved and not expired():
        improved = False

        loads = [sum(instance.job_times[j] for j in seq) for seq in best_sol]
        critical = loads.index(max(loads))
        others = [d for d in range(M) if d != critical]

        if len(best_sol[critical]) > 1:
            for ji in range(len(best_sol[critical])):
                if expired():
                    break
                for dest in others:
                    cand = _copy(best_sol)
                    cand[dest].append(cand[critical].pop(ji))
                    E = evaluate_makespan(cand, instance)
                    if E < best_E:
                        best_sol, best_E, improved = cand, E, True
                        break
                if improved:
                    break
        if improved:
            continue

        for ji in range(len(best_sol[critical])):
            if expired():
                break
            for dest in others:
                for jd in range(len(best_sol[dest])):
                    cand = _copy(best_sol)
                    cand[critical][ji], cand[dest][jd] = cand[dest][jd], cand[critical][ji]
                    E = evaluate_makespan(cand, instance)
                    if E < best_E:
                        best_sol, best_E, improved = cand, E, True
                        break
                if improved:
                    break
            if improved:
                break

    return best_sol, best_E



def population_annealing_rcpms(instance, params, pool=None):
    """Run population annealing with the given parameters and return the best solution."""
    N = params['population_size']
    T_init = params['t_initial']
    T_min = params['t_final']
    alpha = params['cooling_rate']
    mcmc_steps = params['mcmc_steps']
    max_time = params['max_time']
    max_iterations = params.get('max_iterations', float('inf'))

    start_time = time.time()
    deadline = start_time + max_time
    vnd_share = params.get('vnd_share', 0.20)
    pa_deadline = start_time + max_time * (1.0 - vnd_share)

    run_seed = int(params.get('seed', 0))
    random.seed(run_seed)
    task_counter = 0

    owns_pool = pool is None
    if owns_pool:
        pool = multiprocessing.Pool(processes=params['threads'])

    try:
        population = [construct_initial_solution(instance) for _ in range(N)]
        best_sol = _copy(population[0])
        best_E = evaluate_makespan(best_sol, instance)

        T = T_init
        iteration = 0
        while time.time() < pa_deadline and iteration < max_iterations:
            args = [(sol, T, mcmc_steps, instance,
                     run_seed * 1000003 + task_counter + k)
                    for k, sol in enumerate(population)]
            task_counter += len(args)
            results = pool.map(mcmc_step, args)
            random.seed(run_seed * 7919 + task_counter)

            population = [r[0] for r in results]
            energies = [r[1] for r in results]

            min_E = min(energies)
            if min_E < best_E:
                best_E = min_E
                best_sol = _copy(population[energies.index(min_E)])

            weights = [math.exp(min(700.0, (min_E - E) / T)) for E in energies]
            total = sum(weights)
            if total > 0:
                probs = [w / total for w in weights]
                population = [_copy(s) for s in random.choices(population, weights=probs, k=N)]

            T *= alpha
            if T <= T_min:
                T = T_init
                population[0] = _copy(best_sol)
            iteration += 1

        vnd_sol, vnd_E = vnd_intensification(best_sol, instance, deadline=deadline)
        if vnd_E < best_E:
            best_sol, best_E = vnd_sol, vnd_E

        return best_sol, best_E, iteration
    finally:
        if owns_pool:
            pool.close()
            pool.join()



def format_pt_solution(sol_2d):
    """Convert machine sequences into the PT representation."""
    perm, cut_start, cut_end = [], [], []
    idx = 0
    for seq in sol_2d:
        cut_start.append(idx)
        perm.extend(seq)
        idx += len(seq)
        cut_end.append(idx)

    return "\n".join([
        " ".join(map(str, perm)),
        " ".join(map(str, cut_start)),
        " ".join(map(str, cut_end)),
    ])


def resolve_validator(validator_path=None):
    """Locate the PT evaluator executable."""
    base = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "validator_PT")
    candidates = []
    if validator_path:
        candidates.append(validator_path)
    if platform.system() == "Windows":
        candidates += [os.path.join(base, "harness2.exe")]
    else:
        candidates += [os.path.join(base, "harness2_linux"),
                       os.path.join(base, "harness2")]
    for c in candidates:
        if os.path.exists(c):
            if platform.system() != "Windows" and c.endswith(".exe"):
                continue
            return c
    return None


def validate_solution(solution, instance_file, expected_makespan=None,
                      validator_path=None, tmp_file=None):
    """Evaluate a solution with the PT evaluator and compare with the expected makespan."""
    vp = resolve_validator(validator_path)
    if vp is None:
        raise RuntimeError("Validador (harness2) nao encontrado para este SO.")

    if tmp_file is None:
        fd, tmp_file = tempfile.mkstemp(prefix="rcpms_sol_", suffix=".txt")
        os.close(fd)
    with open(tmp_file, 'w') as f:
        f.write(format_pt_solution(solution) + "\n")

    try:
        result = subprocess.run([vp, "rcpms", instance_file, tmp_file],
                                capture_output=True, text=True)
        if result.returncode != 0:
            raise RuntimeError(
                f"Validador retornou codigo {result.returncode}.\n"
                f"stdout: {result.stdout}\nstderr: {result.stderr}")

        token = result.stdout.strip().split()
        if len(token) < 2 or token[0] != "EVAL":
            raise RuntimeError(f"Saida inesperada do validador: {result.stdout!r}")
        eval_value = int(float(token[1]))

        if expected_makespan is not None and eval_value != expected_makespan:
            raise RuntimeError(
                f"Divergencia de objetivo: Python={expected_makespan}, "
                f"harness={eval_value} em {instance_file}")
        return eval_value
    finally:
        if os.path.exists(tmp_file):
            os.remove(tmp_file)



if __name__ == '__main__':
    multiprocessing.freeze_support()
    parser = argparse.ArgumentParser(description="Population Annealing + VND para RCPMS")
    parser.add_argument('--instance', type=str, required=True)
    parser.add_argument('--max-time', type=float, default=60.0)
    parser.add_argument('--threads', type=int, default=multiprocessing.cpu_count())
    parser.add_argument('--validate', action='store_true')
    args = parser.parse_args()

    instance = RCPMSInstance(args.instance)
    params = {
        'max_time': args.max_time, 'max_iterations': float('inf'),
        'population_size': 20, 't_initial': 100.0, 't_final': 0.1,
        'cooling_rate': 0.90, 'mcmc_steps': 500, 'threads': args.threads,
    }

    sol, makespan, iters = population_annealing_rcpms(instance, params)
    print(f"# makespan={makespan} iteracoes={iters}")
    print(format_pt_solution(sol))
    if args.validate:
        print(f"# harness EVAL={validate_solution(sol, args.instance, makespan)}")
