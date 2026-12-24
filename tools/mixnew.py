#!/usr/bin/env python3
"""mixnew.py --out FILE.json --label L [--url URL] [--reps 3]: `mix` of sparkbench.py with a text the server has not read since its start.

`mix` reads the same 45K tokens every time, so from the second read on the Engram rows are in the server's row memory and the Sparks' drives are not
asked. A real new prompt asks them for nearly every piece. Here each repeat reads its own stretch of the US Code, and the other reply is long enough
(1,400 tokens) to be written during the whole read, so the read's own time is the pace beside a writer; no correction needed.
Run it ONCE a start of the server: a second run in the same start finds the rows in memory. Refuses when the server has another request.
Exit 0 done, 3 server busy, 1 a request failed. A repeat that does not count says INCONCLUSIVE and why (the reply ended before the read, or the text
was partly in the prompt cache); the exit stays 0, as sparkbench.py's, so that a script goes on."""
import argparse, json, sys, time
import sparkbench as b

STARTS = (2_900_000, 3_100_000, 3_300_000, 3_500_000)  # no other cell and no text of factcheck.py reads these 180,000 characters


def one(url, rep, n):
    if b.running(url):
        print("server busy: stopped"); sys.exit(3)
    b.ask(url, b.W45, 1, 1, True)  # the writer's own text into the prompt cache
    watch, salt = [], f"Copy {time.time_ns()} of the text.\n"
    new = b.user(salt + b.text(STARTS[rep], 45_000) + "\n\nName the subject of this text.")
    w, r = b.together(url, [(b.W45, n, 100 + 10 * rep, True), (new, 1, 1, False)], watch)
    why = []
    if max(watch, default=0) > 2: why.append("another request ran")
    if w["t0"] + w["wall_s"] < r["t0"] + r["ttft_s"]: why.append("the reply ended before the read")
    if r["cached"]: why.append(f"{r['cached']} tokens came from the prompt cache")
    return {"cell": "mixnew", "rep": rep, "start": STARTS[rep], "status": "INCONCLUSIVE: " + ", ".join(why) if why else "ok", "requests": [w, r]}


a = argparse.ArgumentParser()
a.add_argument("--out", required=True), a.add_argument("--label", required=True), a.add_argument("--url", default="http://127.0.0.1:8888")
a.add_argument("--reps", type=int, default=3, choices=range(1, len(STARTS) + 1)), a.add_argument("--tokens", type=int, default=1400)
o = a.parse_args()
d = {"label": o.label, "utc": time.strftime("%FT%TZ", time.gmtime()), "tokens": o.tokens, "cells": []}
for rep in range(o.reps):
    c = one(o.url, rep, o.tokens)
    d["cells"].append(c)
    json.dump(d, open(o.out, "w"), indent=1)
    w, r = c["requests"]
    print(f"{o.label:14} mixnew rep {rep}  read {r['prompt']} tokens in {r['ttft_s']:.2f} s, {r['prompt'] / r['ttft_s']:.0f} tok/s beside the writer; writer {w['ms_round']:.1f} ms a round over its whole reply"
          + ("" if c["status"] == "ok" else "  " + c["status"]))
