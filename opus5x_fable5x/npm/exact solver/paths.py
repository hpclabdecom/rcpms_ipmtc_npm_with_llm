"""Locations of the SSP-NPM instances, references and results, resolved from the repository root."""
import os, glob
HERE = os.path.dirname(os.path.abspath(__file__))
def _repo_root():
    """Return the repository root: the first parent folder that contains calmels_pt_brkga_git/."""
    d = HERE
    while not os.path.isdir(os.path.join(d, "calmels_pt_brkga_git")):
        p = os.path.dirname(d)
        if p == d: raise RuntimeError("repo root (folder containing calmels_pt_brkga_git/) not found above " + HERE)
        d = p
    return d
ROOT = _repo_root()
def _find(sub):
    """Return a path below the repository root."""
    return os.path.join(ROOT, sub)
INST_I = _find(os.path.join("calmels_pt_brkga_git", "ILS_SSP-NPM", "Heuristics", "instances", "SSP-NPM-I"))
INST_II = _find(os.path.join("calmels_pt_brkga_git", "ILS_SSP-NPM", "Heuristics", "instances", "SSP-NPM-II"))
MATH_MODEL = _find(os.path.join("calmels_pt_brkga_git", "ILS_SSP-NPM", "Math_Model", "results"))
NPM_DIR = _find(os.path.join("opus5x_fable5x", "npm", "reference"))
BRKGA_CSV = os.path.join(NPM_DIR, "brkga_por_instancia.csv")
RESULTS = os.path.join(ROOT, "results", "npm", "ssp-npm-set-i", "full_16w_minipc", "w16_3600")
os.makedirs(RESULTS, exist_ok=True)

def inst_file(set_name, i=None, name=None):
    """Return the file of instance i (or of a given name) of SSP-NPM-I or SSP-NPM-II."""
    d = INST_I if set_name == "I" else INST_II
    if name: return os.path.join(d, name)
    g = glob.glob(os.path.join(d, f"ins{i}_*.csv")); assert len(g) == 1, (set_name, i, g); return g[0]

def sample_names():
    """Return the file names of our SSP-NPM-II development subset."""
    import json
    return [x for v in json.load(open(os.path.join(NPM_DIR, "sample_10pct.json")))["cells"].values() for x in v]
