#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

import argparse, csv, glob, json, os, re, statistics, sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)

from fable_eval import parse, evaluate, tft_exact as tft_dp
from npmx import Kernel

from paths import INST_I, MATH_MODEL as MATH, BRKGA_CSV, RESULTS as RES

GRUPOS = []


def grupo(i: int) -> int:
    return (i - 1) // 20


def carrega_grupos():
    G = []
    for g in range(8):
        tr = set()
        for i in range(20 * g + 1, 20 * g + 21):
            nome = os.path.basename(caminho(i))
            tr.add(tuple(int(x) for x in re.findall(r"m=(\d+)_j=(\d+)_t=(\d+)", nome)[0]))
        assert len(tr) == 1, (g, tr)
        G.append(tr.pop())
    assert len(set(G)) == 8
    return G


def caminho(i: int) -> str:
    g = glob.glob(f"{INST_I}/ins{i}_*.csv")
    assert len(g) == 1, (i, g)
    return g[0]


def carrega_instancias():
    return {i: parse(caminho(i)) for i in range(1, 161)}


def consolida(padrao: str):
    out = {}
    for p in sorted(glob.glob(os.path.join(RES, padrao))):
        for l in open(p, encoding="utf-8"):
            if not l.strip():
                continue
            r = json.loads(l)
            i = r["instance"]
            prov = (r["status"] == "OPT")
            v = r.get("best") if r.get("best") is not None else r.get("ref")
            ant = out.get(i)
            if ant is None or (not ant[1] and prov):
                out[i] = (v, prov)
    return out


def carrega_sequencias(padrao: str):
    out = {}
    for p in sorted(glob.glob(os.path.join(RES, padrao))):
        for l in open(p, encoding="utf-8"):
            if not l.strip():
                continue
            r = json.loads(l)
            if r.get("sequence") and (r["status"] == "OPT" or r["instance"] not in out):
                out[r["instance"]] = r["sequence"]
    return out


LIMITE_PUB = 3600.0
TOL_PUB = 1.0


def carrega_milp(obj: str):
    out = {}
    for r in csv.DictReader(open(f"{MATH}/results_math_{obj}.csv", encoding="utf-8"), delimiter=";"):
        i = int(r["instance"])
        try:
            v = round(float(r[obj]))
        except (ValueError, TypeError):
            v = None
        try:
            t = float(r["time(s)"])
        except (ValueError, TypeError):
            t = float("inf")
        out[i] = (v, t < LIMITE_PUB - TOL_PUB, t)
    return out


def carrega_brkga():
    n2i = {os.path.basename(f): int(re.match(r"ins(\d+)_", os.path.basename(f)).group(1))
           for f in glob.glob(f"{INST_I}/ins*.csv")}
    out = {}
    for r in csv.DictReader(open(BRKGA_CSV, encoding="utf-8"), delimiter=";"):
        if r["conjunto"] != "I" or r["instancia"] not in n2i:
            continue
        out[(r["objetivo"], n2i[r["instancia"]])] = dict(
            brkga_best=round(float(r["brkga_best"])), brkga_media=float(r["brkga_media"]),
            brkga_tempo=float(r["brkga_tempo"]))
    return out


def dp_insercoes(inst, k, seq, limite=2_000_000):
    from itertools import combinations
    cap = inst["cap"][k]
    need = [inst["tools"][j] for j in seq]
    n = len(need)
    if n == 0:
        return 0
    alltools = sorted(set().union(*need))
    extra = [u for u in alltools if u not in need[0]]
    cur = {}
    for r in range(0, min(cap - len(need[0]), len(extra)) + 1):
        for c in combinations(extra, r):
            cur[frozenset(need[0]) | frozenset(c)] = 0
    for i in range(1, n):
        nxt = {}
        req = need[i]
        futuro = set().union(*need[i:])
        room = cap - len(req)
        for S, custo in cur.items():
            novo = custo + len(req - S)
            pool = [u for u in S if u not in req and u in futuro]
            for r in range(0, min(room, len(pool)) + 1):
                for c in combinations(pool, r):
                    S2 = frozenset(req) | frozenset(c)
                    if nxt.get(S2, 10 ** 18) > novo:
                        nxt[S2] = novo
        if len(nxt) > limite:
            return None
        cur = nxt
    return min(cur.values())


def densidade(inst) -> float:
    return sum(len(R) for R in inst["tools"]) / float(inst["t"] * inst["j"])


LIMITE_TIGHT = 5.0


from mede_invariancia import ktns_insertions as _ktns


def uniao_apertada(inst, seq):
    K = Kernel(inst)
    out = []
    for k, S in enumerate(seq):
        U = set().union(*[inst["tools"][j] for j in S]) if S else set()
        lb = max(0, len(U) - inst["cap"][k])
        z, _, prov, _ = K.ssp_exact(list(S), k, time_limit=LIMITE_TIGHT)
        seq_apertada = (sum(_ktns(list(S), inst["tools"], inst["cap"][k])) == lb
                        if len(S) >= 2 else None)
        out.append((bool(prov and z == lb), int(z), int(lb), bool(prov), seq_apertada))
    return out


def confere_ktns_dp(INST, sorteios=400, semente=7):
    import random
    rng = random.Random(semente)
    n = bad = 0
    for _ in range(sorteios):
        inst = INST[rng.randint(1, 160)]
        K = Kernel(inst)
        k = rng.randrange(inst["m"])
        jobs = [j for j in range(inst["j"]) if len(inst["tools"][j]) <= inst["cap"][k]]
        seq = rng.sample(jobs, min(len(jobs), rng.randint(2, 7)))
        b = tft_dp(inst, k, seq)
        if b is None:
            continue
        n += 1
        bad += int(K.cost(seq, k)[2] != b)
    return n, bad


def pearson(x, y):
    n = len(x)
    mx = sum(x) / n
    my = sum(y) / n
    sxy = sum((a - mx) * (b - my) for a, b in zip(x, y))
    sxx = sum((a - mx) ** 2 for a in x)
    syy = sum((b - my) ** 2 for b in y)
    return sxy / (sxx * syy) ** 0.5 if sxx > 0 and syy > 0 else 0.0


def main():
    ap = argparse.ArgumentParser(description="Aggregates of the SSP-NPM-I exact study, printed as JSON.")
    ap.add_argument("--json", action="store_true", help="accepted for compatibility: the output is always JSON")
    ap.add_argument("--tag", default="final",
                    help="suffix of the exact campaign to read: setI_<obj>_<tag>.jsonl (default: final)")
    a = ap.parse_args()
    PAD_T = "setI_tft_%s.jsonl" % a.tag
    PAD_F = "setI_fmax_%s.jsonl" % a.tag
    UB_ARQ = "setI_ub_tft_abertas.json"

    GRUPOS[:] = carrega_grupos()
    ORDEM = sorted(range(8), key=lambda g: GRUPOS[g])
    INST = carrega_instancias()
    NO_t = consolida(PAD_T)
    NO_f = consolida(PAD_F)
    SQ_t = carrega_sequencias(PAD_T)
    SQ_f = carrega_sequencias(PAD_F)
    MI_t = carrega_milp("tft")
    MI_f = carrega_milp("fmax")
    BR = carrega_brkga()
    UB_t = {int(k): v for k, v in json.load(open(os.path.join(RES, UB_ARQ))).items()}
    for i, v in UB_t.items():
        SQ_t.setdefault(i, v["sequence"])
        if NO_t[i][0] is None or v["value"] < NO_t[i][0]:
            NO_t[i] = (v["value"], NO_t[i][1])

    assert len(NO_t) == len(NO_f) == 160

    prov_t = sum(1 for v in NO_t.values() if v[1])
    prov_f = sum(1 for v in NO_f.values() if v[1])
    abertas = sorted(i for i, v in NO_t.items() if not v[1])
    milp_prov_t = sum(1 for v in MI_t.values() if v[1])
    milp_prov_f = sum(1 for v in MI_f.values() if v[1])

    melhora = {}
    for obj, NO, MI in (("tft", NO_t, MI_t), ("fmax", NO_f, MI_f)):
        L = []
        for i in range(1, 161):
            if NO[i][1] and NO[i][0] is not None and MI[i][0] is not None and NO[i][0] < MI[i][0]:
                p = BR[(obj, i)]
                L.append(dict(i=i, grupo=GRUPOS[grupo(i)], pub=MI[i][0], nosso=NO[i][0],
                              pub_seg=MI[i][2], pub_provado=MI[i][1],
                              brkga_best=p["brkga_best"]))
        melhora[obj] = L

    verif = {}
    for obj, SQ in (("tft", SQ_t), ("fmax", SQ_f)):
        NO = NO_t if obj == "tft" else NO_f
        ok_ev = ok_kern = ok_dp = tot = 0
        for i in sorted(SQ):
            inst = INST[i]
            seq = SQ[i]
            alvo = NO[i][0]
            tot += 1
            ok_ev += int(evaluate(inst, seq)[obj] == alvo)
            K = Kernel(inst)
            if obj == "tft":
                ok_kern += int(sum(K.cost(s, k)[2] for k, s in enumerate(seq)) == alvo)
                v = [tft_dp(inst, k, s) for k, s in enumerate(seq)]
                ok_dp += int(all(x is not None for x in v) and sum(v) == alvo)
            else:
                ok_kern += int(max(K.cost(s, k)[1] for k, s in enumerate(seq)) == alvo)
                v = [dp_insercoes(inst, k, s) for k, s in enumerate(seq)]
                cm = max(sum(inst["proc"][k][j] for j in s) + inst["sw"][k] * v[k]
                         for k, s in enumerate(seq)) if all(x is not None for x in v) else None
                ok_dp += int(cm == alvo)
        verif[obj] = dict(total=tot, ktns_py=ok_ev, kernel_c=ok_kern, dp_magazine=ok_dp,
                          concordam=min(ok_ev, ok_kern, ok_dp))
        assert verif[obj]["concordam"] == tot, (
            "os tres avaliadores divergem em algum certificado", obj, verif[obj])

    for obj in ("tft", "fmax"):
        L = melhora[obj]
        verif[obj]["dominadas"] = len(L)
        verif[obj]["dom_estouro"] = sum(1 for d in L if not d["pub_provado"])
        verif[obj]["brkga_iguala"] = sum(1 for d in L if d["brkga_best"] == d["nosso"])

    prot = {}
    for obj, pad in (("tft", PAD_T), ("fmax", PAD_F)):
        seg, wk = {}, {}
        for pth in sorted(glob.glob(os.path.join(RES, pad))):
            for l in open(pth, encoding="utf-8"):
                if not l.strip():
                    continue
                r = json.loads(l)
                if r["status"] == "OPT":
                    seg[r["instance"]] = r["seconds"]
                    wk[r["instance"]] = r.get("workers", 1)
        v = sorted(seg.values())
        prot[obj] = dict(n=len(v), seg_max=max(v), seg_mediana=statistics.median(v),
                         um_processo=sum(1 for x in wk.values() if x == 1),
                         paralelas=sum(1 for x in wk.values() if x > 1),
                         processos=max(wk.values()))

    heur = {}
    for l in open(os.path.join(RES, "setI_heur_tft_open.jsonl"), encoding="utf-8"):
        if not l.strip():
            continue
        r = json.loads(l)
        heur.setdefault(r["instance"], []).append((r["value"], r["budget"], r["seconds"],
                                                   r.get("workers", 1)))
    ab = []
    for i in abertas:
        runs = heur.get(i, [])
        vals = [v for v, _, _, _ in runs]
        p = BR[("tft", i)]
        ab.append(dict(i=i, runs=len(vals), nosso_best=min(vals) if vals else None,
                       nosso_media=sum(vals) / len(vals) if vals else None,
                       orcamento=runs[0][1] if runs else None,
                       seg_media=sum(x[2] for x in runs) / len(runs) if runs else None,
                       brkga_media=p["brkga_media"], brkga_tempo=p["brkga_tempo"],
                       brkga_best=p["brkga_best"], ub=UB_t[i]["value"]))
    iguala = sum(1 for d in ab if d["nosso_best"] == d["brkga_best"])
    melhora_ab = sum(1 for d in ab if d["nosso_best"] < d["brkga_best"])
    ub_iguala = sum(1 for d in ab if d["ub"] == d["brkga_best"])
    ub_melhor = sum(1 for d in ab if d["ub"] < d["brkga_best"])
    todos_runs = [x for i in abertas for x in heur.get(i, [])]
    heur_prot = dict(
        execucoes=len(todos_runs),
        orcamento_medio=sum(x[1] for x in todos_runs) / len(todos_runs),
        seg_medio=sum(x[2] for x in todos_runs) / len(todos_runs),
        excesso_max=max(x[2] - x[1] for x in todos_runs),
        acima=sum(1 for x in todos_runs if x[2] > x[1]),
        processos=max(x[3] for x in todos_runs))

    tight = {"fmax": {}, "tft": {}}
    for obj, SQ in (("fmax", SQ_f), ("tft", SQ_t)):
        for i in range(1, 161):
            seq = SQ.get(i)
            if seq is None:
                continue
            tight[obj][i] = uniao_apertada(INST[i], seq)
    dens = {i: densidade(INST[i]) for i in range(1, 161)}
    dp_sorteios, dp_dif = confere_ktns_dp(INST)

    PROV = {"tft": {i for i in range(1, 161) if NO_t[i][1]},
            "fmax": {i for i in range(1, 161) if NO_f[i][1]}}

    resumo_tight = {}
    for obj in ("fmax", "tft"):
        por_grupo = []
        for g in range(8):
            ids = [i for i in range(20 * g + 1, 20 * g + 21)
                   if i in tight[obj] and i in PROV[obj]]
            allt = [i for i in ids
                    if all(x[4] for x in tight[obj][i] if x[4] is not None)]
            maq = [x for i in ids for x in tight[obj][i] if x[4] is not None]
            por_grupo.append(dict(grupo=GRUPOS[g], n=len(ids), inst_apertadas=len(allt),
                                  maq_apertadas=sum(1 for x in maq if x[4]), maq=len(maq),
                                  dens=sum(dens[i] for i in ids) / len(ids),
                                  dens_apertadas=(sum(dens[i] for i in allt) / len(allt)) if allt else None))
        ids = sorted(tight[obj])
        y = [1.0 if all(x[0] for x in tight[obj][i]) else 0.0 for i in ids]
        x = [dens[i] for i in ids]
        mx = {g: sum(dens[i] for i in ids if grupo(i) == g) / 20.0 for g in range(8)}
        my = {g: sum(yy for i, yy in zip(ids, y) if grupo(i) == g) / 20.0 for g in range(8)}
        xw = [dens[i] - mx[grupo(i)] for i in ids]
        yw = [yy - my[grupo(i)] for i, yy in zip(ids, y)]
        exc = [z - lb for i in ids for _, z, lb, _, _s in tight[obj][i]]
        resumo_tight[obj] = dict(
            por_grupo=por_grupo, n=len(ids), inst_apertadas=int(sum(y)),
            maq_apertadas=sum(1 for i in ids for x0 in tight[obj][i] if x0[0]),
            maq=sum(len(tight[obj][i]) for i in ids),
            n_prov=len([i for i in ids if i in PROV[obj]]),
            maq_conj_prov=sum(1 for i in ids if i in PROV[obj]
                              for x0 in tight[obj][i] if x0[0]),
            maq_apertadas_prov=sum(1 for i in ids if i in PROV[obj]
                                   for x0 in tight[obj][i] if x0[4]),
            maq_prov=sum(1 for i in ids if i in PROV[obj]
                         for x0 in tight[obj][i] if x0[4] is not None),
            maq_seq_todas=sum(1 for i in ids for x0 in tight[obj][i] if x0[4]),
            maq_todas_seq=sum(1 for i in ids for x0 in tight[obj][i]
                              if x0[4] is not None),
            corr_dens=pearson(x, y), corr_dens_intra=pearson(xw, yw),
            excesso_medio=sum(exc) / len(exc), excesso_max=max(exc),
            dens_apertadas=sum(d for d, t in zip(x, y) if t) / max(sum(y), 1),
            dens_frouxas=sum(d for d, t in zip(x, y) if not t) / max(len(y) - sum(y), 1))

    conc = {}
    for obj, NO in (("tft", NO_t), ("fmax", NO_f)):
        prov = [i for i in range(1, 161) if NO[i][1]]
        d = dict(provadas=len(prov))
        for nome, ch in (("brkga", "brkga_best"),):
            d[nome + "_iguala"] = sum(1 for i in prov if BR[(obj, i)][ch] == NO[i][0])
            d[nome + "_pior"] = sum(1 for i in prov if BR[(obj, i)][ch] > NO[i][0])
            d[nome + "_abaixo"] = sorted(i for i in prov if BR[(obj, i)][ch] < NO[i][0])
        conc[obj] = d

    dom_grupo = {obj: [[d for d in melhora[obj] if grupo(d["i"]) == g] for g in range(8)]
                 for obj in ("tft", "fmax")}
    corrob = [dict(i=i, pub=MI_t[i][0], pub_seg=MI_t[i][2], pub_provado=MI_t[i][1],
                   nosso=NO_t[i][0], brkga=BR[("tft", i)]["brkga_best"])
              for i in conc["tft"]["brkga_abaixo"]]

    dados = dict(prov_t=prov_t, prov_f=prov_f, abertas=abertas, milp_prov_t=milp_prov_t,
                 milp_prov_f=milp_prov_f, melhora=melhora, verif=verif, abertas_det=ab,
                 heur_iguala=iguala, heur_melhora=melhora_ab, ub_iguala=ub_iguala,
                 ub_melhor=ub_melhor, prot=prot, heur_prot=heur_prot, corrob=corrob,
                 tight=resumo_tight, conc=conc, dp_sorteios=dp_sorteios, dp_dif=dp_dif)

    print(json.dumps(dados, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main() or 0)
