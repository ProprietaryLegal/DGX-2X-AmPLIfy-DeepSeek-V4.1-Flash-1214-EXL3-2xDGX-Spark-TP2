# Results, one row a test, wins and losses

This page is the build of December 23. What came after it: [RESULTS-2026-12-24.md](RESULTS-2026-12-24.md).

Every number carries its origin: **MEASURED** (on our two DGX Sparks on 2026-12-23 and 24, unless another machine is named), **UPSTREAM** (its author's
figure, with a link) or **ESTIMATE** (arithmetic). The rule and the prediction of each test were written down before its data. A result that decides
nothing is called INCONCLUSIVE and is not a pass.

## How a test was run

- One start of the server for each row ("arm"), one change or one named set of changes against a reference arm of the same evening. Nothing was started twice to
  get a better figure.
- Load: [`tools/sparkbench.py`](tools/sparkbench.py), public text only (United States Code, title 28), temperature 1, thinking on, 700 tokens a reply, two
  repeats a cell. Nothing else ran on the server.
- **Bytes.** Replies cannot be compared: on this engine the same request with the same seed gave other words in 14 of 14 pairs on one unchanged server
  (MEASURED on v1.5.2; [upstream #160](https://github.com/MiaAI-Lab/DeepSeek-V4.1-Flash-1214-2x-DGX-Sparks/issues/160)). So exactness is shown one level
  below: every new kernel is compared byte for byte with the one it replaces, and the comparison counts only after it has caught kernels built
  wrong on purpose. On top, every arm hashes the logits and picked tokens of 47 fixed windows, three times each, 1 to 32 rows, one to four replies
  (patch 0206). "Digest equal" means equal to arm A's in all 141.
- **Speed.** Two starts of the same build differ by 1.0 % (one reply), 2.7 % (two) and 1.2 % (four). A change counts when it gains more than 1.8 % and
  more than that spread. Writing is also read at equal rows ([`tools/equalrows.py`](tools/equalrows.py)), because a round's length depends on how many
  guesses it checks.

## Conditions that hold for every figure here

| Condition | Value |
|---|---|
| Machines | two DGX Sparks (GB10, 128 GB each), one RoCE cable |
| Weights | Mia-AiLab EXL3 v3 2.9 bpw at `d6b31baf` |
| Streams, context | four, 1M tokens |
| `EXPERT_TOPP` | `0.85`, the recipe's default and **lossy**: while writing, each token uses its strongest experts up to 85 % of their weight, at least three of six. Off: `EXPERT_TOPP=` (empty, not left out). Its cost in quality, and the speed without it: not measured by us |
| `PF_DENSE_FP8` | `1`, the recipe's default and **not exact**: prompt pieces of 128 rows or more go through the layers outside the experts that are stored in 5 or 6 bits in 8-bit floating point. Off: `PF_DENSE_FP8=0`. Its cost in quality, and the speed without it: not measured by us |

"Digest equal" and "exact" below therefore mean: the same numbers as the recipe with these two settings on, not the same as the full model.

## Cells

| Cell | What it is |
|---|---|
| w1, w2, w4 | one, two, four replies being written, on texts of 20K to 100K tokens; milliseconds a round, and tokens a second summed over the replies |
| r45, r100 | a prompt of 42,325 and of 97,345 tokens read cold, nothing beside it; seconds to the first token |
| turn | a second turn, 886 new tokens on 101,296 |
| edit | a 101,318-token prompt with one sentence changed in the middle |
| mix | a cold 42,325-token prompt read while one reply is being written; seconds, and the writer's milliseconds a round |
| mixnew | the same with a text the server has never seen, so that the Engram rows come from the drive; tokens a second |

## The reference: the recipe's v1.5.2 as we served it, and its v1.6.1

| Cell | v1.5.2 (two runs of two repeats) | A: v1.6.1 + #317, our switches off |
|---|---:|---:|
| w1 | 34.3 ms, 64.3 tok/s | 34.6 ms, 62.7 tok/s |
| w2 | 44.4 ms, 94.0 tok/s | 45.0 ms, 94.7 tok/s |
| w4 | 61.5 ms, 130.5 tok/s | 60.3 ms, 129.6 tok/s |
| r45 / r100 | 16.5 / 39.2 s | 16.5 / 39.6 s |
| turn / edit | 0.91 / 41.6 s | 0.91 s / not run |
| mix | 30.1 s, writer 115 ms | 31.7 s, writer 69.3 ms |

v1.6.1 alone writes and reads at the same speed. A reply written beside a long prompt goes on at 69 ms a round instead of 115 (upstream's own change; its
authors name patch 0120, hackenschere, for that).

## One change each

| Arm | Switched on | Rule before the data | Result, MEASURED | Verdict |
|---|---|---|---|---|
| C | `SESSION_REWIND=1` (hackenschere, #316), `PREFILL_DECODE_ROWS=2048` | edit about 21 s; mix's read at most 36 s, the writer at least 45 % of its own pace, no pause over 1.0 s | edit **22.5 s against 41.6**; mix 28.3 s and 70 ms; but 25 pauses over 1.0 s in mixed traffic | rewind PASS; 2,048 rows FAIL on pauses, 1,024 taken instead |
| S | C + the context search kernel of #318 (hackenschere) | r100 better by more than the band, nothing worse | r100 **36.4 s against 39.6** (-8.1 %), r45 15.9 against 16.5, w2 unchanged | PASS |
| KS | S + 1,024 rows beside a writer + the 4,096-row set (`PF_4K`, `GM_GU2`, `PF_WS_SHARE`) | both reads faster than S, at least 3.5 GiB free | r100 34.1 s, r45 15.7; longest pause 0.57 s | PASS then; taken out later (arm Z, below) |
| W | writing: `COEF_LATE`, `LIN2_CLUSTER`, `MHC_PROJ_MIN_ROWS=2`, `L2PF_O_NO_IX`, `DENSE_PDL` (all upstream's), patch 0211 | digest equal; w2 or w4 faster beyond the band. Prediction 2 to 4.5 ms less of 44 | at equal rows one reply -0.8 ms (-2.3 %), two -0.85 (-1.9 %), four inside the spread. Digest equal | PASS, but **our prediction was wrong**: 0.8 ms came |
| V | W + always five guesses a draft | +0.5 to 1.5 % with two replies | two replies **-0.1 %**; one reply +2.2 % on paper, -0.4 % as measured, too few tries | **NOT SERVED** (patch 0215 stays, off) |
| N | `ROCE_CPU=18`, patch 0209 | no cell slower; no gain claimed | w1 34.4, w2 44.3, w4 59.3 ms: inside the band; the Engram worker wakes in 0.6 us instead of 40 | on, no gain claimed |
| R | `NCCL_MAX_NCHANNELS=8`, NCCL's proxy thread on its own cores | no reading cell slower | r100 -2.2 %, r45 -0.9 %, mix the same | on |
| M | C + `SESSION_MARKS=1`, no drive for conversations | a third chat with the same system text starts from it | first token 2.67 s, then 0.84 and 1.10; answers right | works, **NOT SERVED**: its writes fall into a running read, and [#295](https://github.com/MiaAI-Lab/DeepSeek-V4.1-Flash-1214-2x-DGX-Sparks/issues/295) has no known cause |

## Everything together

| Cell | v1.5.2 | Y0: all winners | Y: Y0 + patch 0216 | YB: Y + Engram rows from a third machine | Z2: Y + patch 0217, without the 4,096-row set | ZB: Z2 + a third machine |
|---|---:|---:|---:|---:|---:|---:|
| w1, ms | 34.3 | 32.9 | | 32.8 | | |
| w2, ms | 44.4 | 41.4 | | 43.3 | | |
| w4, ms | 61.5 | 58.5 | | 58.8 | | |
| r45, s | 16.5 | 15.2 | 14.7 | 14.6 | 14.9 | 14.7 |
| r100, s | 39.2 | 32.9 | | 32.1 | 34.1 | 34.0 |
| turn, s | 0.91 | 0.86 | | 0.84 | 0.78 | 0.78 |
| edit, s | 41.6 | 20.2 | | 18.3 | 19.0 | 19.1 |
| mix, s / writer, ms | 30.1 / 115 | 29.1 / 64.7 | 28.0 / 65.5 | 27.4 / 64.7 | 26.9 / 65.7 | |
| mixnew, tok/s | | 1,069 | 1,195 | 1,193 | 1,232 | 1,247 |

Digest equal to arm A's in every one of them.

- **Writing at equal rows**, against the arms that leave these kernels alone: one reply 4.9 % less time a round (Y0) and 4.9 % (YB); two replies 4.9 % and
  4.1 %; four replies 2.5 % and 2.1 %. The exact 8-bit Engram matrices (0208) are the largest single part, 0.8 ms a round. Two starts, same direction.
- **Patch 0216** (Y against Y0's undisturbed repeat): new text beside a writer +11.8 %; the writer loses nothing; predicted 9 to 13 %.
- **Patch 0217** (Z2): the kernel alone takes 20 % less time (18.3 to 14.6 ms a layer at 2,048 rows); a whole 97K prompt gained about 4 %. **We had predicted
  8 to 9 %: wrong.** A short second turn 8 % sooner.
- **Y0's** r45, r100, turn, edit and first mixnew ran while a clean-up of ours used one Spark's drive. If anything they are too slow; mixnew was repeated
  undisturbed and that repeat is the figure above.
- **Engram rows from a third machine** (ZB against Z2): new prompts of 2,000 tokens begin 28 ms sooner of 1,024 (2.7 %, all 10 of 10 pairs; the line was 9 of 10 and 1.8 %);
  every other cell inside the spread. It saves reads of the drives, not writes. A switch for those who have such a machine, not a reason to get one.
- **The 4,096-row set, with 0217 on** (`PF_4K=1 GM_GU2=1 PF_WS_SHARE=1`, upstream's; arm Z against Z2): r100 32.9 s against 34.1 (-3.4 %), but r45 **17.0 s against
  14.9 (+14 %)**. One cell worse than its band, so by the rule **NOT SERVED**. Its 45K figures had been unsteady before (13.9 to 16.2 s in Y0 and Y). We stopped
  the rest of its checks at that point, so they give no verdict. Y0, Y and YB above still had this set on.

## Every layer, on real text

HX: the whole set of ZB, traced, against a traced start with the reading and writing switches off (H0: v1.6.1, `SESSION_REWIND=1`, 2,048-row pieces). Two texts of 46,418 and 103,342 tokens; a checksum of every layer's output for
every piece on both Sparks ([`tools/layercheck.py`](tools/layercheck.py)): **3,120 of 3,120 equal**. The third machine's service was stopped in the middle of the second text,
and the rows then came from the drives. Not covered: pieces of 4,096 rows, and texts longer than 103K.

## The installed set

ALL: Z2's settings plus the Engram rows from a third machine ([`config/local.sh.example`](config/local.sh.example), with `ENGRAM_REMOTE=1`), installed and measured whole.

| Cell | v1.5.2 | Installed | Change | Line (1.8 % or v1.5.2's own spread) |
|---|---:|---:|---:|---:|
| w1 | 34.34 ms, 64.3 tok/s | 32.45 ms, 69.7 tok/s | -5.5 % | 3.1 % |
| w2 | 44.39 ms, 94.0 tok/s | 41.59 ms, 101.0 tok/s | -6.3 % | 3.9 % |
| w4 | 61.45 ms, 130.5 tok/s | 57.63 ms, 135.6 tok/s | -6.2 % | 3.5 % |
| r45 | 16.51 s | 14.71 s | -10.9 % | 1.8 % |
| r100 | 39.22 s | 33.99 s | -13.3 % | 1.8 % |
| turn | 0.91 s | 0.78 s | -14.9 % | 1.8 % |
| edit | 41.56 s | 19.10 s | -54.0 % | 1.8 % |
| mix, the read | 30.13 s | 26.97 s | -10.5 % | 1.8 % |
| mix, the writer | 114.53 ms | 64.40 ms | -43.8 % | 6.2 % |

Changes here are of milliseconds a round and of seconds. mixnew: 1,254 and 1,253 tok/s; its second repeat does not count, the reply ended before the read. Digest equal to
arm A's. The start took 91 s.

Gate on the installed server, several checks at once: 144 of 144 tool calls (12 cases, four modes, three times); a needle at 157,189 tokens found; a prompt changed
at 35 % and at 75 % answered from the new text; 22 of 22 picture questions; a chat with pictures keeps its cache; prompt reuse; four writers (135 to 136 tok/s). Lowest
free memory 5.75 and 6.56 GiB on the two Sparks in 501 samples. PASS.

## Experts in 8 bits: faster, but it rounds

YF = Y + `PF_MOE_FP8=1 PF_MOE_BF16_Y=1 PF_ROUTER_TC=1` (npushkarev's, upstream's own switches, off by default): r100 27.8 s against 32.1, r45 12.4 against 14.6,
new text beside a writer +8 %. 78 of 80 fact questions right, the same 78 as without it. **It changes the numbers the model computes**, so it is not in the set
above; 80 questions can show a clear break, not that a change is harmless.

## Kernel tests

| Kernel | Where | Result, MEASURED |
|---|---|---|
| `LIN2_CLUSTER=1` (upstream's) | GB10, real tensors, 1 to 32 rows | same bytes; 5 of 5 kernels built wrong caught |
| `MHC_PROJ_MIN_ROWS=2` (upstream's) | GB10, 1 to 16 rows, both groups | first run INCONCLUSIVE: one planted fault could not show. Test corrected; then same bytes, 5 of 5 caught |
| Engram matrices in 8 bits (0208) | GB10, both real matrices whole | first form **FAIL**: at one row 16 and 21 of 108,800 words differed in the last bits, because cuBLASLt adds in another order there (it was exact on an RTX 3090). Second form, 2 to 16 rows: same bytes, 5 of 5 caught, 0.70 to 0.34 ms a matrix |
| gate/up of the expert kernel (0211) | GB10, real experts, seven forms | same bytes, 5 of 5 caught; read-ahead and wide form alone gain nothing there, with FILL=4 17.6 us less a layer |
| context search of #318 | GB10, 343 shapes to 1M of context, 1,691,510 lists | keys and scores equal, 5 of 5 caught, 2.6 to 4.0 times as fast |
| expert kernels that ask ahead (0217) | GB10, 3-bit weights | same bytes in 84 comparisons; 20 % less time at 2,048 rows |
| reading a rank's prepared weights (0212) | both Sparks | 1.45 GiB/s before, 6.1 with four threads on the slower Spark (12.0 on the other), 72 of 72 reads the same bytes |
| Engram rows from a third machine (0214) | both Sparks, 294,912 rows each | same bytes; five tokens' rows in 34 us against 351 and 741 from the drives; service killed in the middle: nothing changed |
| the other Spark's half taken by the kernel itself | both Sparks | 2.4 to 2.6 us an exchange, about 0.2 ms a round (ESTIMATE): not built |

## Starting

| | v1.5.2 | this build |
|---|---:|---:|
| Start of the server, prepared weights present | about 5 min | 90 to 118 s |
| of it, reading 99 GiB of prepared weights, the two Sparks | 76 and 88 s | 8 and 21 s (0212) |

The rest of the difference is v1.6.1's own: it keeps the checksums it summed anew at every start before. The first start of v1.6.1 writes its own prepared weights once, 101 GiB a Spark, and took 20 minutes here.

## Worked out and not built

- Longer drafts: a further guess lands about 30 % of the time (MEASURED) and a row costs 3.6 to 4.8 ms; it breaks even at best.
- An RTX 3090 beside the Sparks: one card no gain; two about 5 %, up to about 10 % if they also hold layers (ESTIMATE).
- Sharing the index selection of a long prompt between the ranks: #318 took most of the same time.

## Open

- About 4 ms of a writing round are not explained by the bytes it must read at 243 GB/s (ESTIMATE). Our profile run recorded no writing round: the engine's
  profile times only rounds without a recorded graph. It needs `GRAPHS=0`.
- `TF_DSV41_EMC` (guesses coupled to the model's own choice), about +4 % tokens a round (ESTIMATE): not measured.
- Patch 0202 (exchange trace) has not been run on the Sparks; patch 0210 was on in every arm and never had a failure to report. Their host tests pass.
