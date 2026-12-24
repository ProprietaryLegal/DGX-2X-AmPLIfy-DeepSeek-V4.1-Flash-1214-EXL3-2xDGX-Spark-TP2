#!/usr/bin/env python3
"""sharedtext.py: does a NEW chat resume at the end of a system text it shares with an earlier, different chat? One system text of about 5,000 tokens (US Code, new
numbers each run, one registry line in it) and three chats whose first user messages differ. Prints for each: prompt, from cache, first token, right or wrong.

  sharedtext.py [--url ...] [--min 4096]     --min: tokens chats 2 and 3 must take from cache (0: only the answers are judged, for a server without SESSION_MARKS=1)
Exit 0 PASS, 1 FAIL, 3 server busy."""
import argparse, json, re, sys, time, urllib.request
from sparkbench import OPEN, running, text

a = argparse.ArgumentParser()
a.add_argument("--url", default="http://127.0.0.1:8888")
a.add_argument("--min", type=int, default=4096)
o = a.parse_args()
if running(o.url):
    sys.exit(3)
n = time.time_ns() % 80_000
number = 10_000 + n
system = f"Run {n}. You answer questions about the statutes below.\n" + text(4_000_000, 2500) + f"\n\nRegistry line for Dogwood Street: the file number is {number}.\n\n" + text(4_050_000, 2500)
own = [text(3_700_000 + 20_000 * i, 1500) for i in range(3)]
assert len(set(own)) == 3 and all(len(t) > 5000 for t in own), "the three chats must differ"
ok = True
for i in range(3):
    user = own[i] + "\n\nWhat is the file number of Dogwood Street in the registry line of your instructions? Reply with the number only."
    body = {"model": "DeepSeek-V4.1-Flash-1214", "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}], "max_tokens": 40, "temperature": 0,
            "chat_template_kwargs": {"enable_thinking": False}}
    j = json.load(OPEN.open(urllib.request.Request(o.url + "/v1/chat/completions", json.dumps(body).encode(), {"content-type": "application/json"}), timeout=120))
    t, said = j["tensorfold"], re.findall(r"\d+", j["choices"][0]["message"]["content"])
    right = said[:1] == [str(number)]
    ok &= right and (i == 0 or t["cached"] >= o.min)
    print(f"chat {i + 1}: prompt {t['prompt']}  from cache {t['cached']}  first token {t['ttft_s']} s  {'right' if right else f'WRONG: {said}, expected {number}'}")
print("PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
