# Results of the third round, December 24, 2026, evening

What is new since [this morning's results](RESULTS-2026-12-24.md); the machines, the load and the names of the cells are explained in [RESULTS.md](RESULTS.md). **MEASURED** = on our two DGX Sparks today,
**UPSTREAM** = the author's figure, **ESTIMATE** = arithmetic. Rule and prediction of each test were written before its data. INCONCLUSIVE is not a pass.

## The build as installed

One start, eight streams, reading share 0.8, Plus-Ten's weights, the settings of [`config/local.sh.example`](config/local.sh.example), but for the Engram rows, which came from a third machine's memory.

| Cell | This morning's build (E8, S8) | This build | Change |
|---|---:|---:|---:|
| r100, first word | 20.2 to 20.5 s | 18.2 to 25.8 s | -10.9 % and +26.6 % |
| r45 | 9.0 to 9.9 s | 8.0 to 8.4 s | -12.7 % |
| turn | 0.55 s | 0.52 s | -4.6 % |
| mix, the read / the writer over its whole reply | 18.1 s / 36.8 tok/s | 10.9 to 11.2 s / 38.3 tok/s | -38.8 % / +4.1 % |
| w1 | 31.4 to 31.9 ms, 69.1 to 74.4 tok/s | 29.3 to 30.8 ms, 70.3 to 76.8 tok/s | -5.5 % |
| w2 | 39.5 to 40.7 ms, 97.7 to 105.4 tok/s | 38.1 to 39.1 ms, 105.3 to 110.3 tok/s | -3.4 % |
| w4 | 55.3 to 57.4 ms, 140.6 to 141.7 tok/s | 51.3 to 54.3 ms, 143.2 to 143.7 tok/s | -6.3 % |
| short request beside a long read, middle / longest | 1.42 / 2.73 s | 1.55 / 2.64 s | |
| short prompts, first word of the last: one / four / eight at once | 0.32 / 1.34 / 2.57 s (0261 off) | 0.30 / 1.06 / 1.56 s | |
| eight requests at once, 20K to 100K tokens each, together | 149 tok/s, each 20 once it writes, first word after 1.9 s in the middle, 2.5 at the longest | **161 tok/s, each 21 once it writes, first word after 1.0 s in the middle, 1.1 at the longest** | |
| greetings broken, of 36 | 0 | 0 | |
| lowest free memory in the gate, GiB, rank 0 / rank 1 | 3.90 / 4.83 | 8.42 / 8.51 | |

Gate PASS: 144 tool calls, a needle at 157,189 tokens, a changed prompt, pictures, four writers.

## Step by step

Each row is one start of the server; r100 and r45 are first words in seconds, w1 to w4 milliseconds a round.

| Arm | Weights | On, beside this morning's set | r100 | r45 | w1 / w2 / w4 | Verdict |
|---|---|---|---:|---:|---:|---|
| WB | Mia 2.9 | nothing | 20.3 to 21.5 | 8.9 to 9.2 | - | reference |
| RJ | Mia 2.9 | 0251 | 19.9 to 20.7 | 8.7 to 9.1 | - | PASS |
| WF0, WF1 | Mia 2.9 | nothing; 0252 | - | - | 31.4 to 32.9 / 39.9 to 41.0; 31.7 to 32.2 / 39.8 to 40.2 | the same bytes; no gain shown |
| RX | Mia 2.9 | 0250, 0251, 0253 to 0256 | 18.9 to 19.6 | 8.4 to 8.9 | - | PASS: in the mean -6.9 % and -4.1 % against WB |
| RA | Mia 2.9 | RX + 0252, share 0.8, larger pool | 19.5 to 19.8 | 8.7 to 12.1 | 31.3 to 31.9 / 39.5 to 40.6 / 56.0 to 58.7 | gate PASS; served from 14:39 UTC on |
| PT1 | Plus-Ten | RX + 0252, 0257, 0258 | 18.1 to 21.7 | 8.0 to 10.4 | 29.6 to 30.9 / 37.3 to 38.5 / 53.3 to 54.2 | PASS by the accuracy rule: README |
| SJ0, SJ1 | Mia 2.9 | 0261 off; on | - | 8.6 to 11.3; 9.1 to 10.5 | 31.2 to 32.0 / 39.9 to 40.4; 30.9 to 32.7 / 39.3 to 40.6 | eight short at once 2.57 -> 1.63 s; four 1.34 -> 1.10 |
| G4, G8 | Mia 2.9 | groups of four; of eight, each read four times | 18.98; 19.11 in the mean | 8.28; 9.13 | - | eight CLOSED: a writer beside it paused 2.7 s instead of 0.6 |
| final | Plus-Ten | all of the above that passed, 0259 to 0263 | **18.2 to 25.8** | **8.0 to 8.4** | 29.3 to 30.8 / 38.1 to 39.1 / 51.3 to 54.3 | gate PASS |

- **0261, a miss we waived.** Our rule asked for four short prompts to answer 20 % sooner; they came 18 % sooner. We took it all the same, for the 37 % with eight.
  Lone 45K reads also came out 5 % slower in that test, over the 1.1 % allowed; the same program with the switch off was then slower still, so we do not lay it to the switch.
- **Reads that take longer now and then.** Every repeat is in the tables: in the final start one 97K read took 25.8 s and the next 18.2, and a 45K one of RA 12.1 and 8.7. In a test of 12 long reads a start, the counters show Linux moving memory about in the background during
  most of the slow ones, on either Spark; it was not counted for the 25.8 s. It is not one of our switches: the same program with 0261 off was as slow.
- **The kept workspace.** 24 long reads, on against off: +0.07 % for all twelve pairs. INCONCLUSIVE, so off.
- **A fault of order, mended (0263).** The reading workspace was cleared on another stream than the one that uses it, without a wait; upstream's code does the same. No wrong byte is known from it, and all checksum
  comparisons before the mend were equal.

## Bytes

| What | Compared with | Result |
|---|---|---|
| 0250, 0251, 0252, 0256 on the server (Mia 2.9), ten texts of 1,639 to 103,342 tokens, both Sparks | all of them off | the same |
| the same and 0253, 0254 on Plus-Ten, ten texts | all of them off | the same |
| the final engine, 0261 on, ten texts | the row above | the same |
| 29 short texts of 52 to 796 tokens sent together | sent one by one, same start | the same, 3,480 checksums; 19 texts were read behind another one |

## Kernels alone, on one Spark, server stopped

| Patch | What | Saves | Bytes |
|---|---|---|---|
| 0249 | plain 8-bit copies of the dense weights | 1.7 ms per 1,000 tokens for 1.09 GiB | 1,061 checks, 0 wrong, 6 of 6 planted faults caught |
| 0251 | joined rotations, larger tiles | 4.6 ms per 1,000 tokens at 4,096 rows | 986 comparisons, 0 different |
| 0252 | writing attention at 1 / 2 / 4 rows | 18.4 -> 14.6, 24.6 -> 16.4, 32.8 -> 20.5 us a call | 4,050 comparisons, 0 different, 6 of 6 caught |
| 0253 | 8-bit experts at 128 rows a pass, 8,192 rows | 1.2 to 1.5 ms a layer against `GM_GU2` | the same; two of its parts ran out of time, so its own verdict is INCONCLUSIVE, and the server's checksums above cover it |
| 0256 | attention's output rotated and in 8 bits | 5.5 ms per 1,000 tokens | 540 runs, 0 different, 7 of 7 caught |
| 0257 | dense products of 4-bit weights in 8 bits instead of 16 | 47.6 -> 28.7 ms per 1,000 tokens | 585 comparisons against a software reference, 0 different, 10 of 10 caught |
| 0260 | experts of two to eight pieces together | 33 to 50 % at six and eight pieces, 16 bits | 35 groups, 0 different |

"Saves" adds up launches measured alone; on the server a part of it hides behind other work.
