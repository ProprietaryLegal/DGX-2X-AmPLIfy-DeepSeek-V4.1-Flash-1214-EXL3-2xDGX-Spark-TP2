# A third machine's memory for the Engram tables

DeepSeek-V4.1-Flash looks up rows in two very large tables (Engram, 203 GB for both Sparks together). Normally each Spark reads its half from its own drive.
This service keeps all of it in a third machine's memory, and each Spark's network card fetches rows from there by itself (RDMA READ): once a Spark is
connected, no program on the third machine runs for a row. If that machine is away, late or lost, the Spark says so once and reads the same bytes from
its own drive until its next start.

**It is a switch, not a gain.** In our tests ([RESULTS.md](../RESULTS.md)) new prompts of 2,000 tokens began 2.7 % sooner; long prompts and
replies were as fast from the third machine as from the Sparks' drives. It saves reads of those drives. It saves no writes: the tables are never written in service.

| What you need | |
|---|---|
| Memory | 189 GiB pinned, by default only if 100 GiB stay free for the rest |
| Network | an RDMA port (RoCE v2) that each Spark reaches; ours has one port for each Spark |
| Files | DeepSeek's shards `model-00047-of-00048` and `model-00048-of-00048` of `deepseek-ai/DeepSeek-V4.1-Flash-1214` |
| Engine | `patches/engine/0214` and `ENGRAM_REMOTE=1` with this machine's two addresses in the recipe's `local.sh` |

```bash
./build.sh                                  # engram-memory (the service), engram-probe (a client that checks and times it)
cp service.env.example service.env          # addresses, folder of the shards, memory limits
./engram-memory.sh install                  # one systemd unit, not enabled at boot
./engram-memory.sh start                    # loads, checks every table's SHA-256, then says ready
./engram-memory.sh status | stop | remove
```

`tables.txt` names the four tables as the recipe's packer writes them for two Sparks; `src/mk_tables.py` makes it anew from both Sparks'
`engram-manifest.json`. A table that differs in one bit ends the program; it never serves the rest.

MEASURED on an x86 server (its own cards reading back, no cable and no engine in it): whole load 117 s, every SHA-256 equal to the Sparks' files; 98,304 random
rows equal to the weight files; 60 rows at once, about one writing round, 8.5 to 9.0 us at the median; 24,576 rows at once 1.4 to 1.6 ms. MEASURED from
the Sparks: the rows of a five-token round in 34 and 35 us, against 351 and 741 us from the two Sparks' own drives.

[PROTOCOL.md](PROTOCOL.md) is the agreement between the service and the engine. `src/test_service.py` tests every line of it on small real tables. The C++ and
Python here are what ran, with names and addresses changed; the three shell and unit files were rewritten for this repository and have not served yet.

There is no access control: whoever reaches the port can read the public tables. Bind it to the private links only, as the settings file does.
