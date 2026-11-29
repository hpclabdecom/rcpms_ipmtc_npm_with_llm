"""Campaign driver of PX-EO on SSP-NPM-II and SSP-NPM-I.

Each (instance, run) receives the fixed group allowance of campanha_setII.py (Set-II)
or of ALLOW_I_* (Set-I) as nominal wall-clock budget, is solved by the selected engine
(pxeo6 in the campaigns) with 16 cooperative workers and a seed derived from the
master seed and the run number, is re-evaluated by fable_eval and is written as one
JSON record. A protocol manifest records the parameters and source hashes; re-running
resumes.
"""
from __future__ import annotations
import argparse, glob, importlib, json, os, re, statistics, sys, time
from pathlib import Path

_HERE = os.path.dirname(os.path.abspath(__file__))
_PARENT = os.path.dirname(_HERE)
for _p in (_PARENT, _HERE):
    if _p not in sys.path: sys.path.insert(0, _p)

from paths import INST_I, INST_II, NPM_DIR, sample_names
from fable_eval import parse, evaluate
from campanha_setII import GRUPO_FMAX, GRUPO_TFT, BRKGA_SECONDS, ALLOWANCE, classe, semente_run
from campaign_common import (atomic_write_json, load_valid_json, protocol_manifest, bind_protocol,
                             overrun_pct)

ETIQUETA = {"pxeo3": "px-eo3", "pxeo4": "px-eo4", "pxeo6": "px-eo6"}
CAMPOS = ("format", "instance", "run", "objective", "value")
WORKERS_PROTOCOLO = 16
RUNS_PROTOCOLO = 10

# Set-I allowances per group, seconds (same origin as the Set-II allowances, see campanha_setII.py)
ALLOW_I_FMAX = {(2, 10, 10): 29.28, (2, 10, 15): 30.20, (2, 15, 10): 35.52, (2, 15, 15): 39.55,
             (3, 15, 15): 52.87, (3, 15, 20): 43.44, (3, 20, 15): 51.62, (3, 20, 20): 57.79}
ALLOW_I_TFT = {(2, 10, 10): 5.50, (2, 10, 15): 5.87, (2, 15, 10): 6.25, (2, 15, 15): 6.90,
            (3, 15, 15): 10.84, (3, 15, 20): 11.58, (3, 20, 15): 13.06, (3, 20, 20): 14.28}


def inst_dir(conj: str) -> str:
    """Return the instance folder of Set-I or Set-II."""
    return INST_I if conj == "I" else INST_II


REF_ORCAMENTO = "grupo"       # "brkga": allowances = BRKGA+VND group mean times (--orcamento-ref brkga)
_BRKGA_I = None


def _brkga_setI():
    """Read the published BRKGA+VND group times of Set-I."""
    global _BRKGA_I
    if _BRKGA_I is None:
        import csv
        f = os.path.join(_PARENT, "exact solver", "reference", "brkga_vnd_setI_groups.csv")
        with open(f, encoding="utf-8") as fh:
            _BRKGA_I = {(int(r["m"]), int(r["j"]), int(r["t"]), r["objective"]): float(r["brkga_seconds"])
                        for r in csv.DictReader(fh)}
    return _BRKGA_I


def orcamento(obj: str, nome: str, override=None, conj: str = "II") -> float:
    """Return the nominal budget of an instance: override, BRKGA+VND time (Set-I option) or the fixed
    group allowance.
    """
    if override: return float(override)
    if conj == "I" and REF_ORCAMENTO == "brkga":
        return _brkga_setI()[tuple(classe(nome)) + (obj,)]
    if REF_ORCAMENTO == "brkga":            # Set-II: third entry of the group tables = BRKGA+VND mean seconds
        return float((GRUPO_FMAX if obj == "fmax" else GRUPO_TFT)[classe(nome)][BRKGA_SECONDS])
    if conj == "I":
        return float((ALLOW_I_FMAX if obj == "fmax" else ALLOW_I_TFT)[classe(nome)])
    return float((GRUPO_FMAX if obj == "fmax" else GRUPO_TFT)[classe(nome)][ALLOWANCE])


OBJ_DIR = {"fmax": "makespan", "tft": "tft"}


def out_dir(obj: str, tag: str, conj: str = "II") -> Path:
    """Return the output folder of a campaign."""
    from paths import ROOT as _ROOT
    conjunto = "ssp-npm-set-ii" if conj == "II" else "ssp-npm-set-i"
    if tag and tag.startswith("smoke"):
        return Path(_ROOT) / "results" / "smoke" / f"npm_{conjunto}_{tag}" / OBJ_DIR[obj]
    campanha = tag if tag else ("full_16w_minipc" if conj == "II" else "heuristic_16w_minipc")
    return Path(_ROOT) / "results" / "npm" / conjunto / campanha / OBJ_DIR[obj]


def nome_arquivo(algo: str, nome: str, u: int) -> str:
    """Return the record file name of an (engine, instance, run)."""
    return f"{algo}_{nome[:-4]}_r{u}.json"


def instancias(select: str, conj: str = "II"):
    """List the instances of a selection: all, our development subset or a given list."""
    if select == "amostra":
        if conj == "I":
            d = json.load(open(os.path.join(NPM_DIR, "sample_10pct_setI.json"), encoding="utf-8"))
            nomes = [n for v in d["cells"].values() for n in v]
        else:
            nomes = list(sample_names())
    else:
        nomes = [os.path.basename(p) for p in glob.glob(os.path.join(inst_dir(conj), "ins*.csv"))]
    return sorted(nomes, key=lambda n: (classe(n), int(re.match(r"ins(\d+)_", n).group(1))))


def roda_uma(motor_nome: str, nome: str, obj: str, u: int, tl: float, workers: int, mestra: int,
             algo: str, phash: str, conj: str = "II", partida: float = 0.0):
    """Solve one (instance, run), re-evaluate the schedule and write its JSON record."""
    motor = importlib.import_module(motor_nome)
    caminho = os.path.join(inst_dir(conj), nome)
    r_seed = semente_run(mestra, u)
    try:
        modo = motor.decide_mode(caminho, obj)
    except Exception:
        modo = None
    tl_eff = max(0.5, tl - partida)
    t0 = time.perf_counter()
    val, seqs, evals = motor.run_parallel(caminho, obj, tl_eff, workers, seed=r_seed, verbose=False)
    wall = time.perf_counter() - t0
    inst = parse(caminho)
    ev = evaluate(inst, seqs)
    if ev[obj] != val:
        raise AssertionError(f"re-avaliacao independente divergiu em {nome} r{u}: evaluate={ev} solver={val}")
    return dict(format=f"ssp-npm-{conj.lower()}/1", conjunto=conj, instance=nome, run=u, objective=obj, value=int(val), all=ev,
                sequence=seqs, requested_budget=tl, budget_passed=round(tl_eff, 3),
                startup_correction=round(partida, 3), wall_seconds=round(wall, 2),
                overrun_pct=round(overrun_pct(tl, wall), 3), workers=workers, seed=r_seed,
                master_seed=mestra, walker_seed_rule="10^4*r+w", evals=evals, mode=modo,
                algo=algo, motor=motor_nome, protocol_hash=phash, classe=list(classe(nome)),
                finished_at=time.strftime("%Y-%m-%d %H:%M:%S"))


def mede_partida(motor_nome: str, conj: str, obj: str, workers: int, amostras: int = 3) -> float:
    """Measure the start-up overhead of the engine on a few instances."""
    import importlib, statistics as _st
    motor = importlib.import_module(motor_nome)
    todas = sorted(os.path.basename(x) for x in glob.glob(os.path.join(inst_dir(conj), "ins*.csv")))
    porclasse = {}
    for nm in todas:
        porclasse.setdefault(classe(nm), nm)
    alvos = list(porclasse.values())[:max(1, amostras)]
    base = 3.0; v = []
    for i, nm in enumerate(alvos):
        caminho = os.path.join(inst_dir(conj), nm)
        t0 = time.perf_counter()
        motor.run_parallel(caminho, obj, base, workers, seed=1 + i, verbose=False)
        v.append(max(0.0, time.perf_counter() - t0 - base))
    return round(_st.median(v), 3)


def _limiares():
    """Return the TFT detector thresholds of pxeo4, if available."""
    try:
        import pxeo4
        return pxeo4.JT_MIN, pxeo4.SPARSE_MAX_RATIO
    except Exception:
        return None, None


def estado(a, dirp: Path, algo: str, nomes):
    """Report completed, damaged and pending runs of a campaign."""
    feitos, danificados = {}, []
    for path in sorted(dirp.glob(f"{algo}_*.json")):
        v = load_valid_json(path, CAMPOS)
        if v is None: danificados.append(path.name)
        else: feitos[path.name] = v
    if danificados:
        print(f"  {len(danificados)} arquivo(s) danificado(s) serao refeitos: {danificados[:3]}")
    por_inst = {}
    for v in feitos.values():
        por_inst.setdefault(v["instance"], []).append(v)
    n_runs = [len(por_inst.get(n, [])) for n in nomes]
    print(f"{dirp.name}/{algo}: {len(feitos)} execucoes gravadas em {sum(1 for x in n_runs if x)} de {len(nomes)} "
          f"instancias; completas (>= {a.runs} exec.): {sum(1 for x in n_runs if x >= a.runs)}")
    if feitos:
        ov = [v["overrun_pct"] for v in feitos.values()]
        print(f"  estouro do orcamento: medio {statistics.mean(ov):+.2f}%, maximo {max(ov):+.2f}%, "
              f"acima de 0: {sum(1 for x in ov if x > 0)}/{len(ov)}; workers: {sorted(set(v['workers'] for v in feitos.values()))}")
        bad = [k for k, v in feitos.items() if v["workers"] != WORKERS_PROTOCOLO]
        if bad: print(f"  !! {len(bad)} resultado(s) com workers != {WORKERS_PROTOCOLO}: {bad[:3]}")
    return feitos


def main():
    """Command-line entry point: plan the runs in run-major order and execute them."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--obj", default="tft", choices=["fmax", "tft"])
    ap.add_argument("--motor", default="pxeo6", choices=list(ETIQUETA))
    ap.add_argument("--runs", type=int, default=RUNS_PROTOCOLO, help="execucoes por instancia (protocolo: 10)")
    ap.add_argument("--workers", type=int, default=WORKERS_PROTOCOLO)
    ap.add_argument("--forcar-workers", action="store_true", help="permite workers != 16 (fora do protocolo)")
    ap.add_argument("--seed", type=int, default=20260910, help="semente mestra (a mesma das campanhas anteriores do NPM)")
    ap.add_argument("--select", default="todas", choices=["todas", "amostra"])
    ap.add_argument("--time", type=float, default=None, help="sobrescreve o orcamento (so para smoke; muda o hash do protocolo)")
    ap.add_argument("--tag", default="", help="sufixo do diretorio (smoke, etc.)")
    ap.add_argument("--listar", action="store_true"); ap.add_argument("--estado", action="store_true")
    ap.add_argument("--limite", type=int, default=0, help="roda so as N primeiras execucoes pendentes (smoke)")
    ap.add_argument("--partida", type=float, default=None,
                    help="custo de partida em segundos (so --set I); sobrescreve a medicao automatica")
    ap.add_argument("--set", dest="conj", default="II", choices=["I", "II"],
                    help="II = 480 instancias; I = 160")
    ap.add_argument("--orcamento-ref", default="grupo", choices=["grupo", "brkga"],
                    help="grupo: orcamento fixo por grupo (campanha_setII.py, ALLOW_I_*); brkga: orcamento = tempo medio "
                         "do BRKGA+VND por grupo (Set-I: exact solver/reference/brkga_vnd_setI_groups.csv; Set-II: "
                         "tabelas de campanha_setII.py); saida em brkga_time_16w_minipc[_amostra]")
    a = ap.parse_args()
    if a.orcamento_ref == "brkga":
        global REF_ORCAMENTO
        REF_ORCAMENTO = "brkga"
        a.tag = a.tag or "brkga_time_16w_minipc" + {"amostra": "_amostra"}.get(a.select, "")
    if a.workers != WORKERS_PROTOCOLO and not a.forcar_workers:
        raise SystemExit(f"protocolo: {WORKERS_PROTOCOLO} caminhantes por execucao. Use --forcar-workers para sair dele.")
    algo = ETIQUETA[a.motor]
    dirp = out_dir(a.obj, a.tag or ({"amostra": "amostra"}.get(a.select, "")), a.conj)
    nomes = instancias(a.select, a.conj)
    if a.estado:
        estado(a, dirp, algo, nomes); return
    fontes = [Path(_HERE) / f for f in ("pxeo.py", "pxeo2.py", "pxeo3.py", "pxeo3_tt.py", "pxeo4.py", "pxeo6.py",
                                        "npmx.c", "campanha_setII.py")]
    partida = 0.0
    if a.conj == "I" and not a.listar and not a.estado:
        partida = a.partida if a.partida is not None else mede_partida(a.motor, a.conj, a.obj, a.workers)
        print(f"custo de partida {'informado' if a.partida is not None else 'medido'} nesta maquina "
              f"({a.workers} processos): {partida:.2f} s "
              f"-- sera descontado do orcamento de cada execucao", flush=True)
    extra = {} if a.conj == "II" else dict(conjunto="I", budget_setI=("BRKGA+VND mean wall-clock per group" if a.orcamento_ref == "brkga"
                                                                        else "fixed allowance per group (campanha_final.ALLOW_I_*)"),
                                           jt_min=_limiares()[0], sparse_max_ratio=_limiares()[1],
                                           startup_correction="measured per machine at campaign start")
    man = protocol_manifest(Path(_PARENT).parent, algo, [f for f in fontes if f.exists()],
                            objective=a.obj, workers=a.workers, master_seed=a.seed, seed_rule="r=(master%100000)+u; walker=10^4*r+w",
                            budget=(f"override {a.time}s" if a.time else "BRKGA+VND mean wall-clock per class"
                                    if a.orcamento_ref == "brkga" else "fixed allowance per class (campanha_setII.GRUPO_*)"),
                            select=a.select, **extra)
    phash = bind_protocol(dirp, man, filename=f"protocol_{algo}.json")
    feitos = estado(a, dirp, algo, nomes)
    pend = [(u, nm) for u in range(1, a.runs + 1) for nm in nomes if nome_arquivo(algo, nm, u) not in feitos]
    if a.limite: pend = pend[:a.limite]
    total = sum(orcamento(a.obj, nm, a.time, a.conj) for _, nm in pend)
    print(f"{len(pend)} execucoes pendentes ({len(nomes)} instancias x {a.runs}); relogio nominal {total/3600:.1f} h "
          f"(uma instancia por vez, {a.workers} caminhantes)", flush=True)
    if a.listar or not pend:
        return
    import npmx; npmx.build()
    t_ini = time.time(); gasto = 0.0
    for i, (u, nm) in enumerate(pend, 1):
        tl = orcamento(a.obj, nm, a.time, a.conj)
        try:
            rec = roda_uma(a.motor, nm, a.obj, u, tl, a.workers, a.seed, algo, phash, a.conj, partida)
        except Exception as e:
            import traceback
            atomic_write_json(dirp / (nome_arquivo(algo, nm, u) + ".erro"),
                              dict(instance=nm, run=u, objective=a.obj, erro=repr(e), traceback=traceback.format_exc()[-3000:]))
            print(f"[{i}/{len(pend)}] r{u} {nm[:44]:44s} ERRO {e!r} (gravado em .erro; volta para a fila)", flush=True)
            continue
        atomic_write_json(dirp / nome_arquivo(algo, nm, u), rec)
        gasto += rec["wall_seconds"]
        resta = (total - gasto) if total > gasto else 0
        print(f"[{i}/{len(pend)}] r{u} {nm[:44]:44s} = {rec['value']:8d} ({rec['wall_seconds']:.0f}s, "
              f"{rec['overrun_pct']:+.1f}%) {rec['mode'] or ''}  ~{resta/3600:.1f} h restantes", flush=True)
    print(f"pronto: {time.time()-t_ini:.0f} s de relogio nesta sessao")


if __name__ == "__main__":
    main()
