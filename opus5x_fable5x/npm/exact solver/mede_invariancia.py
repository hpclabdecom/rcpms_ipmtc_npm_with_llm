#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Equality with the cumulative union bound in SSP-NPM schedules.

For every machine sequence of a set of schedules (proved Set-I optima or best Set-II
runs), counts the job prefixes whose cumulative KTNS insertions equal (|U(X_i)| - C_k)+
and the machines on which every prefix attains it. Produces the relaxation-equality
table of the supplement.
"""
from __future__ import annotations
import argparse, csv, glob, json, math, os, re, statistics as st, sys
from collections import defaultdict

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
from fable_eval import parse, ktns_insertions
from paths import INST_I, INST_II, RESULTS, ROOT

CACHE = {}


def inst(caminho):
    """Parse an instance with a cache."""
    if caminho not in CACHE: CACHE[caminho] = parse(caminho)
    return CACHE[caminho]


def mede_maquina(ins_dict, k, seq):
    """Return the tight-prefix counts of one machine sequence, or None for sequences of fewer than two
    jobs.
    """
    if len(seq) < 2:
        return None
    tools, cap = ins_dict["tools"], ins_dict["cap"][k]
    ins = ktns_insertions(seq, tools, cap)
    U = set(); acum = 0; justos = 0; folga = 0
    for i, jb in enumerate(seq):
        U |= tools[jb]; acum += ins[i]
        cota = max(0, len(U) - cap)
        if acum == cota: justos += 1
        folga += acum - cota
    cota_final = max(0, len(U) - cap)
    return (len(seq), sum(ins) == cota_final, justos / len(seq), folga)


def solucoes(fonte, tag=""):
    """Yield the schedules of a source: proved Set-I optima or best Set-II runs."""
    if fonte == "exato":
        for obj in ("fmax", "tft"):
            f = os.path.join(RESULTS,
                             "setI_%s%s.jsonl" % (obj, "_" + tag if tag else ""))
            if not tag and not os.path.exists(f):
                alt = os.path.join(RESULTS,
                                   "setI_%s_final.jsonl" % obj)
                if os.path.exists(alt):
                    f = alt
            for linha in open(f, encoding="utf-8"):
                d = json.loads(linha)
                if not d.get("sequence"): continue
                nome = [os.path.basename(p) for p in glob.glob(os.path.join(INST_I, "ins%d_*.csv" % d["instance"]))]
                if not nome: continue
                yield nome[0], os.path.join(INST_I, nome[0]), d["sequence"], obj
    else:
        raiz = os.path.join(ROOT, "results", "npm", "ssp-npm-set-ii", "full_16w_minipc")
        base = INST_I if fonte == "setI" else INST_II
        for obj in ("fmax", "tft"):
            if fonte == "setI":
                d = os.path.join(ROOT, "results", "npm", "ssp-npm-set-i", "heuristic_16w_minipc", obj)
                if not os.path.isdir(d):
                    d = os.path.join(ROOT, "results", "npm", "ssp-npm-set-i", "heuristic_16w_minipc", "makespan" if obj == "fmax" else obj)
            else:
                d = os.path.join(raiz, "makespan" if obj == "fmax" else obj)
            for p in sorted(glob.glob(os.path.join(d, "*_r1.json"))):
                r = json.load(open(p, encoding="utf-8"))
                if not r.get("sequence"): continue
                yield r["instance"], os.path.join(base, r["instance"]), r["sequence"], obj


def main():
    """Command-line entry point: aggregate the counts by density and write the CSV."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fonte", required=True, choices=["exato", "setI", "setII"])
    ap.add_argument("--tag", default="", help="sufixo dos arquivos do exato (ex.: p16 le setI_<obj>_p16.jsonl)")
    ap.add_argument("--csv", default=None)
    a = ap.parse_args()
    linhas = []
    for nome, caminho, seqs, obj in solucoes(a.fonte, a.tag):
        if not os.path.exists(caminho): continue
        d = inst(caminho)
        for k, seq in enumerate(seqs):
            r = mede_maquina(d, k, seq)
            if r is None: continue
            nj, justa, frac, folga = r
            linhas.append(dict(instancia=nome, objetivo=obj, maquina=k, jobs=nj,
                               cap=d["cap"][k], ferramentas=d["t"], maquinas=d["m"],
                               uniao_justa=int(justa), frac_prefixos=frac, folga=folga))
    if not linhas:
        raise SystemExit("nenhuma solucao encontrada para --fonte %s" % a.fonte)
    print("fonte: %s | %d maquinas medidas em %d solucoes"
          % (a.fonte, len(linhas), len({(x["instancia"], x["objetivo"]) for x in linhas})))
    for obj in ("fmax", "tft"):
        v = [x for x in linhas if x["objetivo"] == obj]
        if not v: continue
        print()
        print("-- %s: %d maquinas | uniao-justa em %d (%.1f%%) | prefixos justos: %.1f%% em media"
              % (obj, len(v), sum(x["uniao_justa"] for x in v),
                 100.0 * sum(x["uniao_justa"] for x in v) / len(v),
                 100.0 * st.mean([x["frac_prefixos"] for x in v])))
        B = defaultdict(list)
        for x in v: B[x["jobs"]].append(x)
        print("   %8s %7s %14s %16s" % ("jobs/maq", "maqs", "uniao-justa", "prefixos justos"))
        xs, ys = [], []
        for nj in sorted(B):
            w = B[nj]
            pj = 100.0 * sum(x["uniao_justa"] for x in w) / len(w)
            pp = 100.0 * st.mean([x["frac_prefixos"] for x in w])
            print("   %8d %7d %13.1f%% %15.1f%%" % (nj, len(w), pj, pp))
            xs.append(nj); ys.append(pj)
        if len(xs) > 2:
            n = len(xs); mx = sum(xs) / n; my = sum(ys) / n
            sx = math.sqrt(sum((p - mx) ** 2 for p in xs)); sy = math.sqrt(sum((q - my) ** 2 for q in ys))
            if sx and sy:
                print("   corr(uniao-justa, jobs por maquina) = %+.3f"
                      % (sum((p - mx) * (q - my) for p, q in zip(xs, ys)) / (sx * sy)))
    if a.csv:
        with open(a.csv, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(linhas[0])); w.writeheader(); w.writerows(linhas)
        print("\npor maquina gravado em %s" % a.csv)


if __name__ == "__main__":
    main()
