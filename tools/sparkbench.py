#!/usr/bin/env python3
"""sparkbench.py: reading and writing speed of the two-Spark server at long prompts, alone and side by side. Public text only: US Code title 28 (2023).

  sparkbench.py run --out FILE.json --label L --cells w1,w2 [--url http://127.0.0.1:8888] [--tokens 700]
  sparkbench.py compare BASE.json NEW.json [...]

Cells (each about a minute or less once its texts are in the prompt cache; the first run of a writer cell reads them):
  w1      one reply of --tokens tokens, thinking, temperature 1, fixed seed, on a 45K-token text
  w2      two replies at once, on the 45K and a 100K text
  w4      four at once, 20K 45K 45K 100K
  r45     a cold read of 45K tokens (a new first line, so nothing is reused); r100 the same at 100K
  turn    a second turn of about 900 new tokens on the 100K text
  edit    the 100K text with one sentence changed at half its length
  mix     a cold 45K read while one reply is being written

A reply is not stored: only the server's own figures (rounds, drafted, accepted, decode_s, prefill_s, ttft_s, cached) and its token_sha256.
The same seed does NOT give the same tokens twice on this engine: 0 of 14 replies on one unchanged server (MEASURED, v1.5.2; upstream issue #160). So a hash that differs says nothing,
exactness is proven on the kernels, and ms a round is compared against the spread of two runs of the same build (A/A).
A cell runs only while the server has no other request; when another one appears during it, the cell is INCONCLUSIVE and says so.
Exit 0 done, 3 server busy, 4 a request failed.
"""
import argparse, functools, gzip, json, os, re, statistics, sys, threading, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor

TEXT = os.environ.get("BENCH_TEXT") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "uscode-2023-title28.txt.gz")
CHARS = 4.0  # characters a token in this text, corrected by the server's count in each record
TASKS = ["Which provisions above fix a time limit for a party to act? Explain each limit, what starts it and what follows if it is missed.",
         "Explain how the courts described above are organized, who appoints whom, and which duties each officer has.",
         "Find provisions above that could conflict with each other in practice and reason through how a court should reconcile them.",
         "Write a memorandum for a trial lawyer on the parts above that matter most to removal, venue and transfer."]


@functools.cache
def whole_text():
    with (gzip.open if TEXT.endswith(".gz") else open)(TEXT, "rt", encoding="utf-8") as f:
        return f.read()


def text(start, tokens):
    return whole_text()[start:start + int(tokens * CHARS)]


OPEN = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def running(url):
    try:
        t = OPEN.open(url + "/metrics", timeout=10).read().decode()
    except urllib.error.URLError as e:
        raise SystemExit(f"no server answers at {url}: {e.reason}")
    g = lambda k: int(float(re.search(rf"^tensorfold:{k} (\S+)", t, re.M).group(1)))
    return g("requests_running") + g("requests_waiting")


def ask(url, messages, n, seed, think=True):
    body = {"model": "DeepSeek-V4.1-Flash-1214", "messages": messages, "max_tokens": n, "seed": seed, "temperature": 1.0}
    if not think:
        body["chat_template_kwargs"] = {"enable_thinking": False}
    r = urllib.request.Request(url + "/v1/chat/completions", json.dumps(body).encode(), {"content-type": "application/json"})
    t0 = time.time()
    j = json.load(OPEN.open(r, timeout=900))
    t = j["tensorfold"]
    out = {k: t[k] for k in ("prompt", "cached", "completion", "ttft_s", "prefill_s", "decode_s", "rounds", "drafted", "accepted", "token_sha256")}
    out.update(seed=seed, wall_s=round(time.time() - t0, 3), t0=t0, finish=j["choices"][0]["finish_reason"])
    if out["rounds"]:
        out["ms_round"] = round(1000 * out["decode_s"] / out["rounds"], 3)
        out["tok_s"] = round(out["completion"] / out["decode_s"], 2)
    return out, j["choices"][0]["message"]


def user(s):
    return [{"role": "user", "content": s}]


def writer(i, size, start):
    return user(text(start, size) + "\n\n" + TASKS[i])


W45, W100 = writer(0, 45_000, 0), writer(2, 100_000, 400_000)
W20, W45B = writer(1, 20_000, 900_000), writer(3, 45_000, 1_100_000)


class Busy(Exception):
    pass


def together(url, jobs, watch):
    """jobs: list of (messages, tokens, seed, think). Returns the records; watch collects the most requests seen."""
    stop = threading.Event()

    def look():
        while not stop.wait(1.0):
            watch.append(running(url))

    th = threading.Thread(target=look)
    th.start()
    try:
        with ThreadPoolExecutor(len(jobs)) as ex:
            return [f.result()[0] for f in [ex.submit(ask, url, *j) for j in jobs]]
    finally:
        stop.set()
        th.join()


def cell(url, name, n, rep):
    if running(url):
        raise Busy(name)
    watch, salt = [], f"Copy {time.time_ns()} of the text.\n"
    warm = lambda ms: ask(url, ms, 1, 1, True)[0]
    if name in ("w1", "w2", "w4", "mix"):
        ms = {"w1": [W45], "mix": [W45], "w2": [W45, W100], "w4": [W20, W45, W45B, W100]}[name]
        warmed = [warm(m) for m in ms]
        jobs = [(m, n, 100 + 10 * rep + i, True) for i, m in enumerate(ms)]
        if name == "mix":
            jobs.append((user(salt + text(1_500_000, 45_000) + "\n\nName the subject of this text."), 1, 1, False))
        recs = together(url, jobs, watch)
        want = len(jobs)
        extra = {"warm_cached": [w["cached"] for w in warmed]}
    elif name in ("r45", "r100"):
        size = 45_000 if name == "r45" else 100_000
        recs = together(url, [(user(salt + text(1_500_000, size) + "\n\nName the subject of this text."), 1, 1, False)], watch)
        want, extra = 1, {}
    elif name in ("turn", "edit"):
        first = warm(W100)
        body = W100[0]["content"]
        if name == "turn":
            r = ask(url, W100, 40, 5)[1]
            ms = W100 + [{"role": "assistant", "content": r.get("content") or "I will."}] + user(salt + text(2_000_000, 850) + "\n\nHow does this passage bear on the question?")
        else:
            h = len(body) // 2
            ms = user(body[:h] + f" [Editor's note {time.time_ns()}.] " + body[h:])
        recs, want, extra = together(url, [(ms, 1, 1, True)], watch), 1, {"warm_cached": [first["cached"]]}
    else:
        raise SystemExit(f"no cell {name}")
    return {"cell": name, "rep": rep, "status": "INCONCLUSIVE: another request ran" if max(watch, default=0) > want else "ok", "seen": max(watch, default=0), "requests": recs, **extra}


def figures(c):
    q = [r for r in c["requests"] if r["completion"] > 1]
    f = {}
    if q:
        f["ms_round"] = statistics.mean(r["ms_round"] for r in q)
        f["tok_s_sum"] = sum(r["tok_s"] for r in q)
        f["tok_round"] = sum(r["completion"] for r in q) / sum(r["rounds"] for r in q)
        f["accept"] = sum(r["accepted"] for r in q) / max(1, sum(r["drafted"] for r in q))
    p = [r for r in c["requests"] if r["completion"] <= 1]
    if p:
        f["first_token_s"] = p[0]["ttft_s"]
        f["read_tok_s"] = (p[0]["prompt"] - p[0]["cached"]) / p[0]["ttft_s"]
    return f


def show(d):
    for c in d["cells"]:
        print(f"{d['label']:14} {c['cell']:5} rep {c['rep']} " + "  ".join(f"{k} {v:.2f}" for k, v in figures(c).items()) + ("" if c["status"] == "ok" else "  " + c["status"]))


def compare(paths):
    ds = [json.load(open(p)) for p in paths]
    names = sorted({c["cell"] for d in ds for c in d["cells"]})
    for n in names:
        rows = [[c for c in d["cells"] if c["cell"] == n and c["status"] == "ok"] for d in ds]
        if not all(rows):
            print(f"{n:5} INCONCLUSIVE: missing or disturbed in " + ", ".join(d["label"] for d, r in zip(ds, rows) if not r))
            continue
        for k in figures(rows[0][0]):
            v = [[figures(c)[k] for c in r] for r in rows]
            m = [statistics.mean(x) for x in v]
            print(f"{n:5} {k:14} " + "  ".join(f"{d['label']} {a:.2f} [{min(x):.2f}-{max(x):.2f}]" + (f" ({100 * (a / m[0] - 1):+.1f} %)" if i else "") for i, (d, a, x) in enumerate(zip(ds, m, v))))
        sha = [{(c["rep"], i): r["token_sha256"] for c in r for i, r in enumerate(c["requests"]) if r["completion"] > 1} for r in rows]
        for d, s in zip(ds[1:], sha[1:]):
            both = sha[0].keys() & s.keys()
            if both:
                print(f"{n:5} same tokens as {ds[0]['label']}: {d['label']} {sum(sha[0][k] == s[k] for k in both)} of {len(both)} replies")


def main():
    a = argparse.ArgumentParser()
    s = a.add_subparsers(dest="cmd", required=True)
    r = s.add_parser("run")
    r.add_argument("--out", required=True), r.add_argument("--label", required=True), r.add_argument("--cells", required=True)
    r.add_argument("--url", default="http://127.0.0.1:8888"), r.add_argument("--tokens", type=int, default=700), r.add_argument("--reps", type=int, default=2)
    c = s.add_parser("compare")
    c.add_argument("files", nargs="+")
    o = a.parse_args()
    if o.cmd == "compare":
        return compare(o.files)
    d = {"label": o.label, "utc": time.strftime("%FT%TZ", time.gmtime()), "tokens": o.tokens, "cells": []}
    for rep in range(o.reps):
        for n in o.cells.split(","):
            try:
                d["cells"].append(cell(o.url, n, o.tokens, rep))
            except Busy:
                print(f"server busy before {n}: stopped"), json.dump(d, open(o.out, "w"), indent=1), sys.exit(3)
            json.dump(d, open(o.out, "w"), indent=1)
            show({"label": o.label, "cells": d["cells"][-1:]})


if __name__ == "__main__":
    main()
