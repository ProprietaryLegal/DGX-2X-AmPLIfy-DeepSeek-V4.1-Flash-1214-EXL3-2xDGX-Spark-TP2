# DGX 2X AmPLIfy: DeepSeek-V4.1-Flash-1214 on two DGX Sparks (EXL3, TP2)

Built by [PLI Labs](https://proprietarylegal.com/labs.html) · [proprietarylegal.com](https://proprietarylegal.com)

DeepSeek-V4.1-Flash-1214 served from two NVIDIA DGX Sparks. The base is
[MiaAI-Lab's two-Spark recipe](https://github.com/MiaAI-Lab/DeepSeek-V4.1-Flash-1214-2x-DGX-Sparks) v1.6.1 and its engine,
[ashhart/TensorFold](https://github.com/ashhart/TensorFold) at `83b5b7f1`. This repository holds what we put on top: seventeen engine patches, two recipe
settings, a service that lends a third machine's memory, the tests, and every result including what did not work. It holds no weights and no compiled
code.

Everything we added to the installed set is exact: it computes the same numbers as the recipe without it. What rounds is named and left off.

The recipe itself is not the full model by default. Two of its settings trade exactness for speed; we left both as they come, and **every figure on this page was measured with both on**:

- `EXPERT_TOPP=0.85`: while a reply is being written, each token uses its strongest experts up to 85 % of their weight, at least three of six, and skips the rest. Upstream calls it lossy.
  Off: `EXPERT_TOPP=` (empty, not left out) in `scripts/local.sh`.
- `PF_DENSE_FP8=1`: while a prompt is read, in pieces of 128 rows or more, the layers outside the experts that are stored in 5 or 6 bits are multiplied in 8-bit floating point. Off: `PF_DENSE_FP8=0`.

What either costs in quality, or its absence in speed, is not measured by us.

## Speed

| | Recipe v1.5.2, as we served it before | This build | Change |
|---|---:|---:|---:|
| One reply | 64.3 tok/s, 34.3 ms a round | **69.7 tok/s**, 32.5 ms | -5.5 % a round |
| Two replies at once, together | 94.0 tok/s, 44.4 ms | **101.0 tok/s**, 41.6 ms | -6.3 % |
| Four replies at once, together | 130.5 tok/s, 61.5 ms | **135.6 tok/s**, 57.6 ms | -6.2 % |
| Reading a 42K-token prompt, to the first token | 16.5 s | **14.7 s** (2,877 tok/s) | -10.9 % |
| Reading a 97K-token prompt | 39.2 s | **34.0 s** (2,864 tok/s) | -13.3 % |
| A second turn on 101K tokens | 0.91 s | **0.78 s** | -14.9 % |
| A 101K-token prompt changed in the middle | 41.6 s | **19.1 s** | -54 % |
| Reading a 42K prompt while a reply is being written | 30.1 s | **27.0 s** | -10.5 % |
| and that reply meanwhile | 115 ms a round | **64 ms** | -44 % (upstream's, v1.6.1) |

Tokens a second swing with how many guesses a text lets through; the time of a round is the steadier figure. At equal rows a round takes 4 to 5 % less with one
or two replies and 2 to 2.5 % less with four, in two starts; v1.6.1 alone writes and reads at v1.5.2's speed ([RESULTS.md](RESULTS.md)).

Conditions: two DGX Sparks (GB10, 128 GB each) joined by one cable (RoCE), four streams, 1M context,
[Mia-AiLab/DeepSeek-V4.1-Flash-1214-EXL3-v3-2.9bpw](https://huggingface.co/Mia-AiLab/DeepSeek-V4.1-Flash-1214-EXL3-v3-2.9bpw) at `d6b31baf`. Temperature 1, thinking on,
700 tokens a reply, on long statute texts of 20K to 100K tokens (public law). MEASURED with [`tools/sparkbench.py`](tools/sparkbench.py), two repeats a cell. Writing speed
depends on the text: these are long legal prompts at temperature 1, not the short greedy prompts of most tables, so do not set them beside
other builds' figures.

Where it comes from:

| Part | By | What it brings, MEASURED here |
|---|---|---|
| Resume of a changed prompt (`SESSION_REWIND`, [#316](https://github.com/MiaAI-Lab/DeepSeek-V4.1-Flash-1214-2x-DGX-Sparks/pull/316)) | hackenschere | a 101K-token prompt changed in the middle: 41.6 to about 20 s |
| Context search kernel ([#318](https://github.com/MiaAI-Lab/DeepSeek-V4.1-Flash-1214-2x-DGX-Sparks/pull/318)) | hackenschere | a 97K-token prompt 8 % sooner |
| Expert kernels that ask for their weights ahead (0217) | PLI Labs | about 4 % on a 97K prompt, 8 % on a short second turn |
| Engram rows asked for behind the launches (0216) | PLI Labs | new text read beside a reply being written: 12 % faster |
| 1,024 rows a piece beside a writer | upstream's setting | reads faster than at 512, longest pause 0.57 s; 2,048 is faster still but makes others wait over a second |
| Engram matrices in 8 bits, exactly (0208) | PLI Labs | 0.8 ms of each writing round |
| Five of upstream's exact writing switches and our expert kernel (0211) | MiaAI-Lab, npushkarev, jayleaton's idea; PLI Labs | 0.8 ms of each writing round together |
| `NCCL_MAX_NCHANNELS=8` | a setting | about 1 to 2 % on a long prompt |
| Prepared weights read by several threads (0212, 0213) | PLI Labs, after micachi's idea | 99 GiB a Spark in 8 and 21 s instead of 76 and 88. With v1.6.1's kept checksums a start takes about 1.5 to 2 minutes instead of 5 |

Every test, with its rule, prediction and verdict: **[RESULTS.md](RESULTS.md)**.

## What did not gain, or is not served

- **Always guessing five words ahead** (0215): -0.1 % with two replies.
- **`SESSION_MARKS=1`**: works, but it writes to the drive in the middle of a read while [#295](https://github.com/MiaAI-Lab/DeepSeek-V4.1-Flash-1214-2x-DGX-Sparks/issues/295) is open.
- **Helper threads on cores of their own** (0209, `ROCE_CPU=18`): no measurable gain. On, because it is not slower and keeps the launch core free.
- **8-bit experts** (`PF_MOE_FP8` and its two companions, npushkarev's): a 97K prompt in 27.8 s, but they change the numbers the model computes. 78 of 80 fact questions right, the same 78 as without. An option, off.
- **The 4,096-row set** (`PF_4K`, `GM_GU2`, `PF_WS_SHARE`, upstream's): a 97K prompt 3 % sooner, a 42K one 14 % later. Off.
- **Engram rows from a third machine** (0214): new 2,000-token prompts begin 2.7 % sooner, everything else the same speed; it takes about 189 GiB of that machine's memory. On here, because the machine was
  there; not a reason to get one. It spares the Sparks' drives reads, not writes.
- Our own predictions were wrong three times; RESULTS.md says where.

## Building and running

You need a working two-Spark setup of MiaAI-Lab's recipe; its README explains the hardware, the cable, the weights and the start.

```bash
git clone https://github.com/MiaAI-Lab/DeepSeek-V4.1-Flash-1214-2x-DGX-Sparks recipe && cd recipe
git checkout 1035d447                                             # v1.6.1
git am <this repository>/patches/recipe/*.patch                   # #317, #316, #318, EXTRA_ENV, ENGRAM_REMOTE
cp <this repository>/patches/engine/*.patch zig/patches-upstream/ # 0201 to 0217, applied after the recipe's own
cat <this repository>/config/local.sh.example >> scripts/local.sh # then look it over
scripts/prepare.sh && ./start.sh                                  # builds the image and the kernels; the first start writes new prepared weights
```

- The first start of v1.6.1 writes prepared weights once: 101 GiB on each Spark. Check the space first.
- CHECKED: all 153 engine patches apply in this order to `83b5b7f1` the way the recipe's Dockerfile applies them, and give the tree we tested, but for example
  addresses and machine names in one test, one label and two comments. NOT TESTED: the recipe's own image build with these files; our image was made from the same tree by
  cross-building on an x86 host.
- If upstream has merged one of the pull requests above by the time you read this, leave that patch out.

**Switching a part off:** every part is one name in `scripts/local.sh`; take it out and restart. No stored data changes its form. With all of ours out, the
engine does what the recipe's does.

## How exactness was tested

1. Each new kernel against the one it replaces, on real tensors, byte for byte, at every row count it serves, 20 repeats, outputs filled with NaN before. The
   test counts only after it has caught kernels built wrong on purpose. The test programs are in the patches: `dsv41-test switch-bits`, `engram-bits`, `x3ld-epi`.
2. The 8-bit Engram kernel is compared with NVIDIA's library again at every start, and the server does not start on one different byte.
3. Two long real texts (46,418 and 103,342 tokens), a checksum of every layer's output for every piece on both Sparks: 3,120 of 3,120 equal with the whole set on.
4. After each start the logits and the picked tokens of 47 fixed windows are hashed (0206). The whole set gives the hash of the engine with everything off.
5. A gate on the running server: 144 tool calls, a needle at 157K tokens, a changed prompt whose old answer would be wrong ([`tools/editcheck.py`](tools/editcheck.py)),
   chats with pictures, memory under four writers.

The first form of the 8-bit Engram kernel passed on an RTX 3090 and failed on the Spark, in the last bit of 16 words of 108,800. Test on the machine that
serves.

## Contents

| | |
|---|---|
| [`patches/engine/`](patches/engine/README.md) | 0201 to 0217, one subject each, with its switch and its test |
| [`patches/recipe/`](patches/recipe/) | three upstream pull requests under their author's name, two settings of ours |
| [`config/local.sh.example`](config/local.sh.example) | the settings of the installed set |
| [`memory-service/`](memory-service/README.md) | the Engram tables in a third machine's memory |
| [`tools/`](tools/README.md) | benches and checks |
| [`RESULTS.md`](RESULTS.md) | every test, wins and losses |

## Limits

- Measured in one night on one pair of Sparks. Hours of mixed load are not in these figures.
- About 150 MiB more memory a Spark for the 8-bit matrices; the lowest free memory we saw, with four writers, was 5.75 and 6.56 GiB on the two Sparks.
- Answer quality is the base build's, with its two default shortcuts (`EXPERT_TOPP=0.85`, `PF_DENSE_FP8=1`, above): the checks show that nothing changed against it, not how good it is.

## Related

[MiaAI-Lab's recipe](https://github.com/MiaAI-Lab/DeepSeek-V4.1-Flash-1214-2x-DGX-Sparks) · [dsv41-remote-engram-rdma](https://github.com/ProprietaryLegal/dsv41-remote-engram-rdma) (the same idea in our earlier vLLM build) ·
[DGX sPLIce](https://github.com/ProprietaryLegal/DGX-sPLIce-DeepSeek-V4.1-Flash-2xDGX-Spark-2xRTX3090-drafter-x86-offload)

## Licence and credits

Apache-2.0 ([LICENSE](LICENSE), [NOTICE](NOTICE)); the patches quote TensorFold and the recipe, which keep their authors' copyright under the same licence.
Who wrote what: [CREDITS.md](CREDITS.md).
