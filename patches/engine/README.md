# Engine patches 0201 to 0217

They apply in name order after the recipe's v1.6.1 patches 0001 to 0135 and hackenschere's 0137 and 0138 (`patches/recipe/`), on TensorFold `83b5b7f1`. Every switch is off
unless named; with all of them off the engine does what it does without these patches. None changes a number the model computes.

"Proof" is the test that shows the bytes; "gain" is MEASURED on two Sparks. Details: [RESULTS.md](../../RESULTS.md).

| Patch | What it does | Switch | Proof | Gain | Served |
|---|---|---|---|---|---|
| 0201 | the profile keeps a prompt's pieces apart by size and position | `TF_DSV41_PROFILE=<file>` (upstream's) | host tests | a tool | no |
| 0202 | writes down four times for every RoCE exchange; read by `tools/roce_trace.py` | `TF_TP_ROCE_TRACE=/dev/shm/<file>` | host tests; not run on the Sparks | a tool | no |
| 0203 | `LIN2_CLUSTER=1` leaves a launch with a fused rotation to the ordinary kernel | none, a guard | host test. Same fix as upstream #319 | a fault that could not occur with the recipe's settings | yes |
| 0204 | timing marks inside the round graphs (from TensorFold `c59e5462e4`, BadAd84) | `TF_DSV41_GRAPH_MARKS=1..16` | digest equal | a tool; costs about 0.4 to 0.7 ms a round while on | no |
| 0205 | the profile names rows and weight site | `TF_DSV41_PROFILE` | host tests | a tool | no |
| 0206 | hashes the logits and picked tokens of 47 fixed windows after a start's measurement | `TF_DSV41_CALIB_DIGEST=<repeats>` | equal over 141 windows in every exact arm; another hash with rounding switches on | a check | as you like: it only runs at a start |
| 0207 | `dsv41-test switch-bits`: byte test of `LIN2_CLUSTER` and of the fused mHC projection | a test program | catches 10 kernels built wrong | a check | - |
| 0208 | the two Engram matrices also in 8 bits, every value exact, for 2 to 16 rows; compared with cuBLASLt at every start | `TF_DSV41_ENGRAM_X8=1` | `engram-bits`: whole real matrices, 5 of 5 caught | 0.8 ms a round | yes |
| 0209 | the Engram worker gets a core of its own | `TF_DSV41_ENGRAM_CPU=auto TF_DSV41_ENGRAM_SPIN_US=5000` | no number is touched | none shown; not slower | yes |
| 0210 | when a rank fails, one line a thread: what it was waiting for (for upstream #295) | `TF_TP_FATE_THREADS=1` | host tests; no failure has happened yet | a report | yes |
| 0211 | gate/up half of the expert kernel: read ahead, wide form, idle blocks fetch the down half | `TF_DSV41_X3LD_EPI_PD_GU=2 TF_DSV41_X3LD_EPI_GU_WIDE=1 TF_DSV41_X3LD_EPI_GU_FILL=4` | `x3ld-epi`: seven forms, 5 of 5 caught | 17.6 us a layer, about 0.7 ms a round (ESTIMATE from the kernel test) | yes |
| 0212 | prepared weights read past the page cache by several threads | `TF_DSV41_PREPARED_READERS=4` | 72 of 72 reads equal; every stored checksum compared once | the read of 99 GiB in 8 and 21 s instead of 76 and 88 | yes |
| 0213 | a start's check of the codebook marks by several threads | `TF_DSV41_ADMIT_READERS=16` | host tests | about 9 s of a start (ESTIMATE) | yes |
| 0214 | Engram rows from a third machine's memory | `TF_DSV41_ENGRAM_REMOTE`, the recipe's `ENGRAM_REMOTE=1` | 294,912 rows read both ways on each Spark, all equal; service killed in the middle | new 2,000-token prompts begin 2.7 % sooner, else the same speed; spares reads of the drives | yes, where a third machine has the memory |
| 0215 | one or two replies always draft five words | `TF_DSV41_DSPARK_WIDE_UPTO=1 or 2` | only guesses change | -0.1 % | **no** |
| 0216 | the next piece's Engram rows are asked for behind the running piece's launches | `TF_DSV41_PREFETCH_LATE=1` | a hint only: the reader checks every row | new text beside a writer 12 % faster | yes |
| 0217 | the expert kernels that read a prompt ask for their weights ahead | `TF_DSV41_GM_AHEAD=1` | 84 comparisons equal; with the whole set 3,120 of 3,120 layer checksums on two long texts | about 4 % on a 97K prompt, 8 % on a short second turn | yes |

Host tests: with the whole series the steps `test-dsv41-env-host`, `-device-host`, `-prepared-host`, `-shared`, `-contract` and `-experts` pass; `test-dsv41-cuda-host`, `-forward`, `-draft` and
the bounds test fail only where the untouched base (v1.6.1 with #316 and #317) fails, compared name by name (14 failures there and here).

The series was tested as a whole. The states between two patches were not built one by one.
