#!/usr/bin/env python3
"""layercheck.py: do two boots compute the same thing on real text? Every layer's output of three cold reads, compared by its SHA-256.

  layercheck.py send OUT.json [--sizes 45000,100000,180000] [--url http://127.0.0.1:8888]
  layercheck.py compare FOLDER-A FOLDER-B        each folder: send.json, hash.r0.jsonl, hash.r1.jsonl (the two trace files, renamed)
  layercheck.py show FOLDER                        what one boot's files hold

The boot is traced by TF_DSV41_LAYER_HASH=<prefix> on both Sparks: the engine writes <prefix>.rank0.jsonl and <prefix>.rank1.jsonl, one line a layer
and piece. Texts: US Code, title 28 (public), each with a first line used nowhere else, so that nothing is reused; `cached` must be 0. Kept: counts and
times only; no text, no tokens. A read's lines are found by its token count and by its token hash, which both boots must share.
compare: exit 0 SAME (every line equal), 3 DIFFERENT (the first piece and layer that differ); 2, or any other code, INCONCLUSIVE (a line, a rank or a text
is missing, or a file could not be read)."""
import argparse, gzip, json, os, sys, time, urllib.error, urllib.request

TEXT = os.environ.get("BENCH_TEXT") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "uscode-2023-title28.txt.gz")
ENCODER = range(20)   # layers 0-19 run over every token of a prompt but its last (GpuTarget.piece, `last = ids.len - 1`), in pieces; then the
DECODER = range(20, 40)   # later layers run once over its last rows, phase "replay"; the last token itself is a writing round and is not compared
OPEN = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def whole_text():
    with (gzip.open if TEXT.endswith(".gz") else open)(TEXT, "rt", encoding="utf-8") as f:
        return f.read()


def busy(url):
    get = lambda x: OPEN.open(x, timeout=10).read().decode()
    names = ("tensorfold:requests_running ", "tensorfold:requests_waiting ")
    try:
        m = [float(l.split()[1]) for l in get(url + "/metrics").splitlines() if l.startswith(names)]
    except urllib.error.URLError as e:
        raise SystemExit(f"no server answers at {url}: {e.reason}")
    if len(m) != 2:
        raise SystemExit("the server's counters are missing")
    return sum(m)


def send(url, size):
    if busy(url):
        raise SystemExit("the server is busy: nothing sent")
    at = 1_700_000 + size   # any fixed place; the first line alone keeps the read cold
    text = f"Layer check, reading text of {size} tokens.\n" + whole_text()[at:at + 4 * size]
    body = {"model": "DeepSeek-V4.1-Flash-1214", "max_tokens": 1, "temperature": 0, "seed": 1, "chat_template_kwargs": {"enable_thinking": False},
            "messages": [{"role": "user", "content": text + "\n\nName the subject of this text."}]}
    r = urllib.request.Request(url + "/v1/chat/completions", json.dumps(body).encode(), {"content-type": "application/json"})
    t0 = time.time()
    t = json.load(OPEN.open(r, timeout=1800))["tensorfold"]
    out = {"size": size, "prompt": t["prompt"], "cached": t["cached"], "ttft_s": t["ttft_s"], "wall_s": round(time.time() - t0, 2)}
    if out["cached"] != 0:
        raise SystemExit(f"{size}: {out['cached']} tokens were reused; the read is not cold")
    return out


def reads(path):
    """One rank's file: {(token hash, number) of a request: {(phase, start, rows, tokens of the piece, layer): hash}}. A line that does not parse stops the run."""
    out = {}
    for l in open(path, encoding="utf-8"):
        x = json.loads(l)
        if x["kind"] == "request":
            out[x["request_sha256"], x["request"]] = {}
        elif x["kind"] == "layer" and x["request"] != 0 and x["phase"] != "decode":
            k = (x["phase"], x["start"], x["rows"], x["ids_sha256"], x["layer"])
            of = out[x["request_sha256"], x["request"]]
            if k in of:
                raise SystemExit(f"{path}: piece {k[:3]}, layer {k[4]} written twice")
            of[k] = x["sha256"]
    return out


def covered(lines):
    """The tokens a whole read's pieces cover: layers 0-19 without a gap from 0, the later layers once up to the same end; else None."""
    spans = {L: sorted((k[1], k[2]) for k in lines if k[0] == "prefill" and k[4] == L) for L in ENCODER}
    if not spans[0] or any(spans[L] != spans[0] for L in ENCODER):
        return None
    at = 0
    for start, rows in spans[0]:
        if start != at:
            return None
        at += rows
    tail = {(k[1], k[2]) for k in lines if k[0] == "replay"}
    if len(tail) != 1 or {k[4] for k in lines if k[0] == "replay"} != set(DECODER) or sum(tail.pop()) != at:
        return None
    return at


def load(folder):
    sent = json.load(open(os.path.join(folder, "send.json")))
    return sent, [reads(os.path.join(folder, f"hash.r{r}.jsonl")) for r in (0, 1)]


def pick(ranks, prompt):
    """The one request of `prompt` tokens that both ranks read whole: its key in both files, or the reason there is none."""
    found = [[h for h, lines in r.items() if covered(lines) == prompt - 1] for r in ranks]
    if found[0] != found[1] or len(found[0]) != 1:
        seen = [sorted({n for n in map(covered, r.values()) if n}) for r in ranks]
        return None, f"whole reads of {prompt} tokens on rank 0: {len(found[0])}, rank 1: {len(found[1])} (one each, the same, is needed); whole reads seen cover {seen[0]} and {seen[1]} tokens"
    return found[0][0], ""


def compare(a, b):
    (sa, ra), (sb, rb) = a, b
    code, out = 0, []
    if [(s["size"], s["prompt"]) for s in sa] != [(s["size"], s["prompt"]) for s in sb] or not sa:
        return 2, ["the two boots did not read the same texts"]
    for s in sa:
        (ha, wa), (hb, wb) = pick(ra, s["prompt"]), pick(rb, s["prompt"])
        name = f"text of {s['prompt']} tokens"
        if ha is None or hb is None or ha[0] != hb[0]:
            out.append(f"{name}: INCONCLUSIVE, {wa or wb or 'the token hashes differ'}"); code = 2; continue
        bad, n, gaps = [], 0, 0
        for rank in (0, 1):
            x, y = ra[rank][ha], rb[rank][hb]
            gaps += len(x.keys() ^ y.keys()); n += len(x)
            bad += [(k[1], k[4], k[2], k[0], rank) for k in x.keys() & y.keys() if x[k] != y[k]]
        if gaps:
            out.append(f"{name}: INCONCLUSIVE, {gaps} lines are in one boot only"); code = 2
        elif bad:
            start, layer, rows, phase, rank = min(bad)
            out.append(f"{name}: DIFFERENT, {len(bad)} of {n} lines; first at token {start} ({rows} rows, {phase}), layer {layer}, rank {rank}"); code = code or 3
        else:
            out.append(f"{name}: SAME, {n} lines on both ranks")
    return code, out + ["layercheck: " + {0: "SAME", 3: "DIFFERENT", 2: "INCONCLUSIVE"}[code]]


def main():
    p = argparse.ArgumentParser(); q = p.add_subparsers(dest="do", required=True)
    a = q.add_parser("send"); a.add_argument("out"); a.add_argument("--sizes", default="45000,100000,180000"); a.add_argument("--url", default="http://127.0.0.1:8888")
    b = q.add_parser("compare"); b.add_argument("h0"); b.add_argument("h1"); c = q.add_parser("show"); c.add_argument("folder")
    o = p.parse_args()
    if o.do == "send":
        if os.path.exists(o.out):
            raise SystemExit(f"{o.out} is already there")
        done = []
        for size in map(int, o.sizes.split(",")):
            done.append(send(o.url, size)); print(done[-1], flush=True); json.dump(done, open(o.out, "w"), indent=1)
        return 0
    if o.do == "show":
        sent, ranks = load(o.folder)
        for s in sent:
            h, why = pick(ranks, s["prompt"])
            print(s, why or [f"rank {r}: {len(ranks[r][h])} lines, layers {sorted({k[4] for k in ranks[r][h]})}" for r in (0, 1)])
        return 0
    code, lines = compare(load(o.h0), load(o.h1))
    print("\n".join(lines))
    return code


if __name__ == "__main__":
    sys.exit(main())
