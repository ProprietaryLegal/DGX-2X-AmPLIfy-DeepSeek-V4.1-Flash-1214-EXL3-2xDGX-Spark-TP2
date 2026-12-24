#!/usr/bin/env python3
"""ENGRAM_ADDRESSES=ip0,ip1 test_service.py SHARDS MANIFEST-RANK0 MANIFEST-RANK1: engram-memory against PROTOCOL.md, on the memory machine itself, over its own cards (loopback, port 18612).
Real rows: four small tables cut from the real shards by mk_tables.py, whose sums hashlib makes. The HELLOs here are written from the page by
hand, not by proto.h. The bytes themselves are compared by engram-probe. Starts and stops only its own programs. Exit 0: every line PASS."""
import os, re, signal, socket, struct, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
BIN = os.path.dirname(HERE)
SHARDS, M0, M1 = sys.argv[1:4]
PORT, IPS = 18612, dict(enumerate(os.environ["ENGRAM_ADDRESSES"].split(",")))  # this machine's two addresses, the first for rank 0
OUT = os.path.join(BIN, "test-" + time.strftime("%m%dT%H%M%SZ", time.gmtime()))
os.mkdir(OUT)
results = []


def check(name, ok, note=""):
    results.append(bool(ok))
    print(("PASS " if ok else "FAIL ") + name + (f": {note}" if note != "" else ""), flush=True)


def tables(path, rows):
    text = subprocess.run([sys.executable, os.path.join(HERE, "mk_tables.py"), "--small", SHARDS, str(rows), M0, M1], check=True, capture_output=True, text=True).stdout
    open(path, "w").write(text)
    out = {0: [], 1: []}
    for l in text.splitlines():
        if not l.startswith("#"):
            f = l.split()
            out[int(f[0])].append(dict(layer=int(f[1]), row=264, lo=int(f[2]), hi=int(f[3]), total=int(f[4]), size=int(f[5]), sha=bytes.fromhex(f[6]), last=0))
    return out


def hello(rank=0, world=2, tabs=(), queues=((7, 1),), reads=16, mtu=5, magic=b"DSV41ERQ", version=1, patch=()):
    b = bytearray(512)
    b[0:8] = magic
    struct.pack_into("<6I", b, 8, version, rank, world, len(tabs), len(queues), reads)
    b[32:48] = bytes(10) + b"\xff\xff" + socket.inet_aton(IPS[rank if rank in IPS else 0])
    struct.pack_into("<I", b, 48, mtu)
    for i, t in enumerate(tabs[:4]):
        struct.pack_into("<2I4Q", b, 64 + 80 * i, t["layer"], t["row"], t["lo"], t["hi"], t["total"], t["size"])
        b[104 + 80 * i:136 + 80 * i] = t["sha"]
        struct.pack_into("<Q", b, 136 + 80 * i, t["last"])
    for i, q in enumerate(queues[:16]):
        struct.pack_into("<2I", b, 384 + 8 * i, *q)
    for at, v in patch:
        b[at] = v
    return bytes(b)


def dial(link):
    s = socket.create_connection((IPS[link], PORT), timeout=2)
    s.settimeout(3)
    return s


def hear(s):
    """The WELCOME, or None if the line ended without one."""
    got = b""
    while len(got) < 512:
        k = s.recv(512 - len(got))
        if not k:
            assert got == b"", "half a WELCOME"
            return None
        got += k
    assert got[:8] == b"DSV41ERA" and struct.unpack_from("<I", got, 8)[0] == 1
    return dict(status=struct.unpack_from("<I", got, 12)[0], started=struct.unpack_from("<Q", got, 16)[0], nq=struct.unpack_from("<I", got, 24)[0],
                reads=struct.unpack_from("<I", got, 28)[0], text=got[192:384].split(b"\0")[0].decode(), last=got[383])


def ask(link, msg):
    with dial(link) as s:
        s.sendall(msg)
        w = hear(s)
        if w and w["status"] != 0:
            w["closed"] = s.recv(1) == b""
        return w


THERE = hello(queues=(), reads=0, mtu=0)


class Service:
    n = 0

    def __init__(self, table_file, *more, prefix=()):
        Service.n += 1
        self.log = f"{OUT}/service{Service.n}.log"
        self.p = subprocess.Popen([*prefix, f"{BIN}/engram-memory", "--tables", table_file, "--shards", SHARDS, "--serve", f"0={IPS[0]}", "--serve", f"1={IPS[1]}", "--port", str(PORT), *more],
                                  stderr=open(self.log, "w"))

    def text(self):
        return open(self.log).read()

    def ready(self):
        while "READY" not in self.text():
            if self.p.poll() is not None:
                raise SystemExit(f"the service ended: {self.text()[-400:]}")
            time.sleep(0.05)
        return self


def probe(rank, name, *more, table_file=None):
    return subprocess.Popen([f"{BIN}/engram-probe", "--tables", table_file or f"{OUT}/small.txt", "--shards", SHARDS, "--rank", str(rank), "--to", f"{IPS[rank]}:{PORT}", *more], stdout=open(f"{OUT}/{name}.log", "w"))


def seconds(name):
    return len(re.findall(r"^second ", open(f"{OUT}/{name}.log").read(), re.M))


def until(cond, limit):
    t = time.time()
    while not cond():
        if time.time() - t > limit:
            return None
        time.sleep(0.02)
    return time.time() - t


def main():
    T = tables(f"{OUT}/small.txt", 3_000_000)
    s = Service(f"{OUT}/small.txt")
    until(lambda: "loading 4 tables" in s.text(), 5)
    a, b = ask(0, THERE), ask(1, hello(rank=1, tabs=T[1]))
    check("while it loads: a question and a HELLO both get status 1", a and b and a["status"] == b["status"] == 1 and "READY" not in s.text(), (a and a["status"], b and b["status"]))
    s.ready()
    a = ask(0, THERE)
    check("are you there: status 0, a text, a start time of now", a["status"] == 0 and "sha256 checked" in a["text"] and abs(a["started"] / 1e9 - time.time()) < 120, a["text"])
    with dial(1) as c:
        c.sendall(THERE); hear(c)
        check("a question's line is closed after the answer", c.recv(1) == b"")

    t0 = T[0]
    bad = dict(magic=hello(tabs=t0, magic=b"DSV41ERX"), version=hello(tabs=t0, version=2), world=hello(tabs=t0, world=1), rank=hello(tabs=t0, rank=2), tables5=hello(tabs=t0 * 3)[:20] + struct.pack("<I", 5) + hello(tabs=t0 * 3)[24:],
               queues0=hello(tabs=t0, queues=()), queues17=hello(tabs=t0, queues=((7, 1),) * 17), queues_only=hello(tabs=()), reads0=hello(tabs=t0, reads=0), reads17=hello(tabs=t0, reads=17), mtu0=hello(tabs=t0, mtu=0),
               mtu6=hello(tabs=t0, mtu=6), queue_number_0=hello(tabs=t0, queues=((0, 1),)), queue_number_25_bits=hello(tabs=t0, queues=((1 << 24, 1),)), packet_number_25_bits=hello(tabs=t0, queues=((7, 1 << 24),)),
               spare_52=hello(tabs=t0, patch=[(52, 1)]), spare_table=hello(tabs=t0, patch=[(64 + 80 * 2 + 5, 1)]), spare_table_end=hello(tabs=t0, patch=[(136, 1)]), spare_queue=hello(tabs=t0, patch=[(511, 1)]), noise=bytes(range(256)) * 2)
    got = {k: ask(0, v) for k, v in bad.items()}
    wrong = {k: w for k, w in got.items() if not (w and w["status"] == 3 and w["closed"] and w["text"])}
    check(f"{len(bad)} broken HELLOs: status 3, a reason, closed", not wrong, wrong or "")

    def other(**kw):
        return [t0[0], {**t0[1], **kw}]
    alien = dict(layer=other(layer=2), row_bytes=other(row=256), lo=other(lo=t0[1]["lo"] + 1), hi=other(hi=t0[1]["hi"] - 1), total=other(total=t0[1]["total"] + 1), size=other(size=t0[1]["size"] + 4096),
                 sha_first_bit=other(sha=bytes([t0[1]["sha"][0] ^ 128]) + t0[1]["sha"][1:]), sha_last_bit=other(sha=t0[1]["sha"][:31] + bytes([t0[1]["sha"][31] ^ 1])), other_rank=[T[1][0]])
    got = {k: ask(0, hello(tabs=v)) for k, v in alien.items()}
    got["rank 1 on rank 0's link"] = ask(0, hello(rank=1, tabs=T[1]))
    wrong = {k: w for k, w in got.items() if not (w and w["status"] == 2 and w["closed"] and w["nq"] == 0)}
    check(f"{len(got)} tables that are not the ones held, one field off each: status 2, closed", not wrong, wrong or "")

    with dial(0) as slow:
        t = time.time(); slow.sendall(hello(tabs=t0)[:300])
        quick = []
        for link in (0, 1, 0, 1):
            q = time.time(); quick.append(ask(link, THERE)["status"] == 0 and time.time() - q)
        w = hear(slow); took = time.time() - t
    check("a client with 300 of 512 bytes is closed after 2 s and holds up nobody", w is None and 1.9 < took < 2.4 and all(quick) and max(quick) < 0.1, f"closed after {took:.2f} s, others answered in {max(quick) * 1000:.1f} ms at most")
    crowd = [dial(0) for _ in range(16)]; time.sleep(0.2)
    with dial(0) as more:
        check("the 17th at once is closed, the other link goes on", hear(more) is None and ask(1, THERE)["status"] == 0)
    for c in crowd: c.close()
    check("and the link answers again", until(lambda: (ask(0, THERE) or {}).get("status") == 0, 3) is not None)

    for i in range(2000):                                    # callers that give up at once, with a reset instead of a goodbye
        c = socket.socket(); c.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0)); c.setblocking(False)
        c.connect_ex((IPS[0], PORT)); c.close()
    check("2,000 callers that hang up at once: the link answers on", until(lambda: (ask(0, THERE) or {}).get("status") == 0, 5) is not None and s.p.poll() is None)

    ps = {r: probe(r, f"bytes{r}", "--seconds", "1", "--rows", "24576") for r in (0, 1)}
    codes = {r: p.wait() for r, p in ps.items()}
    said = [l for r in (0, 1) for l in open(f"{OUT}/bytes{r}.log").read().splitlines()]
    check("both links at once: 24,576 rows a table equal to the shards, byte for byte", codes == {0: 0, 1: 0} and sum("equal to the shard" in l for l in said) == 4, codes)
    for l in said: print("     " + l)
    p = probe(0, "few", "--seconds", "0.2", "--queues", "1", "--reads", "1", "--limit-ms", "1000"); check("one queue, one read in flight", p.wait() == 0)

    one, two = probe(0, "hold1", "--seconds", "0", "--hold"), probe(0, "hold2", "--seconds", "0", "--hold")
    until(lambda: seconds("hold1") and seconds("hold2"), 10)
    n = ask(0, THERE)["text"]
    one.kill(); one.wait()
    ok = until(lambda: "1 connected" in ask(0, THERE)["text"], 3)
    before = seconds("hold2"); time.sleep(2.2)
    check("two HELLOs of one rank live side by side; one killed by -9 is noticed, the other goes on", "2 connected" in n and ok is not None and seconds("hold2") >= before + 2 and two.poll() is None, f"noticed after {ok and ok * 1000:.0f} ms")

    s.p.send_signal(signal.SIGSTOP); before = seconds("hold2")
    c = socket.create_connection((IPS[0], PORT), timeout=2); c.settimeout(2); c.sendall(THERE)
    try: c.recv(1); silent = False
    except TimeoutError: silent = True
    c.close(); time.sleep(1.2)
    reading = seconds("hold2") - before
    s.p.send_signal(signal.SIGCONT)
    check("service frozen: the connected client reads on, a new one hears nothing for 2 s; thawed, it answers", silent and reading >= 3 and two.poll() is None and ask(0, THERE)["status"] == 0, f"{reading} s of reads while frozen")

    r2 = Service(f"{OUT}/small.txt"); code = r2.p.wait()
    check("a second service on the same port ends with a reason, the first goes on", code == 1 and "cannot listen" in r2.text() and two.poll() is None and ask(0, THERE)["status"] == 0)

    t = time.time(); s.p.terminate(); code = s.p.wait(); ended = time.time() - t; lost = two.wait(); gone = time.time() - t
    check("SIGTERM: the service ends with 0, its client learns it from the closed line, no read fails", code == 0 and lost == 5 and "stopped" in s.text(), f"service gone after {ended * 1000:.0f} ms, client {gone * 1000:.0f} ms: {open(f'{OUT}/hold2.log').read().splitlines()[-1]}")

    s = Service(f"{OUT}/small.txt").ready()
    three = probe(1, "hold3", "--seconds", "0", "--hold"); until(lambda: seconds("hold3"), 10)
    t = time.time(); s.p.kill(); s.p.wait(); lost = three.wait(); gone = time.time() - t
    check("SIGKILL: the client notices", lost in (5, 6), f"after {gone * 1000:.0f} ms: {open(f'{OUT}/hold3.log').read().splitlines()[-1]}")

    text = open(f"{OUT}/small.txt").read(); sha = T[1][1]["sha"].hex()
    open(f"{OUT}/wrong.txt", "w").write(text.replace(sha, sha[:-1] + ("0" if sha[-1] != "0" else "1")))
    w = Service(f"{OUT}/wrong.txt"); code = w.p.wait()
    check("one table with a wrong sum: exit 1, never READY", code == 1 and "is not the Sparks' table" in w.text() and "READY" not in w.text())
    lines = [l for l in text.splitlines() if not l.startswith("#")]; f = lines[0].split(); f[8] = str(int(f[8]) + 256)
    open(f"{OUT}/shift.txt", "w").write("\n".join([" ".join(f)] + lines[1:]) + "\n")
    w = Service(f"{OUT}/shift.txt"); code = w.p.wait()
    check("rows read one row off: exit 1, never READY", code == 1 and "is not the Sparks' table" in w.text() and "READY" not in w.text())
    for name, more, prefix, want in (("less than --leave-gib left for others", ["--leave-gib", "10000"], (), "would be left for others"), ("over --limit-gib", ["--limit-gib", "2"], (), "the limit is"),
                                     ("a locked-memory limit below the tables", [], ("prlimit", "--memlock=1073741824:1073741824"), "may lock")):
        w = Service(f"{OUT}/small.txt", *more, prefix=prefix); code = w.p.wait()
        check(name + ": refuses before it loads", code == 1 and want in w.text() and "loading 4 tables" not in w.text())
    w = Service(f"{OUT}/small.txt"); until(lambda: "loading 4 tables" in w.text(), 5); w.p.terminate(); code = w.p.wait()
    check("SIGTERM while it loads: ends with 0", code == 0 and "READY" not in w.text())
    print(f"{sum(results)} of {len(results)} PASS; logs {OUT}")
    return 0 if all(results) else 1


sys.exit(main())
