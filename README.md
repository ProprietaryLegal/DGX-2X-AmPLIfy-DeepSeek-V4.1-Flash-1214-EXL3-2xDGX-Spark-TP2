# Mega Speed Honeypot: DeepSeek-V4.1-Flash-1214 on two DGX Sparks (EXL3, TP2)

Built by [PLI Labs](https://proprietarylegal.com/labs.html) · [proprietarylegal.com](https://proprietarylegal.com)

DeepSeek-V4.1-Flash-1214 served from two NVIDIA DGX Sparks. The base is
[MiaAI-Lab's two-Spark recipe](https://github.com/MiaAI-Lab/DeepSeek-V4.1-Flash-1214-2x-DGX-Sparks) v1.6.1 and its engine,
[ashhart/TensorFold](https://github.com/ashhart/TensorFold) at `83b5b7f1`. This repository holds what we put on top: sixty-three engine patches, two recipe
settings, a service that lends a third machine's memory, the tests, and every result including what did not work. It holds no weights and no compiled
code.

**Mega Speed Honeypot** (`megaspeed-honeypot` on the benchmark; until today DGX 2X AmPLIfy) is the name of our engine and settings only: the model is DeepSeek-V4.1-Flash-1214, unchanged by us, in
[Plus-Ten's EXL3 2.8-bit weights](https://huggingface.co/Plus-Ten/DeepSeek-V4.1-Flash-1214-EXL3-2.8bpw) ([put together](weights/README.md) with six small tensors of Mia-AiLab's; [the finished folder](https://huggingface.co/ProprietaryLegal/DGX-2X-AmPLIfy-DeepSeek-V4.1-Flash-1214-EXL3-2xDGX-Spark-TP2)). The form before it, on Mia-AiLab's
2.9-bit weights, is commit `561f7a6b62`.

**This is not the full model, and it is not the recipe's output word for word.** What differs:

| What | Since | Effect | Off |
|---|---|---|---|
| The weights: Plus-Ten's EXL3 quantization, routed experts 2.778 bits on average, attention 4 bits. The recipe's are Mia-AiLab's, 2.92 bits | **new here** | rounds, by its maker's measurement a little less than the recipe's | `MODEL_DIR` |
| The KV cache in FP8 | the recipe | rounds | - |
| `EXPERT_TOPP=0.85`: while a reply is written, each token uses its strongest experts up to 85 % of their weight, at least three of six | the recipe's default | leaves out | `EXPERT_TOPP=` (empty, not left out) |
| `PF_DENSE_FP8=1`: prompts, layers outside the experts in 8-bit floating point | the recipe's default | rounds | `PF_DENSE_FP8=0` |
| `PF_MOE_FP8=1`: prompts, the experts in 8-bit floating point as well (npushkarev's kernels) | `561f7a6b62` | rounds, only what is read | see `config/local.sh.example` |
| `TF_DSV41_NON_BOS_GUARD=1`: 22 experts that serve the begin-of-text token are closed to all others | `561f7a6b62` | changes replies a little, repairs short greetings | leave it out |

Everything else we added computes the same numbers as without it, or changes only the drafter's guesses (0245). The model itself decides every word. But a guess more or less changes how many
rows a round has, and rounding depends on that: a reply can come out in other words, as it can between any two starts of the recipe.

## Speed

| | Recipe v1.5.2, as we served it first | Our build `561f7a6b62`, this morning | **This build** | Change from this morning |
|---|---:|---:|---:|---:|
| Reading a 97K-token prompt, to the first token | 39.2 s | 20.4 s | **18.2 and 25.8 s** (5,362 and 3,773 tok/s) | -10.9 % and +26.6 % |
| Reading a 42K-token prompt | 16.5 s | 9.4 s | **8.2 s** (5,144 tok/s) | -12.7 % |
| A second turn on 101K tokens | 0.91 s | 0.55 s | **0.52 s** | -4.6 % |
| Reading a 42K prompt while a reply is being written | 30.1 s | 18.1 s | **11.1 s** | -38.8 % |
| and that reply, over all its 700 tokens | not kept | 36.8 tok/s | **38.3 tok/s** | +4.1 % |
| A short request while a 97K prompt is read, middle / longest | not measured | 1.42 / 2.73 s | **1.55 / 2.64 s** | |
| Eight short prompts at once, first word of the last | not measured | 2.57 s | **1.56 s** | -39.3 % |
| One reply | 64.3 tok/s, 34.3 ms a round | 70.8 tok/s, 31.6 ms | **74.6 tok/s**, 29.9 ms | -5.5 % a round |
| Two replies at once, together | 94.0 tok/s, 44.4 ms | 100.6 tok/s, 39.9 ms | **107.4 tok/s**, 38.6 ms | -3.4 % |
| Four replies at once, together | 130.5 tok/s, 61.5 ms | 141.1 tok/s, 56.3 ms | **143.4 tok/s**, 52.8 ms | -6.3 % |
| Eight requests at once on 20K to 100K tokens, together | not measured | 149 tok/s, first word after 1.9 s in the middle | **161 tok/s, each 21 once it writes, first word after 1.0 s in the middle, 1.1 at the longest** | |

**What a bigger reading share costs.** While a prompt is read beside a reply, reading now takes 80 % of the time instead of 50 (`PREFILL_SHARE=0.8`). The prompt is there sooner; the reply that is
being written meanwhile runs at about 17 tokens a second until the prompt is in, instead of 75 before it came, and pauses 0.7 s at the longest. Nothing changes when nobody is reading.
Take the line out if your users write more than they read.

Conditions: two DGX Sparks (GB10, 128 GB each) joined by one cable (RoCE), stock clocks, eight streams, 1M context, Plus-Ten's weights at `3953ff76` (the first two columns: Mia-AiLab's at `d6b31baf`).
Temperature 1, thinking on, 700 tokens a reply, on long statute texts of 20K to 100K tokens (public law). MEASURED with [`tools/sparkbench.py`](tools/sparkbench.py); every cell of the last column comes from one start,
one or two replies four times, the rest twice. The Engram rows came from a third machine's memory; from the Sparks' own drives a new short prompt starts about 0.03 s later and everything else is the same ([RESULTS.md](RESULTS.md)). The row
of eight short prompts in the middle column is of a later engine with joint reading switched off. Writing speed depends on the text: these are long legal prompts at temperature 1, not the short greedy
prompts of most tables, so do not set them beside other builds' figures. Two figures in one
place are two repeats more than 10 % apart: a single long read takes longer now and then, by our counters mostly while Linux moves memory about on a Spark ([evening's results](RESULTS-2026-12-24-evening.md)).

## SparkModelBench

**Mega Speed Honeypot.** One configuration fixed beforehand, one run that counts, two Sparks and nothing else ([Enntity/sparkmodelbench](https://github.com/Enntity/sparkmodelbench), protocol 4, low effort). Commit `2aec2bcda1` of this repository:

| | This build | `561f7a6b62`, this morning |
|---|---:|---:|
| SparkIndex, December 24, 2026 | **77.2**, [on their board](https://enntity.github.io/sparkmodelbench/?run=deepseek-v41-flash-1214-pli-labs-megaspeed-honeypot-tp2) (77.6 when it was sent) | 74.5, [on their board](https://enntity.github.io/sparkmodelbench/?run=deepseek-v41-flash-1214-pli-labs-1214-tp2) (74.9 when it was sent) |
| Quality tasks, of 12 | 11 | 11 |
| Two-hop needles, of 24 | 24 | 24 |
| Prompt NLL, short / 32K (their reference 1.2955 / 0.5542) | 1.3152 / 0.5643 | 1.3162 / 0.5610 |
| Cold reading, 8K / 32K / 64K / 128K / 256K, tok/s | 4,833 / 5,473 / 5,723 / 5,561 / 5,453 | 3,553 / 4,741 / 4,957 / 4,987 / 4,887 |
| Writing: code / prose / structured, tok/s | 98.4 / 65.0 / 130.8 | 94.2 / 61.2 / 129.4 |
| Four prompts a second apart, all done after | 25.1 s | 32.3 s |
| 1 / 2 / 4 / 8 requests at once, together, tok/s | 70.0 / 102.5 / 145.7 / 179.5 | 69.0 / 100.8 / 133.3 / 172.9 |

The index scores writing speed and concurrency against the fastest run of the same model on their board, so it moves when faster ones arrive; what we measured does not. Known before the scored run: everything of our first entry of the same day (74.9 on commit 561f7a6b62), its texts, answers and one failed task included. After it we reckoned with the benchmark's public scoring program what faster reading, other weights, a larger reading share and short prompts read together would bring, and we chose what to build and which weights to try partly by that. All of it runs in our daily server too. The weights were taken for their speed and for their accuracy as their maker measured it, and admitted by a rule of ours that uses the benchmark's 47 prompt-scoring texts: they were scored on these weights twice, with the greeting guard off and on, on engines just before this one. No setting was changed after that because of a score. No agent task, needle, writing, reading, c4 or concurrency lane of the benchmark had run on these weights or this engine. A check that every feature answers ran on the same server directly before the scored run, the benchmark's prompt-scoring texts once included; nothing was changed after it. The machine that sent the requests was almost idle otherwise: load 0 to 3, 0 in the middle, on 48 processor threads, over the seven measured lanes; the capability probes after them are not in this figure. The Sparks served nothing else. Failed tasks: statement-redact (model exhausted output token cap). The short texts' loss is 0.0197 above their reference, past their tolerance of 0.015, so their table marks the entry yellow. It ran with [`config/local.sh.benchmark`](config/local.sh.benchmark) on top of the settings below: two switches that let the server answer prompt log-probabilities and
`cache_salt`, and kept conversations in memory only. Prompt NLL covers how a prompt is read; it says nothing about the experts left out while writing.

## What it costs in accuracy

**The weights.** Their maker compared both packs with the original by one tool on 66 prompts of its own: KL 0.0143 for this pack against 0.0181 for the recipe's, on final answers (UPSTREAM, not repeated by us).
Our own check, before we took them, on the prompt-scoring texts of SparkModelBench (nats a token, lower is better), greeting guard on in both:

| | Mia-AiLab 2.9 | Plus-Ten 2.8 |
|---|---:|---:|
| 46 short texts, as the benchmark sends them | 1.3162 | 1.3152 (difference -0.0010, error 0.0018) |
| the same as a user's message in a chat | 1.3990 | **1.3781** (-0.0209, error 0.0086) |
| 32K of code | 0.5610 | 0.5643 |
| short greetings broken, of 36 | 0 | 0 |

**The greeting guard.** The benchmark sends its texts without the begin-of-text token; there the guard costs 0.007 nats a token (1.3152 with it, 1.3084 without). In a chat, which always starts with that token, it
improves the score by 0.052 (1.3781 with it, 1.4300 without), and without it 22 of 36 short greetings came out broken. So it stays on, also for the benchmark, where it costs us points.

**8-bit reading**, measured this morning on the recipe's weights, six public texts, 179,432 scored tokens, against the same weights read exactly: -0.0014 nats a token (error 0.0006), so no loss is shown over
all of them; on two statute texts a small one, +0.003 and +0.005. With Plus-Ten's 4-bit projections (0257) on the benchmark's short texts: 1.3070 before the change of weights, 1.3084 after, guard off in both.
What the experts left out while writing (`EXPERT_TOPP=0.85`, on, as in the recipe) cost is not measured.

## Where it comes from

"Together" figures are of whole sets; most parts were not timed alone on a server. Kernel times are of the kernel alone on one Spark.

| Part | By | What it brings, MEASURED here |
|---|---|---|
| **New in this form** | | |
| Weights with 4-bit attention, read in 8-bit arithmetic (0257) | Plus-Ten; kernels after jayleaton and MiaAI-Lab | a writing round -5.4 % with one reply, -4.1 % with two, -8.0 % with four, against the recipe's weights on the engine just before this one, another start |
| Reading: each Spark routes its own rows, joined rotations, attention's output in 8 bits, 128 rows a pass, Engram's exchanges hidden (0250, 0251, 0253 to 0256) | PLI Labs; kernels after jayleaton; row routing after an idea of Flare's | together, all exact, on the recipe's weights: a 97K prompt in 18.9 to 19.6 s instead of 20.3 to 21.5, in the mean -6.9 %; a 42K one -4.1 % |
| Short prompts of several requests read in one program (0261) | PLI Labs | eight at once: first word of the last 2.57 -> 1.63 s, four at once 1.34 -> 1.10 |
| A reading share of 0.8 | the recipe's setting | a 42K prompt beside a writer: first word after 10.9 to 11.1 s instead of 18.1 (on the recipe's weights, together with the reading parts above) |
| Room for eight tasks of 200,000 tokens (`POOL_TOKENS`) | the recipe's setting | about 0.47 GiB a Spark |
| **New this morning** | | |
| Up to four pieces of a prompt share one pass over the experts (0218) | PLI Labs, after BeastLlama | with 8-bit experts a 97K prompt in 26.0 to 26.2 s instead of 34.0 |
| Exchanges beside another piece's work, each Spark mixes its own rows, CUDA attention, wider router, shared context search (0219 to 0221, 0225, 0227) | PLI Labs, after jayleaton and ashhart | with 0218, all exact: 34.0 -> 24.1 to 24.6 s; with 8-bit experts too: 21.0 to 21.1 s |
| 8-bit experts that ask for their weights ahead (0224) | npushkarev's kernels; PLI Labs | 18.5 -> 14.6 ms a layer |
| Only new messages are tokenized (0223) | PLI Labs | about 0.1 s of every second turn |
| A long prompt stops between layers for replies; short prompts go first (0232, 0233) | PLI Labs; bounded debt by ajbmachon | a short request beside a long read: first word after 1.42 s in the middle, 2.73 at the longest, instead of 2.76 and 3.01. What layer turns alone bring or cost: **not measured** |
| Greeting guard (0230) | ashhart, sglang | without it 23 of 36 short greetings ("Hi", "Hello", "Good morning") broke, with it 0 of 36 |
| Writing: attention, router at 9 to 16 rows, search, draft head, plan link (0235, 0236, 0238, 0241, 0243, 0245) | PLI Labs; attention after jayleaton | all together with the rest of this round, against the same night's start of December 23's build: milliseconds a round, one reply -2.5 %, two -4.1 %, four -0.6 %. **What each one brings by itself on a server was not measured**; RESULTS has their kernels' times |
| **Before** | | |
| Resume of a changed prompt (`SESSION_REWIND`, [#316](https://github.com/MiaAI-Lab/DeepSeek-V4.1-Flash-1214-2x-DGX-Sparks/pull/316)) | hackenschere | a 101K-token prompt changed in the middle: 41.6 to about 20 s |
| Context search kernel ([#318](https://github.com/MiaAI-Lab/DeepSeek-V4.1-Flash-1214-2x-DGX-Sparks/pull/318)) | hackenschere | a 97K-token prompt 8 % sooner |
| Expert kernels that ask for their weights ahead (0217) | PLI Labs | about 4 % on a 97K prompt, 8 % on a short second turn |
| Engram rows asked for behind the launches (0216) | PLI Labs | new text read beside a reply being written: 12 % faster |
| 1,024 rows a piece beside a writer | upstream's setting | reads faster than at 512, longest pause 0.57 s; 2,048 is faster still but makes others wait over a second |
| Engram matrices in 8 bits, exactly (0208) | PLI Labs | 0.8 ms of each writing round |
| Five of upstream's exact writing switches and our expert kernel (0211) | MiaAI-Lab, npushkarev, jayleaton's idea; PLI Labs | 0.8 ms of each writing round together |
| `NCCL_MAX_NCHANNELS=8` | a setting | about 1 to 2 % on a long prompt |
| Prepared weights read by several threads (0212, 0213) | PLI Labs, after micachi's idea | 99 GiB a Spark in 8 and 21 s instead of 76 and 88. With v1.6.1's kept checksums a start takes about 1.5 to 2 minutes instead of 5 |

Every test, with its verdict: **[RESULTS.md](RESULTS.md)** (December 23), **[RESULTS-2026-12-24.md](RESULTS-2026-12-24.md)** (this morning's build) and
**[RESULTS-2026-12-24-evening.md](RESULTS-2026-12-24-evening.md)** (this one).

## What did not gain, or is not served

- **Groups of eight pieces** (0260 allows them): no faster to read, and everybody who waits waits longer. Four stay.
- **Plain 8-bit copies of the dense weights** (0249): right, but 1.7 ms per 1,000 tokens for 1.09 GiB. Off.
- **Keeping the reading workspace between prompts** (`TF_DSV41_PF_WS_KEEP`, upstream's switch, mended in 0260 and 0262): no gain shown. Off.
- **A writing round's attention at 1 to 4 rows** (0252): its kernel is 20 to 37 % quicker, on the server no gain could be seen. On, since the bytes are the same.
- **8-bit exchanges between the Sparks, 8-bit attention, the router's bias in 32 bits (0234)**: closed, slower than what we have, or no gain. Off. Plus-Ten's pack holds the router's bias in 32 bits by itself.
- **Always guessing five words ahead** (0215): -0.1 % with two replies.
- **`SESSION_MARKS=1`**: works, but it writes to the drive in the middle of a read while [#295](https://github.com/MiaAI-Lab/DeepSeek-V4.1-Flash-1214-2x-DGX-Sparks/issues/295) is open.
- **Helper threads on cores of their own** (0209, `ROCE_CPU=18`): no measurable gain. On, because it is not slower and keeps the launch core free.
- **The 4,096-row set** (`PF_4K`, `GM_GU2`, `PF_WS_SHARE`, upstream's): a 97K prompt 3 % sooner, a 42K one 14 % later. Off; `GM_GU2` alone is on now, for the groups of 0218.
- **Engram rows from a third machine** (0214): new 2,000-token prompts begin 2.7 % sooner, everything else the same speed; it takes about 189 GiB of that machine's memory. Off by
  default here; not a reason to get such a machine. It spares the Sparks' drives reads, not writes.
- Our own predictions were wrong three times; RESULTS.md says where.

## Building and running

You need two DGX Sparks (128 GB each) joined by one QSFP cable, with IPv4 addresses on both ends of it, and on both of them DGX OS with driver 580 or newer, Docker with NVIDIA's
container toolkit, and your user in the `docker` group. The first Spark logs in to the second without a password (`ssh-copy-id user@<second Spark>`). Free drive space: about 780 GB on
the first Spark and 460 GB on the second (`--no-prepared`: 107 GB less on each). On the first Spark:

```bash
git clone https://github.com/ProprietaryLegal/DGX-2X-AmPLIfy-DeepSeek-V4.1-Flash-1214-EXL3-2xDGX-Spark-TP2 megaspeed && cd megaspeed
scripts/all.sh user@<second Spark>
```

That is everything: it ends with a running server at `http://<first Spark>:8888/v1`. It stops at the first thing that is missing and says what to do; run it again and it goes on from there. The same, step by step:

```bash
scripts/fetch.sh                          # the recipe at its pinned commit, with both patch sets, into recipe/
scripts/configure.sh user@<second Spark>  # writes recipe/scripts/local.sh from config/local.sh.example; look it over
scripts/check.sh                          # what is missing on either Spark; changes nothing
scripts/download.sh                       # 407 GB, every file compared with weights/sums/
scripts/build.sh                          # the recipe's prepare.sh: image from source, weights and tables to both Sparks, kernels
scripts/start.sh                          # the recipe's start.sh; "scripts/start.sh restart" after a change of settings
scripts/smoke.sh                          # asks the server one sum
scripts/stop.sh
```

`--dry-run` after fetch, configure, download, build, start, smoke or stop prints what it would do; `--help` says what each one is for.

- **Run on two real Sparks** (driver 580.178.04, the only one we ran): fetch, configure, check, and the smoke test against our running server, which these scripts did not start. **Not run there yet:** the
  download, the image build on a Spark, and start and stop by these scripts.
- **Run on two other Sparks, 2026-12-26:** `configure.sh --no-prepared`, `download.sh`, `build.sh`, `start.sh`, `smoke.sh` and `stop.sh` in that order, none failing: 203.8 GB in about 35 minutes (about 100 MB/s),
  the image from source in about 1.5 hours with the second Spark's copy and both ranks' Engram tables, an answer after about 11 minutes on the first start (about 7 after a change of settings), 17 x 23 = 391.
  The two DeepSeek Engram tables were already in `$HF_CACHE/hub/models--deepseek-ai--DeepSeek-V4.1-Flash-1214/snapshots/1589ebaa.../`; `check.sh` counted them as there and `download.sh` fetched nothing of them.
- **The build makes the second Spark's weights folder (`WORKER_MODEL_DIR`) an exact copy of the first's**: the recipe copies with `rsync --delete`. `scripts/build.sh`, and `scripts/start.sh` after a changed setting, stop before that if the folder
  holds other files or is the first Spark's own folder over a shared drive; the recipe's `prepare.sh`, started by hand, does not.
- Nothing asks for a key: port 8888 is open to your network. `API_KEY=1` in `recipe/scripts/local.sh` makes one.
- If `check.sh` does not find the cable, add the line `FABRIC_PEER=<the second Spark's address on it>` to `recipe/scripts/local.sh`. The recipe's README explains the link.
- After the build DeepSeek's two table files (203 GB, `~/.cache/huggingface/hub/models--deepseek-ai--DeepSeek-V4.1-Flash-1214` on the first Spark) are not read any more and can be deleted.
- `tests/check_patches.sh` applies all patches to the engine and compares the source tree; `tests/test_probe.sh` tests the check, `tests/test_copy_target.sh` the refusal above. None needs a Spark.
- The first start of v1.6.1 writes prepared weights once: about 100 GiB on each Spark. Check the space first. Ours ran without them (`configure.sh --no-prepared`, which puts `TF_DSV41_PREPARED_WRITE=0` in `EXTRA_ENV`), so its starts take
  about 7 minutes instead of 2; nothing else changes.
- CHECKED: all 199 engine patches apply in name order with `git apply`, the way the recipe's Dockerfile applies them, and give the tree our programs were built from, but for addresses, machine
  names and three remarks in tests, comments and labels, and one test that held the times of our own requests.
- **How our image was made.** We did not run the recipe's own image build with these files. The two programs `tensorfold-dsv41` and `tf-dsv41` were cross-built from that tree on an x86 machine:
  `zig build dsv41-serve -Dtarget=aarch64-linux-gnu -Dcpu=cortex_a725 -Dsm=121 -Doptimize=ReleaseFast`, with `-Dnvcc`, `-Ddsv41-nvcc` and `-Dtp-fatbin` pointing to the CUDA compiler and `mailbox.cu`'s
  fatbin. They were then copied over the two of the image that the recipe's v1.5.2 builds on a Spark; nothing else in it was changed. sha256:
  `tensorfold-dsv41` `df0d77ac9ff6fd3dcc99522a4a42a7d4d3b021439da96e4413ffc0ca229e3c10`,
  `tf-dsv41` `58cd1f117596397197944ec896ccc10ffe535bc0ef685a026e9c857f1fca8af1`.
  A build by `scripts/build.sh` uses the same sources and the CPU of the Spark; its checksums will differ.
- The last column of the speed table and the SparkModelBench run were measured with exactly these two programs. The figures of the parts come from the programs on the way to it.
- For SparkModelBench add the lines of `config/local.sh.benchmark` for that one start and take them out again.
- If upstream has merged one of the pull requests above by the time you read this, leave that patch out.

**Switching a part off:** every part is one name in `recipe/scripts/local.sh`; take it out and restart. No stored data changes its form. With all of ours out, the
engine does what the recipe's does.

## How exactness was tested

Points 1 to 5 were done for the build of this morning. For this one: the kernels of 0250 to 0257 again each against what it replaces (table in the evening's results); all new reading switches on the recipe's
weights and again on Plus-Ten's, on against off, ten texts of 1,639 to 103,342 tokens, layer checksums equal on both Sparks; and the final engine with short prompts together: the ten long texts the same again,
and 29 short texts sent together against the same ones sent one by one, 3,480 checksums equal. Reading 4-bit weights in 8 bits (0257) rounds, so there the reference is a software one: 585 comparisons, 0 different.

1. Each new kernel against the one it replaces, on real tensors, byte for byte, at every row count it serves, 20 repeats, outputs filled with NaN before. The
   test counts only after it has caught kernels built wrong on purpose. The test programs are in the patches: `dsv41-test switch-bits`, `engram-bits`, `x3ld-epi`.
2. The 8-bit Engram kernel is compared with NVIDIA's library again at every start, and the server does not start on one different byte.
3. Two long real texts (46,418 and 103,342 tokens), a checksum of every layer's output for every piece on both Sparks: 3,120 of 3,120 equal, for December 23's set and again with groups, attention,
   router and shared search. With all new reading parts: ten texts of 1,639 to 103,342 tokens, 120 of 120 checksums a text equal on both Sparks, in 16-bit reading and again in 8-bit. Those cover the
   upper layers over a prompt's last rows, so a small difference in a middle piece could hide. The final set, with everything of this round on, gives the
   same checksums again on all ten texts, in 16 bits as the plain 16-bit reading and in 8 bits as the plain 8-bit reading; and with one fixed draft plan eight greedy replies are word for word those of
   December 23's build (the greeting guard was off in these checks: it changes numbers on purpose).
4. After each start the logits and the picked tokens of 47 fixed windows are hashed (0206). In December 23's set the whole gave the hash of the engine with everything off; the new draft
   head and the guard change that hash by design.
5. A gate on the running server: 144 tool calls, a needle at 157K tokens, a changed prompt whose old answer would be wrong ([`tools/editcheck.py`](tools/editcheck.py)),
   chats with pictures, memory under four writers.

The first form of the 8-bit Engram kernel passed on an RTX 3090 and failed on the Spark, in the last bit of 16 words of 108,800. Test on the machine that
serves.

## Contents

| | |
|---|---|
| [`patches/engine/`](patches/engine/README.md) | 0201 to 0263, with each one's switch and test |
| [`patches/recipe/`](patches/recipe/) | three upstream pull requests under their author's name, two settings of ours |
| [`weights/`](weights/README.md) | which weights, how to put them together, one small script; no weights |
| [`config/local.sh.example`](config/local.sh.example) | the settings of this build, two Sparks alone |
| [`config/local.sh.benchmark`](config/local.sh.benchmark) | three more lines, only for a benchmark start |
| [`memory-service/`](memory-service/README.md) | the Engram tables in a third machine's memory |
| [`scripts/`](scripts/) | from a fresh clone to a running server, one script a step |
| [`tools/`](tools/README.md) | benches and checks |
| [`RESULTS.md`](RESULTS.md), [`RESULTS-2026-12-24.md`](RESULTS-2026-12-24.md), [`RESULTS-2026-12-24-evening.md`](RESULTS-2026-12-24-evening.md) | every test, wins and losses |

## Limits

- Measured in two nights and a day on one pair of Sparks. Hours of mixed load are not in these figures.
- Lowest free memory while the gate ran (many tool calls, a 157K prompt, pictures, four writers): 8.42 GiB on the first Spark (rank 0), 8.51 on the second (rank 1). With eight long chats and a cold 100K read beside them: 8.80 and 8.76. December 23's set left 5.75 and 6.56.
- Two starts of the same program can differ by 1 to 2 % in writing; 0241 removes one cause.
- Replies to pictures and kept conversations were tested by use, not byte by byte.
- `reasoning_effort` on the chat route takes names only: none, minimal, low, medium, high, xhigh, max. In the prompt low is 50, high 75, max 100, as in DeepSeek's encoding reference for the 1214 release. A number is refused (HTTP 400). A budget by number (1 to 100) can be written into the prompt itself through `/v1/completions`, in the reference's words. `chat_template_kwargs: {"enable_thinking": false}` turns thinking off.

## Related

[MiaAI-Lab's recipe](https://github.com/MiaAI-Lab/DeepSeek-V4.1-Flash-1214-2x-DGX-Sparks) · [dsv41-remote-engram-rdma](https://github.com/ProprietaryLegal/dsv41-remote-engram-rdma) (the same idea in our earlier vLLM build) ·
[DGX sPLIce](https://github.com/ProprietaryLegal/DGX-sPLIce-DeepSeek-V4.1-Flash-2xDGX-Spark-2xRTX3090-drafter-x86-offload)

## Licence and credits

Apache-2.0 ([LICENSE](LICENSE), [NOTICE](NOTICE)); the patches quote TensorFold and the recipe, which keep their authors' copyright under the same licence.
Who wrote what: [CREDITS.md](CREDITS.md).
