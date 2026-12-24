# Benches and checks

Python 3, standard library only (`picturechat.py` needs Pillow). They talk to the server's HTTP port (`--url`, default `http://127.0.0.1:8888`), refuse to run while it has another
request, and store counts, times and hashes, never text. The text they read is public law: unpack it once.

```bash
gunzip -k uscode-2023-title28.txt.gz      # United States Code, title 28 (govinfo.gov), as plain text; or point BENCH_TEXT at it
python3 sparkbench.py run --out before.json --label before --cells w1,w2,w4,r45,r100,turn,edit,mix
python3 sparkbench.py compare before.json after.json
```

| Tool | What it answers |
|---|---|
| `sparkbench.py` | reading and writing speed at long prompts, alone and side by side; every cell with its spread |
| `mixnew.py` | a prompt the server has never seen, read beside a reply being written. Once a start: a second run finds its rows in memory |
| `editcheck.py` | after a change in the middle of a long prompt, does the answer follow the new text? `--spoil` must fail |
| `sharedtext.py` | does a new chat start from a system text it shares with an earlier one? |
| `picturechat.py` | does a chat with pictures keep its cache? |
| `factcheck.py` | 80 questions with one right answer over long public texts; shows a clear break, never that a change is harmless. `--self-test` |
| `layercheck.py` | do two starts compute the same bytes in every layer on a long real prompt? Both started with `TF_DSV41_LAYER_HASH=<prefix>`; a traced read is about eight times slower |
| `acceptance.py` | from `TF_DSV41_ACCEPT_LOG`: how many guesses were sent and landed, what a row costs. `--self-test` |
| `equalrows.py` | milliseconds a writing round at equal rows, two builds or settings, from the same log |
| `roce_trace.py` | what the exchanges between the two Sparks cost and which one waits (patch 0202). `--self-test`; not yet used on a real trace |

The kernels' byte tests are in the engine patches: `zig build dsv41-test` with `switch-bits`, `engram-bits`, `x3ld-epi`.
