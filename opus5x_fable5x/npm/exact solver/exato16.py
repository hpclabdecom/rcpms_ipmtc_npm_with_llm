"""Exact method for SSP-NPM-I with parallel subtrees (the campaign solver of the paper).

Extends particao_exata.Particao with incremental bitmask memoization of machine
bounds, the minimum switch count over machines by dynamic programming over the
minimum-union tables, and the assignment bound for TFT. The search tree is split at a
fixed depth into prefixes that worker processes solve independently from a common
upper bound (initial incumbents from PX-EO). An instance is proved optimal when every
prefix closes without timeout and every machine optimum at the leaves is proved.
Results are appended to results/npm/ssp-npm-set-i/.../setI_<objective>.jsonl.
"""
from __future__ import annotations
import argparse, glob, json, os, sys, time

for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
           "NUMEXPR_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ.setdefault(_v, "1")

AQUI = os.path.dirname(os.path.abspath(__file__))
PAI = os.path.dirname(AQUI)
sys.path.insert(0, AQUI); sys.path.insert(0, PAI)
from paths import INST_I, RESULTS, inst_file
from fable_eval import parse, evaluate
from particao_exata import Particao

try:
    import numpy as np
    from scipy.optimize import linear_sum_assignment
    TEM_SCIPY = True
except Exception:
    TEM_SCIPY = False

BIG = 10 ** 6


class ParticaoRapida(Particao):
    """Branch-and-bound of the campaign: Particao with incremental bounds and prefix decomposition.
    """
    def zstar(self, k, S):
        """Machine tool-switch optimum; records whether any leaf remains unproven."""
        r = Particao.zstar(self, k, S)
        if not r[2]: self.unproven_leaf = True
        return r

    def tftstar(self, k, S):
        """Machine total-flow-time optimum; records whether any leaf remains unproven."""
        r = Particao.tftstar(self, k, S)
        if not r[2]: self.unproven_leaf = True
        return r

    def _prep_troca(self):
        """Precompute per machine the cumulative switch bound h_k(i) for i jobs from the minimum-union
        table.
        """
        g = self._min_union_tables()
        self._h = []
        for k in range(self.m):
            gk = g[k]
            if gk is None: self._h.append(None); continue
            h = [0.0] * (self.n + 1); acc = 0
            for i in range(1, self.n + 1):
                if i >= len(gk):
                    h[i] = float("inf")
                    continue
                acc += max(0, gk[i] - self.cap[k]); h[i] = self.sw[k] * acc
            self._h.append(h)
        self._memo_troca = {}

    def troca_min(self, conta):
        """Least total switch bound over the ways to complete the machine job counts (dynamic program,
        memoized).
        """
        if any(h is None for h in self._h): return 0
        v = self._memo_troca.get(conta)
        if v is not None: return v
        n = self.n; INF = float("inf")
        dp = [INF] * (n + 1); dp[0] = 0.0
        for k in range(self.m):
            hk = self._h[k]; ak = conta[k]; nd = [INF] * (n + 1)
            for j in range(n + 1):
                d = dp[j]
                if d == INF: continue
                for t in range(ak, n - j + 1):
                    x = d + hk[t]
                    if x < nd[j + t]: nd[j + t] = x
            dp = nd
        v = int(dp[n]) if dp[n] != INF else 0
        self._memo_troca[conta] = v
        return v

    def prepara(self):
        """Initialize the bitmasks and memo tables of the incremental bounds."""
        n, m = self.n, self.m
        self._mask = [0] * m
        self._memo_lbm = getattr(self, '_memo_persistente', None)
        if self._memo_lbm is None: self._memo_lbm = {}
        self._memo_abel = {}
        if getattr(self, 'cota_trocas', False): self._prep_troca()
        if not TEM_SCIPY or self.obj != "tft":
            self._C0 = None; self._W = None; return
        C0 = np.full((n, m * n), BIG, dtype=np.int64)
        for j in range(n):
            for k in range(m):
                if len(self.tools[j]) <= self.cap[k]:
                    C0[j, k * n:(k + 1) * n] = [self.proc[k][j] * r for r in range(1, n + 1)]
        self._C0 = C0
        self._W = C0.copy()

    def _lbm(self, k, S, U):
        """Memoized machine lower bound keyed by the job bitmask."""
        key = (k, self._mask[k])
        v = self._memo_lbm.get(key)
        if v is None:
            v = self.lb_machine(k, S, U); self._memo_lbm[key] = v
        return v

    def _abel(self, k, nS):
        """Memoized positional switch bound for a job count."""
        key = (k, nS)
        v = self._memo_abel.get(key)
        if v is None:
            v = self.lb_switch_abel(k, list(range(nS))); self._memo_abel[key] = v
        return v

    def bound(self, parts, U, P):
        """Lower bound of a partial assignment; for TFT uses the linear assignment bound with the
        switch terms.
        """
        if self.obj != "tft" or self._C0 is None:
            return Particao.bound(self, parts, U, P)
        rows, cols = linear_sum_assignment(self._W)
        proc = int(self._W[rows, cols].sum())
        if proc >= BIG: return BIG
        troca = 0
        for k in range(self.m):
            mins = self._lbm(k, parts[k], U[k]); cap = max(1, self.cap[k])
            fraca = self.sw[k] * sum(1 + i // cap for i in range(mins))
            troca += max(fraca, self._abel(k, len(parts[k])))
        if getattr(self, "cota_trocas", False):
            troca = max(troca, self.troca_min(tuple(len(p) for p in parts)))
        return proc + troca

    def _rec(self, d, order, parts, U, P):
        """Depth-first assignment with incremental bitmasks and pruning."""
        if self.timed_out: return
        self.nodes += 1
        if (self.nodes & 1023) == 0 and time.time() > self.deadline:
            self.timed_out = True; return
        if self.bound(parts, U, P) >= self.best: return
        if d == self.n:
            self.leaves += 1
            c = self.leaf_cost(parts)
            if c < self.best:
                self.best = c; self.best_parts = [list(p) for p in parts]
            return
        j = order[d]
        cands = [k for k in range(self.m) if len(self.tools[j]) <= self.cap[k]]
        cands.sort(key=lambda k: -len(self.tools[j] & U[k]))
        W, n = self._W, self.n
        for k in cands:
            addU = self.tools[j] - U[k]
            parts[k].append(j); U[k] |= addU; P[k] += self.proc[k][j]; self._mask[k] |= 1 << j
            if W is not None:
                for kk in range(self.m):
                    if kk != k: W[j, kk * n:(kk + 1) * n] = BIG
            self._rec(d + 1, order, parts, U, P)
            parts[k].pop(); U[k] -= addU; P[k] -= self.proc[k][j]; self._mask[k] &= ~(1 << j)
            if W is not None: W[j] = self._C0[j]
            if self.timed_out: return

    def resolve_prefixo(self, ub, time_limit, prefixo, deadline=None):
        """Solve the subtree below a fixed assignment prefix from an upper bound until a deadline.
        """
        self.prepara()
        order = sorted(range(self.n), key=lambda j: -len(self.tools[j]))
        self.deadline = deadline if deadline is not None else time.time() + time_limit
        self.best = ub; self.best_parts = None
        parts = [[] for _ in range(self.m)]; U = [set() for _ in range(self.m)]; P = [0] * self.m
        n = self.n
        for d, k in enumerate(prefixo):
            j = order[d]
            if len(self.tools[j]) > self.cap[k]: return None, None, 0
            parts[k].append(j); U[k] |= self.tools[j]; P[k] += self.proc[k][j]; self._mask[k] |= 1 << j
            if self._W is not None:
                for kk in range(self.m):
                    if kk != k: self._W[j, kk * n:(kk + 1) * n] = BIG
        self._rec(len(prefixo), order, parts, U, P)
        return self.best, self.best_parts, self.nodes


def prefixos(inst, obj, d0):
    """Enumerate the assignment prefixes of depth d0 that split the search tree."""
    m = inst["m"]; tools = inst["tools"]; cap = inst["cap"]
    order = sorted(range(inst["j"]), key=lambda j: -len(tools[j]))
    out = [[]]
    for d in range(d0):
        j = order[d]; novo = []
        for p in out:
            for k in range(m):
                if len(tools[j]) <= cap[k]: novo.append(p + [k])
        out = novo
    return out


_CACHE = {}


def _trab(args):
    """Worker: solve one prefix and return its best value, solution, proof flag and node count."""
    caminho, obj, kt, ub, fim, pref, ct = args
    inst = parse(caminho)
    P = ParticaoRapida(inst, obj, kt); P.cota_trocas = ct
    memo, lbmemo = _CACHE.setdefault((caminho, obj), ({}, {}))
    P.memo = memo; P._memo_persistente = lbmemo
    b, parts, nos = P.resolve_prefixo(ub, None, pref, deadline=fim)
    P.lbmemo = lbmemo
    return (b, parts, nos, P.timed_out, P.unproven_leaf)


def carrega_ub(obj):
    """Read the stored upper bounds of an objective."""
    p = os.path.join(RESULTS, f"setI_ub_{obj}.json")
    return {int(k): v for k, v in json.load(open(p)).items()} if os.path.exists(p) else {}


def melhor_publicado(obj):
    """Read the best values reported in the BRKGA+VND repository per Set-I instance, used only for
    display.
    """
    import csv as _csv, re as _re
    from paths import BRKGA_CSV as p
    if not os.path.exists(p): return {}
    n2i = {os.path.basename(f): int(_re.match(r"ins(\d+)_", os.path.basename(f)).group(1))
           for f in glob.glob(os.path.join(INST_I, "ins*.csv"))}
    out = {}
    for r in _csv.DictReader(open(p, encoding="utf-8"), delimiter=";"):
        if r["objetivo"] != obj or r["instancia"] not in n2i: continue
        out[n2i[r["instancia"]]] = int(float(r["brkga_best"]))
    return out


def exatos(obj):
    """Read the instances already proved under an objective from the results files."""
    out = {}
    for p in sorted(glob.glob(os.path.join(RESULTS, f"setI_{obj}.jsonl")) +
                    glob.glob(os.path.join(RESULTS, f"setI_{obj}_*.jsonl"))):
        for l in open(p, encoding="utf-8"):
            if not l.strip(): continue
            try: r = json.loads(l)
            except Exception: continue
            i = r["instance"]; prov = (r["status"] == "OPT")
            v = r.get("best") if r.get("best") is not None else r.get("ref")
            ant = out.get(i)
            if ant is None or (not ant[1] and prov): out[i] = (v, prov)
    return out


def main():
    """Command-line entry point: select instances, distribute the prefixes over workers and record
    proofs.
    """
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--obj", default="tft", choices=["tft", "fmax", "ts"])
    ap.add_argument("--ids", default="abertas",
                    help="'abertas' (nao provadas ainda), 'todas' (1-160), um intervalo 'lo-hi' "
                         "ou uma lista '1,7,12'")
    ap.add_argument("--ub-file", default=None,
                    help="arquivo de cotas superiores a usar em TODAS as instancias, no lugar da "
                         "cadeia de condicionais por instancia.  Para um protocolo declaravel, "
                         "passe results/setI_ub_<obj>_heur.json (gerado por gera_ub_setI.py).")
    ap.add_argument("--time", type=float, default=3600.0,
                    help="relogio de PAREDE por instancia, em segundos.  E um instante-limite "
                         "absoluto compartilhado por todos os processos (ver resolve_prefixo), "
                         "nao a soma dos tempos de processo.")
    ap.add_argument("--workers", type=int, default=os.cpu_count() or 4)
    ap.add_argument("--profundidade", type=int, default=0, help="0 = escolhe sozinho pelo --por-processo")
    ap.add_argument("--por-processo", type=int, default=20,
                    help="subarvores por processo ao escolher a profundidade.  Quanto maior, melhor o "
                         "equilibrio: na ins141 uma subarvore sozinha levou 36,8 dos 60 min enquanto 15 "
                         "processos ficaram parados.")
    ap.add_argument("--kernel-time", type=float, default=2.0)
    ap.add_argument("--ub-publicado", action="store_true",
                    help="usa o melhor valor publicado (BRKGA+VND) como cota superior. E seguro: se a "
                         "solucao existe a busca a encontra e o certificado passa a ser nosso; se nao "
                         "existe, a corrida REFUTA o valor publicado. Sem isso, usa a nossa referencia.")
    ap.add_argument("--cota-trocas", action="store_true",
                    help="liga a cota de trocas que vale antes de atribuir (ver ParticaoRapida._prep_troca)")
    ap.add_argument("--tag", default="x16")
    ap.add_argument("--perfil", action="store_true", help="mede nos/s e compara com a versao antiga")
    ap.add_argument("--relatorio", action="store_true")
    a = ap.parse_args()
    from paths import ROOT as _ROOT
    _resdir = os.path.join(_ROOT, "results", "smoke", "npm_setI_exact") if a.tag.startswith("smoke") else RESULTS
    os.makedirs(_resdir, exist_ok=True)
    saida = os.path.join(_resdir, f"setI_{a.obj}_{a.tag}.jsonl")

    if not a.relatorio:
        try:
            sys.path.insert(0, os.path.join(AQUI, "..", "heuristic solver"))
            from campaign_common import protocol_manifest, bind_protocol
            from pathlib import Path
            fontes = [Path(AQUI) / f for f in ("exato16.py", "particao_exata.py", "npmx.c", "fable_eval.py")]
            man = protocol_manifest(Path(AQUI).parent.parent, "exato/%s" % a.tag,
                                    [f for f in fontes if f.exists()],
                                    objective=a.obj, workers=a.workers, time_limit_wall_s=a.time,
                                    ub_source=a.ub_file or "cadeia por instancia",
                                    cota_trocas=bool(a.cota_trocas), kernel_time=a.kernel_time,
                                    por_processo=a.por_processo, profundidade=a.profundidade or "auto")
            nome_man = "protocol_setI_exato_%s_%s.json" % (a.obj, a.tag)
            phash = bind_protocol(Path(_resdir), man, filename=nome_man)
            print("protocolo %s (%s)" % (phash, nome_man))
        except Exception as e:
            raise SystemExit("nao consegui fixar o manifesto de protocolo: %s\n"
                             "Rode a partir de npm/exact solver com npm/heuristic solver/campaign_common.py no lugar." % e)
    E = exatos(a.obj)
    if a.ub_file:
        cam = a.ub_file if os.path.isabs(a.ub_file) else os.path.join(AQUI, a.ub_file)
        UB = {int(k): v for k, v in json.load(open(cam, encoding="utf-8")).items()}
        print("cota superior: %s (%d instancias) -- origem unica para todas" % (a.ub_file, len(UB)))
    else:
        UB = carrega_ub(a.obj)
    PUB = melhor_publicado(a.obj)

    if a.relatorio:
        n = ok = 0
        for l in (open(saida) if os.path.exists(saida) else []):
            if l.strip():
                r = json.loads(l); n += 1; ok += (r["status"] == "OPT")
        print(f"{saida}: {n} instancias, {ok} provadas")
        return

    if a.ids == "todas":
        ids = list(range(1, 161))
    elif a.ids == "abertas":
        ids = sorted(i for i in range(1, 161) if not E.get(i, (None, False))[1])
    elif "-" in a.ids:
        lo, hi = (int(x) for x in a.ids.split("-")); ids = list(range(lo, hi + 1))
    else:
        ids = [int(x) for x in a.ids.split(",")]
    feitos = set()
    if os.path.exists(saida):
        for l in open(saida):
            if l.strip():
                r = json.loads(l)
                if r["status"] == "OPT": feitos.add(r["instance"])
    ids = [i for i in ids if i not in feitos]
    if not ids: print("nada a fazer -- tudo ja provado neste arquivo"); return
    print(f"{len(ids)} instancia(s), {a.workers} processos, {a.time:.0f} s cada")
    if not UB and not a.ub_publicado:
        print("AVISO: nao achei results/setI_ub_%s.json e --ub-publicado nao foi pedido -- vou usar a "
              "referencia CP-SAT, que e cota mais frouxa.  Gere o arquivo de cotas com gera_ub_setI.py, ou passe "
              "--ub-publicado." % a.obj)
    elif not UB:
        print("(sem certificado proprio ainda; --ub-publicado ligado, entao a cota vem do melhor valor "
              "publicado -- a linha de cada instancia diz qual foi usada)")

    import multiprocessing as mp
    for i in ids:
        caminho = inst_file("I", i); inst = parse(caminho)
        cert = UB.get(i); pub = PUB.get(i) if a.ub_publicado else None
        nosso = E.get(i, (None, False))[0]
        if cert and (pub is None or cert["value"] <= pub):
            ub, origem, ub_nosso = cert["value"] + 1, f"certificado nosso {cert['value']}", True
        elif pub is not None and (nosso is None or pub <= nosso):
            ub, origem, ub_nosso = pub + 1, f"publicado BRKGA+VND {pub}", False
        elif nosso is not None:
            ub, origem, ub_nosso = nosso + 1, f"CP-SAT {nosso}", True
        else:
            print(f"ins{i}: sem cota superior nenhuma, pulando"); continue
        d0 = a.profundidade
        if not d0:
            d0 = 1
            while len(prefixos(inst, a.obj, d0)) < a.por_processo * a.workers and d0 < 9: d0 += 1
        PR = prefixos(inst, a.obj, d0)
        print(f"\nins{i}: cota superior {ub-1} ({origem}); profundidade {d0} -> {len(PR)} subarvores", flush=True)
        t0 = time.time(); fim = t0 + a.time
        tarefas = [(caminho, a.obj, a.kernel_time, ub, fim, p, a.cota_trocas) for p in PR]
        melhor, partes, nos, estourou, folha_nao_provada = ub, None, 0, False, False
        feitas = 0; ultimo = time.time()
        with mp.Pool(min(a.workers, len(tarefas))) as pool:
            for b, parts, nn, to, unp in pool.imap_unordered(_trab, tarefas):
                nos += nn; estourou |= to; folha_nao_provada |= unp
                if b is not None and b < melhor: melhor, partes = b, parts
                feitas += 1
                if time.time() - ultimo > 30 or feitas == len(tarefas):
                    el = time.time() - t0
                    resta = el * (len(tarefas) - feitas) / max(feitas, 1)
                    print(f"    {feitas}/{len(tarefas)} subarvores, {nos:,} nos, {nos/max(el,1e-9):,.0f} nos/s, "
                          f"{el/60:.1f} min corridos, ~{resta/60:.0f} min restantes"
                          + ("  [algum processo estourou o tempo]" if estourou else ""), flush=True)
                    ultimo = time.time()
        dt = time.time() - t0
        status = "TIMEOUT" if estourou else ("OPT" if not folha_nao_provada else "OPT?(folha nao provada)")
        achou = melhor < ub
        if status == "OPT" and not achou and not ub_nosso:
            status = "REFUTA_COTA"
        rec = dict(instance=i, obj=a.obj, ref=E.get(i, (None, False))[0],
                   best=(melhor if achou else ((cert["value"] if cert else None) if ub_nosso else None)),
                   status=status, nodes=nos, seconds=round(dt, 1), workers=a.workers,
                   depth=d0, subtrees=len(PR), ub=ub - 1, ub_origem=origem)
        if status == "OPT":
            seqs = None
            if partes is not None:
                _PR = ParticaoRapida(inst, a.obj, a.kernel_time)
                _f = _PR.tftstar if a.obj == "tft" else _PR.zstar
                seqs = [_f(k, partes[k])[1] for k in range(inst["m"])]
            elif cert: seqs = cert["sequence"]
            if seqs and all(s is not None for s in seqs):
                ev = evaluate(inst, seqs)
                assert ev[a.obj] == rec["best"], ("certificado nao bate", i, ev, rec["best"])
                rec["sequence"] = seqs; rec["all"] = ev
        with open(saida, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec) + "\n"); fh.flush(); os.fsync(fh.fileno())
        print(f"ins{i}: {status}  valor {rec['best']}  {nos:,} nos em {dt:.0f} s "
              f"({nos/max(dt,1e-9):,.0f} nos/s agregado)", flush=True)


if __name__ == "__main__":
    main()
