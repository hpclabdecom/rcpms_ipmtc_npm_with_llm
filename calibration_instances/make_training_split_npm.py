#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Our SSP-NPM subsets: the 48 SSP-NPM-II development instances (two per cell of the factorial
design) and the 16 SSP-NPM-I instances of the adaptation check (two per group).

Copies the instances listed in opus5x_fable5x/npm/reference/sample_10pct*.json into
calibration_instances/npm and writes the manifests; --check verifies them.
"""
from __future__ import annotations
import argparse, csv, json, os, random, re, shutil, sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
REPO = AQUI.parent
NPM = REPO / "opus5x_fable5x" / "npm" / "reference"
TREINO = AQUI / "npm"
INST = REPO / "calmels_pt_brkga_git" / "ILS_SSP-NPM" / "Heuristics" / "instances"

FONTES = {
    "setI": dict(json_amostra=NPM / "sample_10pct_setI.json", origem=INST / "SSP-NPM-I",
                 destino=TREINO / "ssp-npm-set-i" / "ours", manifesto=TREINO / "ssp-npm-set-i" / "manifest_npm_setI.csv",
                 rotulo="SSP-NPM-I", papel="validacao (A/B do limiar, 15/09/2026)", ordem="numero"),
    "setII": dict(json_amostra=NPM / "sample_10pct.json", origem=INST / "SSP-NPM-II",
                  destino=TREINO / "ssp-npm-set-ii" / "ours" / "npm_setII", manifesto=TREINO / "ssp-npm-set-ii" / "ours" / "manifest_npm_setII.csv",
                  rotulo="SSP-NPM-II", papel="desenvolvimento (limiares e constantes)", ordem="nome"),
}
RE_I = re.compile(r"ins(\d+)_m=(\d+)_j=(\d+)_t=(\d+)_var=(\d+)\.csv$")
RE_II = re.compile(r"ins(\d+)_m=(\d+)_j=(\d+)_t=(\d+)_sw=(\w+)_dens=(\w+)_var=(\d+)\.csv$")


def campos(nome):
    """Parse m, j, t, switch level, density and variant from an SSP-NPM-II instance name."""
    m = RE_II.match(nome)
    if m:
        return dict(num=int(m.group(1)), m=int(m.group(2)), j=int(m.group(3)), t=int(m.group(4)),
                    sw=m.group(5), dens=m.group(6), var=int(m.group(7)),
                    cell="m=%s_j=%s_t=%s_sw=%s_dens=%s" % m.group(2, 3, 4, 5, 6))
    m = RE_I.match(nome)
    if m:
        return dict(num=int(m.group(1)), m=int(m.group(2)), j=int(m.group(3)), t=int(m.group(4)),
                    sw="", dens="", var=int(m.group(5)), cell="m=%s_j=%s_t=%s" % m.group(2, 3, 4))
    raise SystemExit("nome de instancia nao reconhecido: %s" % nome)


def nomes(payload):
    """List the instance names of a subset in cell order."""
    return [n for c in sorted(payload["cells"]) for n in payload["cells"][c]]


def confere(chave, f):
    """Verify a stored subset: two instances per cell and byte identity with the originals."""
    p = json.loads(f["json_amostra"].read_text(encoding="utf-8"))
    pop = [x.name for x in f["origem"].glob("ins*.csv")]
    pop = sorted(pop, key=(lambda n: campos(n)["num"]) if f["ordem"] == "numero" else None)
    if not pop:
        print("  %-6s instancias nao encontradas em %s -- conferencia pulada" % (chave, f["origem"]))
        return None
    cells = {}
    for n in pop:
        cells.setdefault(campos(n)["cell"], []).append(n)
    rng = random.Random(p["seed"])
    redes = {c: sorted(rng.sample(cells[c], p["per_cell"])) for c in sorted(cells)}
    igual = redes == {c: sorted(v) for c, v in p["cells"].items()}
    print("  %-6s %3d de %3d (%.0f%%) | %2d celulas | semente %d | redesenho da semente: %s"
          % (chave, p["sampled"], p["population"], 100 * p["fraction"], len(p["cells"]),
             p["seed"], "IDENTICO" if igual else "DIVERGE"))
    if igual:
        print("         (ordenacao da populacao: por %s)" % f["ordem"])
    if not igual:
        so_arq = set(nomes(p)) - {n for v in redes.values() for n in v}
        print("     !! %d nome(s) so no arquivo: %s" % (len(so_arq), sorted(so_arq)[:4]))
    return p


def escreve(chave, f, p):
    """Copy the instances of a subset and write its manifest."""
    f["destino"].mkdir(parents=True, exist_ok=True)
    linhas = []
    for nome in nomes(p):
        org = f["origem"] / nome
        if not org.exists():
            print("     !! ausente: %s" % org); continue
        shutil.copy2(org, f["destino"] / nome)
        c = campos(nome)
        linhas.append(dict(stem=nome[:-4], num=c["num"], m=c["m"], j=c["j"], t=c["t"],
                           sw=c["sw"], dens=c["dens"], var=c["var"], cell=c["cell"],
                           papel=f["papel"],
                           source=str(org.relative_to(REPO)).replace(os.sep, "/")))
    with open(f["manifesto"], "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(linhas[0])); w.writeheader(); w.writerows(linhas)
    print("     -> %d instancias em %s e manifesto em %s"
          % (len(linhas), f["destino"].relative_to(REPO), f["manifesto"].relative_to(REPO)))


def main():
    """Command-line entry point."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true"); ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    if not (a.check or a.write): a.check = True
    print("amostras de 10% do SSP-NPM")
    for chave, f in FONTES.items():
        if not f["json_amostra"].exists():
            print("  %-6s SEM arquivo de amostra (%s)" % (chave, f["json_amostra"].name)); continue
        p = confere(chave, f)
        if a.write and p: escreve(chave, f, p)


if __name__ == "__main__":
    main()
