#!/usr/bin/env python3
"""mk_tables.py MANIFEST-RANK0 MANIFEST-RANK1 > tables.txt          the four tables, sums from both Sparks' engram-manifest.json
   mk_tables.py --small SHARDS ROWS MANIFEST-RANK0 MANIFEST-RANK1   the same tables cut to ROWS real rows each, for quick tests; their sums are made here,
                                                                    by hashlib from the shards, not by the service"""
import hashlib, json, struct, sys

MAGIC = 0x31344E4531565344


def main(args):
    shards = rows = None
    if args and args[0] == "--small":
        shards, rows, args = args[1], int(args[2]), args[3:]
    if len(args) != 2:
        raise SystemExit(__doc__)
    print("# rank layer lo hi total size sha256 shard weight-offset scale-offset (mk_tables.py)")
    for rank, path in enumerate(args):
        m = json.load(open(path))
        assert (m["format"], m["version"], m["row_bytes"], m["values"]) == ("dsv41-engram-manifest", 1, 264, 256), path
        src = {s["tensor"]: s for s in m["sources"]}
        for t in m["tables"]:
            L, lo, hi, total = t["layer"], t["lo"], t["hi"], t["total"]
            w, s = src[f"layers.{L}.engram.embed.weight"], src[f"layers.{L}.engram.embed.scale"]
            assert f"-r{rank}of2." in t["file"] and w["file"] == s["file"] and w["shape"] == [total, 256] and s["shape"] == [total, 8]
            assert (w["dtype"], s["dtype"]) == ("F8_E4M3", "F8_E8M0") and w["length"] == 256 * total and s["length"] == 8 * total
            size, sha = t["size"], t["sha256"]
            if rows:
                lo = lo + 1234567        # not a round place, so that no read starts on a sector
                hi = lo + rows
                size = 4096 + 264 * rows
                with open(f"{shards}/{w['file']}", "rb") as f:
                    f.seek(w["offset"] + 256 * lo); wb = f.read(256 * rows)
                    f.seek(s["offset"] + 8 * lo); sb = f.read(8 * rows)
                assert len(wb) == 256 * rows and len(sb) == 8 * rows
                h = hashlib.sha256(struct.pack("<6Q", MAGIC, L, lo, hi, total, 264).ljust(4096, b"\0"))
                h.update(b"".join(wb[256 * i:256 * i + 256] + sb[8 * i:8 * i + 8] for i in range(rows)))
                sha = h.hexdigest()
            assert size == 4096 + 264 * (hi - lo)
            print(rank, L, lo, hi, total, size, sha, w["file"], w["offset"], s["offset"])


main(sys.argv[1:])
