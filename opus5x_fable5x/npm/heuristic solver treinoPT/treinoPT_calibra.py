"""Re-reading of the PX-EO quantities on the PT authors' SSP-NPM-II calibration subset.

PX-EO reads five quantities from its development subset: the three ratio thresholds
and the size threshold of the procedure detector, and the coefficient ALPHA0 of the
hybrid ranking model. This script applies the same reading rules to the PT authors'
48 instances (calibration_instances/npm/ssp-npm-set-ii/pt), validates the ALPHA0 rule
by recovering the published value on our subset within TOL_ALPHA, writes the
re-read configuration into this tree and compares it with the published one.

        python treinoPT_calibra.py --compara     # published and re-read quantities side by side
"""
from __future__ import annotations

import argparse
import csv
import glob
import hashlib
import json
import os
import random
import re
import shutil
import statistics as st
import sys
from pathlib import Path
from typing import Dict, List, Tuple

HERE = Path(__file__).resolve().parent
RAIZ = HERE.parents[2]
SETII = HERE.parent / "heuristic solver"
SAIDA = HERE
CACHE = HERE / "reference" / "regime_setII.json"
FONTES = ["pxeo.py", "pxeo2.py", "pxeo3.py", "pxeo3_tt.py", "pxeo4.py", "pxeo6.py"]
ARVORE = HERE
SEMENTES_DETECTOR = (7, 8)
TOL_ALPHA = 0.01


def _importa(arvore: Path = SETII):
    """Import the PX-EO modules of a code tree and return them with the evaluator and kernel."""
    for p in (str(arvore), str(SETII)):
        if p not in sys.path:
            sys.path.insert(0, p)
    import pxeo, pxeo2, pxeo3, pxeo4, pxeo6
    from fable_eval import parse
    from npmx import Kernel
    from paths import INST_II
    return pxeo, pxeo2, pxeo3, pxeo4, pxeo6, parse, Kernel, INST_II


def hashes(arvore: Path) -> Dict[str, str]:
    """Return the SHA-256 prefixes of the PX-EO sources of a tree."""
    fora = {}
    for f in FONTES:
        p = arvore / f
        if p.exists():
            fora[f] = hashlib.sha256(p.read_bytes()).hexdigest()[:16]
    return fora


def constantes(pxeo, pxeo2, pxeo3, pxeo4) -> Dict[str, dict]:
    """List the constants of the executed path with their value and provenance (read from the subset,
    design value or fixed without search).
    """
    M, P, S = "MEDIDO-NA-AMOSTRA", "PROJETO", "SEM-REGISTRO"
    return {
        "TIGHT_MAX_RATIO": dict(v=pxeo2.TIGHT_MAX_RATIO, onde="pxeo2.py:45", prov=M,
                                modo="tight/hybrid/classic (deteccao)"),
        "HYBRID_MAX_RATIO": dict(v=pxeo2.HYBRID_MAX_RATIO, onde="pxeo2.py:697", prov=M,
                                 modo="tight/hybrid/classic (deteccao)"),
        "SPARSE_MAX_RATIO": dict(v=pxeo4.SPARSE_MAX_RATIO, onde="pxeo4.py:38", prov=M,
                                 modo="tftsparse/classic (deteccao)"),
        "JT_MIN": dict(v=pxeo4.JT_MIN, onde="pxeo4.py:39", prov=M,
                       modo="tftsparse/classic (deteccao)"),
        "ALPHA0": dict(v=pxeo3.ALPHA0, onde="pxeo3.py:48", prov=M, modo="hybrid"),
        "HYBRID_FRAC": dict(v=pxeo3.HYBRID_FRAC, onde="pxeo3.py:527", prov=S, modo="hybrid"),
        "MOTOR": dict(v=pxeo3.MOTOR, onde="pxeo3.py:530", prov=P, modo="hybrid"),
        "FRAC_SURR": dict(v=pxeo4.FRAC_SURR, onde="pxeo4.py:43", prov=S, modo="tftsparse"),
        "RAJADA": dict(v=pxeo4.RAJADA, onde="pxeo4.py:539", prov=S, modo="tftsparse"),
        "TOL": dict(v=pxeo4.TOL, onde="pxeo4.py:540", prov=S, modo="tftsparse"),
        "N_REFINO": dict(v=pxeo4.N_REFINO, onde="pxeo4.py:538", prov=S, modo="tftsparse"),
        "N_TRIAGEM": dict(v=pxeo4.N_TRIAGEM, onde="pxeo4.py:537", prov=S, modo="tftsparse"),
        "PERFIL_PADRAO": dict(v="b", onde="pxeo6.py:366", prov=S, modo="tftsparse"),
        "PAIR_NODES": dict(v=pxeo2.PAIR_NODES, onde="pxeo2.py:46", prov=S, modo="tight"),
        "PAIR_NODES_DEEP": dict(v=pxeo2.PAIR_NODES_DEEP, onde="pxeo2.py:47", prov=S,
                                modo="tight"),
        "STALL_RESTART": dict(v=pxeo2.STALL_RESTART, onde="pxeo2.py:48", prov=S, modo="tight"),
        "TAU": dict(v=pxeo.TAU, onde="pxeo.py:30", prov=P, modo="classic (herdado do PR-EO)"),
        "STALL": dict(v=pxeo.STALL, onde="pxeo.py:31", prov=P, modo="classic"),
        "NODE_CAP": dict(v=pxeo.NODE_CAP, onde="pxeo.py:32", prov=P, modo="classic"),
        "THETA0": dict(v=pxeo4.THETA0, onde="pxeo4.py:41", prov=M + " (MORTO no pxeo6)",
                       modo="-- pxeo6.py:69 poe theta=[1.0]"),
    }


def amostra(caminho: Path) -> set:
    """Read the instance numbers of a calibration subset manifest."""
    with caminho.open(encoding="utf-8") as h:
        return {int(r["num"]) for r in csv.DictReader(h)}


def regime() -> Dict[int, dict]:
    """Read the detector statistics of the 480 instances."""
    if not CACHE.exists():
        raise SystemExit(f"ausente: {CACHE} -- rode troca_o_treino.py --calcula --conjunto II")
    return {int(k): v for k, v in json.loads(CACHE.read_text(encoding="utf-8")).items()}


def ponto_medio(vals: List[float], tau: float) -> Tuple[float, float, float]:
    """Midpoint of the admissible interval of a threshold between the largest value below and the
    smallest value above.
    """
    b = [v for v in vals if v <= tau]
    a = [v for v in vals if v > tau]
    lo = max(b) if b else tau
    hi = min(a) if a else tau
    return lo, hi, (lo + hi) / 2


def limiares_na_amostra(ids: set) -> Dict[str, dict]:
    """Re-read the detector thresholds on a subset."""
    reg = regime()
    amo = [reg[i] for i in ids if i in reg]
    fora = {}
    for ident, est, tau in (("TIGHT_MAX_RATIO", "tight", 1.05),
                            ("HYBRID_MAX_RATIO", "tight", 1.40),
                            ("SPARSE_MAX_RATIO", "sparse", 1.80),
                            ("JT_MIN", "jt", 6000.0)):
        vs = [x[est] for x in amo if x.get(est) is not None]
        lo, hi, meio = ponto_medio(vs, tau)
        fora[ident] = dict(publicado=tau, intervalo=[lo, hi], relido=meio, n=len(vs))
    return fora


def inclinacoes(i: int, parse, Kernel, pxeo, INST_II, nm) -> List[float]:
    """Per-job slopes of the insertion error of the hybrid model on one instance."""
    inst = parse(os.path.join(INST_II, nm[i]))
    K = Kernel(inst)
    fora = []
    for s in SEMENTES_DETECTOR:
        E = pxeo.construir_afinidade(pxeo.Estado(inst, K, "fmax"), random.Random(s))
        for k, seq in enumerate(E.seqs):
            if len(seq) < 2:
                continue
            sq, _ = K.local_search(seq, k, "fmax")
            U = set().union(*(inst["tools"][j] for j in sq))
            z = max(0, len(U) - inst["cap"][k])
            fora.append((sum(K.ktns(sq, k)) - z) / len(sq))
    return fora


def alpha_na_amostra(ids: set) -> dict:
    """Re-read ALPHA0 on a subset as the median of the per-job slopes of its hybrid instances."""
    pxeo, pxeo2, pxeo3, pxeo4, pxeo6, parse, Kernel, INST_II = _importa()
    reg = regime()
    nm = {int(re.match(r"ins(\d+)_", os.path.basename(p)).group(1)): os.path.basename(p)
          for p in glob.glob(os.path.join(INST_II, "ins*.csv"))}
    hyb = sorted(i for i in ids
                 if i in reg and pxeo2.TIGHT_MAX_RATIO < reg[i]["tight"] <= pxeo2.HYBRID_MAX_RATIO)
    por_inst, todas = {}, []
    for i in hyb:
        v = inclinacoes(i, parse, Kernel, pxeo, INST_II, nm)
        por_inst[i] = dict(mediana=st.median(v), min=min(v), max=max(v), n=len(v))
        todas += v
    return dict(instancias_hybrid=hyb, por_instancia=por_inst,
                relido=st.median(todas) if todas else None, n=len(todas))


def congela() -> int:
    """Copy the published PX-EO sources with their hashes."""
    pxeo, pxeo2, pxeo3, pxeo4, pxeo6, *_ = _importa()
    d = SAIDA / "codigo_publicado"
    d.mkdir(parents=True, exist_ok=True)
    for f in FONTES:
        shutil.copyfile(SETII / f, d / f)
    cfg = dict(rotulo="publicado",
               descricao="pxeo6 exatamente como rodou as campanhas totais do SSP-NPM",
               constantes={k: v for k, v in constantes(pxeo, pxeo2, pxeo3, pxeo4).items()},
               hashes=hashes(d), hashes_repo=hashes(SETII))
    (SAIDA / "config_publicada.json").write_text(json.dumps(cfg, indent=1), encoding="utf-8")
    iguais = cfg["hashes"] == cfg["hashes_repo"]
    print(f"congelado em {d} ({len(FONTES)} fontes); hashes batem com o repo: {iguais}")
    for k, v in cfg["constantes"].items():
        print(f"  {k:<18}{str(v['v']):>12}   {v['prov']}")
    return 0 if iguais else 1


def recalibra() -> int:
    """Re-read the five quantities on the PT authors' subset, validate the rule on ours and write the
    re-read tree and configuration.
    """
    pxeo, pxeo2, pxeo3, pxeo4, pxeo6, *_ = _importa()
    nossa = amostra(RAIZ / "calibration_instances" / "npm" / "ssp-npm-set-ii" / "ours" / "manifest_npm_setII.csv")
    pt = amostra(RAIZ / "calibration_instances" / "npm" / "ssp-npm-set-ii" / "pt" / "manifest_npm_setII.csv")
    print(f"nossa amostra: {len(nossa)}   amostra do PT: {len(pt)}\n")

    print("1. limiares, pela regra do ponto medio")
    L_nosso, L_pt = limiares_na_amostra(nossa), limiares_na_amostra(pt)
    print(f"   {'limiar':<18}{'publicado':>11}{'nossa':>10}{'PT':>10}   intervalo do PT")
    for k in L_pt:
        print(f"   {k:<18}{L_pt[k]['publicado']:>11.4f}{L_nosso[k]['relido']:>10.4f}"
              f"{L_pt[k]['relido']:>10.4f}   [{L_pt[k]['intervalo'][0]:.4f}, "
              f"{L_pt[k]['intervalo'][1]:.4f}]")

    print("\n2. ALPHA0, pela mediana das inclinacoes -- a regra e' validada na NOSSA amostra")
    A_nosso = alpha_na_amostra(nossa)
    pub = pxeo3.ALPHA0
    erro = abs(A_nosso["relido"] - pub)
    print(f"   hybrid nas nossas 48: {A_nosso['instancias_hybrid']}")
    for i, d in A_nosso["por_instancia"].items():
        print(f"      ins{i}: mediana {d['mediana']:.4f}  faixa "
              f"[{d['min']:.3f}, {d['max']:.3f}]  n={d['n']}")
    print(f"   regra na nossa amostra: {A_nosso['relido']:.4f}   publicado: {pub}   "
          f"erro {erro:.4f} (tolerancia {TOL_ALPHA})")
    if erro > TOL_ALPHA:
        print("   ABORTA: a regra nao reproduz o valor publicado, logo nao e' a regra que o "
              "produziu.\n   Aplicar uma regra errada a' amostra do PT nao responderia nada.")
        return 1
    print("   regra VALIDADA.")
    A_pt = alpha_na_amostra(pt)
    print(f"   hybrid nas 48 do PT: {A_pt['instancias_hybrid']}")
    for i, d in A_pt["por_instancia"].items():
        print(f"      ins{i}: mediana {d['mediana']:.4f}  faixa "
              f"[{d['min']:.3f}, {d['max']:.3f}]  n={d['n']}")
    print(f"   ALPHA0 relido na amostra do PT: {A_pt['relido']:.4f}")

    novos = {k: L_pt[k]["relido"] for k in L_pt}
    novos["ALPHA0"] = A_pt["relido"]

    print("\n3. materializa a arvore recalibrada")
    d = ARVORE
    d.mkdir(parents=True, exist_ok=True)
    for f in sorted(os.listdir(SETII)):
        o = SETII / f
        if o.is_dir() or f.endswith((".pyc", ".jsonl", ".log", ".md")):
            continue
        if f not in FONTES:
            shutil.copyfile(o, d / f)
    troca = {
        "pxeo2.py": [(r"^TIGHT_MAX_RATIO = [\d.]+", f"TIGHT_MAX_RATIO = {novos['TIGHT_MAX_RATIO']:.6f}"),
                     (r"^HYBRID_MAX_RATIO = [\d.]+", f"HYBRID_MAX_RATIO = {novos['HYBRID_MAX_RATIO']:.6f}")],
        "pxeo4.py": [(r"^SPARSE_MAX_RATIO = [\d.]+", f"SPARSE_MAX_RATIO = {novos['SPARSE_MAX_RATIO']:.6f}"),
                     (r"^JT_MIN = [\d.]+", f"JT_MIN = {int(round(novos['JT_MIN']))}")],
        "pxeo3.py": [(r"^ALPHA0 = [\d.]+", f"ALPHA0 = {novos['ALPHA0']:.6f}")],
    }
    for f in FONTES:
        txt = (SETII / f).read_text(encoding="utf-8")
        for pad, novo in troca.get(f, []):
            txt, n = re.subn(pad, novo, txt, count=1, flags=re.M)
            if n != 1:
                raise SystemExit(f"nao achei {pad!r} em {f} -- o codigo mudou; conserte antes")
        (d / f).write_text(txt, encoding="utf-8")
    cfg = dict(rotulo="treinoPT",
               descricao="pxeo6 com os parametros LIDOS DA AMOSTRA relidos nas 48 do PT; "
                         "as constantes sem registro de proveniencia ficam identicas",
               regra_limiares="ponto medio do intervalo admissivel na amostra",
               regra_alpha0=f"mediana das inclinacoes (trocas KTNS - z)/|S_k|, sementes "
                            f"{SEMENTES_DETECTOR}; validada na nossa amostra "
                            f"({A_nosso['relido']:.4f} contra {pub} publicado)",
               arvore=str(d.relative_to(RAIZ)),
               relidos=novos, limiares_detalhe=L_pt, alpha_detalhe=A_pt,
               hashes=hashes(d))
    (SAIDA / "config_treinoPT.json").write_text(json.dumps(cfg, indent=1), encoding="utf-8")
    print(f"   {d.relative_to(RAIZ)} gravada; hashes: {len(cfg['hashes'])} fontes")
    import subprocess
    cod = ("import sys;sys.path.insert(0,r'%s');import pxeo2,pxeo3,pxeo4;"
           "print(pxeo2.TIGHT_MAX_RATIO,pxeo2.HYBRID_MAX_RATIO,pxeo4.SPARSE_MAX_RATIO,"
           "pxeo4.JT_MIN,pxeo3.ALPHA0,pxeo3.__file__)" % d)
    r = subprocess.run([sys.executable, "-c", cod], capture_output=True, text=True)
    saida = r.stdout.strip()
    print(f"   conferencia em processo limpo: {saida}")
    esperado = [novos["TIGHT_MAX_RATIO"], novos["HYBRID_MAX_RATIO"],
                novos["SPARSE_MAX_RATIO"], novos["JT_MIN"], novos["ALPHA0"]]
    try:
        lido = [float(x) for x in saida.split()[:5]]
    except Exception:
        print(f"   FALHA ao conferir: {r.stdout}{r.stderr}")
        return 1
    if any(abs(a - b) > 1e-6 for a, b in zip(lido, esperado)) or ARVORE.name not in saida:
        print(f"   FALHA: a arvore nao carrega os valores novos.  esperado {esperado}")
        return 1
    print("   OK: a arvore recalibrada carrega os cinco valores relidos.")
    return 0


def compara() -> int:
    """Print the published and re-read quantities and which instances change procedure."""
    a = SAIDA / "config_publicada.json"
    b = SAIDA / "config_treinoPT.json"
    if not a.exists() or not b.exists():
        raise SystemExit("rode --congela e --recalibra antes")
    A = json.loads(a.read_text(encoding="utf-8"))
    B = json.loads(b.read_text(encoding="utf-8"))
    print("pxeo6 publicado  x  pxeo6 recalibrado nas 48 do PT\n")
    print(f"  {'parametro':<18}{'publicado':>12}{'treinoPT':>12}{'muda?':>8}   proveniencia")
    for k, v in A["constantes"].items():
        novo = B["relidos"].get(k, v["v"])
        muda = "SIM" if str(novo) != str(v["v"]) else "-"
        nf = f"{novo:.4f}" if isinstance(novo, float) else str(novo)
        vf = f"{v['v']:.4f}" if isinstance(v["v"], float) else str(v["v"])
        print(f"  {k:<18}{vf:>12}{nf:>12}{muda:>8}   {v['prov']}  [{v['modo']}]")
    dif = [f for f in A["hashes"] if A["hashes"][f] != B["hashes"].get(f)]
    print(f"\n  fontes que diferem entre as duas arvores: {dif or 'nenhuma'}")
    return 0


def main(argv=None) -> int:
    """Command-line entry point."""
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--congela", action="store_true")
    ap.add_argument("--recalibra", action="store_true")
    ap.add_argument("--compara", action="store_true")
    a = ap.parse_args(argv)
    if a.congela:
        return congela()
    if a.recalibra:
        return recalibra()
    if a.compara:
        return compara()
    ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
