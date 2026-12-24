# Engine patches 0201 to 0263

They apply in name order after the recipe's v1.6.1 patches 0001 to 0135 and hackenschere's 0137 and 0138 (`patches/recipe/`), on TensorFold `83b5b7f1`. Every switch is off
unless named; with all of them off the engine does what it does without these patches. None of 0201 to 0217 changes a number the model computes;
of the later ones 0230, 0234 and 0249 do, and 0257 with weights of 4 bits.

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
| 0214 | Engram rows from a third machine's memory | `TF_DSV41_ENGRAM_REMOTE`, the recipe's `ENGRAM_REMOTE=1` | 294,912 rows read both ways on each Spark, all equal; service killed in the middle | new 2,000-token prompts begin 2.7 % sooner, else the same speed; spares reads of the drives | optional, off in `config/local.sh.example` |
| 0215 | one or two replies always draft five words | `TF_DSV41_DSPARK_WIDE_UPTO=1 or 2` | only guesses change | -0.1 % | **no** |
| 0216 | the next piece's Engram rows are asked for behind the running piece's launches | `TF_DSV41_PREFETCH_LATE=1` | a hint only: the reader checks every row | new text beside a writer 12 % faster | yes |
| 0217 | the expert kernels that read a prompt ask for their weights ahead | `TF_DSV41_GM_AHEAD=1` | 84 comparisons equal; with the whole set 3,120 of 3,120 layer checksums on two long texts | about 4 % on a 97K prompt, 8 % on a short second turn | yes |

Host tests of 0201 to 0217: with that series the steps `test-dsv41-env-host`, `-device-host`, `-prepared-host`, `-shared`, `-contract` and `-experts` pass; `test-dsv41-cuda-host`, `-forward`, `-draft` and
the bounds test fail only where the untouched base (v1.6.1 with #316 and #317) fails, compared name by name (14 failures there and here).

The series was tested as a whole. The states between two patches were not built one by one.

## 0218 to 0248 (December 24)

"Exact" = the same bytes as without it, shown on a Spark as [RESULTS-2026-12-24.md](../../RESULTS-2026-12-24.md) says. Comments in the code use our own numbers (last column); some equal a public
number of another patch. The figures of single kernels are in that file.

| Patch | What it does | Switch | Changes numbers? | Served | In the code |
|---|---|---|---|---|---|
| 0218 | up to four pieces of a prompt read alone share one pass over the experts (after BeastLlama) | `TF_DSV41_PF_GROUP=4` | exact | yes | 0205 |
| 0219 | a group's exchanges between the Sparks travel while another piece computes | `TF_DSV41_PF_GROUP_SIDE=1` | exact | yes | 0409 |
| 0220 | each Spark mixes its own half of the rows, in one pass (jayleaton 0071, 0072); attention projects its own rows | `TF_DSV41_MHC_PF_SPLIT=1 TF_DSV41_MHC_PF_FUSED=1 TF_DSV41_PF_ATTN_OWN=1` | exact | yes | 0410, 0411 |
| 0221 | a prompt's attention and its two norms on CUDA kernels (after jayleaton 0082, 0131) | `TF_DSV41_ATTN_PF_CUDA=1 TF_DSV41_ATTN_RMS2_CUDA=1` | exact | yes | 0250, 0251 |
| 0222 | kept conversations go to the drive on a thread of their own (one way to upstream #295) | `TF_DSV41_SESSION_DISK_THREAD=1` | no | **no** | 0220 |
| 0223 | only new or changed messages are tokenized | `TF_DSV41_TOKEN_CACHE=1` | no, the same ids | yes | 0520 |
| 0224 | the 8-bit expert kernels ask for their weights ahead | `TF_DSV41_GM_FP8_AHEAD=1` | no more than 8-bit reading does | yes | 0210 |
| 0225 | the two Sparks share a long prompt's context search (after TensorFold `fec7a61cd7`) | `TF_DSV41_INDEX_TP_SHARD=1` | exact | yes | 0202 |
| 0226 | switches both Sparks must have alike are compared at the start | none | no | yes | 0701, 0702 |
| 0227 | a prompt's router with more rows and experts side by side | `TF_DSV41_ROUTER_WIDE=1` | exact | yes | 0221 |
| 0228 | 8-bit experts at 128 rows a pass | `TF_DSV41_GM_FP8_WIDE=4096` | no more than 8-bit reading does | yes, with 0253 | 0211 |
| 0229 | times every launch inside the writing graphs | `TF_DSV41_GRAPH_PROFILE=<file>` | no; slows the rounds | a tool | 0310 |
| 0230 | 22 begin-of-text experts closed to every other token (port of TensorFold `bff83f21cb`) | `TF_DSV41_NON_BOS_GUARD=1` | **yes, replies change** | yes | 0621 |
| 0231 | a prompt that leaves early gives its workspace back at once | none | no | yes | 0205, 0703 |
| 0232 | a long prompt's piece stops between layers for replies being written; bounded debt (TensorFold `79e082b8ae`) | `TF_DSV41_LAYER_TURNS=250 TF_DSV41_DEBT_BOUND=1` | no | yes | 0501, 0506 |
| 0233 | short prompts read first; smaller groups in company | `TF_DSV41_ENDING_FIRST=1`; `TF_DSV41_PF_GROUP_COMPANY` | no | the first | 0206, 0207 |
| 0234 | the router's bias in 32 bits, from a file you must have | `TF_DSV41_BIAS32=<file>` | **yes** | **no** | 0622 |
| 0235, 0242 | the search's head weights on our kernel, 2 to 12 rows | `TF_DSV41_IX_WP_KERNEL=1` | exact, compared at every start | yes | 0507 |
| 0236 | new search keys on the side stream | `TF_DSV41_SEARCH_FIRST=1` | exact | yes | 0508 |
| 0237 | layer checksums with rows split between the Sparks | `TF_DSV41_LAYER_HASH_UPPER=1` | no | a check | 0704 |
| 0238 | the router of a writing round of 9 to 16 rows | `TF_DSV41_ROUTER_ROUND=1` | exact | yes | 0222 |
| 0239 | mends 0233: a long prompt is put off at most four times in a row | with 0233 | no | yes | 0206 |
| 0240 | drafts priced by a named table, so that two starts can be compared | `TF_DSV41_CALIB_FILE=<file>` | no | a check | 0322 |
| 0241 | the second Spark opens its plan link again until the packets reach a CPU that is awake | `TF_TP_PLAN_DRAW=1` | no | yes | 0321 |
| 0243 | a writing round's attention, all heads in one block | `TF_DSV41_ATTN_WRITE=1` | exact | yes | 0253 |
| 0244 | mends 0230 for prompts with pictures | with 0230 | with 0230 | yes | 0621 |
| 0245 | the draft head in two steps | `TF_DSV41_DS_HEAD2=1` | only guesses, all checked by the model | yes | 0311 |
| 0246 | `cache_salt`, and the log-probability of every token of a prompt | `TF_DSV41_CACHE_SALT=1 TF_DSV41_PROMPT_LOGPROBS=1` | no | **only for a benchmark**; `cache_salt` needs 0248, without it the server refuses it | 0601 to 0604 |
| 0247 | tests | none | no | - | 0311 |
| 0248 | mends 0246: a request with `cache_salt` is served, not refused with 400 | with 0246 | no | **only for a benchmark** | - |

## 0249 to 0263 (December 24, evening)

Bytes and figures: [RESULTS-2026-12-24-evening.md](../../RESULTS-2026-12-24-evening.md).

| Patch | What it does | Switch | Changes numbers? | Served | In the code |
|---|---|---|---|---|---|
| 0249 | a prompt's dense products on plain 8-bit copies of the weights | `TF_DSV41_PF_DENSE_PLAIN=1 or 2` | **yes** | **no**, saves too little | 0208 |
| 0250, 0255 | each Spark routes its own half of a prompt's rows (Flare's idea, own code); 0255 mends it for a server with pictures | `TF_DSV41_ROUTER_OWN=1` | exact | yes; never 0250 without 0255 | 0522 |
| 0251 | dense projections with joined rotations and larger tiles (jayleaton 0073, 0074, 0133) | `TF_DSV41_PF_DENSE_JOIN=1` | exact | yes | 0223 |
| 0252 | a writing round's attention at 1 to 4 rows (operands after jayleaton 0082) | `TF_DSV41_ATTN_WRITE_FEW=1` | exact | yes, no gain shown on a server | 0254 |
| 0253 | 0228's down kernel runs two blocks an SM | with 0228 | no more than 8-bit reading does | yes | 0211 |
| 0254 | the Engram layers' exchanges travel while another piece computes | `TF_DSV41_PF_GROUP_SIDE_ENGRAM=1` | exact | yes; 206 MB more a Spark | 0412 |
| 0256 | a prompt's attention leaves its output rotated and in 8 bits (jayleaton 0130) | `TF_DSV41_ATTN_PF_X8=1` | exact | yes | 0255 |
| 0257 | dense products of 4-bit weights read in 8 bits, as those of 5 and 6 | none of its own; `TF_DSV41_PF_DENSE_FP8` | **with 4-bit weights only** | yes | 0224 |
| 0258 | the greeting guard also takes DeepSeek's published router rows (Plus-Ten's pack) | with 0230 | with 0230 | yes | 0621 |
| 0259 | the kernel lists know every router kernel | none | no | - | - |
| 0260 | groups of up to eight pieces; a kept workspace is numbered anew for every prompt; a finer profile | `TF_DSV41_PF_GROUP=4` as before; `TF_DSV41_PF_WS_KEEP=1` | exact | four pieces; the kept workspace **no** | 0205 |
| 0261 | short prompts of several requests read in one program | `TF_DSV41_SHORT_JOIN=1` | exact | yes | 0509 |
| 0262 | `TF_DSV41_PF_WS_KEEP` is compared between the ranks | none | no | - | - |
| 0263 | the reading workspace is cleared on the engine's own stream and waited for | none, always on | no | yes | - |

Host tests of our own tree at 0263: `test-dsv41-group` 52 of 52, `-short-join` 133 of 133, `-turns` 12 of 12, `-env-host` 34 of 34, `-cuda-host` 197 of 197, `test-kernel-contract` 503 of 503, `test-dsv41-device-host` 423 of 424 and
one skipped. `-forward` and `-draft` fail in five tests each and the link tests in one, the same ones as without our patches of this round. The published tree differs from it as the main page says; its own suites were not run again.

## Tests of the morning's tree

Host tests of the public tree with 0201 to 0247 (0248 changes one line of the lane host and adds a test): `test-dsv41-group` 43 of 43, `test-dsv41-turns` 10 of 10, `test-dsv41-env-host` 34 of 34. Of our own tree at that state, further:
`test-environment-host` 67 of 67, `test-dsv41-device-host` 413 of 414 and one skipped, `test-kernel-contract` 503 of 503. `test-dsv41-cuda-host` fails in two tests, `catalog_test` and `launch_bounds_test` (159 of 161),
as it does without our patches. With 0248: `test-server-cpu` 2,797 passed, 26 skipped; without its one line its own test fails.
