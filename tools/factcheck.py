#!/usr/bin/env python3
"""factcheck.py: does the server still find facts in a long text? 80 questions with one right answer each, over public law (US Code, title 28, 2023).

  factcheck.py run --out FILE.json --label L [--url http://127.0.0.1:8888]        about 5 minutes; at most 4 requests at once
  factcheck.py compare C1.json C2.json NEW.json      two runs of the unchanged server, then the one to judge
  factcheck.py show [--text 0..3]                    the questions and their right answers, no server needed
  factcheck.py --self-test                           the grading and the verdict, on hand-worked values

Four texts (two of about 45,000 tokens, two of about 100,000), 20 questions each: 10 ask for one number, 10 for two numbers that stand at least a
third of the text apart. The numbers are pages of the Statutes at Large in the source line that ends each section ("62 Stat. 881"): nobody knows them by
heart, neighbours differ by one or two, and the right answer is read from the text by a pattern, not by a model. Thinking off, temperature 0. An
answer is right only when its numbers are exactly the expected ones in the expected order. Each text gets a first line used nowhere else, so every run
reads it anew (`cached` must be 0); the questions are second turns on it and must reuse at least nine tenths of it.
Stored: counts, times, right or wrong for each question. No answer text and no tokens.
compare looks only at questions the unchanged server answered the same way twice; NEW is BROKEN when it loses so many more of these than it gains that
chance gives this less than once in 100 (one-sided sign test: 7 lost and 0 gained, or 10 and 1). It shows a clear break only: "no clear break" is not a proof of equal
quality. Exit 0 no clear break, 3 BROKEN, 2 INCONCLUSIVE (also: a server busy or a request failed in `run`)."""
import argparse, functools, gzip, json, math, os, re, sys, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor

TEXT = os.environ.get("BENCH_TEXT") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "uscode-2023-title28.txt.gz")
PLACES = [(2_300_000, 45_000), (0, 100_000), (3_800_000, 45_000), (2_500_000, 100_000)]   # first character, tokens (4 characters each)
OPEN = urllib.request.build_opener(urllib.request.ProxyHandler({}))
HEAD = re.compile(r"^§(\d+[a-z]?)\. (.+)$", re.M)
CITE = re.compile(r"\b(\d+) Stat\. (\d+)")
ALONE, FEWEST = 0.01, 40


def facts(text):
    """[(place, section, volume, page)]: sections named once in the text, whose source line cites that volume once."""
    heads = list(HEAD.finditer(text))
    names = [h.group(1) for h in heads]
    out = []
    for h, end in zip(heads, [n.start() for n in heads[1:]]):          # the last section may be cut off: not used
        line = re.search(r"^\((?:Added |June |Pub\. L\.|[A-Z][a-z]+\.? \d).*\)$", text[h.end():end], re.M)
        if names.count(h.group(1)) != 1 or not line:
            continue
        cites = list(CITE.finditer(line.group(0)))
        once = [c for c in cites if sum(c.group(1) == d.group(1) for d in cites) == 1
                and not re.match(r"\d|, \d|[A-Z]?[–-]\d|[A-Z]", line.group(0)[c.end():])]      # "98, 145, 195" and "1501A-12" have no one right number
        if once:
            v, p = once[-1].groups()                                   # the newest act: the page least likely to be known by heart
            out.append((h.start(), h.group(1), int(v), int(p)))
    return out


def questions(text):
    """20 questions over one text: [(kind, question, right numbers)], spread evenly over its length."""
    f, n = facts(text), len(text)
    ask = lambda x: f"the page of volume {x[2]} of the Statutes at Large (\"{x[2]} Stat.\") cited in the source line in parentheses at the end of section {x[1]}"
    near = lambda at, among: min(among, key=lambda x: abs(x[0] - at))
    out, used = [], set()

    def take(at, lo, hi):
        x = near(at, [y for y in f if y[1] not in used and lo <= y[0] < hi])
        used.add(x[1])
        return x

    for i in range(10):
        a, b = take(n * (i + 0.5) / 30, 0, n / 3), take(n * (20 + i + 0.5) / 30, 2 * n / 3, n)
        if i % 2:
            a, b = b, a
        out.append(("two", f"From the text above, give two numbers: first {ask(a)}; then {ask(b)}. Answer with the two numbers only, in that order, separated by a semicolon.", [a[3], b[3]]))
    for i in range(10):
        x = take(n * (i + 0.5) / 10, 0, n)
        out.append(("one", f"From the text above, give {ask(x)}. Answer with that one number only.", [x[3]]))
    return out


def right(answer, want):
    return [int(x) for x in re.findall(r"\d+", re.sub(r"(?<=\d),(?=\d{3}\b)", "", answer or ""))] == want


@functools.cache
def whole_text():
    with (gzip.open if TEXT.endswith(".gz") else open)(TEXT, "rt", encoding="utf-8") as f:
        return f.read()


def running(url):
    try:
        t = OPEN.open(url + "/metrics", timeout=10).read().decode()
    except urllib.error.URLError as e:
        raise SystemExit(f"no server answers at {url}: {e.reason}")
    return sum(int(float(re.search(rf"^tensorfold:{k} (\S+)", t, re.M).group(1))) for k in ("requests_running", "requests_waiting"))


def ask(url, *turns):
    body = {"model": "DeepSeek-V4.1-Flash-1214", "max_tokens": 48, "temperature": 0, "seed": 1, "chat_template_kwargs": {"enable_thinking": False},
            "messages": [{"role": ("user", "assistant")[i % 2], "content": x} for i, x in enumerate(turns)]}
    r = urllib.request.Request(url + "/v1/chat/completions", json.dumps(body).encode(), {"content-type": "application/json"})
    j = json.load(OPEN.open(r, timeout=900))
    return j["choices"][0]["message"].get("content"), j["choices"][0]["finish_reason"], j["tensorfold"]


def run(url, label):
    if running(url):
        raise ValueError("the server is busy; nothing sent")
    whole, out, t0 = whole_text(), [], time.time()
    for i, (start, tokens) in enumerate(PLACES):
        text = whole[start:start + 4 * tokens]
        head = f"Fact check {time.time_ns()}, text {i + 1} of {len(PLACES)}.\n"
        qs = questions(text)
        opening = head + text + "\n\nI will ask you about the text above. Reply with the word Ready and nothing else."
        read = ask(url, opening)[2]                      # the engine keeps a prompt's state at its end only, so the questions come as a second turn
        if read["cached"] != 0:
            raise ValueError(f"text {i + 1}: {read['cached']} tokens were reused; the read is not cold")

        def send(q):
            g = ask(url, opening, "Ready", q[1])
            if g[2]["cached"] < 0.9 * read["prompt"]:
                raise ValueError(f"text {i + 1}: a question reused only {g[2]['cached']} of {read['prompt']} tokens; the rest would be read again for each")
            return g

        with ThreadPoolExecutor(4) as ex:
            got = list(ex.map(send, qs[:4]))             # a text that is not kept shows itself here, at the cost of four reads
            got += ex.map(send, qs[4:])
        rec = {"text": i, "prompt": read["prompt"], "ttft_s": read["ttft_s"], "kind": [q[0] for q in qs],
               "right": [right(g[0], q[2]) for g, q in zip(got, qs)], "cut": sum(g[1] != "stop" for g in got)}
        out.append(rec)
        print(f"{label}: text {i + 1}, {rec['prompt']} tokens: right {sum(rec['right'])} of {len(qs)}, answers cut off {rec['cut']}", flush=True)
    return {"label": label, "at": time.strftime("%FT%TZ", time.gmtime(t0)), "wall_s": round(time.time() - t0, 1), "texts": out}


def verdict(c1, c2, new):
    """Three lists of right or wrong for the same questions. -> (exit code, line)"""
    if not len(c1) == len(c2) == len(new) == 20 * len(PLACES):
        return 2, "INCONCLUSIVE: the runs do not hold the same 80 questions"
    same = [(a, n) for a, b, n in zip(c1, c2, new) if a == b]
    lost, gained, sure = sum(a and not n for a, n in same), sum(n and not a for a, n in same), sum(a for a, _ in same)
    said = f"right: {sum(c1)} and {sum(c2)} unchanged, {sum(new)} new; of {sure} right both times the new one loses {lost}, of {len(same) - sure} wrong both times it gains {gained}"
    if sure < FEWEST:
        return 2, f"INCONCLUSIVE: the unchanged server is right both times on {sure} questions only, {FEWEST} are needed; {said}"
    m = lost + gained
    p = sum(math.comb(m, k) for k in range(lost, m + 1)) / 2 ** m
    return (3, f"BROKEN: {said}; chance {p:.4f}") if p < ALONE else (0, f"no clear break: {said}; chance {p:.4f}")


def self_test():
    assert right("881", [881]) and right("Page 881.", [881]) and right("1,412; 882", [1412, 882]) and not right("882; 1412", [1412, 882])
    assert not right("", [881]) and not right(None, [881]) and not right("62 Stat. 881", [881]) and not right("881 or 882", [881])
    ok = [True] * 70 + [False] * 10
    assert verdict(ok, ok, ok)[0] == 0
    assert verdict(ok, ok, [False] * 6 + ok[6:])[0] == 0      # 1/64
    assert verdict(ok, ok, [False] * 7 + ok[7:])[0] == 3      # 1/128
    assert verdict(ok, ok, [False] * 10 + [True] * 61 + [False] * 9)[0] == 3     # (1 + 11) / 2048 = 0.0059
    assert verdict(ok, ok, [False] * 9 + [True] * 62 + [False] * 9)[0] == 0      # (1 + 10) / 1024 = 0.0107
    assert verdict([True] * 39 + [False] * 41, [True] * 39 + [False] * 41, ok)[0] == 2 and verdict(ok, ok, ok[:60])[0] == 2
    small = "§1. One\nWords.\n(June 25, 1948, ch. 646, 62 Stat. 881; Pub. L. 95–573, §2, Nov. 2, 1978, 92 Stat. 2458.)\nNote 92 Stat. 7.\n§2. Two\n(Added Pub. L. 1–1, 5 Stat. 6, 5 Stat. 7.)\n§3. Three\n(Pub. L. 1–2, 7 Stat. 98, 145; Pub. L. 1–3, 8 Stat. 1501A–12.)\n§4. Four\nx"
    assert facts(small) == [(0, "1", 92, 2458)], facts(small)
    print("self-test: PASS")


def main():
    a = argparse.ArgumentParser()
    a.add_argument("do", nargs="?", choices=["run", "compare", "show"]); a.add_argument("files", nargs="*")
    a.add_argument("--out"); a.add_argument("--label", default="run"); a.add_argument("--url", default="http://127.0.0.1:8888")
    a.add_argument("--text", type=int, choices=range(len(PLACES))); a.add_argument("--self-test", action="store_true")
    a = a.parse_args()
    if a.self_test:
        return self_test()
    if a.do == "run":
        if not a.out:
            raise SystemExit("run needs --out FILE.json")
        r = run(a.url, a.label)
        with open(a.out, "x", encoding="utf-8") as f:
            json.dump(r, f, indent=1)
        print(f"{a.label}: right {sum(sum(t['right']) for t in r['texts'])} of 80 in {r['wall_s']} s; written {a.out}")
    elif a.do == "compare" and len(a.files) == 3:
        code, line = verdict(*[[x for t in json.load(open(f, encoding="utf-8"))["texts"] for x in t["right"]] for f in a.files])
        print(line)
        return code
    elif a.do == "show":
        whole = whole_text()
        for i, (start, tokens) in enumerate(PLACES):
            if a.text in (None, i):
                text = whole[start:start + 4 * tokens]
                print(f"text {i + 1}: {len(facts(text))} usable sections")
                for kind, q, want in questions(text):
                    print(f"  {kind}  {want}  {q}")
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, KeyError, ValueError) as e:
        sys.exit(print(f"INCONCLUSIVE: {type(e).__name__}: {e}") or 2)
