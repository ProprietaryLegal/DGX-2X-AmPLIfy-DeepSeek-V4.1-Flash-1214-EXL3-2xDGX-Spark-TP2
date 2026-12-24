#!/usr/bin/env python3
"""picturechat.py: does a chat with pictures reuse what it already read? A conversation of 5 turns on about 20K tokens of public text (US Code title 28);
turns 1, 2 and 4 each add one rendered page of the same text as a picture. Prints per turn the prompt length, the tokens taken from the cache and the first-token
time. PASS: from turn 2 on, every turn takes at least 90 % of the previous turn's prompt from the cache. Builds before v1.5.2 stood still at the first picture.

  picturechat.py [--url http://127.0.0.1:8888]
Exit 0 PASS, 1 FAIL, 3 server busy."""
import argparse, base64, io, json, sys, textwrap, time
from PIL import Image, ImageDraw, ImageFont
from sparkbench import OPEN, running, text
import urllib.request


def page(start):
    im = Image.new("RGB", (1000, 1300), "white")
    d, f = ImageDraw.Draw(im), ImageFont.load_default(18)
    d.multiline_text((50, 50), "\n".join(sum((textwrap.wrap(p, 95) or [""] for p in text(start, 900).split("\n")), [])[:52]), fill="black", font=f)
    b = io.BytesIO()
    im.save(b, "PNG")
    return {"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()}}


a = argparse.ArgumentParser()
a.add_argument("--url", default="http://127.0.0.1:8888")
url = a.parse_args().url
if running(url):
    sys.exit(3)
ms, before, ok = [], 0, True
for turn in range(1, 6):
    words = {"type": "text", "text": (f"Run {time.time_ns()}.\n" + text(2_400_000, 20_000) + "\n\n" if turn == 1 else "") + f"Question {turn}: in two sentences, what is the main rule " + ("on the page in this picture?" if turn in (1, 2, 4) else "in the text you just saw, and who must follow it?")}
    ms.append({"role": "user", "content": [words] + ([page(2_600_000 + 60_000 * turn)] if turn in (1, 2, 4) else [])})
    r = urllib.request.Request(url + "/v1/chat/completions", json.dumps({"model": "DeepSeek-V4.1-Flash-1214", "messages": ms, "max_tokens": 200, "seed": turn, "chat_template_kwargs": {"enable_thinking": False}}).encode(), {"content-type": "application/json"})
    j = json.load(OPEN.open(r, timeout=300))
    t = j["tensorfold"]
    good = turn == 1 or t["cached"] >= 0.9 * before
    ok &= good
    print(f"turn {turn}: picture {'yes' if turn in (1, 2, 4) else 'no '}  prompt {t['prompt']}  from cache {t['cached']}  first token {t['ttft_s']} s  {'' if good else 'STOOD STILL'}", flush=True)
    before = t["prompt"]
    ms.append({"role": "assistant", "content": j["choices"][0]["message"]["content"]})
print("PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
