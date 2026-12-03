#!/usr/bin/env python3
"""Denominators of the two construction ratios that select the PX-EO search procedure.

For makespan, pxeo2.tight_ratio divides the summed evaluated machine costs by the summed relaxed costs of two
tool-affinity constructions; for TFT on instances with n*l >= pxeo4.JT_MIN, pxeo4.sparse_ratio_tft divides the KTNS
insertions of one construction by its summed union bounds. Both functions return 1 when the denominator is zero. This
script recomputes numerator and denominator with the same calls, checks that their quotient equals the value the solver
uses, and writes results/npm/detector_denominators.csv: set, instance, objective, numerator, denominator, ratio and
the procedure the thresholds select.

    python detector_denominators.py            # 160 + 480 makespan ratios, 240 TFT ratios; an interrupted call resumes
    python detector_denominators.py --check    # recomputes everything and compares with the stored file
"""
from __future__ import annotations

import argparse, csv, glob, multiprocessing as mp, os, random, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import npmx, pxeo, pxeo2, pxeo4  # noqa: E402
from fable_eval import parse  # noqa: E402
from npmx import Kernel  # noqa: E402
from paths import INST_I, INST_II, ROOT  # noqa: E402

OUT = os.path.join(ROOT, "results", "npm", "detector_denominators.csv")
SEED = 7


def makespan_terms(inst, K):
    """Numerator and denominator of pxeo2.tight_ratio."""
    num = den = 0
    for s_ in (SEED, SEED + 1):
        E = pxeo.construir_afinidade(pxeo.Estado(inst, K, "fmax"), random.Random(s_))
        for k, s in enumerate(E.seqs):
            if len(s) < 2:
                continue
            sq, c = K.local_search(s, k, "fmax")
            U = set().union(*(inst["tools"][j] for j in sq))
            num += c
            den += sum(inst["proc"][k][j] for j in sq) + inst["sw"][k] * max(0, len(U) - inst["cap"][k])
    return num, den


def tft_terms(inst, K):
    """Numerator and denominator of pxeo4.sparse_ratio_tft."""
    tot = z = 0
    E = pxeo.construir_afinidade(pxeo.Estado(inst, K, "tft"), random.Random(SEED))
    for k, s in enumerate(E.seqs):
        if len(s) < 2:
            continue
        U = set().union(*(inst["tools"][j] for j in s))
        z += max(0, len(U) - inst["cap"][k])
        tot += sum(K.ktns(s, k))
    return tot, z


FIELDS = ["set", "instance", "objective", "numerator", "denominator", "ratio", "procedure"]


def instance_files():
    """List (set label, path) of the SSP-NPM-I and SSP-NPM-II instances in instance order."""
    out = []
    for label, folder in (("I", INST_I), ("II", INST_II)):
        files = sorted(glob.glob(os.path.join(folder, "ins*.csv")),
                       key=lambda p: int(re.search(r"ins(\d+)_", os.path.basename(p)).group(1)))
        out += [(label, path) for path in files]
    return out


def instance_rows(item):
    """Compute the ratios of one instance: makespan always, TFT on SSP-NPM-II when n*l >= pxeo4.JT_MIN."""
    label, path = item
    inst = parse(path)
    K = Kernel(inst)
    name = os.path.basename(path)
    num, den = makespan_terms(inst, K)
    ratio = num / den if den else 1.0
    if ratio != pxeo2.tight_ratio(inst, K):
        raise SystemExit(f"{name}: makespan ratio differs from pxeo2.tight_ratio")
    mode = "set-guided" if ratio <= pxeo2.TIGHT_MAX_RATIO else "hybrid" if ratio <= pxeo2.HYBRID_MAX_RATIO else "direct"
    out = [dict(set=label, instance=name, objective="makespan", numerator=num, denominator=den,
                ratio=f"{ratio:.6f}", procedure=mode)]
    if label == "II" and inst["j"] * inst["t"] >= pxeo4.JT_MIN:
        num, den = tft_terms(inst, K)
        ratio = num / den if den else 1.0
        if ratio != pxeo4.sparse_ratio_tft(inst, K):
            raise SystemExit(f"{name}: TFT ratio differs from pxeo4.sparse_ratio_tft")
        mode = "prefix-guided" if ratio <= pxeo4.SPARSE_MAX_RATIO else "direct"
        out.append(dict(set=label, instance=name, objective="tft", numerator=num, denominator=den,
                        ratio=f"{ratio:.6f}", procedure=mode))
    return out


def stored(path):
    """Read the rows already written to a file."""
    if not os.path.exists(path):
        return []
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def compute(path, workers):
    """Append the rows of the instances not yet in the file, in instance order; an interrupted call resumes."""
    done = {r["instance"] for r in stored(path)}
    todo = [item for item in instance_files() if os.path.basename(item[1]) not in done]
    fresh = not os.path.exists(path)
    with open(path, "a", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=FIELDS, lineterminator="\n")
        if fresh:
            writer.writeheader()
        with mp.Pool(workers) as pool:
            for result in pool.imap(instance_rows, todo):
                writer.writerows(result)
                fh.flush()


def main(argv=None):
    """Write the table, or compare a fresh computation with the stored file."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="recompute everything and compare with the stored file")
    parser.add_argument("--out", default=OUT, help="output file")
    parser.add_argument("--workers", type=int, default=os.cpu_count(), help="processes")
    args = parser.parse_args(argv)
    npmx.build()
    target = args.out + ".check" if args.check else args.out
    if args.check and os.path.exists(target):
        os.remove(target)
    compute(target, args.workers)
    table = stored(target)
    for objective in ("makespan", "tft"):
        sel = [r for r in table if r["objective"] == objective]
        print(f"{objective}: {len(sel)} ratios, {sum(int(r['denominator']) > 0 for r in sel)} with a positive denominator")
    if args.check:
        same = os.path.exists(args.out) and open(args.out, encoding="utf-8").read() == open(target, encoding="utf-8").read()
        os.remove(target)
        print("check:", "file reproduced" if same else "file differs")
        return 0 if same else 1
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
