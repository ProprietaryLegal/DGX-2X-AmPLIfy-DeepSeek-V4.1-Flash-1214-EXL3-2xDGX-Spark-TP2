# Engram rows from another machine's memory: the protocol (version 1)

The agreement between `engram-memory` (this folder) and the engine's reader (`patches/engine/0214`). A change to it gets a new version number. "The memory machine" is the third computer.

## In one paragraph
The memory machine holds each packed table exactly as the Spark's own file holds it, byte for byte, and lets the Spark's network card read any part of that memory by itself (RDMA READ, "one-sided"). There is no request to answer: once a Spark is connected, no program on it runs for a row. The service loads, checks, registers, answers one handshake per Spark, and then only keeps the line open.

## Why one-sided (arithmetic, ESTIMATE; first two rows from our own measurements of an earlier build on a 40 Gb/s link)
| | request and answer | one-sided reads |
|---|---|---|
| a round (about 60 records of 264 bytes a table a Spark) | 6-10 us: request, the server's thread wakes or spins, gathers, writes | 4-8 us: 60 reads at once over 16 queues, one round trip of 3-5 us |
| a 2,048-row piece (24,576 records, 6.5 MB a table a Spark, fewer after removing repeats) | about 0.8 ms: 98 KB of ids, 24,576 gathers on several cores, 6.5 MB at 11 GB/s | 1.0-2.0 ms: 24,576 reads, limited by how fast the Spark posts them |
| cost on the memory machine | a core that spins day and night, or 10-50 us more for waking one | none |
| service frozen (SIGSTOP, swapping, a busy machine) | every row waits | nothing happens: the card answers |

A piece takes the model about 800 ms, so the 1 ms by which the big read loses is 0.1 % of a piece, and it is read ahead. The round is the case that counts, and there one-sided is at least equal. Decision: one-sided.

## What the service holds
Four tables, each one contiguous block: the 4,096-byte header page, then `hi - lo` records of 264 bytes (256 weight bytes, then the 8 scale bytes of the same row). That is the packed file, so **record `row` lies at `addr + 4096 + (row - lo) * 264`**, and the SHA-256 of the block must equal the file's:

| table | lo | hi | total | size | sha256 |
|---|---|---|---|---|---|
| layer 1, rank 0 | 0 | 192001740 | 384006168 | 50688463456 | ce8458543add3633ad15fead9cdafe9ea6dc21a5712ef68e93f6b93d4e37d849 |
| layer 14, rank 0 | 0 | 192007016 | 384016682 | 50689856320 | c758c4699126ad7d97d30dddd295635ea7b689f58188c27ee493b2c3ee0d65a7 |
| layer 1, rank 1 | 192001740 | 384006168 | 384006168 | 50689173088 | f8442bda379eea209ae1583f6786105f7fb0b1a3f785cbd641a6af92d677a130 |
| layer 14, rank 1 | 192007016 | 384016682 | 384016682 | 50690555920 | a65777b70f0156a4a246b6497a5e11c2c865de0c87f3309571854f6a0b0bde1a |

(From both Sparks' `engram-manifest.json`, which the recipe's packer writes.) Together 202.8 GB = 188.8 GiB.
- Build the blocks in memory from the two raw shards on the memory machine (`weight` row = `offset + 256 * row`, `scale` row = `offset + 8 * row`, offsets in the manifest: layer 1 weight 664, scale 98305579672 in shard 47; layer 14 weight 672, scale 98308271264 in shard 48). Header page: six little-endian u64 `0x31344E4531565344, layer, lo, hi, total, 264`, then zeros. No packed copy needs to be written to its drive.
- A table is offered only after its hash has been compared with the table above. A wrong one: the service says so and exits; it never serves the other three.
- Memory: anonymous, `madvise(MADV_HUGEPAGE)` before the first touch, block start AND length rounded up to 2 MiB (the card takes one page size for a whole registration), so the card needs 24,000 page entries a table instead of 12 million. After the check nothing writes to it (`mprotect(PROT_READ)`). Print AnonHugePages before registering.
- Registered once per card with `IBV_ACCESS_REMOTE_READ` only (no remote write, no atomics). Registering pins it, so it runs as a SYSTEM unit with `LimitMEMLOCK=infinity`, not enabled at boot (a user unit got 63 GiB of locked memory on our host whatever it asked: MEASURED).
- Each Spark is served on its own link: listen on this machine's address on each Spark's link, TCP port **18611**, never on 0.0.0.0. Rank 0's tables are registered only on the card of rank 0's link and rank 1's only on the other; find the card by its RoCE v2 GID equal to the address, not by name.

## The handshake
One TCP connection per Spark. The client sends one HELLO, the service answers one WELCOME, 512 bytes each, all numbers little-endian, unused bytes zero. Nothing else is ever sent on it; it stays open as long as the Spark uses the tables. A client that has not sent its 512 bytes within 2 s is closed, and one slow client never holds up the other.

HELLO
| at | what |
|---|---|
| 0 | 8 bytes `DSV41ERQ` |
| 8 | u32 version = 1 |
| 12, 16 | u32 rank, u32 world |
| 20 | u32 tables wanted, 0-4. **0 with 0 queues = "are you there": status and text only, then the service closes** |
| 24, 28 | u32 queue pairs (1-16), u32 reads in flight a queue (1-16) |
| 32 | 16 bytes GID of the client's port |
| 48 | u32 path MTU as `enum ibv_mtu` (5 = 4096) |
| 64 + 80 i | table i: u32 layer, u32 row bytes (264), u64 lo, u64 hi, u64 total, u64 size, 32 bytes sha256, u64 0 |
| 384 + 8 i | queue i: u32 QP number, u32 first packet number (24 bits) |

WELCOME
| at | what |
|---|---|
| 0 | 8 bytes `DSV41ERA` |
| 8 | u32 version = 1 |
| 12 | u32 status: 0 ready, 1 still loading, 2 a table asked for is not one I hold (identity), 3 bad request, 4 cannot serve (reason in the text) |
| 16 | u64 time the service started (ns since 1970) |
| 24, 28 | u32 queue pairs, u32 reads in flight a queue: the client's, or fewer reads if the card allows fewer |
| 32 | 16 bytes GID of the service's port |
| 48 | u32 path MTU: the smaller of the two |
| 64 + 32 i | table i, in the client's order: u64 address, u64 length (= size), u32 rkey, u32 0, u64 0 |
| 192 | 192 bytes of text, zero-ended: what is held, or why it is refused |
| 384 + 8 i | queue i: u32 QP number, u32 first packet number |

Order: the client has its queues in INIT and sends HELLO. The service compares **every field of every table** (layer, row bytes, lo, hi, total, size, sha256) with what it holds; any difference is status 2 and the connection closes. If all agree it creates as many queues, brings them to RTR against the client's (`max_dest_rd_atomic` = reads in flight, `min_rnr_timer` 12) and only then answers. The client goes to RTR and RTS and reads (its queues: `timeout` 10 = 4.2 ms, at worst four times that, `retry_cnt` 7, `max_rd_atomic` = reads in flight; one lost packet is sent again well inside the 50 ms below). The service never posts anything.

The client then proves the tables itself before the first use: the first and the last record of each table, the manifest's sample rows in its range and 4,096 random ones, read both ways (the memory machine and its own drive), must be equal byte for byte. A difference counts as identity: refused, loudly.

## How each side sees the other gone
**The Spark** (states OFF, REMOTE, LOST; LOST is entered once and only a new start leaves it):
1. the socket: end of file or an error, looked at without waiting whenever a read is started. A killed or stopped service closes it, at the latest when the system has taken its memory down;
2. a read that comes back with an error;
3. a batch not complete **50 ms** after it was posted, judged only after looking: first the completions are collected, then the clock is read, so a thread that was off its core loses nothing (`TF_DSV41_ENGRAM_REMOTE_LIMIT_MS`; a round's batch takes under 0.02 ms, a piece's under 5). Covers the pulled cable, a dead machine, a dead switch.

On any of the three, inside the same call that noticed it: state LOST; the rows of every incomplete batch are asked from the Spark's own drive at once, into the drive's own buffers; then the queues are destroyed; one error line with the reason, a counter, the drive's keep-awake runs again. The call returns the rows; no round fails. It never connects again until the next start.
**Why no late byte can do harm:** the memory the remote rows land in belongs to the remote reader alone. No local read ever uses it, after LOST none of it is used again or freed until the engine closes, and the completion queue is never looked at again. Batches that were complete before LOST stay valid. While REMOTE a landing buffer is free again only when its batch has completed on every queue it used.
**Landing memory:** registered buffers in sizes of a power of two, kept and used again; when none is free one more is registered (two tables, a piece and the piece read ahead: about 26 MB). If the card refuses to register, that is LOST with that reason.

**The memory machine**: end of file on the socket, or TCP keep-alive (`TCP_KEEPIDLE` 10 s, `TCP_KEEPINTVL` 2 s, `TCP_KEEPCNT` 3) for a Spark that vanished. It destroys that connection's queues and keeps the tables. A second HELLO of the same rank while the first is open is normal (a restart): serve it, both live until their sockets end.

**A frozen service** (SIGSTOP) is no failure: established Sparks go on reading. A new start against it gets no WELCOME within 2 s (the TCP connect included) and counts as absent.

**The service absent, loading, or refusing at a Spark's start**: `TF_DSV41_ENGRAM_REMOTE` alone: start on the local drive, state LOST, one error line, counted. With `TF_DSV41_ENGRAM_REMOTE_REQUIRE=1`: the start fails with the reason (tests).

## Switches on the engine's side
| | |
|---|---|
| `TF_DSV41_ENGRAM_REMOTE` | unset or empty: off, today's path, same code. Else either one `address:port`, this Spark's own (as the recipe writes it), or one a rank in rank order: `192.0.2.1:18611,198.51.100.1:18611`. Any other count, or an address that does not parse, refuses the start: that is a wrong setting, not an absent service. The recipe writes the list form, the same text on both Sparks, and compares the two texts at a start; the engine takes either form and itself compares nothing between the ranks |
| `TF_DSV41_ENGRAM_REMOTE_REQUIRE` | `1`: refuse to start without it. Default 0 |
| `TF_DSV41_ENGRAM_REMOTE_LIMIT_MS` | 1-1000, default 50 |

In /metrics: `tensorfold:engram_remote_state` (0 off, 1 remote, 2 lost), `tensorfold:engram_remote_lost_total`, `tensorfold:engram_rows_read_total{source="remote"|"drive"}`. Rank 0's; rank 1 says the same in its log.

The two Sparks need not be in the same state: every source gives the same bytes, so one may be LOST and the other REMOTE.
