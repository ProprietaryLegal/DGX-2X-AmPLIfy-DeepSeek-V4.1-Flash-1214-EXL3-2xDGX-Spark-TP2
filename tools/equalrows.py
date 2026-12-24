#!/usr/bin/env python3
"""equalrows.py --ref LOG [LOG ...] --new LOG [LOG ...] [--replies 2]: milliseconds a writing round at EQUAL rows, two builds or two settings.

Each LOG is rank 0's TF_DSV41_ACCEPT_LOG of one start. A round checks one row a reply plus its guesses, and how many guesses a reply sends differs from
run to run with the text, so the plain mean of ms a round compares unlike rounds. Here only rounds with the same number of rows are compared: a 10 %
trimmed mean at each row count that every log has at least 8 times, weighted by the pooled counts.
  LOG may be LOG,TIMES,OFFSET,CELL to take one cell of it (see acceptance.py: TIMES has lines "cell start end" in UTC, OFFSET is time.time() -
  time.monotonic() on the head Spark).
Prints each start apart, so that the spread of the reference starts stands beside the difference. Nothing is judged here."""
import argparse, collections, sys
import acceptance as acc


def load(spec, S):
    p = spec.split(",")
    R = acc.rounds(open(p[0]))
    if len(p) == 4: R = dict(acc.cells(R, p[1], float(p[2])))[p[3]]
    elif len(p) != 1: sys.exit(f"{spec}: LOG or LOG,TIMES,OFFSET,CELL")
    by, wide = collections.defaultdict(list), 2 if S == 4 else 3      # guesses priced a reply: 3, with four replies 2
    for r in R:
        if r["S"] == S and len(r["asks"]) == S and r["ms"] < 90 and all(c["drafted"] for c in r["com"]) and all(len(a["q"]) == wide for a in r["asks"].values()):
            by[sum(c["rows"] for c in r["com"])].append(r["ms"])
    return by


def tmean(v):
    v = sorted(v); k = len(v) // 10; v = v[k:len(v) - k]
    return sum(v) / len(v)


a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
a.add_argument("--ref", nargs="+", required=True); a.add_argument("--new", nargs="+", required=True); a.add_argument("--replies", type=int, default=2, choices=(1, 2, 4))
o = a.parse_args()
D = [load(x, o.replies) for x in o.ref + o.new]
rows = [k for k in range(1, 33) if all(len(d.get(k, [])) >= 8 for d in D)]
if not rows: sys.exit("INCONCLUSIVE: no row count that every log has 8 times")
w = {k: sum(len(d[k]) for d in D) for k in rows}
m = [sum(w[k] * tmean(d[k]) for k in rows) / sum(w.values()) for d in D]
ref = m[:len(o.ref)]; base = sum(ref) / len(ref)
print(f"{o.replies} replies, rows {rows}, rounds {[sum(len(d[k]) for k in rows) for d in D]}")
print(f"reference {', '.join(f'{x:.2f}' for x in ref)} ms, mean {base:.2f}, spread {max(ref) - min(ref):.2f}")
for x, s in zip(m[len(o.ref):], o.new): print(f"new {x:.2f} ms: {x - base:+.2f} ms ({100 * (x / base - 1):+.1f} %)")
