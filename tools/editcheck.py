#!/usr/bin/env python3
"""editcheck.py: is the answer right after a long prompt was changed in the middle? A text of about 40K tokens (US Code) carries three registry lines, before, at
and after the place that changes. The prompt is read once, then sent again with the middle line's number changed; the model must give all three numbers of the NEW
text. An engine that keeps too much of the old state gives the old number (or a wrong one after it); one that reads all again is right but reports nothing cached.
Two places of change, 35 % and 75 %.

  editcheck.py [--url http://127.0.0.1:8888] [--spoil]      --spoil expects the OLD middle number: it must FAIL (shows the check can)
Exit 0 PASS, 1 FAIL, 3 server busy."""
import argparse, json, re, sys, time
import urllib.request
from sparkbench import OPEN, running, text

a = argparse.ArgumentParser()
a.add_argument("--url", default="http://127.0.0.1:8888")
a.add_argument("--spoil", action="store_true")
a.add_argument("--shared", action="store_true", help="do not stop when other requests run (several checks at once)")
o = a.parse_args()
if not o.shared and running(o.url):
    sys.exit(3)
TOK, LINE = 40_000, "\n\nRegistry line for {}: the file number is {}.\n\n"


def ask(prompt):
    q = '\n\nThe text holds three registry lines, for Alder Street, Birch Street and Cedar Street. Reply with only this JSON: {"alder": number, "birch": number, "cedar": number}'
    r = urllib.request.Request(o.url + "/v1/chat/completions", json.dumps({"model": "DeepSeek-V4.1-Flash-1214", "messages": [{"role": "user", "content": prompt + q}], "max_tokens": 120, "temperature": 0,
                               "chat_template_kwargs": {"enable_thinking": False}}).encode(), {"content-type": "application/json"})
    j = json.load(OPEN.open(r, timeout=300))
    m = re.search(r"\{.*\}", j["choices"][0]["message"]["content"], re.S)
    return (json.loads(m[0]) if m else None), j["tensorfold"]


ok = True
for place in (0.35, 0.75):
    n = time.time_ns() % 80_000  # new numbers each run: no kept prompt can already hold them
    alder, old, new, cedar = 10_000 + n, 10_007 + n, 10_507 + n, 10_901 + n
    cut = [int(TOK * x) for x in (place * 0.5, place, (1 + place) / 2)]
    base = 3_000_000
    parts = [text(base, cut[0]), text(base + 200_000, cut[1] - cut[0]), text(base + 400_000, cut[2] - cut[1]), text(base + 600_000, TOK - cut[2])]
    build = lambda birch: f"Run {n}.\n" + parts[0] + LINE.format("Alder Street", alder) + parts[1] + LINE.format("Birch Street", birch) + parts[2] + LINE.format("Cedar Street", cedar) + parts[3]
    for label, birch, want in (("first", old, old), ("changed", new, old if o.spoil else new)):
        got, t = ask(build(birch))
        good = got == {"alder": alder, "birch": want, "cedar": cedar}
        ok &= good
        print(f"change at {place:.0%}, {label}: prompt {t['prompt']}  from cache {t['cached']}  first token {t['ttft_s']} s  {'right' if good else f'WRONG: {got}, expected {alder} {want} {cedar}'}", flush=True)
print("PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
