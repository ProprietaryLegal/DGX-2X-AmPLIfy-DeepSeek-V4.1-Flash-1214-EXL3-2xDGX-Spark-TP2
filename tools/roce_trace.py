#!/usr/bin/env python3
"""roce_trace.py <file.r0> <file.r1> [--from SEQ] [--to SEQ] [--json OUT] | --self-test
What the exchanges of two Sparks cost, and where one waits for the other.
Reads the two files TF_TP_ROCE_TRACE leaves (zig/src/fabric/tp/roce_trace.zig). No clock is compared between ranks:
for one exchange, half the sum of the two ranks' (arrive - door) is the one-way time, half the difference who was late."""
import argparse, json, mmap, struct, sys
from collections import defaultdict
HDR = struct.Struct("<Q4Iq"); REC = struct.Struct("<2I5Q"); MAGIC = 0x3145434152544654; BASE = 4096
ROW = 10240          # bytes of one row's half (5,120 columns, BF16)
IN_ROUND = 81        # exchanges of a row's halves in a round: the embedding, then two a layer
MIN_ROUNDS, MIN_SHARE = 200, 0.90

def load(path):
    with open(path, "rb") as f:
        m = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
    magic, rank, size, cap, last, epoch = HDR.unpack_from(m, 0)
    if magic != MAGIC or size != REC.size: sys.exit(f"{path}: not a trace of this version")
    out = {}
    for i in range(cap):
        r = REC.unpack_from(m, BASE + i * REC.size)
        if r[1]: out[r[0]] = r
    return rank, last, epoch, out

def pct(v, q):
    v = sorted(v); return v[min(len(v) - 1, int(q * len(v)))] if v else float("nan")

def rounds(seq_bytes):
    """[(seq, bytes)] in order -> ([[seq of the 81 row halves]], halves in runs of 20 or more: a round or part of one; the
    drafter's few exchanges have such sizes too and are not counted): runs of consecutive exchanges of one row count (halves
    b, Engram rows 0.6 b, their projection 2.5 b) that hold exactly 81 halves. A read's chunk never matches: over 1 MiB
    it does not go this way. A run of draft or sampler exchanges ends a round."""
    out, run, b, prev, layer = [], [], 0, None, [0]
    def close():
        if len(run) >= 20: layer[0] += len(run)
        if len(run) == IN_ROUND: out.append(list(run))
    for s, n in seq_bytes:
        same = b and prev is not None and s == prev + 1 and (n == b or n * 10 == b * 6 or n * 10 == b * 25)
        if not same:
            close(); run, b = [], 0
            if n % ROW == 0: b = n
        elif n == b and len(run) == IN_ROUND:
            close(); run = []            # a round straight after a round
        if b and n == b: run.append(s)
        prev = s
    close()
    return out, layer[0]

def judge(lag, seq_bytes):
    """lag: seq -> ns (positive: rank 1 late). -> (verdict, facts)"""
    rs, halves = rounds(seq_bytes)
    rs = [r for r in rs if all(s in lag for s in r)]
    share = IN_ROUND * len(rs) / halves if halves else 0.0
    f = {"rounds": len(rs), "share_in_rounds": share}
    if len(rs) < MIN_ROUNDS or share < MIN_SHARE: return "INCONCLUSIVE", f
    n = len(rs)
    unsigned = [sum(abs(lag[r[p]]) for r in rs) / n / 1e3 for p in range(IN_ROUND)]
    signed = [sum(lag[r[p]] for r in rs) / n / 1e3 for p in range(IN_ROUND)]
    w = sum(unsigned); layers = sum(unsigned[1:])
    f.update(wait_ms=w / 1e3, start_us=unsigned[0], start_signed_us=signed[0], signed_us=signed,
             one_spark=abs(sum(signed[1:])) / layers if layers else 0.0, by_place=sum(map(abs, signed)) / w if w else 0.0)
    if w < 500: return "UNDER 0.5 MS", f
    if w < 1000: return "0.5 TO 1 MS", f
    if unsigned[0] >= 0.5 * w: return "START", f
    if f["one_spark"] >= 0.7: return "ONE SPARK", f
    if f["by_place"] >= 0.7: return "PLACE", f
    return "SCATTER", f

def self_test():
    def make(wait):  # 300 rounds of 5 rows: embedding, two Engram pairs, 80 halves, then a choice and a draft
        sb, lag, s = [], {}, 0
        for i in range(300):
            for p in range(IN_ROUND):
                s += 1; sb.append((s, 5 * ROW)); lag[s] = wait(i, p)
                if p in (3, 29):
                    for b in (5 * 6144, 5 * 25600): s += 1; sb.append((s, b)); lag[s] = 0
            for b in (80, *[10 * ROW] * 7, 1024, 1024): s += 1; sb.append((s, b)); lag[s] = 0
        return judge(lag, sb)
    # by hand: 80 x 5 us = 0.4 ms; 80 x 10 us = 0.8; 1,000 us at the first of 81; 80 x 20 us = 1.6 one way, by turns, by chance
    want = [("UNDER 0.5 MS", lambda i, p: 5000 * (p > 0)), ("0.5 TO 1 MS", lambda i, p: 10000 * (p > 0)),
            ("START", lambda i, p: 1000000 if p == 0 else 1000), ("ONE SPARK", lambda i, p: -20000 * (p > 0)),
            ("PLACE", lambda i, p: 0 if p == 0 else (20000 if p % 2 else -20000)),
            ("SCATTER", lambda i, p: 0 if p == 0 else (20000 if (i + p) % 2 else -20000))]
    for name, w in want:
        v, f = make(w)
        if v != name or f["rounds"] != 300: sys.exit(f"SELF-TEST FAIL: wanted {name}, got {v} {f['rounds']} rounds")
    if judge({}, [(1, ROW)])[0] != "INCONCLUSIVE": sys.exit("SELF-TEST FAIL: too few rounds must be INCONCLUSIVE")
    print("self-test: 7 cases pass")

def main():
    if sys.argv[1:] == ["--self-test"]: return self_test()
    ap = argparse.ArgumentParser(); ap.add_argument("r0"); ap.add_argument("r1"); ap.add_argument("--from", dest="lo", type=int, default=0)
    ap.add_argument("--to", dest="hi", type=int, default=1 << 32); ap.add_argument("--json"); a = ap.parse_args()
    k0, last0, _, A = load(a.r0); k1, last1, _, B = load(a.r1)
    if (k0, k1) != (0, 1): sys.exit(f"give rank 0's file first (got ranks {k0}, {k1})")
    print(f"last exchange recorded: rank 0 {last0}, rank 1 {last1}" + ("" if last0 == last1 else "   DIFFERENT: one rank never started the other's last exchange"))
    seqs = [s for s in sorted(A.keys() & B.keys()) if a.lo <= s <= a.hi]
    use, half = [], 0
    for s in seqs:
        x, y = A[s], B[s]
        if not all((x[2], y[2], x[4], y[4], x[5], y[5])): half += 1; continue
        use.append((s, x, y))
    if not use: sys.exit("INCONCLUSIVE: no exchange is complete on both ranks")
    by, lag = defaultdict(list), {}
    for s, x, y in use:
        a0, a1 = x[4] - x[2], y[4] - y[2]
        lag[s] = (a0 - a1) / 2
        by[x[1]].append(((a0 + a1) / 2e3, (a0 - a1) / 2e3, (x[5] - max(x[4], x[2])) / 1e3, (y[5] - max(y[4], y[2])) / 1e3))
    print(f"{len(use)} exchanges complete on both ranks, {half} not (left out)")
    print("  bytes      n | one way us p50   p90   p99 | rank 1 late %  wait for the late one us mean   p50   p90   p99 | copy-out us p50 r0/r1")
    tot = [0.0, 0.0, 0]
    for b, v in sorted(by.items()):
        ow = [t[0] for t in v]; lg = [t[1] for t in v]; w = [abs(t) for t in lg]
        tot[0] += sum(ow); tot[1] += sum(w); tot[2] += len(v)
        print(f"{b:7d} {len(v):6d} | {pct(ow,.5):13.1f} {pct(ow,.9):5.1f} {pct(ow,.99):5.1f} | {100*sum(t>0 for t in lg)/len(lg):13.1f} {sum(w)/len(w):34.1f} {pct(w,.5):5.1f} {pct(w,.9):5.1f} {pct(w,.99):5.1f} | {pct([t[2] for t in v],.5):.1f}/{pct([t[3] for t in v],.5):.1f}")
    span = (use[-1][1][5] - use[0][1][2]) / 1e3
    print(f"all: one-way {tot[0]/1e3:.1f} ms, waiting for the late rank {tot[1]/1e3:.1f} ms, of {span/1e3:.1f} ms from the first doorbell to the last copy-out on rank 0")
    verdict, f = judge(lag, [(s, A[s][1]) for s in seqs])
    print(f"{verdict}; {f['rounds']} whole rounds, {100*f['share_in_rounds']:.1f} % of the layers' exchanges in them")
    if "wait_ms" in f:
        print(f"  a round waits {f['wait_ms']:.2f} ms: {f['start_us']/1e3:.2f} at its first exchange (rank 1 late by {f['start_signed_us']:.1f} us on average); one-Spark share {f['one_spark']:.2f}, by-place share {f['by_place']:.2f}")
        top = sorted(range(1, IN_ROUND), key=lambda p: -abs(f["signed_us"][p]))[:8]
        print("  most uneven: " + ", ".join(f"layer {(p-1)//2} {'attention' if p % 2 else 'experts'} {f['signed_us'][p]:+.1f} us" for p in top))
    if a.json: json.dump({"n": tot[2], "one_way_us": tot[0], "wait_us": tot[1], "span_us": span, "incomplete": half, "verdict": verdict, **f}, open(a.json, "w"))

if __name__ == "__main__": main()
