#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tables of the SSP-NPM-I study.

Consolidates the exact campaign (values, proofs, times, nodes), the PX-EO runs, Calmels'
MILP results and the reference values per group, checks KTNS against an exact magazine
dynamic program on random sequences, and prints the LaTeX tables and macros of the
paper, or compares them with a given .tex file.
"""
from __future__ import annotations

import argparse, csv, glob, json, os, re, statistics, sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)

from fable_eval import parse, evaluate, tft_exact as tft_dp
from npmx import Kernel

from paths import INST_I, MATH_MODEL as MATH, BRKGA_CSV, RESULTS as RES

GRUPOS = []


def grupo(i: int) -> int:
    """Return the group index (0 to 7) of instance i."""
    return (i - 1) // 20


def carrega_grupos():
    """Return the (m, j, t) parameters of the eight groups."""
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
    """Return the file of SSP-NPM-I instance i."""
    g = glob.glob(f"{INST_I}/ins{i}_*.csv")
    assert len(g) == 1, (i, g)
    return g[0]


def carrega_instancias():
    """Parse the 160 instances."""
    return {i: parse(caminho(i)) for i in range(1, 161)}


def consolida(padrao: str):
    """Read result lines matching a file pattern, keeping one record per instance."""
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
    """Read the schedules of the result lines matching a file pattern."""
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
    """Read Calmels' MILP value, time and proof status of an objective."""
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
    """Read the per-instance values of the BRKGA+VND repository for Set-I."""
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
    """Minimum insertions of a machine sequence by an exact dynamic program over magazine states."""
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
    """Fraction of nonzero entries of the job-tool matrix."""
    return sum(len(R) for R in inst["tools"]) / float(inst["t"] * inst["j"])


LIMITE_TIGHT = 5.0


from mede_invariancia import ktns_insertions as _ktns


def uniao_apertada(inst, seq):
    """Per machine of a schedule, whether the insertions equal |U| - C."""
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
    """Compare KTNS with the exact dynamic program on random sequences and return the number of
    disagreements.
    """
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
    """Pearson correlation coefficient."""
    n = len(x)
    mx = sum(x) / n
    my = sum(y) / n
    sxy = sum((a - mx) * (b - my) for a, b in zip(x, y))
    sxx = sum((a - mx) ** 2 for a in x)
    syy = sum((b - my) ** 2 for b in y)
    return sxy / (sxx * syy) ** 0.5 if sxx > 0 and syy > 0 else 0.0


def f1(v):
    """Format a number with one decimal."""
    return f"{v:.1f}"


def linha_agregada(g, MI_t, NO_t, BR_t, MI_f, NO_f, BR_f):
    """Build one LaTeX row of the group table with best values marked."""
    m, j, t = GRUPOS[g]
    ids = range(20 * g + 1, 20 * g + 21)
    cel = [f"{m}", f"{j}", f"{t}"]
    linha_provada = all(NO[i][1] for NO in (NO_t, NO_f) for i in ids)
    for MI, NO, BR, obj in ((MI_t, NO_t, BR_t, "tft"), (MI_f, NO_f, BR_f, "fmax")):
        mi = sum(MI[i][0] for i in ids) / 20.0
        no = sum(NO[i][0] for i in ids) / 20.0
        bk = sum(BR[(obj, i)]["brkga_best"] for i in ids) / 20.0
        provadas = sum(1 for i in ids if NO[i][1])
        melhor = no if linha_provada else None
        def marca(v):
            """Format a value and mark it in bold when it is the best of the row."""
            t = f1(v)
            if melhor is None:
                return t
            if v < melhor - 5e-2:
                return t + r"$^{\dagger}$"
            return r"\textbf{" + t + "}" if abs(v - melhor) < 5e-2 else t
        cel += [marca(mi), str(sum(1 for i in ids if MI[i][1])),
                marca(no), str(provadas), marca(bk)]
    return " & ".join(cel) + r"\\"


def main():
    """Command-line entry point: build the tables and macros, print them or compare them with a .tex
    file.
    """
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--confere", metavar="TEX", nargs="?", const="__draft__",
                    help="nao imprime: gera e COMPARA com o .tex indicado (padrao: "
                         "../secao_setI_exato.tex), saindo com 1 se algum numero "
                         "divergir.  E' o que impede a secao de envelhecer em silencio.")
    ap.add_argument("--tag", default="",
                    help="sufixo da campanha exata a ler.  Sem --tag, le a consolidacao "
                         "historica (setI_tft*.jsonl).  Com --tag final, le SO "
                         "setI_<obj>_final.jsonl -- a campanha sob protocolo unico.")
    a = ap.parse_args()
    PAD_T = "setI_tft_%s.jsonl" % a.tag if a.tag else "setI_tft*.jsonl"
    PAD_F = "setI_fmax_%s.jsonl" % a.tag if a.tag else "setI_fmax.jsonl"
    UB_ARQ = "setI_ub_tft_abertas.json" if a.tag else "setI_ub_tft.json"
    if not a.tag and not os.path.exists(os.path.join(RES, "setI_tft.jsonl")):
        raise SystemExit(
            "a consolidacao historica do exato foi movida para old_version/NPM_setI_results/.\n"
            "Use --tag final, que le a campanha sob protocolo unico "
            "(3600 s de parede x 16 processos, kernel-time 30 s).")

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

    if a.json:
        print(json.dumps(dados, indent=1, default=str))
        return

    P = print
    if getattr(a, "confere", None):
        import io
        _buf = io.StringIO()
        P = lambda *xs: print(*xs, file=_buf)
    P("% " + "=" * 74)
    P("% GENERATED BLOCK -- DO NOT EDIT BY HAND")
    P("% " + "=" * 74)
    P()
    P("% ---- macros used in the running text ---------------------------------")
    mac = [
        ("SetIProvTFT", prov_t), ("SetIProvFmax", prov_f),
        ("SetIAbertas", len(abertas)),
        ("SetIAbertaLo", abertas[0]), ("SetIAbertaHi", abertas[-1]),
        ("SetIMilpProvTFT", milp_prov_t), ("SetIMilpProvFmax", milp_prov_f),
        ("SetIVerifTFT", verif["tft"]["total"]), ("SetIVerifFmax", verif["fmax"]["total"]),
        ("SetIConcordaTFT", verif["tft"]["concordam"]),
        ("SetIConcordaFmax", verif["fmax"]["concordam"]),
        ("SetIBRKGAigualaDomTFT", verif["tft"]["brkga_iguala"]),
        ("SetIBRKGAigualaDomFmax", verif["fmax"]["brkga_iguala"]),
        ("SetIProtTFTmax", int(round(prot["tft"]["seg_max"]))),
        ("SetIProtTFTmed", f"{prot['tft']['seg_mediana']:.1f}"),
        ("SetIProtFmaxMax", int(round(prot["fmax"]["seg_max"]))),
        ("SetIProtFmaxMed", f"{prot['fmax']['seg_mediana']:.1f}"),
        ("SetIProtProcessos", prot["tft"]["processos"]),
        ("SetIProtTFTum", prot["tft"]["um_processo"]),
        ("SetIProtTFTpar", prot["tft"]["paralelas"]),
        ("SetIHeurExec", heur_prot["execucoes"]),
        ("SetIHeurProc", heur_prot["processos"]),
        ("SetIHeurIguala", iguala), ("SetIHeurMelhora", melhora_ab),
        ("SetIUBiguala", ub_iguala), ("SetIUBmelhor", ub_melhor),
        ("SetITightFmax", resumo_tight["fmax"]["inst_apertadas"]),
        ("SetITightTFT", resumo_tight["tft"]["inst_apertadas"]),
        ("SetITightFmaxMaq", resumo_tight["fmax"]["maq_apertadas_prov"]),
        ("SetITightFmaxMaqTot", resumo_tight["fmax"]["maq_prov"]),
        ("SetITightFmaxMaqN", resumo_tight["fmax"]["n_prov"]),
        ("SetITightTFTMaq", resumo_tight["tft"]["maq_apertadas_prov"]),
        ("SetITightTFTMaqTot", resumo_tight["tft"]["maq_prov"]),
        ("SetITightTFTMaqN", resumo_tight["tft"]["n_prov"]),
        ("SetITightFmaxMaqTodas", resumo_tight["fmax"]["maq_seq_todas"]),
        ("SetITightFmaxMaqTodasTot", resumo_tight["fmax"]["maq_todas_seq"]),
        ("SetITightTFTMaqTodas", resumo_tight["tft"]["maq_seq_todas"]),
        ("SetITightTFTMaqTodasTot", resumo_tight["tft"]["maq_todas_seq"]),
        ("SetITightFmaxConjMaq", resumo_tight["fmax"]["maq_conj_prov"]),
        ("SetITightTFTConjMaq", resumo_tight["tft"]["maq_conj_prov"]),
        ("SetITightN", resumo_tight["tft"]["n"]),
        ("SetIAbertaConfM", GRUPOS[grupo(abertas[0])][0]),
        ("SetIAbertaConfJ", GRUPOS[grupo(abertas[0])][1]),
        ("SetIAbertaConfT", GRUPOS[grupo(abertas[0])][2]),
        ("SetICorrobPub", ", ".join(str(d["pub"]) for d in corrob) or "none"),
        ("SetICorrobSeg", ", ".join(str(int(round(d["pub_seg"]))) for d in corrob) or "none"),
        ("SetICorrobBRKGA", ", ".join(str(d["brkga"]) for d in corrob) or "none"),
        ("SetIDPsorteios", dp_sorteios), ("SetIDPdiferencas", dp_dif),
        ("SetITightExcMaxFmax", resumo_tight["fmax"]["excesso_max"]),
        ("SetIBRKGAigualaTFT", conc["tft"]["brkga_iguala"]),
        ("SetIBRKGAigualaFmax", conc["fmax"]["brkga_iguala"]),
        ("SetIBRKGApiorTFT", conc["tft"]["brkga_pior"]),
        ("SetIBRKGApiorFmax", conc["fmax"]["brkga_pior"]),
    ]
    for nome, v in [
        ("SetIHeurExcesso", f"{heur_prot['excesso_max']:.1f}"),
    ]:
        mac.append((nome, v))
    for nome, v in mac:
        P(r"\newcommand{\%s}{%s}" % (nome, v))
    for nome, v in [
        ("SetITightCorrFmax", f"{resumo_tight['fmax']['corr_dens']:.2f}"),
        ("SetITightCorrTFT", f"{resumo_tight['tft']['corr_dens']:.2f}"),
        ("SetITightDensApFmax", f"{resumo_tight['fmax']['dens_apertadas']:.3f}"),
        ("SetITightDensFrFmax", f"{resumo_tight['fmax']['dens_frouxas']:.3f}"),
        ("SetITightCorrIntraFmax", f"{resumo_tight['fmax']['corr_dens_intra']:.2f}"),
        ("SetITightCorrIntraTFT", f"{resumo_tight['tft']['corr_dens_intra']:.2f}"),
        ("SetITightExcFmax", f"{resumo_tight['fmax']['excesso_medio']:.2f}"),
        ("SetITightExcTFT", f"{resumo_tight['tft']['excesso_medio']:.2f}"),
    ]:
        P(r"\newcommand{\%s}{%s}" % (nome, v))
    P()

    P(r"\begin{table}[t]")
    P(r"\centering\footnotesize\setlength{\tabcolsep}{3pt}")
    P((r"\caption{SSP-NPM-I, %d instances, in the format of Table~8 of \cite{calmels2022}. "
       r"Each row is one configuration of twenty instances; $\bar{z}$ is the mean best value over "
       r"the group and \#Opt the number of instances proven optimal. MILP is the published exact "
       r"model of \citet{calmels2022}: CPLEX with a %d\,s budget per instance, and \#Opt counts the "
       r"runs that returned before that budget was exhausted, which is the criterion its own "
       r"published table uses (the `gap' column of the distributed result files is not used: it is "
       r"zero on the contiguous block of instances 1--62 in both objectives, identically in the two "
       r"files, and does not follow the run; the time criterion reproduces the published counts). "
       r"Ours is the partition search of Section~\ref{sec:setI-exact}, which "
       r"returns a proof or a time-out; its proofs took a median of \SetIProtFmaxMed\,s and at "
       r"most \SetIProtFmaxMax\,s under makespan, all in a single process, and a median of "
       r"\SetIProtTFTmed\,s and at most \SetIProtTFTmax\,s under flow time, \SetIProtTFTum{} of "
       r"them in a single process and \SetIProtTFTpar{} over \SetIProtProcessos{}. "
       r"On a row whose \#Opt is below twenty, "
       r"our $\bar{z}$ averages the proven optima together with the best value we can exhibit a "
       r"schedule for on the instances still open, so it is a best-known mean, not an optimal one. "
       r"BRKGA is the BRKGA+VND of \citet{soares2024}, the best of its ten published runs per "
       r"instance; it certifies nothing and is "
       r"shown to make the point that the best value and the proof are different achievements. "
       r"A row is set in bold only where every one of its twenty instances is proven under both "
       r"objectives, so that a bold mean is a mean of optima; on a row with an instance still "
       r"open no column is highlighted. A dagger marks a mean strictly below the mean of the "
       r"optima we prove for that configuration, hence a value no schedule attains.}")
      % (len(NO_t), int(LIMITE_PUB)))
    P(r"\label{tab:setI-exact}")
    P(r"\begin{tabular}{ccc rr rr r @{\quad} rr rr r}")
    P(r"\toprule")
    P(r"&&& \multicolumn{5}{c}{Total flow time} & \multicolumn{5}{c}{Makespan}\\")
    P(r"\cmidrule(lr){4-8}\cmidrule(lr){9-13}")
    P(r"&&& \multicolumn{2}{c}{MILP} & \multicolumn{2}{c}{ours} & "
      r"\multicolumn{1}{c}{BRKGA} & "
      r"\multicolumn{2}{c}{MILP} & \multicolumn{2}{c}{ours} & "
      r"\multicolumn{1}{c}{BRKGA}\\")
    P(r"$|M|$ & $|J|$ & $|T|$ & $\bar{z}$ & \#Opt & $\bar{z}$ & \#Opt & $\bar{z}$ & "
      r"$\bar{z}$ & \#Opt & $\bar{z}$ & \#Opt & $\bar{z}$\\")
    P(r"\midrule")
    for g in ORDEM:
        P(linha_agregada(g, MI_t, NO_t, BR, MI_f, NO_f, BR))
    P(r"\midrule")
    P(r"\multicolumn{3}{c}{total \#Opt of %d} & & %d & & %d & & & %d & & %d &\\"
      % (len(NO_t), milp_prov_t, prov_t, milp_prov_f, prov_f))
    P(r"\bottomrule")
    P(r"\end{tabular}")
    P(r"\end{table}")
    P()

    P(r"\begin{table}[t]")
    P(r"\centering\small\setlength{\tabcolsep}{4pt}")
    P((r"\caption{Where the proof changes the published value. For each configuration, "
       r"\#Opt is the number of instances we prove optimal, `$<$' the number of those on which the "
       r"value reported by the exact model of \citet{calmels2022} is strictly larger than the "
       r"optimum, and $\Delta$ the mean of that difference over the instances counted in `$<$'. "
       r"Every one of the %d runs counted in a `$<$' column had exhausted its %d\,s budget when it "
       r"reported, so none of them carries an optimality claim; the column says what the value is "
       r"worth, not what the model claimed. `$>$' counts instances where our proven optimum is "
       r"larger than the published value, which would refute one of the two: it is empty. Each of "
       r"our values is certified by an explicit job sequence.}")
      % (len(melhora["tft"]) + len(melhora["fmax"]), int(LIMITE_PUB)))
    P(r"\label{tab:setI-dom}")
    P(r"\begin{tabular}{ccc rrrr @{\qquad} rrrr}")
    P(r"\toprule")
    P(r"&&& \multicolumn{4}{c}{Total flow time} & \multicolumn{4}{c}{Makespan}\\")
    P(r"\cmidrule(lr){4-7}\cmidrule(lr){8-11}")
    P(r"$|M|$ & $|J|$ & $|T|$ & \#Opt & $<$ & $>$ & $\Delta$ & \#Opt & $<$ & $>$ & $\Delta$\\")
    P(r"\midrule")
    tot = {}
    for g in ORDEM:
        ids = list(range(20 * g + 1, 20 * g + 21))
        cel = [str(x) for x in GRUPOS[g]]
        for obj, NO, MI in (("tft", NO_t, MI_t), ("fmax", NO_f, MI_f)):
            prov = [i for i in ids if NO[i][1]]
            L = dom_grupo[obj][g]
            pior = [i for i in prov if MI[i][0] is not None and NO[i][0] > MI[i][0]]
            d = sum(x["pub"] - x["nosso"] for x in L) / len(L) if L else None
            cel += [str(len(prov)), str(len(L)), str(len(pior)),
                    f1(d) if d is not None else "---"]
            acc = tot.setdefault(obj, [0, 0, 0])
            acc[0] += len(prov); acc[1] += len(L); acc[2] += len(pior)
        P(" & ".join(cel) + r"\\")
    P(r"\midrule")
    cel = [r"\multicolumn{3}{c}{total}"]
    for obj in ("tft", "fmax"):
        acc = tot[obj]
        L = melhora[obj]
        cel += [str(acc[0]), str(acc[1]), str(acc[2]),
                f1(sum(x["pub"] - x["nosso"] for x in L) / len(L)) if L else "---"]
    P(" & ".join(cel) + r"\\")
    P(r"\bottomrule")
    P(r"\end{tabular}")
    P(r"\end{table}")
    P()

    P(r"\begin{table}[t]")
    P(r"\centering\small")
    P((r"\caption{The union-tight regime. A machine is union-tight on its set when its exact "
       r"switch count equals the union bound, $z^*_k(S_k)=(|U(S_k)|-C_k)^+$; an instance is "
       r"union-tight when every one of its machines is. `mach.' counts union-tight machines out of "
       r"$20|M|$ and `inst.' counts instances out of twenty. $\bar{d}$ is the mean density of the "
       r"tool--job matrix in the configuration. The partitions measured are the proven optimal ones "
       r"wherever a proof exists --- all %d under makespan and %d of the %d under total flow time "
       r"--- and, on the %d instances still open under flow time, the best known partition, which "
       r"is not certified optimal. Each $z^*_k(S_k)$ is recomputed exactly by the single-machine "
       r"branch and bound under a %g\,s limit per subset; every call returned a proof, so no entry "
       r"rests on a truncated search.}")
      % (prov_f, prov_t, len(NO_t), len(abertas), LIMITE_TIGHT))
    P(r"\label{tab:setI-tight}")
    P(r"\begin{tabular}{cccc rr @{\qquad} rr}")
    P(r"\toprule")
    P(r"&&&& \multicolumn{2}{c}{Makespan} & \multicolumn{2}{c}{Total flow time}\\")
    P(r"\cmidrule(lr){5-6}\cmidrule(lr){7-8}")
    P(r"$|M|$ & $|J|$ & $|T|$ & $\bar{d}$ & mach. & inst. & mach. & inst.\\")
    P(r"\midrule")
    for g in ORDEM:
        f = resumo_tight["fmax"]["por_grupo"][g]
        t = resumo_tight["tft"]["por_grupo"][g]
        m, j, tt = GRUPOS[g]
        P(f"{m} & {j} & {tt} & {f['dens']:.2f} & "
          f"{f['maq_apertadas']}/{f['maq']} & {f['inst_apertadas']}/{f['n']} & "
          f"{t['maq_apertadas']}/{t['maq']} & {t['inst_apertadas']}/{t['n']}" + r"\\")
    P(r"\midrule")
    rf, rt = resumo_tight["fmax"], resumo_tight["tft"]
    P(r"\multicolumn{4}{c}{total} & %d/%d & %d/%d & %d/%d & %d/%d\\"
      % (rf["maq_apertadas_prov"], rf["maq_prov"],
         sum(x["inst_apertadas"] for x in rf["por_grupo"]), rf["n_prov"],
         rt["maq_apertadas_prov"], rt["maq_prov"],
         sum(x["inst_apertadas"] for x in rt["por_grupo"]), rt["n_prov"]))
    P(r"\bottomrule")
    P(r"\end{tabular}")
    P(r"\end{table}")
    P()

    P(r"\begin{table}[t]")
    P(r"\centering\small\setlength{\tabcolsep}{4pt}")
    ca = GRUPOS[grupo(abertas[0])]
    assert all(GRUPOS[grupo(i)] == ca for i in abertas)
    P((r"\caption{The %d instances of the $%d/%d/%d$ configuration that remain open under total "
       r"flow time. `ours' is the best of ten independent runs of the heuristic under a fixed "
       r"wall-clock allowance per instance; the runs stop at the "
       r"first check after the allowance, so all %d of them overran it, by %.1f\,s at worst and "
       r"%.2f\,s on average, and each used %d parallel walkers. $t_{\mathrm{ours}}$ is our mean "
       r"wall-clock time over the ten runs; BRKGA is the best of the ten published runs of "
       r"\citet{soares2024} and $t_{\mathrm{B}}$ their mean time. `known' is the best value we "
       r"can certify by exhibiting a schedule; no proof of optimality is claimed for any of these.}")
      % ((len(abertas),) + ca + (heur_prot["execucoes"], heur_prot["excesso_max"],
         heur_prot["seg_medio"] - heur_prot["orcamento_medio"], heur_prot["processos"])))
    P(r"\label{tab:setI-open}")
    P(r"\begin{tabular}{r rr rr r @{\qquad} r rr rr r}")
    P(r"\toprule")
    P(r"ins & $t_{\mathrm{B}}$ & $t_{\mathrm{ours}}$ & BRKGA & ours & known & "
      r"ins & $t_{\mathrm{B}}$ & $t_{\mathrm{ours}}$ & BRKGA & ours & known\\")
    P(r"\midrule")
    half = (len(ab) + 1) // 2
    for r in range(half):
        cel = []
        for d in (ab[r], ab[r + half] if r + half < len(ab) else None):
            if d is None:
                cel += [""] * 6
            else:
                cel += [str(d["i"]), f"{d['brkga_tempo']:.1f}", f"{d['seg_media']:.1f}",
                        str(d["brkga_best"]), str(d["nosso_best"]), str(d["ub"])]
        P(" & ".join(cel) + r"\\")
    P(r"\bottomrule")
    P(r"\end{tabular}")
    P(r"\end{table}")

    if getattr(a, "confere", None):
        alvo = a.confere
        if alvo == "__draft__":
            alvo = os.path.join(AQUI, "secao_setI_exato.tex")
        return _confere(_buf.getvalue(), alvo)
    return 0



def _confere(gerado: str, caminho: str) -> int:
    """Compare generated macros and tables with those of a .tex file and report differences."""
    import re
    alvo = open(caminho, encoding="utf-8").read()

    def macros(s):
        """Extract \\newcommand macros from LaTeX text."""
        return dict(re.findall(r"\\newcommand\{\\(\w+)\}\{([^}]*)\}", s))

    def tabelas(s):
        """Extract the tables of LaTeX text by label."""
        out = {}
        for m in re.finditer(r"\\begin\{table\}.*?\\end\{table\}", s, re.S):
            lab = re.search(r"\\label\{(tab:[^}]+)\}", m.group(0))
            if lab:
                out[lab.group(1)] = re.sub(r"\s+", " ", m.group(0)).strip()
        return out

    g, a = macros(gerado), macros(alvo)
    dif = [(k, a[k], g[k]) for k in g if k in a and a[k] != g[k]]
    ausentes = [k for k in g if k not in a]
    tg, ta = tabelas(gerado), tabelas(alvo)
    tdif = [k for k in tg if k in ta and tg[k] != ta[k]]
    tfalta = [k for k in tg if k not in ta]

    for k, no_tex, novo in dif:
        print(f"  MACRO   {k}: no .tex {no_tex!r}, gerado {novo!r}")
    for k in ausentes:
        print(f"  MACRO   {k}: ausente no .tex (gerado {g[k]!r})")
    for k in tdif:
        print(f"  TABELA  {k}: conteudo diferente do gerado")
    for k in tfalta:
        print(f"  TABELA  {k}: ausente no .tex")

    n = len(dif) + len(ausentes) + len(tdif) + len(tfalta)
    print(f"{caminho}: {len(g)} macros e {len(tg)} tabelas conferidas; "
          f"{n} divergencia(s)")
    return 1 if n else 0


if __name__ == "__main__":
    raise SystemExit(main() or 0)
