#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Aggregates the SSP-NPM-II campaign of PX-EO and compares it with BRKGA+VND (Soares and Carvalho, 2024).

Every run is re-evaluated (fable_eval.evaluate) before it is counted. Output: protocol check, the group table
(S* = mean of per-instance best values, mu = mean of all runs, against the BRKGA+VND group values), the per-instance
comparison with the published BRKGA+VND runs (best values and means: mean relative difference with a percentile
bootstrap interval over instances, median, counts and exact sign test), the time ratio (BRKGA+VND seconds over the
PX-EO allowance) and the equality with the union bound by density.

    python gera_tabela_setII.py --obj fmax [--json]
    python gera_tabela_setII.py --obj tft  [--json]
"""
from __future__ import annotations

import argparse, csv, json, math, os, random, re, statistics, sys
from pathlib import Path

AQUI = os.path.dirname(os.path.abspath(__file__))
PAI = os.path.dirname(AQUI)
for _p in (PAI, AQUI):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from paths import INST_II, BRKGA_CSV, NPM_DIR
from fable_eval import parse, evaluate, ktns_insertions
from campanha_setII import GRUPO_FMAX, GRUPO_TFT, BRKGA_BEST, BRKGA_MEAN, BRKGA_SECONDS, ALLOWANCE, classe, semente_run
from campanha_final import (CAMPOS, WORKERS_PROTOCOLO, RUNS_PROTOCOLO, orcamento, out_dir)
from campaign_common import load_valid_json

CLASSES = [(4, 40, 60), (4, 40, 120), (4, 60, 60), (4, 60, 120), (6, 80, 120), (6, 120, 120)]


def celula(nome: str):
    """Return the (switch-time, density) cell of an instance name."""
    return tuple(re.search(r"sw=(\w)_dens=(\w)", nome).groups())


def carrega_calmels(obj: str):
    """Read Calmels' ILS reference values for Set-II, if available."""
    out = {}
    p = os.path.join(NPM_DIR, "reference_calmels_setii.csv")
    for r in csv.DictReader(open(p, encoding="utf-8"), delimiter=";"):
        c = (int(r["m"]), int(r["j"]), int(r["t"]))
        out[c] = dict(best=float(r["best_" + obj]), p1=float(r["p1_" + obj]),
                      p2=float(r["p2_" + obj]), p3=float(r["p3_" + obj]))
    return out


def carrega_resultados(dirp: Path, algo: str, obj: str):
    """Read the run records of a campaign and count damaged, foreign and duplicate files."""
    R, aviso = {}, dict(danificados=0, outro_obj=0, outro_algo=0, duplicados=0, arquivos=0,
                        erros=0, manifesto=None)
    if not dirp.is_dir():
        return R, aviso
    aviso["erros"] = len(list(dirp.glob(f"{algo}_*.json.erro")))
    man = dirp / f"protocol_{algo}.json"
    if man.exists():
        try:
            aviso["manifesto"] = json.loads(man.read_text(encoding="utf-8")).get("hash")
        except ValueError:
            aviso["manifesto"] = None
    for path in sorted(dirp.glob(f"{algo}_*.json")):
        if path.name.startswith("protocol"):
            continue
        aviso["arquivos"] += 1
        r = load_valid_json(path, CAMPOS)
        if r is None:
            aviso["danificados"] += 1
            continue
        if r["objective"] != obj:
            aviso["outro_obj"] += 1
            continue
        if r.get("algo", algo) != algo:
            aviso["outro_algo"] += 1
            continue
        d = R.setdefault(r["instance"], {})
        if r["run"] in d:
            aviso["duplicados"] += 1
            continue
        d[r["run"]] = r
    return R, aviso


def justeza(inst, seqs):
    """Count prefixes and machines of a schedule that attain the cumulative union bound."""
    pj = pt = mj = mt = 0
    for k, seq in enumerate(seqs):
        if not seq:
            continue
        ins = ktns_insertions(seq, inst["tools"], inst["cap"][k])
        U = set(); I = 0; todos = True
        for i, j in enumerate(seq):
            U |= inst["tools"][j]; I += ins[i]
            pt += 1
            if I == max(0, len(U) - inst["cap"][k]):
                pj += 1
            else:
                todos = False
        mt += 1; mj += int(todos)
    return pj, pt, mj, mt


def verifica(R, obj: str):
    """Re-evaluate every recorded schedule with fable_eval and count agreements."""
    ok = tot = sem_arquivo = 0
    cache = {}
    for nome, runs in R.items():
        caminho = os.path.join(INST_II, nome)
        if nome not in cache:
            cache[nome] = parse(caminho) if os.path.exists(caminho) else None
        inst = cache[nome]
        for u, r in runs.items():
            tot += 1
            if inst is None:
                sem_arquivo += 1
                r["_verificada"] = False
                continue
            ev = evaluate(inst, r["sequence"])
            assert ev[obj] == r["value"], ("valor gravado nao reproduz", nome, u, ev, r["value"])
            if "all" in r:
                assert ev == r["all"], ("tripla gravada nao reproduz", nome, u, ev, r["all"])
            r["_verificada"] = True
            r["_justeza"] = justeza(inst, r["sequence"])
            ok += 1
    return dict(total=tot, verificadas=ok, sem_arquivo=sem_arquivo)


def protocolo(R, obj: str, manifesto=None):
    """Check that budgets, seeds, source hashes and procedures agree with the protocol manifest."""
    workers = {}
    orc_dif = seed_dif = hash_dif = modo_dif = 0
    hashes = set(); mestras = set()
    ov = []
    nominal = parede = 0.0
    modos = {}
    for nome, runs in R.items():
        for u, r in runs.items():
            workers[r.get("workers")] = workers.get(r.get("workers"), 0) + 1
            if abs(float(r["requested_budget"]) - orcamento(obj, nome)) > 1e-6:
                orc_dif += 1
            if "master_seed" in r:
                mestras.add(r["master_seed"])
                if r["seed"] != semente_run(r["master_seed"], u):
                    seed_dif += 1
            hashes.add(r.get("protocol_hash"))
            if manifesto is not None and r.get("protocol_hash") != manifesto:
                hash_dif += 1
            ov.append(float(r["overrun_pct"]))
            nominal += float(r["requested_budget"])
            parede += float(r["wall_seconds"])
        ms = {r.get("mode") for r in runs.values()}
        if len(ms) > 1:
            modo_dif += 1
        m0 = next(iter(runs.values())).get("mode")
        modos[m0] = modos.get(m0, 0) + 1
    return dict(workers=workers, workers_fora=sum(v for k, v in workers.items() if k != WORKERS_PROTOCOLO),
                orcamento_dif=orc_dif, seed_dif=seed_dif, hashes=sorted(str(h) for h in hashes),
                hash_dif=hash_dif, modo_dif=modo_dif, mestras=sorted(mestras),
                estouro_medio=statistics.mean(ov) if ov else None, estouro_max=max(ov) if ov else None,
                acima=sum(1 for x in ov if x > 0), execucoes=len(ov),
                horas_nominal=nominal / 3600.0, horas_parede=parede / 3600.0, modos=modos)



def carrega_brkga(obj: str):
    """Read the per-instance values of the BRKGA+VND repository for Set-II."""
    out = {}
    with open(BRKGA_CSV, encoding="utf-8") as fh:
        for r in csv.DictReader(fh, delimiter=";"):
            if r["objetivo"] == obj and r["conjunto"] == "II":
                out[r["instancia"]] = (float(r["brkga_best"]), float(r["brkga_media"]), float(r["brkga_tempo"]))
    return out


def gap(a: float, b: float) -> float:
    """Percentage difference of a over b."""
    return 100.0 * (a - b) / b


def sinais(pos: int, neg: int) -> float:
    """Exact two-sided sign test p-value."""
    n = pos + neg
    if n == 0:
        return 1.0
    k = min(pos, neg)
    return min(1.0, 2 * sum(math.comb(n, j) for j in range(k + 1)) / (1 << n))


def boot(xs, reps=10000, seed=20260910):
    """Percentile bootstrap 95% interval of a mean."""
    rng = random.Random(seed); n = len(xs)
    ms = sorted(sum(rng.choice(xs) for _ in range(n)) / n for _ in range(reps))
    return ms[int(0.025 * reps)], ms[int(0.975 * reps) - 1]


def resumo_dif(d):
    """Summarize a list of differences: mean, interval and counts lower and higher."""
    lo, hi = boot(d)
    w, l = sum(x < 0 for x in d), sum(x > 0 for x in d)
    return dict(n=len(d), media=statistics.mean(d), ic95=[lo, hi], mediana=statistics.median(d), melhor=w,
                igual=len(d) - w - l, pior=l, p_sinais=sinais(w, l), min=min(d), max=max(d))


def agrega(R, BR, CAL, obj: str):
    """Aggregate the campaign by group and cell and compare with the reference values."""
    tab = GRUPO_FMAX if obj == "fmax" else GRUPO_TFT
    grupos = []
    for c in CLASSES:
        nomes = [n for n in R if classe(n) == c]
        if not nomes:
            continue
        best = [min(r["value"] for r in R[n].values()) for n in nomes]
        todos = [r["value"] for n in nomes for r in R[n].values()]
        g = tab[c]; s, mu = statistics.mean(best), statistics.mean(todos)
        grupos.append(dict(classe=list(c), instancias=len(nomes), runs=len(todos), s=s, mu=mu, brkga_s=g[BRKGA_BEST],
                           brkga_mu=g[BRKGA_MEAN], gap_s=gap(s, g[BRKGA_BEST]), gap_mu=gap(mu, g[BRKGA_MEAN]),
                           brkga_seconds=g[BRKGA_SECONDS], allowance=g[ALLOWANCE], time_ratio=g[BRKGA_SECONDS] / g[ALLOWANCE],
                           calmels_best=(CAL.get(c) or {}).get("best")))
    db, dm, dens = [], [], {"s": [], "d": []}
    just = {"s": [0, 0, 0, 0], "d": [0, 0, 0, 0]}
    for n, runs in R.items():
        if n not in BR:
            continue
        b = min(r["value"] for r in runs.values()); m = statistics.mean(r["value"] for r in runs.values())
        db.append(gap(b, BR[n][0])); dm.append(gap(m, BR[n][1]))
        d = celula(n)[1]; dens[d].append(db[-1])
        melhor = min(runs.values(), key=lambda r: (r["value"], r["run"]))
        if "_justeza" in melhor:
            for i in range(4):
                just[d][i] += melhor["_justeza"][i]
    por_dens = {d: dict(instancias=len(v), gap_best=statistics.mean(v) if v else None,
                        prefixos=just[d][1], prefixos_justos_pct=100.0 * just[d][0] / just[d][1] if just[d][1] else None,
                        maquinas=just[d][3], maquinas_justas_pct=100.0 * just[d][2] / just[d][3] if just[d][3] else None)
                for d, v in dens.items()}
    tot_b = sum(g["brkga_seconds"] * g["runs"] for g in grupos); tot_a = sum(g["allowance"] * g["runs"] for g in grupos)
    return dict(objetivo=obj, grupos=grupos, media_gap_s=statistics.mean(g["gap_s"] for g in grupos),
                media_gap_mu=statistics.mean(g["gap_mu"] for g in grupos), por_instancia_best=resumo_dif(db),
                por_instancia_media=resumo_dif(dm), por_densidade=por_dens,
                razao_tempo_total=tot_b / tot_a, razao_tempo_media_grupos=statistics.mean(g["time_ratio"] for g in grupos))


def main():
    """Command-line entry point: check, aggregate and print the Set-II tables."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--obj", required=True, choices=["fmax", "tft"])
    ap.add_argument("--algo", default="px-eo6", help="solver label in the file names")
    ap.add_argument("--dir", default=None, help="folder of the run JSONs (default: results/npm/ssp-npm-set-ii/full_16w_minipc/<makespan|tft>)")
    ap.add_argument("--json", action="store_true", help="print the aggregates as JSON")
    a = ap.parse_args()
    dirp = Path(a.dir) if a.dir else out_dir(a.obj, "", "II")
    R, aviso = carrega_resultados(dirp, a.algo, a.obj)
    if not R:
        raise SystemExit(f"no run under {dirp}")
    ver = verifica(R, a.obj)
    prot = protocolo(R, a.obj, aviso["manifesto"])
    A = agrega(R, carrega_brkga(a.obj), carrega_calmels(a.obj), a.obj)
    if a.json:
        print(json.dumps(dict(arquivos=aviso, verificacao=ver, protocolo=prot, agregados=A), indent=1, default=str))
        return
    print(f"{a.obj}: {ver['verificadas']} of {ver['total']} runs re-evaluated; {len(R)} instances; workers {prot['workers']}; "
          f"allowance mismatches {prot['orcamento_dif']}, seed mismatches {prot['seed_dif']}")
    print(f"elapsed over allowance: mean {prot['estouro_medio']:+.2f}%, max {prot['estouro_max']:+.2f}%, {prot['acima']} of {prot['execucoes']} runs above; "
          f"{prot['horas_parede']:.1f} h of wall clock; procedures {prot['modos']}")
    print(f"\n{'m  n   l':<12}{'BRKGA S*':>10}{'BRKGA mu':>10}{'PX-EO S*':>10}{'PX-EO mu':>10}{'dS* %':>8}{'dmu %':>8}{'BRKGA s':>9}{'allow. s':>9}{'ratio':>7}")
    for g in A["grupos"]:
        c = g["classe"]
        print(f"{c[0]:<3}{c[1]:<4}{c[2]:<5}{g['brkga_s']:>10.2f}{g['brkga_mu']:>10.2f}{g['s']:>10.2f}{g['mu']:>10.2f}{g['gap_s']:>+8.3f}{g['gap_mu']:>+8.3f}"
              f"{g['brkga_seconds']:>9.1f}{g['allowance']:>9.1f}{g['time_ratio']:>7.1f}")
    print(f"mean group difference: S* {A['media_gap_s']:+.3f}%, mu {A['media_gap_mu']:+.3f}%; BRKGA+VND time over PX-EO allowance: "
          f"{A['razao_tempo_total']:.2f}x in total, {A['razao_tempo_media_grupos']:.2f}x mean of the groups")
    for nome, k in (("best values", "por_instancia_best"), ("means", "por_instancia_media")):
        r = A[k]
        print(f"per instance, {nome}: mean {r['media']:+.3f}% [{r['ic95'][0]:+.3f}, {r['ic95'][1]:+.3f}], median {r['mediana']:+.3f}%, "
              f"better/equal/worse {r['melhor']}/{r['igual']}/{r['pior']}, sign test p = {r['p_sinais']:.2e}, range [{r['min']:+.2f}, {r['max']:+.2f}]%")
    for d, r in A["por_densidade"].items():
        if not r["instancias"] or not r["prefixos"]:
            continue
        print(f"density {d}: {r['instancias']} instances, tight prefixes {r['prefixos_justos_pct']:.1f}% of {r['prefixos']}, "
              f"tight machines {r['maquinas_justas_pct']:.1f}% of {r['maquinas']}, mean difference of best values {r['gap_best']:+.3f}%")


if __name__ == "__main__":
    main()
