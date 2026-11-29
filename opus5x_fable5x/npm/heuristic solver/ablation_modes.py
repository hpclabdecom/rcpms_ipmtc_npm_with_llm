#!/usr/bin/env python3
"""Ablation of the PX-EO/6 mode selector on the 48 instances of our development sample (SSP-NPM-II).

For each instance and objective the detector (pxeo6.decide_mode) chooses one search procedure: makespan `tight`,
`hybrid` or `classic`; TFT `tftsparse` or `classic`. This driver runs, on every instance, each procedure the detector
did NOT choose (`--arms` to restrict), with the campaign protocol (16 walkers, campaign group allowance, campaign seeds,
master 20260910, schedule re-evaluated), and compares each run with the campaign run of the same (instance, seed),
which is the detector's choice. Output: results/npm/ssp-npm-set-ii/ablation_modes/<objective>/<mode>/px-eo6_<stem>_r<u>.json
and, from --relatorio, the CSVs ablation_modes_<objective>.csv (per instance and forced mode) and
ablation_modes_<objective>_resumo.csv (per cell detected -> forced).

    python ablation_modes.py --preflight [--obj fmax|tft|both] [--runs 3]
    python ablation_modes.py --roda --obj both --runs 3          # resumable; one run at a time, 16 walkers
    python ablation_modes.py --relatorio --obj both
    python ablation_modes.py --resumo --obj both             # summaries from the per-instance CSVs alone
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional

HERE = Path(__file__).resolve().parent
RAIZ = HERE.parents[2]
SAIDA = RAIZ / "results" / "npm" / "ssp-npm-set-ii" / "ablation_modes"
CAMPANHA = {"fmax": RAIZ / "results" / "npm" / "ssp-npm-set-ii" / "full_16w_minipc" / "makespan",
            "tft": RAIZ / "results" / "npm" / "ssp-npm-set-ii" / "full_16w_minipc" / "tft"}
MODOS = {"fmax": ("tight", "hybrid", "classic"), "tft": ("tftsparse", "classic")}
MESTRA = 20260910
MANIFEST = RAIZ / "calibration_instances" / "npm" / "ssp-npm-set-ii" / "ours" / "manifest_npm_setII.csv"

FILHO = r'''
import json, os, sys, time
arvore, inst_nome, obj, seed, tl, workers, modo, saida = sys.argv[1:9]
seed, tl, workers = int(seed), float(tl), int(workers)
sys.path.insert(0, arvore)
import pxeo6
from fable_eval import parse, evaluate
from paths import INST_II
if os.path.realpath(os.path.dirname(pxeo6.__file__)) != os.path.realpath(arvore):
    raise SystemExit("ARVORE ERRADA: %s" % pxeo6.__file__)
caminho = os.path.join(INST_II, inst_nome)
detectado = pxeo6.decide_mode(caminho, obj)
t0 = time.perf_counter()
val, seqs, evals = pxeo6.run_parallel(caminho, obj, tl, workers, seed=seed, mode=modo, verbose=False)
wall = time.perf_counter() - t0
inst = parse(caminho)
ev = evaluate(inst, seqs)
if ev[obj] != val:
    raise SystemExit("re-avaliacao divergiu: evaluate=%s solver=%s" % (ev, val))
reg = dict(conjunto="II", instance=inst_nome, objective=obj, value=int(val), all=ev, sequence=seqs,
           requested_budget=tl, startup_correction=0.0, wall_seconds=round(wall, 2), workers=workers, seed=seed,
           master_seed=__MESTRA__, walker_seed_rule="10^4*r+w", evals=evals, mode=modo, mode_detected=detectado,
           motor="pxeo6", arvore=os.path.basename(os.path.realpath(arvore)),
           modulo=os.path.realpath(pxeo6.__file__), finished_at=time.strftime("%Y-%m-%d %H:%M:%S"))
tmp = saida + ".tmp"
open(tmp, "w", encoding="utf-8").write(json.dumps(reg, indent=1))
os.replace(tmp, saida)
print("RESULT %s %s %s" % (val, round(wall, 1), detectado), flush=True)
'''.replace("__MESTRA__", str(MESTRA))


def _setup():
    """Import the campaign driver and return its helpers."""
    p = str(HERE)
    if p not in sys.path:
        sys.path.insert(0, p)
    import campanha_final as CF
    from campanha_setII import semente_run
    import glob
    nm = {int(re.match(r"ins(\d+)_", os.path.basename(x)).group(1)): os.path.basename(x)
          for x in glob.glob(os.path.join(CF.inst_dir("II"), "ins*.csv"))}
    return CF, semente_run, nm


def alvos() -> List[int]:
    """Return the instance numbers of our development subset."""
    with MANIFEST.open(encoding="utf-8") as h:
        return sorted({int(r["num"]) for r in csv.DictReader(h)})


def detectados(nm, A, obj) -> Dict[int, str]:
    """Return the procedure the detector selects for each development instance under an objective.
    """
    sys.path.insert(0, str(HERE))
    import pxeo6
    from paths import INST_II
    return {i: pxeo6.decide_mode(os.path.join(INST_II, nm[i]), obj) for i in A}


def campanha(obj: str, nome: str, u: int) -> Optional[dict]:
    """Return the campaign record of an (instance, run), or None."""
    f = CAMPANHA[obj] / f"px-eo6_{nome[:-4]}_r{u}.json"
    if not f.exists():
        return None
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except ValueError:
        return None


def arquivo(obj: str, modo: str, nome: str, u: int) -> Path:
    """Return the record path of a forced-procedure run."""
    return SAIDA / obj / modo / f"px-eo6_{nome[:-4]}_r{u}.json"


def objetivos(obj: str):
    """Expand 'both' into the two objectives."""
    return ("fmax", "tft") if obj == "both" else (obj,)


def tarefas(obj: str, runs: int, arms: str, nm, A):
    """List the forced-procedure runs: every procedure the detector did not select, per instance and
    run.
    """
    det = detectados(nm, A, obj)
    use = [m for m in MODOS[obj] if not arms or m in arms.split(",")]
    out = []
    for u in range(1, runs + 1):
        for i in A:
            for modo in use:
                if modo != det[i]:
                    out.append((u, i, modo))
    return out, det


def preflight(a) -> int:
    """Check inputs and print the plan without running."""
    CF, semente_run, nm = _setup()
    A = alvos()
    ok = True
    print(f"1. alvos: {len(A)} instancias da amostra de desenvolvimento ({min(A)}..{max(A)})")
    for obj in objetivos(a.obj):
        T, det = tarefas(obj, a.runs, a.arms, nm, A)
        from collections import Counter
        print(f"2. {obj}: detector -> {dict(Counter(det.values()))}; modos forcados por instancia = os nao escolhidos")
        pend = [t for t in T if not arquivo(obj, t[2], nm[t[1]], t[0]).exists()]
        horas = sum(CF.orcamento(obj, nm[i], conj="II") for _, i, _ in pend) / 3600
        ctrl = sum(1 for u in range(1, a.runs + 1) for i in A if campanha(obj, nm[i], u) is not None)
        print(f"   {len(T)} execucoes ({a.runs} runs x {len(A)} instancias x modos nao escolhidos), {len(pend)} pendentes, "
              f"{horas:.1f} h de orcamento; controle (campanha): {ctrl} de {len(A) * a.runs} runs disponiveis")
        ok &= ctrl == len(A) * a.runs
    r = subprocess.run([sys.executable, "-c", f"import sys;sys.path.insert(0,r'{HERE}');import pxeo6;print(pxeo6.__file__)"],
                       capture_output=True, text=True)
    print(f"3. arvore publicada em processo limpo: {r.stdout.strip() or r.stderr.strip()[:80]}")
    ok &= str(HERE) in r.stdout
    print(f"4. saida: {SAIDA.relative_to(RAIZ)}\n{'PRONTO' if ok else 'NAO RODAR: conserte os itens acima'}")
    return 0 if ok else 1


def roda(a) -> int:
    """Run the pending forced-procedure runs with the campaign protocol."""
    CF, semente_run, nm = _setup()
    A = alvos()
    for obj in objetivos(a.obj):
        T, det = tarefas(obj, a.runs, a.arms, nm, A)
        for u, i, modo in T:
            nome = nm[i]
            f = arquivo(obj, modo, nome, u)
            if f.exists():
                continue
            f.parent.mkdir(parents=True, exist_ok=True)
            tl = CF.orcamento(obj, nome, conj="II")
            t0 = time.time()
            r = subprocess.run([sys.executable, "-c", FILHO, str(HERE), nome, obj, str(semente_run(MESTRA, u)),
                                str(tl), str(a.workers), modo, str(f)], capture_output=True, text=True)
            if r.returncode != 0:
                print(f"  ins{i} {obj} {modo} r{u}: FALHOU\n{r.stdout}{r.stderr}")
                return 1
            linha = [x for x in r.stdout.splitlines() if x.startswith("RESULT ")]
            if not linha:
                print(f"  ins{i} {obj} {modo} r{u}: sem linha RESULT na saida\n{r.stdout[-500:]}{r.stderr[-500:]}")
                return 1
            val = int(linha[-1].split()[1])
            c = campanha(obj, nome, u)
            par = ""
            if c is not None:
                d = 100.0 * (val - c["value"]) / c["value"]
                par = f"  ||  seletor({det[i]}) {c['value']}  {modo} {val}  {d:+.3f}%  " + \
                      ("PIOR" if d > 1e-9 else "melhor" if d < -1e-9 else "igual")
            print(f"  ins{i:<4} {obj:<4} {modo:<9} r{u:<3} {val:<7} ({time.time() - t0:.0f}s){par}", flush=True)
    return relatorio(a)


def _sinais(pos: int, neg: int) -> float:
    """Exact two-sided sign test p-value."""
    import math
    n = pos + neg
    if n == 0:
        return 1.0
    k = min(pos, neg)
    return min(1.0, 2 * sum(math.comb(n, j) for j in range(k + 1)) / (1 << n))


def _boot(xs, reps=10000, seed=20260910):
    """Percentile bootstrap 95% interval of a mean."""
    import random
    if len(xs) < 2:
        return float("nan"), float("nan")
    rng = random.Random(seed); n = len(xs)
    ms = sorted(sum(rng.choice(xs) for _ in range(n)) / n for _ in range(reps))
    return ms[int(0.025 * reps)], ms[int(0.975 * reps) - 1]


def _resumo(obj: str, linhas: List[dict], A: List[int]) -> List[dict]:
    """Per cell detected -> forced; `all`: every instance where the procedure was not the choice; `fixed`: the
    procedure on all the instances, with difference 0 where it is the detector's choice. Counts and sign test per run
    (pior/igual/melhor, p_sinal) and per instance, by the sign of its mean paired difference (inst_*, p_sinal_inst)."""
    def linha(d, m, ds, L):
        """Build one summary row for a pair of procedures."""
        mu = sum(ds) / len(ds); lo, hi = _boot(ds)
        pos, ig, neg = (sum(int(r[k]) for r in L) for k in ("pior", "igual", "melhor"))
        ip, im = sum(1 for x in ds if x > 0), sum(1 for x in ds if x < 0)
        return dict(objetivo=obj, detectado=d, forcado=m, instancias=len(ds), runs=pos + ig + neg, media_dif_pct=mu,
                    ic95_inf=lo, ic95_sup=hi, pior=pos, igual=ig, melhor=neg, p_sinal=_sinais(pos, neg),
                    inst_pior=ip, inst_igual=len(ds) - ip - im, inst_melhor=im, p_sinal_inst=_sinais(ip, im))
    out = []
    for d, m in sorted({(r["detectado"], r["forcado"]) for r in linhas}) + [("all", m) for m in MODOS[obj]]:
        L = [r for r in linhas if r["forcado"] == m and (d == "all" or r["detectado"] == d)]
        if L:
            out.append(linha(d, m, [float(r["dif_pareada_pct"]) for r in L], L))
    for m in MODOS[obj]:
        L = [r for r in linhas if r["forcado"] == m]
        if L:
            resto = len(set(A) - {int(r["instancia"]) for r in L})
            out.append(linha("fixed", m, [float(r["dif_pareada_pct"]) for r in L] + [0.0] * resto, L))
    return out


def _mostra_e_grava(obj: str, resumo: List[dict]) -> None:
    """Print the summary and write it to CSV."""
    print(f"\n  {'detectado -> forcado':<28}{'inst':>5}{'runs':>6}{'mean dif%':>11}{'95% CI':>22}{'runs +/=/-':>12}{'inst +/=/-':>12}{'p inst':>9}")
    for r in resumo:
        ci = f"[{r['ic95_inf']:+.3f}, {r['ic95_sup']:+.3f}]"
        print(f"  {r['detectado'] + ' -> ' + r['forcado']:<28}{r['instancias']:>5}{r['runs']:>6}{r['media_dif_pct']:>+11.3f}{ci:>22}"
              f"{str(r['pior']) + '/' + str(r['igual']) + '/' + str(r['melhor']):>12}"
              f"{str(r['inst_pior']) + '/' + str(r['inst_igual']) + '/' + str(r['inst_melhor']):>12}{r['p_sinal_inst']:>9.4f}")
    print("  'dif' positivo = o procedimento forcado e' PIOR que a escolha do detector; '+/=/-' = pior / igual / melhor;")
    print("  p inst = teste exato dos sinais sobre as instancias; IC = bootstrap percentil, 10 000 reamostragens das instancias.")
    with (SAIDA / f"ablation_modes_{obj}_resumo.csv").open("w", newline="", encoding="utf-8") as h:
        w = csv.DictWriter(h, fieldnames=list(resumo[0])); w.writeheader(); w.writerows(resumo)
    print(f"  escrito: {SAIDA / f'ablation_modes_{obj}_resumo.csv'}")


def resumo_csv(a) -> int:
    """Rebuilds the summaries from ablation_modes_<objective>.csv alone (no solver import)."""
    A = alvos()
    for obj in objetivos(a.obj):
        f = SAIDA / f"ablation_modes_{obj}.csv"
        if not f.exists():
            print(f"{obj}: falta {f} (rode --relatorio)")
            continue
        with f.open(encoding="utf-8") as h:
            _mostra_e_grava(obj, _resumo(obj, list(csv.DictReader(h)), A))
    return 0


def relatorio(a) -> int:
    """Pair every forced run with the campaign run of the same instance and seed and write the tables.
    """
    CF, semente_run, nm = _setup()
    A = alvos()
    for obj in objetivos(a.obj):
        T, det = tarefas(obj, a.runs, a.arms, nm, A)
        linhas = []
        for i in A:
            for modo in MODOS[obj]:
                if modo == det[i]:
                    continue
                pares = []
                for u in range(1, a.runs + 1):
                    f = arquivo(obj, modo, nm[i], u); c = campanha(obj, nm[i], u)
                    if f.exists() and c is not None:
                        v = json.loads(f.read_text(encoding="utf-8"))["value"]
                        pares.append((c["value"], v))
                if not pares:
                    continue
                dif = [100.0 * (y - x) / x for x, y in pares]
                pos, neg = sum(1 for d in dif if d > 0), sum(1 for d in dif if d < 0)
                linhas.append(dict(instancia=i, detectado=det[i], forcado=modo, n=len(pares),
                                   s_seletor=min(x for x, _ in pares), s_forcado=min(y for _, y in pares),
                                   media_seletor=sum(x for x, _ in pares) / len(pares),
                                   media_forcado=sum(y for _, y in pares) / len(pares),
                                   dif_pareada_pct=sum(dif) / len(dif), pior=pos, igual=len(dif) - pos - neg, melhor=neg,
                                   p_sinal=_sinais(pos, neg)))
        if not linhas:
            print(f"{obj}: nada em {SAIDA / obj} ainda")
            continue
        print(f"\nPX-EO/6 {obj}: procedimento forcado x escolha do detector (campanha), {a.runs} runs pareados por semente")
        print(f"  {'inst':>5} {'detectado':<10}{'forcado':<10}{'n':>3}{'S* sel':>8}{'S* forc':>8}{'med sel':>10}{'med forc':>10}{'dif par%':>10}{'+/=/-':>9}{'p':>8}")
        for r in linhas:
            print(f"  {r['instancia']:>5} {r['detectado']:<10}{r['forcado']:<10}{r['n']:>3}{r['s_seletor']:>8}{r['s_forcado']:>8}"
                  f"{r['media_seletor']:>10.1f}{r['media_forcado']:>10.1f}{r['dif_pareada_pct']:>+10.3f}"
                  f"{str(r['pior']) + '/' + str(r['igual']) + '/' + str(r['melhor']):>9}{r['p_sinal']:>8.3f}")
        SAIDA.mkdir(parents=True, exist_ok=True)
        with (SAIDA / f"ablation_modes_{obj}.csv").open("w", newline="", encoding="utf-8") as h:
            w = csv.DictWriter(h, fieldnames=list(linhas[0])); w.writeheader(); w.writerows(linhas)
        print(f"  escrito: {SAIDA / f'ablation_modes_{obj}.csv'}")
        _mostra_e_grava(obj, _resumo(obj, linhas, A))
    return 0


def main(argv=None) -> int:
    """Command-line entry point."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--preflight", action="store_true")
    ap.add_argument("--roda", action="store_true")
    ap.add_argument("--relatorio", action="store_true")
    ap.add_argument("--resumo", action="store_true", help="rebuild the summary CSVs from the per-instance CSVs")
    ap.add_argument("--obj", choices=["fmax", "tft", "both"], default="both")
    ap.add_argument("--runs", type=int, default=3, help="runs per instance and forced mode, paired with campaign runs 1..runs")
    ap.add_argument("--workers", type=int, default=16)
    ap.add_argument("--arms", default="", help="comma-separated subset of the forced modes (default: all not chosen)")
    a = ap.parse_args(argv)
    if a.preflight:
        return preflight(a)
    if a.roda:
        return roda(a)
    if a.relatorio:
        return relatorio(a)
    if a.resumo:
        return resumo_csv(a)
    ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
