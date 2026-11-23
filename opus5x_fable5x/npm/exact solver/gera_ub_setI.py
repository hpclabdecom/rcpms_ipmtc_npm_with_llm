#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations
import argparse, glob, json, os, re, sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
from fable_eval import parse, evaluate
from paths import INST_I

from paths import ROOT as _ROOT
CAMPANHA = os.path.join(_ROOT, "results", "npm", "ssp-npm-set-i")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--obj", required=True, choices=["fmax", "tft"])
    ap.add_argument("--dir", default=None)
    a = ap.parse_args()
    d = a.dir or os.path.join(CAMPANHA, "heuristic_16w_minipc", a.obj)
    if not os.path.isdir(d):
        d = os.path.join(CAMPANHA, "heuristic_16w_minipc", "makespan" if a.obj == "fmax" else a.obj)
    if not os.path.isdir(d):
        raise SystemExit("campanha heuristica nao encontrada: %s" % d)
    melhor = {}
    for p in glob.glob(os.path.join(d, "px-eo6_*.json")):
        r = json.load(open(p, encoding="utf-8"))
        i = int(re.match(r"ins(\d+)_", r["instance"]).group(1))
        if i not in melhor or r["value"] < melhor[i]["value"]:
            melhor[i] = dict(value=int(r["value"]), sequence=r["sequence"], instancia=r["instance"])
    if len(melhor) != 160:
        print("AVISO: %d instancias, esperava 160" % len(melhor))
    ruim = 0
    for i, x in sorted(melhor.items()):
        inst = parse(os.path.join(INST_I, x["instancia"]))
        ev = evaluate(inst, x["sequence"])
        if ev[a.obj] != x["value"]:
            print("  !! ins%d: sequencia vale %d, registro diz %d" % (i, ev[a.obj], x["value"])); ruim += 1
        x["all"] = ev
    if ruim:
        raise SystemExit("%d cota(s) nao conferem -- nada gravado" % ruim)
    saida = os.path.join(AQUI, "reference", "setI_ub_%s_heur.json" % a.obj)
    payload = {str(i): dict(value=x["value"], sequence=x["sequence"]) for i, x in sorted(melhor.items())}
    json.dump(payload, open(saida, "w", encoding="utf-8"), indent=1)
    print("%d cotas gravadas em %s (todas re-avaliadas e conferidas)" % (len(payload), saida))


if __name__ == "__main__":
    main()
