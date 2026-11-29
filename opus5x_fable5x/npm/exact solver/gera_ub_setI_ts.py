"""Upper bounds for the tool-switch objective of SSP-NPM-I from the schedules proved for makespan and
TFT.

Evaluates the tool switches of every proved makespan and TFT schedule, keeps the
smaller per instance and writes reference/setI_ub_ts_agendas.json.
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

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
from fable_eval import parse, evaluate
from paths import INST_I

from paths import RESULTS as RES, MATH_MODEL as _MATH
REF = os.path.join(AQUI, "reference")
CALMELS = os.path.join(_MATH, "results_math_ts.csv")


def agendas_provadas(obj: str) -> dict:
    """Read the proved schedules of an objective from the final results file."""
    caminho = os.path.join(RES, f"setI_{obj}_final.jsonl")
    if not os.path.exists(caminho):
        raise SystemExit(f"ausente: {caminho} (rode a campanha exata de {obj})")
    out = {}
    for linha in open(caminho, encoding="utf-8"):
        if not linha.strip():
            continue
        d = json.loads(linha)
        if d.get("status") == "OPT" and d.get("sequence"):
            out[d["instance"]] = d["sequence"]
    return out


def calmels() -> dict:
    """Read Calmels' MILP tool-switch values and times per instance, if available."""
    if not os.path.exists(CALMELS):
        return {}
    return {int(r["instance"]): (int(float(r["ts"].replace(",", "."))),
                                 float(r["time(s)"].replace(",", ".")))
            for r in csv.DictReader(open(CALMELS, encoding="utf-8"),
                                    delimiter=";")}


def main(argv=None) -> int:
    """Command-line entry point: evaluate the proved schedules under TS and write the upper-bound file.
    """
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--saida", default=os.path.join(REF, "setI_ub_ts_agendas.json"))
    ap.add_argument("--conferir-so", action="store_true",
                    help="calcula e confere, sem gravar")
    a = ap.parse_args(argv)

    A = {o: agendas_provadas(o) for o in ("fmax", "tft")}
    print(f"agendas provadas arquivadas: fmax {len(A['fmax'])}, tft {len(A['tft'])}")

    nome = {int(re.match(r"ins(\d+)_", os.path.basename(p)).group(1)): p
            for p in glob.glob(os.path.join(INST_I, "ins*.csv"))}
    if len(nome) != 160:
        raise SystemExit(f"esperava 160 instancias em {INST_I}, achei {len(nome)}")

    cal = calmels()
    ub, detalhe, violacoes, folgas = {}, {}, [], []
    for i in sorted(nome):
        inst = parse(nome[i])
        cand = {}
        for o in ("fmax", "tft"):
            if i in A[o]:
                cand[o] = evaluate(inst, A[o][i])["ts"]
        if not cand:
            raise SystemExit(f"ins{i}: nenhuma agenda provada -- cota impossivel")
        origem = min(cand, key=lambda o: cand[o])
        ub[i] = cand[origem]
        detalhe[i] = {"value": cand[origem], "origem": f"agenda otima de {origem}",
                      "ts_fmax": cand.get("fmax"), "ts_tft": cand.get("tft")}
        if i in cal:
            c, t = cal[i]
            if t < 3600:
                folgas.append(ub[i] - c)
                if ub[i] < c:
                    violacoes.append((i, ub[i], c))

    print(f"cota construida para {len(ub)} instancias; faixa "
          f"{min(ub.values())}..{max(ub.values())}")
    if violacoes:
        raise SystemExit(
            "FALHA: cota abaixo de otimo provado pela Calmels em "
            f"{len(violacoes)} instancias: {violacoes[:5]}\n"
            "Isso significa que o nosso ts e o dela NAO sao a mesma grandeza. "
            "Nao gravei nada.")
    if folgas:
        print(f"confronto com as {len(folgas)} que a Calmels prova em <3600 s: "
              f"0 violacoes; folga mediana {statistics.median(folgas):.1f}, "
              f"min {min(folgas)}, max {max(folgas)}")
    else:
        print("aviso: sem valores da Calmels para conferir")

    if a.conferir_so:
        print("--conferir-so: nada gravado")
        return 0
    with open(a.saida, "w", encoding="utf-8") as h:
        json.dump({str(k): detalhe[k] for k in sorted(detalhe)}, h, indent=1,
                  ensure_ascii=False)
    print(a.saida)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
