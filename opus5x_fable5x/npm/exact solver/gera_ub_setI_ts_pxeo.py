"""Upper bounds for the tool-switch objective of SSP-NPM-I from PX-EO runs under the TS objective.
"""
from __future__ import annotations

import argparse
import csv
import glob
import json
import os
import re
import statistics
import sys
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
sys.path.insert(0, os.path.join(AQUI, "..", "heuristic solver"))
from fable_eval import parse, evaluate
from paths import INST_I

RES = os.path.join(AQUI, "reference")
from paths import MATH_MODEL as _MATH
CALMELS = os.path.join(_MATH, "results_math_ts.csv")


def instancias():
    """Map each SSP-NPM-I instance number to its file."""
    fora = {}
    for p in glob.glob(os.path.join(INST_I, "ins*.csv")):
        i = int(re.match(r"ins(\d+)_", os.path.basename(p)).group(1))
        fora[i] = p
    return fora


def calmels():
    """Read Calmels' MILP tool-switch values and times per instance, if available."""
    if not os.path.exists(CALMELS):
        return {}
    return {int(r["instance"]): (int(float(r["ts"].replace(",", "."))),
                                 float(r["time(s)"].replace(",", ".")))
            for r in csv.DictReader(open(CALMELS, encoding="utf-8"), delimiter=";")}


def main(argv=None) -> int:
    """Command-line entry point: run PX-EO under TS and write setI_ub_ts_pxeo.json."""
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ids", default="todas")
    ap.add_argument("--runs", type=int, default=2,
                    help="execucoes por instancia; a cota e' a melhor delas")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--tempo", type=float, default=None,
                    help="sobrescreve o orcamento por instancia (segundos)")
    ap.add_argument("--saida", default=os.path.join(RES, "setI_ub_ts_pxeo.json"))
    ap.add_argument("--semente", type=int, default=20260925)
    a = ap.parse_args(argv)

    from campanha_final import orcamento
    from pxeo6 import run_parallel

    INST = instancias()
    if a.ids == "todas":
        ids = sorted(INST)
    elif "-" in a.ids:
        lo, hi = (int(x) for x in a.ids.split("-")); ids = list(range(lo, hi + 1))
    else:
        ids = [int(x) for x in a.ids.split(",")]

    base = {}
    agendas = os.path.join(RES, "setI_ub_ts_agendas.json")
    if os.path.exists(agendas):
        base = {int(k): v["value"] for k, v in
                json.load(open(agendas, encoding="utf-8")).items()}
        print(f"rede de seguranca: cota das agendas, {len(base)} instancias")

    cal = calmels()
    saida, folgas, piores = {}, [], []
    t_ini = time.time()
    for n, i in enumerate(ids, 1):
        caminho = INST[i]
        nome = os.path.basename(caminho)
        orc = a.tempo if a.tempo else orcamento("ts", nome, conj="I")
        inst = parse(caminho)
        melhor, melhor_seq = None, None
        for u in range(1, a.runs + 1):
            val, seqs, _ = run_parallel(caminho, "ts", orc, a.workers,
                                        a.semente + u, verbose=False)
            ev = evaluate(inst, seqs)
            if ev["ts"] != val:
                raise SystemExit(f"ins{i}: PX-EO devolveu {val}, reavaliacao deu "
                                 f"{ev['ts']} -- nao gravei nada")
            if melhor is None or ev["ts"] < melhor:
                melhor, melhor_seq = ev["ts"], seqs
        origem = "PX-EO"
        if i in base and base[i] < melhor:
            melhor, origem = base[i], "agenda arquivada (PX-EO nao melhorou)"
        saida[i] = {"value": melhor, "origem": origem,
                    "orcamento_s": round(orc, 2), "runs": a.runs}
        marca = ""
        if i in cal:
            d = melhor - cal[i][0]
            folgas.append(d)
            if d > 0:
                piores.append((i, melhor, cal[i][0]))
            marca = f"   Calmels {cal[i][0]}{'' if d == 0 else f' (folga {d:+d})'}"
            if melhor < cal[i][0] and cal[i][1] < 3600:
                marca += "  <-- ABAIXO de um otimo provado dela"
        print(f"  ins{i:>3}: ts <= {melhor:>2}  ({orc:5.1f}s x {a.runs}){marca}", flush=True)

    dt = time.time() - t_ini
    print(f"\n{len(ids)} instancias em {dt/60:.1f} min")
    if folgas:
        print(f"folga sobre os valores da Calmels: mediana "
              f"{statistics.median(folgas):.1f}, min {min(folgas)}, max {max(folgas)}, "
              f"iguais {sum(1 for x in folgas if x == 0)} de {len(folgas)}")
    if a.ids == "todas":
        json.dump({str(k): saida[k] for k in sorted(saida)},
                  open(a.saida, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
        print(a.saida)
    else:
        print("(sonda: nada gravado -- use sem --ids para gerar o arquivo)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
