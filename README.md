# DGX 2X AmPLIfy: DeepSeek-V4.1-Flash-1214 on two DGX Sparks (EXL3, TP2)

Built by [PLI Labs](https://proprietarylegal.com/labs.html) · [proprietarylegal.com](https://proprietarylegal.com)

DeepSeek-V4.1-Flash-1214 served from two NVIDIA DGX Sparks. The base is
[MiaAI-Lab's two-Spark recipe](https://github.com/MiaAI-Lab/DeepSeek-V4.1-Flash-1214-2x-DGX-Sparks) v1.6.1 and its engine,
[ashhart/TensorFold](https://github.com/ashhart/TensorFold) at `83b5b7f1`. This repository holds what we put on top: forty-eight engine patches, two recipe
settings, a service that lends a third machine's memory, the tests, and every result including what did not work. It holds no weights and no compiled
code.

**This is not the full model, and it is not the recipe's output word for word.** What differs (the last two are on in this build only, not in the columns of earlier builds):

| What | Since | Effect | Off |
|---|---|---|---|
| The weights: a third party's EXL3 quantization, 2.92 bits a weight; the KV cache in FP8 | the recipe | rounds | - |
| `EXPERT_TOPP=0.85`: while a reply is written, each token uses its strongest experts up to 85 % of their weight, at least three of six | the recipe's default | leaves out | `EXPERT_TOPP=` (empty, not left out) |
| `PF_DENSE_FP8=1`: prompts, layers outside the experts in 8-bit floating point | the recipe's default | rounds | `PF_DENSE_FP8=0` |
| `PF_MOE_FP8=1`: prompts, the experts in 8-bit floating point as well (npushkarev's kernels) | **new here** | rounds, only what is read | see `config/local.sh.example` |
| `TF_DSV41_NON_BOS_GUARD=1`: 22 experts that serve the begin-of-text token are closed to all others | **new here** | changes replies a little, repairs short greetings | leave it out |

Everything else we added computes the same numbers as without it, or changes only the drafter's guesses (0245). The model itself decides every word. But a guess more or less changes how many
rows a round has, and rounding depends on that: a reply can come out in other words, as it can between any two starts of the recipe.

## Speed

| | Recipe v1.5.2, as we served it first | This repository on December 23 | **This build** | Change from the first |
|---|---:|---:|---:|---:|
| Reading a 97K-token prompt, to the first token | 39.2 s | 34.0 s (2,864 tok/s) | **20.4 s** (4,776 tok/s) | -48.0 % |
| Reading a 42K-token prompt | 16.5 s | 14.7 s (2,877 tok/s) | **9.4 s** (4,498 tok/s) | -42.9 % |
| A second turn on 101K tokens | 0.91 s | 0.78 s | **0.55 s** | -39.8 % |
| Reading a 42K prompt while a reply is being written | 30.1 s | 27.0 s | **18.1 s** | -40.0 % |
| and that reply meanwhile | 115 ms a round | 64 ms | **61.9 ms** | -46.0 % |
| A short request while a 97K prompt is read, middle / longest | not measured | 2.76 / 3.01 s | **1.42 / 2.73 s** | |
| One reply | 64.3 tok/s, 34.3 ms a round | 69.7 tok/s, 32.5 ms | **70.8 tok/s**, 31.6 ms | -7.9 % a round |
| Two replies at once, together | 94.0 tok/s, 44.4 ms | 101.0 tok/s, 41.6 ms | **100.6 tok/s**, 39.9 ms | -10.0 % |
| Four replies at once, together | 130.5 tok/s, 61.5 ms | 135.6 tok/s, 57.6 ms | **141.1 tok/s**, 56.3 ms | -8.3 % |
| Eight requests at once on 20K to 100K tokens, together | not measured | not measured | **149 tok/s, each 20 once it writes, first word after 1.9 s in the middle, 2.5 at the longest** (with four slots 129 tok/s, each 34 once it writes, first word after 10.9 s in the middle, 23.6 at the longest) | |

This round is about reading. Writing gained less: against December 23's build the time of a round changes by -2.5 % (one reply), -4.1 % (two) and -0.6 % (four) in the same night, and tokens a second lie inside the spread between
two starts, or close to it. Reading, the second turn, the short request and the greetings were measured with four streams, writing and memory with eight; nothing else differed. Tokens a second swing with how many guesses a text lets through; the time of a round is the steadier figure. Reading swings little.

Conditions: two DGX Sparks (GB10, 128 GB each) joined by one cable (RoCE), stock clocks, eight streams, 1M context,
[Mia-AiLab/DeepSeek-V4.1-Flash-1214-EXL3-v3-2.9bpw](https://huggingface.co/Mia-AiLab/DeepSeek-V4.1-Flash-1214-EXL3-v3-2.9bpw) at `d6b31baf`. Temperature 1, thinking on,
700 tokens a reply, on long statute texts of 20K to 100K tokens (public law). MEASURED with [`tools/sparkbench.py`](tools/sparkbench.py), two repeats a cell. The second column
and this build's had the Engram rows from a third machine's memory; from the Sparks' own drives a new short prompt starts about 0.03 s later and everything else is the same
([RESULTS.md](RESULTS.md)). Writing speed depends on the text: these are long legal prompts at temperature 1, not the short greedy prompts of most tables, so do not set them beside
other builds' figures.

## SparkModelBench

One configuration fixed beforehand, one run, two Sparks and nothing else ([Enntity/sparkmodelbench](https://github.com/Enntity/sparkmodelbench), protocol 4, low effort). Commit `561f7a6b62` of this repository:

| | |
|---|---:|
| SparkIndex | **74.9**, by their scoring program; not yet on their board |
| Quality tasks, of 12 | 11 |
| Two-hop needles, of 24 | 24 |
| Prompt NLL, short / 32K (their reference 1.2955 / 0.5542) | 1.3162 / 0.5610 |
| Cold reading, 8K / 32K / 64K / 128K / 256K, tok/s | 3,553 / 4,741 / 4,957 / 4,987 / 4,887 |
| Writing: code / prose / structured, tok/s | 94.2 / 61.2 / 129.4 |
| Four prompts a second apart, all done after | 32.3 s |
| 1 / 2 / 4 / 8 requests at once, together, tok/s | 69.0 / 100.8 / 133.3 / 172.9 |

Known before the scored run: the whole suite on our build of December 23, and two of its lanes, c4 and concurrency, on this build without patch 0248: test start E8 (four slots): c4 31.7 s, concurrency 69 / 102 / 137 / 132 tok/s at 1 / 2 / 4 / 8; test start S8 (eight slots): c4 31.2 s, concurrency 76 / 96 / 140 / 172 tok/s at 1 / 2 / 4 / 8. These two lanes were reported, not judged: no setting was chosen by them. Four or eight slots was decided by tests of our own; the gain with eight chats by one with eight long chats on public law texts, a rule set before the eight-slot start had given any figure. A check that every feature answers ran on the same server directly before the scored run, the benchmark's prompt-scoring texts once included; nothing was changed after it. An earlier check, on an earlier start, had failed: the server refused cache_salt. Patch 0248 mends that, and the whole check was made again. The prompt-scoring texts had been scored on that earlier start too, and the 32K one also on test starts before it, as one of six texts by which reading in 8 bits was judged. The machine that sent the requests was doing other work at the same time, at low priority: load 8 to 26, 15 in the middle, on 48 processor threads, over the seven measured lanes; the capability probes after them are not in this figure. The Sparks served nothing else. Failed tasks: statement-redact (model exhausted output token cap). The short texts' loss is 0.0207 above their reference, past their tolerance of 0.015, so their table marks the entry yellow. It ran with [`config/local.sh.benchmark`](config/local.sh.benchmark) on top of the settings below: two switches that let the server answer prompt log-probabilities and
`cache_salt`, and kept conversations in memory only. Prompt NLL covers how a prompt is read; it says nothing about the experts left out while writing.

## What it costs in accuracy

MEASURED on six public texts, 179,432 scored tokens, against the same weights read exactly: 8-bit reading changes the mean log loss by -0.0014 nats a token (error 0.0006), so no loss is shown over all of them.
On the two statute texts there is a small one, +0.003 and +0.005. It changes 2.2 % of first choices, about as many (1.8 %) as writing the same tokens instead of reading them.
On the benchmark's 32K text: 0.5588, all exact 0.5590, their reference 0.5542. Measured before the greeting guard and with the recipe's `PF_ROUTER_TC=1`, which this build does not use. What the experts left
out while writing (`EXPERT_TOPP=0.85`, on, as in the recipe) cost is not measured.

## Where it comes from

"Together" figures are of whole sets; most parts were not timed alone on a server. Kernel times are of the kernel alone on one Spark.

| Part | By | What it brings, MEASURED here |
|---|---|---|
| **New in this round** | | |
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

Every test, with its verdict: **[RESULTS.md](RESULTS.md)** (December 23) and **[RESULTS-2026-12-24.md](RESULTS-2026-12-24.md)** (this round).

## What did not gain, or is not served

- **8-bit exchanges between the Sparks, 8-bit attention, 128 rows a pass (0228), the router's bias in 32 bits (0234)**: closed, slower than what we have, or not decided. Off.
- **Always guessing five words ahead** (0215): -0.1 % with two replies.
- **`SESSION_MARKS=1`**: works, but it writes to the drive in the middle of a read while [#295](https://github.com/MiaAI-Lab/DeepSeek-V4.1-Flash-1214-2x-DGX-Sparks/issues/295) is open.
- **Helper threads on cores of their own** (0209, `ROCE_CPU=18`): no measurable gain. On, because it is not slower and keeps the launch core free.
- **The 4,096-row set** (`PF_4K`, `GM_GU2`, `PF_WS_SHARE`, upstream's): a 97K prompt 3 % sooner, a 42K one 14 % later. Off; `GM_GU2` alone is on now, for the groups of 0218.
- **Engram rows from a third machine** (0214): new 2,000-token prompts begin 2.7 % sooner, everything else the same speed; it takes about 189 GiB of that machine's memory. Off by
  default here; not a reason to get such a machine. It spares the Sparks' drives reads, not writes.
- Our own predictions were wrong three times; RESULTS.md says where.

## Building and running

You need a working two-Spark setup of MiaAI-Lab's recipe; its README explains the hardware, the cable, the weights and the start.

```bash
git clone https://github.com/MiaAI-Lab/DeepSeek-V4.1-Flash-1214-2x-DGX-Sparks recipe && cd recipe
git checkout 1035d447                                             # v1.6.1
git am <this repository>/patches/recipe/*.patch                   # #317, #316, #318, EXTRA_ENV, ENGRAM_REMOTE
cp <this repository>/patches/engine/*.patch zig/patches-upstream/ # 0201 to 0248, applied after the recipe's own
cat <this repository>/config/local.sh.example >> scripts/local.sh # then look it over
scripts/prepare.sh && ./start.sh                                  # builds the image and the kernels; the first start writes new prepared weights
```

- The first start of v1.6.1 writes prepared weights once: 101 GiB on each Spark. Check the space first.
- CHECKED: all 184 engine patches apply in name order with `git apply`, the way the recipe's Dockerfile applies them, and give the tree our programs were built from, but for addresses, machine
  names and two remarks in tests, comments and labels, and one test that held the times of our own requests.
- **How our image was made.** We did not run the recipe's own image build with these files. The two programs `tensorfold-dsv41` and `tf-dsv41` were cross-built from that tree on an x86 machine:
  `zig build dsv41-serve -Dtarget=aarch64-linux-gnu -Dcpu=cortex_a725 -Dsm=121 -Doptimize=ReleaseFast`, with `-Dnvcc`, `-Ddsv41-nvcc` and `-Dtp-fatbin` pointing to the CUDA compiler and `mailbox.cu`'s
  fatbin. They were then copied over the two of the image that the recipe's v1.5.2 builds on a Spark; nothing else in it was changed. sha256:
  `tensorfold-dsv41` `823ae9ea00c4a19b58a116a4fd87c026d5c6fb252ad9ab1c9df5946448e37d30`,
  `tf-dsv41` `9aa9c0ef0a55f5e27d613e6da14cfd48e97a29dc9c52e841d5679576751c4d37`.
  A build by `scripts/prepare.sh` uses the same sources and the CPU of the Spark; its checksums will differ.
- Every figure of December 24 but the SparkModelBench run was measured with the programs built before 0248 (`tensorfold-dsv41` `db1c9bbf...`). 0248 changes one line, and with `TF_DSV41_CACHE_SALT` off, as in all of them, that line gives the same value as before.
- For SparkModelBench add the lines of `config/local.sh.benchmark` for that one start and take them out again.
- If upstream has merged one of the pull requests above by the time you read this, leave that patch out.

**Switching a part off:** every part is one name in `scripts/local.sh`; take it out and restart. No stored data changes its form. With all of ours out, the
engine does what the recipe's does.

## How exactness was tested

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
| [`patches/engine/`](patches/engine/README.md) | 0201 to 0248, with each one's switch and test |
| [`patches/recipe/`](patches/recipe/) | three upstream pull requests under their author's name, two settings of ours |
| [`config/local.sh.example`](config/local.sh.example) | the settings of this build, two Sparks alone |
| [`config/local.sh.benchmark`](config/local.sh.benchmark) | three more lines, only for a benchmark start |
| [`memory-service/`](memory-service/README.md) | the Engram tables in a third machine's memory |
| [`tools/`](tools/README.md) | benches and checks |
| [`RESULTS.md`](RESULTS.md), [`RESULTS-2026-12-24.md`](RESULTS-2026-12-24.md) | every test, wins and losses |

## Limits

- Measured in two nights on one pair of Sparks. Hours of mixed load are not in these figures.
- Lowest free memory while the gate ran (many tool calls, a 157K prompt, pictures, four writers): 3.90 GiB on the first Spark (rank 0), 4.83 on the second (rank 1). With eight long chats and a cold 100K read beside them: 5.06 and 5.16. December 23's set left 5.75 and 6.56.
- Two starts of the same program can differ by 1 to 2 % in writing; 0241 removes one cause.
- Replies to pictures and kept conversations were tested by use, not byte by byte.

## Related

[MiaAI-Lab's recipe](https://github.com/MiaAI-Lab/DeepSeek-V4.1-Flash-1214-2x-DGX-Sparks) · [dsv41-remote-engram-rdma](https://github.com/ProprietaryLegal/dsv41-remote-engram-rdma) (the same idea in our earlier vLLM build) ·
[DGX sPLIce](https://github.com/ProprietaryLegal/DGX-sPLIce-DeepSeek-V4.1-Flash-2xDGX-Spark-2xRTX3090-drafter-x86-offload)

## Licence and credits

Apache-2.0 ([LICENSE](LICENSE), [NOTICE](NOTICE)); the patches quote TensorFold and the recipe, which keep their authors' copyright under the same licence.
Who wrote what: [CREDITS.md](CREDITS.md).
