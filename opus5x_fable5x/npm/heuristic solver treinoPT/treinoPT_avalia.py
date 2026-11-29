"""Confirmatory runs of the PX-EO configuration re-read on the PT authors' subset.

Runs the re-read configuration (ALPHA0 = 0.418435) at the campaign allowance and with
the campaign seeds on the instances where it acts (the hybrid instances of our
development subset), pairs every run with the campaign run of the same instance and
seed, and reports the paired differences with a bootstrap interval and a sign test.
Output: results/npm/ssp-npm-set-ii/sensitivity/treinoPT_full_budget.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

HERE = Path(__file__).resolve().parent
RAIZ = HERE.parents[2]
SAIDA = RAIZ / "results" / "npm" / "ssp-npm-set-ii" / "sensitivity" / "treinoPT_full_budget"
ARVORES = {"publicado": HERE.parent / "heuristic solver",
           "treinoPT": HERE}
CFG = HERE / "config_treinoPT.json"
MESTRA = 20260910
OBJ = "fmax"

FILHO = r'''
import json, os, sys, time
arvore, inst_nome, obj, seed, tl, workers, alpha_esp, saida = sys.argv[1:9]
seed, tl, workers, alpha_esp = int(seed), float(tl), int(workers), float(alpha_esp)
sys.path.insert(0, arvore)
import pxeo3, pxeo6
from fable_eval import parse, evaluate
from paths import INST_II
for mod in (pxeo3, pxeo6):
    if os.path.realpath(os.path.dirname(mod.__file__)) != os.path.realpath(arvore):
        raise SystemExit("ARVORE ERRADA: %s veio de %s" % (mod.__name__, mod.__file__))
if abs(pxeo3.ALPHA0 - alpha_esp) > 1e-9:
    raise SystemExit("ALPHA0 %s, esperado %s" % (pxeo3.ALPHA0, alpha_esp))
caminho = os.path.join(INST_II, inst_nome)
modo = pxeo6.decide_mode(caminho, obj)
t0 = time.perf_counter()
val, seqs, evals = pxeo6.run_parallel(caminho, obj, tl, workers, seed=seed, verbose=False)
wall = time.perf_counter() - t0
inst = parse(caminho)
ev = evaluate(inst, seqs)
if ev[obj] != val:
    raise SystemExit("re-avaliacao divergiu: evaluate=%s solver=%s" % (ev, val))
reg = dict(conjunto="II", instance=inst_nome, objective=obj, value=int(val), all=ev,
           sequence=seqs, requested_budget=tl, budget_passed=tl, startup_correction=0.0,
           wall_seconds=round(wall, 2), workers=workers, seed=seed, master_seed=__MESTRA__,
           walker_seed_rule="10^4*r+w", evals=evals, mode=modo, motor="pxeo6",
           arvore=os.path.basename(os.path.realpath(arvore)), alpha0=pxeo3.ALPHA0,
           modulo=os.path.realpath(pxeo6.__file__),
           finished_at=time.strftime("%Y-%m-%d %H:%M:%S"))
tmp = saida + ".tmp"
open(tmp, "w", encoding="utf-8").write(json.dumps(reg, indent=1))
os.replace(tmp, saida)
print("%s %s" % (val, round(wall, 1)))
'''.replace("__MESTRA__", str(MESTRA))


ESCOPOS = {"amostra": "as `hybrid` da nossa amostra de desenvolvimento",
           "hybrid480": "as 40 `hybrid` das 480",
           "nossas48": "as 48 da nossa amostra de desenvolvimento"}


def alvos(escopo: str = "amostra") -> List[int]:
    """Return the instances of a scope where the re-read coefficient acts."""
    import csv
    reg = json.loads((HERE / "reference" / "regime_setII.json")
                     .read_text(encoding="utf-8"))
    hyb = sorted(int(k) for k, v in reg.items() if 1.05 < v["tight"] <= 1.40)
    if escopo == "hybrid480":
        return hyb
    with (RAIZ / "calibration_instances" / "npm" / "ssp-npm-set-ii" / "ours" / "manifest_npm_setII.csv").open(encoding="utf-8") as h:
        nosso = sorted({int(r["num"]) for r in csv.DictReader(h)})
    if escopo == "nossas48":
        return nosso
    return [i for i in hyb if i in nosso]


def _setup():
    """Import the campaign driver of the published tree and return its helpers."""
    p = str(ARVORES["publicado"])
    if p not in sys.path:
        sys.path.insert(0, p)
    import campanha_final as CF
    from campanha_setII import semente_run
    import glob
    nm = {int(re.match(r"ins(\d+)_", os.path.basename(x)).group(1)): os.path.basename(x)
          for x in glob.glob(os.path.join(CF.inst_dir("II"), "ins*.csv"))}
    return CF, semente_run, nm


def alphas() -> Dict[str, float]:
    """Read the published and re-read values of ALPHA0."""
    if not CFG.exists():
        raise SystemExit(f"ausente: {CFG} -- rode treinoPT_calibra.py --recalibra")
    novo = json.loads(CFG.read_text(encoding="utf-8"))["relidos"]["ALPHA0"]
    return {"publicado": 0.45, "treinoPT": round(float(novo), 6)}


CAMPANHA = RAIZ / "results" / "npm" / "ssp-npm-set-ii" / "full_16w_minipc" / "makespan"


def campanha_480(nome: str, u: int) -> Optional[int]:
    """Return the campaign makespan of an (instance, run), or None."""
    f = CAMPANHA / f"px-eo6_{nome[:-4]}_r{u}.json"
    if not f.exists():
        return None
    try:
        return json.loads(f.read_text(encoding="utf-8"))["value"]
    except Exception:
        return None


def arquivo(braco: str, nome: str, u: int) -> Path:
    """Return the record path of an (arm, instance, run)."""
    return SAIDA / braco / f"px-eo6_{nome[:-4]}_r{u}.json"


def _filtra(A, so: str):
    """Restrict the instances to a given list."""
    if not so:
        return A
    q = {int(x) for x in so.replace(" ", "").split(",") if x}
    fora = [i for i in A if i in q]
    faltam = q - set(A)
    if faltam:
        raise SystemExit(f"nao sao alvos: {sorted(faltam)} -- os alvos sao {A}")
    return fora


def preflight(runs: int, workers: int, so: str = "", escopo: str = "amostra",
              bracos: str = "ambos") -> int:
    """Check inputs and print the plan without running."""
    CF, semente_run, nm = _setup()
    A, al = _filtra(alvos(escopo), so), alphas()
    ok = True
    print(f"1. alvos ({ESCOPOS[escopo]}): {len(A)} instancias" + (f": {A}" if len(A) <= 8 else f" ({min(A)}..{max(A)})"))
    for b, d in ARVORES.items():
        existe = d.is_dir() and (d / "pxeo6.py").exists()
        print(f"2. arvore {b:<10} {d.relative_to(RAIZ)}  ALPHA0 esperado {al[b]:.6f}  "
              f"{'ok' if existe else 'AUSENTE'}")
        ok &= existe
    print("3. a arvore carrega o ALPHA0 esperado, em processo limpo:")
    for b, d in ARVORES.items():
        r = subprocess.run([sys.executable, "-c",
                            f"import sys;sys.path.insert(0,r'{d}');import pxeo3;"
                            f"print(pxeo3.ALPHA0, pxeo3.__file__)"],
                           capture_output=True, text=True)
        saida = r.stdout.strip()
        try:
            bate = abs(float(saida.split()[0]) - al[b]) < 1e-9 and str(d) in saida
        except Exception:
            bate = False
        print(f"   {b:<10} {saida or r.stderr.strip()[:60]}  {'ok' if bate else 'FALHA'}")
        ok &= bool(bate)
    total = 0.0
    n_br = 2 if bracos == "ambos" else 1
    print(f"4. {len(A)} alvos, escopo {escopo}, {n_br} braco(s); orcamentos do PT por classe:")
    for i in A:
        orc = CF.orcamento(OBJ, nm[i], conj="II")
        total += n_br * runs * orc
        if len(A) <= 8:
            print(f"   ins{i:<4} {nm[i][:34]:<34} {orc:>7.1f}s")
    if len(A) > 8:
        print(f"   (lista longa; {min(A)}..{max(A)})")
    print(f"5. custo: {n_br} braco(s) x {runs} execucoes x {len(A)} instancias = "
          f"{total / 3600:.1f} h")
    if bracos != "ambos":
        pron = sum(1 for i in A for u in range(1, runs + 1)
                   if campanha_480(nm[i], u) is not None)
        print(f"   controle vem da campanha das 480: {pron} de {len(A) * runs} execucoes "
              f"ja disponiveis em {CAMPANHA.relative_to(RAIZ)}")
        afer = [i for i in A if arquivo("publicado", nm[i], 1).exists()]
        print(f"   afericao de maquina possivel em {len(afer)} instancia(s) "
              f"(temos o braco publicado rodado aqui): {afer}")
    print(f"6. desconto de partida: 0.0 s, como a campanha das 480 "
          f"(campanha_final.py:220)")
    print(f"7. saida: {SAIDA.relative_to(RAIZ)} -- nao escreve em campanha nenhuma")
    print(f"\n{'PRONTO' if ok else 'NAO RODAR: conserte os itens acima'}")
    return 0 if ok else 1


def roda(runs: int, workers: int, ordem: str = "pareada", so: str = "",
         escopo: str = "amostra", bracos: str = "ambos") -> int:
    """Run the pending runs of the selected arms."""
    CF, semente_run, nm = _setup()
    A, al = _filtra(alvos(escopo), so), alphas()
    usar = list(ARVORES) if bracos == "ambos" else ["treinoPT"]
    for braco in usar:
        (SAIDA / braco).mkdir(parents=True, exist_ok=True)
    if ordem == "profunda":
        tarefas = [(u, i, b) for i in A for u in range(1, runs + 1) for b in usar]
    elif ordem == "por_instancia":
        tarefas = [(u, i, b) for i in A for b in usar for u in range(1, runs + 1)]
    else:
        tarefas = [(u, i, b) for u in range(1, runs + 1) for i in A for b in usar]
    for u, i, braco in tarefas:
        arv = ARVORES[braco]
        nome = nm[i]
        tl = CF.orcamento(OBJ, nome, conj="II")
        if True:
            if True:
                f = arquivo(braco, nome, u)
                if f.exists():
                    continue
                t0 = time.time()
                r = subprocess.run([sys.executable, "-c", FILHO, str(arv), nome, OBJ,
                                    str(semente_run(MESTRA, u)), str(tl), str(workers),
                                    repr(al[braco]), str(f)],
                                   capture_output=True, text=True)
                if r.returncode != 0:
                    print(f"  ins{i} {braco} r{u}: FALHOU\n{r.stdout}{r.stderr}")
                    return 1
                val = int(r.stdout.split()[0])
                outro = "treinoPT" if braco == "publicado" else "publicado"
                f2 = arquivo(outro, nome, u)
                par = ""
                v2 = None
                if f2.exists():
                    v2 = json.loads(f2.read_text(encoding="utf-8"))["value"]
                elif braco == "treinoPT" and bracos != "ambos":
                    v2 = campanha_480(nome, u)
                    if v2 is not None:
                        par = "  (controle: campanha)"
                if v2 is not None:
                    pub, tpt = (v2, val) if braco == "treinoPT" else (val, v2)
                    d = 100.0 * (tpt - pub) / pub
                    seta = "PIOR" if d > 1e-9 else ("melhor" if d < -1e-9 else "igual")
                    par += f"  ||  pub {pub}  treinoPT {tpt}  {d:+.3f}%  {seta}"
                    pos, neg, ig = 0, 0, 0
                    for w in range(1, runs + 1):
                        a2 = arquivo("treinoPT", nome, w)
                        x = _controle(nome, w, bracos)
                        if a2.exists() and x is not None:
                            y = json.loads(a2.read_text(encoding="utf-8"))["value"]
                            pos += y > x; neg += y < x; ig += y == x
                    par += f"  [placar ins{i}: {pos} pior / {ig} igual / {neg} melhor]"
                print(f"  ins{i:<4} {braco:<10} r{u:<3} {val:<7} "
                      f"({time.time() - t0:.0f}s){par}", flush=True)
    return relatorio(escopo, bracos)


def _controle(nome: str, u: int, bracos: str) -> Optional[int]:
    """Control value of (instance, run): the published tree run here when it exists, else the campaign of the 480."""
    f = arquivo("publicado", nome, u)
    if f.exists():
        return json.loads(f.read_text(encoding="utf-8"))["value"]
    if bracos != "ambos":
        return campanha_480(nome, u)
    return None


def _sinais(pos: int, neg: int) -> float:
    """Exact two-sided sign test on the non-zero paired differences (integer arithmetic)."""
    n = pos + neg
    if n == 0:
        return 1.0
    k = min(pos, neg)
    num = 2 * sum(_comb(n, j) for j in range(0, k + 1))
    return min(1.0, num / (1 << n))


def _bootstrap(xs: List[float], reps: int = 10000, seed: int = 20260910) -> Tuple[float, float]:
    """Percentile 95 % bootstrap CI of the mean of xs (resampling the instances)."""
    import random
    if len(xs) < 2:
        return (float("nan"), float("nan"))
    rng = random.Random(seed)
    n = len(xs)
    means = sorted(sum(rng.choice(xs) for _ in range(n)) / n for _ in range(reps))
    return (means[int(0.025 * reps)], means[int(0.975 * reps) - 1])


def relatorio(escopo: str = "amostra", bracos: str = "ambos") -> int:
    """Paired report of the treinoPT tree against the control (the published tree run here, else the campaign of the
    480 on the same machine, seeds and budget). Per instance: mode, S*, mean, paired difference, +/=/- and sign test;
    aggregates for the `hybrid` instances (where ALPHA0 acts), for the others (identical code path: a replicate that
    measures the reproducibility of the campaign on this machine) and for all, with a 95 % bootstrap CI over
    instances. Writes <saida>/treinoPT_vs_controle_<escopo>.csv."""
    import csv
    CF, _, nm = _setup()
    A = alvos(escopo)
    Q: Dict[int, Dict[int, int]] = {}
    modo: Dict[int, str] = {}
    prov = set()
    d = SAIDA / "treinoPT"
    if d.is_dir():
        for f in d.glob("px-eo6_*_r*.json"):
            r = json.loads(f.read_text(encoding="utf-8"))
            i = int(re.match(r"ins(\d+)_", r["instance"]).group(1))
            if i not in A:
                continue
            u = int(re.search(r"_r(\d+)\.json$", f.name).group(1))
            Q.setdefault(i, {})[u] = r["value"]
            modo[i] = r.get("mode", "?")
            prov.add((r.get("arvore"), r.get("alpha0")))
    if not Q:
        print(f"nada em {SAIDA / 'treinoPT'} ainda")
        return 0
    fonte = "arvore publicada rodada aqui" if (SAIDA / "publicado").is_dir() and bracos == "ambos" \
        else f"campanha das 480 ({CAMPANHA.relative_to(RAIZ)})"
    print(f"\npxeo6 publicado (ALPHA0 0.45) x recalibrado nas 48 do PT (ALPHA0 0.418435)")
    print(f"makespan, {ESCOPOS[escopo]}; controle = {fonte}; mesmas sementes, mesmo orcamento integral\n")
    print(f"  {'inst':>6} {'modo':<9}{'n':>3}{'S* ctr':>8}{'S* tPT':>8}{'dif S*%':>9}{'med ctr':>10}{'med tPT':>10}"
          f"{'dif par%':>10}{'+/=/-':>9}{'p sinal':>9}")
    linhas = []
    for i in A:
        if i not in Q:
            continue
        nome = nm[i]
        pares = [(u, _controle(nome, u, bracos), Q[i][u]) for u in sorted(Q[i])]
        pares = [(u, x, y) for u, x, y in pares if x is not None]
        if not pares:
            continue
        xs, ys = [x for _, x, _ in pares], [y for _, _, y in pares]
        dif = [100.0 * (y - x) / x for _, x, y in pares]
        pos, neg = sum(1 for v in dif if v > 0), sum(1 for v in dif if v < 0)
        ig = len(dif) - pos - neg
        p = _sinais(pos, neg)
        row = dict(instancia=i, modo=modo[i], n=len(pares), s_controle=min(xs), s_treinoPT=min(ys),
                   dif_s_pct=100.0 * (min(ys) - min(xs)) / min(xs), media_controle=sum(xs) / len(xs),
                   media_treinoPT=sum(ys) / len(ys), dif_pareada_pct=sum(dif) / len(dif),
                   pior=pos, igual=ig, melhor=neg, p_sinal=p)
        linhas.append(row)
        print(f"  {i:>6} {row['modo']:<9}{row['n']:>3}{row['s_controle']:>8}{row['s_treinoPT']:>8}"
              f"{row['dif_s_pct']:>+9.3f}{row['media_controle']:>10.1f}{row['media_treinoPT']:>10.1f}"
              f"{row['dif_pareada_pct']:>+10.3f}{f'{pos}/{ig}/{neg}':>9}{p:>9.4f}")
    print()
    grupos = [("hybrid (ALPHA0 acts)", [r for r in linhas if r["modo"] == "hybrid"]),
              ("other modes (identical code path: replicate)", [r for r in linhas if r["modo"] != "hybrid"]),
              ("all", linhas)]
    print(f"  {'group':<46}{'inst':>5}{'runs':>6}{'mean dif%':>11}{'95% CI (bootstrap)':>22}{'+/=/-':>12}{'p sinal':>9}")
    resumo = []
    for rot, L in grupos:
        if not L:
            continue
        ds = [r["dif_pareada_pct"] for r in L]
        m = sum(ds) / len(ds)
        lo, hi = _bootstrap(ds)
        pos, ig, neg = sum(r["pior"] for r in L), sum(r["igual"] for r in L), sum(r["melhor"] for r in L)
        p = _sinais(pos, neg)
        print(f"  {rot:<46}{len(L):>5}{pos + ig + neg:>6}{m:>+11.3f}{f'[{lo:+.3f}, {hi:+.3f}]':>22}"
              f"{f'{pos}/{ig}/{neg}':>12}{p:>9.4f}")
        resumo.append(dict(grupo=rot, instancias=len(L), runs=pos + ig + neg, media_dif_pct=m, ic95_inf=lo,
                           ic95_sup=hi, pior=pos, igual=ig, melhor=neg, p_sinal=p))
    print("\n  'dif' positivo = o recalibrado nas 48 do PT e' PIOR (makespan maior); '+/=/-' = execucoes pior / igual / melhor;")
    print("  p = teste exato dos sinais (bilateral) sobre as execucoes; IC = bootstrap percentil, 10 000 reamostragens das instancias.")
    print(f"  proveniencia gravada no braco treinoPT: {sorted(prov)}")
    out = SAIDA / f"treinoPT_vs_controle_{escopo}.csv"
    with out.open("w", newline="", encoding="utf-8") as h:
        w = csv.DictWriter(h, fieldnames=list(linhas[0])); w.writeheader(); w.writerows(linhas)
    out2 = SAIDA / f"treinoPT_vs_controle_{escopo}_resumo.csv"
    with out2.open("w", newline="", encoding="utf-8") as h:
        w = csv.DictWriter(h, fieldnames=list(resumo[0])); w.writeheader(); w.writerows(resumo)
    print(f"  escrito: {out}, {out2}")
    return 0


def _comb(n: int, k: int) -> int:
    """Binomial coefficient."""
    import math
    return math.comb(n, k)


def main(argv=None) -> int:
    """Command-line entry point."""
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--preflight", action="store_true")
    ap.add_argument("--roda", action="store_true")
    ap.add_argument("--relatorio", action="store_true")
    ap.add_argument("--runs", type=int, default=10)
    ap.add_argument("--workers", type=int, default=16)
    ap.add_argument("--ordem", choices=["pareada", "profunda", "por_instancia"],
                    default="pareada",
                    help="pareada: r1 das instancias nos dois bracos, depois r2...; "
                         "profunda: as dez pareadas de uma instancia, depois a proxima")
    ap.add_argument("--escopo", choices=["amostra", "hybrid480", "nossas48"], default="amostra",
                    help="amostra: as 4 `hybrid` das nossas 48; hybrid480: as 40 das 480; "
                         "nossas48: as 48 da nossa amostra de desenvolvimento")
    ap.add_argument("--bracos", choices=["ambos", "treinoPT"], default="ambos",
                    help="treinoPT: so' o braco recalibrado; o controle vem da campanha")
    ap.add_argument("--instancias", default="",
                    help="subconjunto dos alvos, ex.: 575,579 (padrao: as quatro)")
    a = ap.parse_args(argv)
    if a.preflight:
        return preflight(a.runs, a.workers, a.instancias, a.escopo, a.bracos)
    if a.roda:
        return roda(a.runs, a.workers, a.ordem, a.instancias, a.escopo, a.bracos)
    if a.relatorio:
        return relatorio(a.escopo, a.bracos)
    ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
