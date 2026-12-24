#!/usr/bin/env python3
"""acceptance.py <accept log of rank 0, TF_DSV41_ACCEPT_LOG> [calib-zig-*.json] [--times <times> --offset <s>]: reads the engine's own draft log (draft/acclog.zig). Counts and times only.
A round = one "choose" line, then a "commit" line for each reply; its time = from its choose to the next one's (gaps over 250 ms left out).
--times: one report for each cell ("item start end", UTC). The log has the Spark's monotonic clock; --offset is time.time() - time.monotonic()
read on the head Spark, before any reboot. A cell without rounds is said, not skipped.
--self-test: a made-up log with known answers."""
import json, sys, collections, statistics as st
def rounds(lines):
    out = []; cur = None
    for l in lines:
        d = json.loads(l)
        if d['ev'] == 'choose':
            if cur: cur['ms'] = (d['t'] - cur['t']) / 1e6; out.append(cur)
            cur = {'t': d['t'], 'S': d['windows'], 'asks': {a['slot']: a for a in d['asks']}, 'com': []}
        elif cur: cur['com'].append(d)
    return [r for r in out if len(r['com']) == r['S']]
def cells(R, times, offset):
    from datetime import datetime, timezone
    at = lambda x: datetime.fromisoformat(x.replace('Z', '+00:00')).replace(tzinfo=timezone.utc).timestamp()
    for l in open(times):
        if not l.strip(): continue
        n, a, b = l.split(); yield n, [r for r in R if at(a) <= r['t'] / 1e9 + offset <= at(b)]
def report(R, table=None, say=print):
    res = {}
    for S in sorted({r['S'] for r in R}):
        L = [r for r in R if r['S'] == S]; T = [r for r in L if r['ms'] < 250]
        if len(L) < 20: say(f'{S} replies: only {len(L)} rounds, left out'); continue
        dr = [(r['asks'][c['slot']], c) for r in L for c in r['com'] if c['drafted'] and c['slot'] in r['asks']]
        n = max(1, len(dr)); rows = sum(c['rows'] for r in L for c in r['com']) / len(L); ms = sum(r['ms'] for r in T) / max(1, len(T))
        tok = sum(c['keep'] for r in L for c in r['com']) / len(L) / S
        say(f'\n{S} replies: {len(L)} rounds, {rows:.2f} rows, {tok:.3f} tokens a round a reply, {ms:.1f} ms a round; own drafts sent {sum(c["rows"] - 1 for _, c in dr) / n:.2f}, landed {sum(c["keep"] - 1 for _, c in dr) / n:.2f}')
        by = collections.defaultdict(list)
        for r in T: by[sum(c['rows'] for c in r['com'])].append(r['ms'])
        pts = [(k, st.median(v), len(v)) for k, v in sorted(by.items()) if len(v) >= 15]
        price = {}
        if table:
            for k, _, _ in pts:
                m = table.get('verify_multi', [[0] * 16] * 4)[S - 1][k - 1] if S <= 4 and k <= 16 else 0
                price[k] = (m or table['verify'][k - 1] + table.get('slot', 0) * (S - 1)) + (table.get('draft_narrow') or [table['draft']] * 4)[S - 1] + .5
        say('  rows: median ms (rounds)' + (' | table with draft pass' if table else '') + ': ' + ', '.join(f'{k}: {m:.1f} ({c})' + (f' | {price[k]:.1f}' if table else '') for k, m, c in pts))
        if len(pts) > 1:
            w = sum(c for *_, c in pts); mx = sum(k * c for k, _, c in pts) / w; my = sum(m * c for _, m, c in pts) / w
            slope = sum(c * (k - mx) * (m - my) for k, m, c in pts) / sum(c * (k - mx) ** 2 for k, _, c in pts); say(f'  a row costs {slope:.2f} ms'); res[S, 'slope'] = slope
            if table: d = sum(c * price[k] for k, _, c in pts) / w / my - 1; res[S, 'table'] = d; say(f'  the table is {100 * d:+.0f} % off the measured round' + ('  <-- OVER 10 %' if abs(d) > .1 else ''))
        cal = collections.defaultdict(lambda: [0, 0, 0.0])
        for a, c in dr:
            for j in range(min(c['rows'] - 1, len(a['q']), c['keep'])):       # draft j was tried only if all before it landed
                for key in ((j + 1, int(a['q'][j] * 10)), (j + 1, 'all')): b = cal[key]; b[0] += 1; b[1] += j + 1 < c['keep']; b[2] += a['q'][j]
        for (j, b), (k, h, q) in sorted(cal.items(), key=lambda x: (x[0][0], str(x[0][1]))):
            if k >= 30: say(f'  draft {j}, ' + ('all' if b == 'all' else f'chance {b / 10:.1f}-{b / 10 + .1:.1f}') + f': said {q / k:.2f}, landed {h / k:.2f} ({k})')
            res[S, j, b] = (k, h / k)
        res[S] = (len(L), rows, tok, ms)
        if len(pts) > 1:
            Q = [[a['q'] for a in r['asks'].values()] for r in L if len(r['asks']) == S]
            base = lambda k: my + slope * (k - mx)
            def best(f, truth):                                                   # the engine's rule at its fixed point, valued at `truth`
                rate = .08
                for _ in range(12):
                    t = m1 = m2 = 0
                    for q in Q:
                        g = []
                        for s in q:
                            p = 1
                            for v in s: p *= v; g.append(p)
                        g.sort(reverse=True); acc, bk, bv, ba = 0, 0, -rate * f(S), 0
                        for i, v in enumerate(g):
                            acc += v
                            if acc - rate * f(S + i + 1) > bv + 1e-12: bk, bv, ba = i + 1, acc - rate * f(S + i + 1), acc
                        t += S + ba; m1 += f(S + bk); m2 += truth(S + bk)
                    rate = t / m1
                return 1000 * t / m2
            if len(Q) >= 50:
                now = best(base, base); res[S, 'replay'] = {x: 100 * (best(lambda k: base(k) + (x - 1) * slope * (k - mx), base) / now - 1) for x in (.6, .8, 1.2, 1.5)}
                say('  replay, tok/s lost when a row is priced wrongly: ' + ', '.join(f'x{x}: {v:+.2f} %' for x, v in res[S, 'replay'].items()))
    return res
if __name__ == '__main__':
    if sys.argv[1:] == ['--self-test']:
        import random; random.seed(5); L = []; t = 0
        for r in range(4000):                                                     # two replies, 20 ms + 4 ms a row, chances 0.8 / 0.5, k 1 or 2
            ks = [random.choice((1, 2)) for _ in range(2)]
            L.append(json.dumps({'ev': 'choose', 'r': r, 't': t, 'windows': 2, 'rows': 6, 'others': 0, 'asks': [{'slot': s, 'start': 9, 'most': 2, 'k': k, 'conf': [.8, .5], 'q': [.8, .5]} for s, k in enumerate(ks)]}))
            for s, k in enumerate(ks):
                keep = 1
                while keep <= k and random.random() < (.8, .5)[keep - 1]: keep += 1
                L.append(json.dumps({'ev': 'commit', 'r': r, 't': t, 'slot': s, 'rows': 1 + k, 'keep': keep, 'drafted': True, 'finished': False, 'generated': 1, 'max_new': 9}))
            t += int(1e6 * (20 + 4 * (2 + sum(ks))))
        x = report(rounds(L), {'verify': [0] * 16, 'draft': 1.5, 'verify_multi': [[0] * 16, [24 + 4.4 * k for k in range(1, 17)]]})
        assert abs(x[2, 'slope'] - 4) < 1e-6 and abs(x[2][2] - 2.0) < .03 and abs(x[2, 1, 'all'][1] - .8) < .02 and abs(x[2, 2, 'all'][1] - .5) < .03   # 1 + .8 + .5 * .4 = 2.0 tokens
        assert abs(x[2, 'table'] - 8 / 40) < .01                                   # 26 + 4.4 k against 20 + 4 k at 5 rows: 48 against 40
        import tempfile
        f = tempfile.NamedTemporaryFile('w', suffix='.times'); f.write('one 2026-12-23T18:00:00.000Z 2026-12-23T18:00:10.000Z\ntwo 2026-12-23T19:00:00.000Z 2026-12-23T19:00:10.000Z\n'); f.flush()
        q = {n: len(c) for n, c in cells(rounds(L), f.name, 1798048800.0)}; print(q)                 # 18:00:00Z = 1798048800; 10 s of 40.1 ms rounds = about 249
        assert abs(q['one'] - 249) <= 3 and q['two'] == 0
        print('\nself-test: as computed by hand'); sys.exit()
    import argparse
    p = argparse.ArgumentParser(); p.add_argument('log'); p.add_argument('table', nargs='?'); p.add_argument('--times'); p.add_argument('--offset', type=float); a = p.parse_args()
    R = rounds(open(a.log)); T = json.load(open(a.table)) if a.table else None
    if not a.times: report(R, T); sys.exit()
    if a.offset is None: sys.exit('--times needs --offset')
    for n, c in cells(R, a.times, a.offset): print(f'\n=== {n}: {len(c)} rounds' + ('' if c else ': NONE, the clocks or the log do not match')); report(c, T)
