#!/usr/bin/env python3
"""engram_from_mia.py MIA_FOLDER PLUSTEN_INDEX OUT_FOLDER

Plus-Ten's pack leaves the Engram layers' projections to DeepSeek's own files 47 and 48; the engine reads them from the pack.
This copies those six tensors, byte for byte, out of Mia-AiLab's pack of the same checkpoint into one small file and writes an index
that names them beside Plus-Ten's own tensors. It changes neither pack. Python's standard library only.

MIA_FOLDER needs three files: model.safetensors.index.json, model-00001-of-00041.safetensors, model-00014-of-00041.safetensors.
PLUSTEN_INDEX is Plus-Ten's model.safetensors.index.json. OUT_FOLDER must exist and hold neither output yet."""
import hashlib, json, os, struct, sys

if len(sys.argv) != 4:
    sys.exit(__doc__)
mia, index, out = sys.argv[1:]
NAME = "model-engram-from-mia.safetensors"
want = [f"layers.{l}.engram.{n}" for l in (1, 14) for n in ("k_weight", "q_weight", "wkv.weight")]


def head(path):
    with open(path, "rb") as f:
        n = struct.unpack("<Q", f.read(8))[0]
        return 8 + n, json.loads(f.read(n))


where = json.load(open(f"{mia}/model.safetensors.index.json"))["weight_map"]
pack = json.load(open(index))
if clash := [n for n in pack["weight_map"] if ".engram." in n]:
    sys.exit(f"this index names Engram tensors itself, nothing to add: {clash}")
parts, header, at = [], {}, 0
for n in want:
    path = f"{mia}/{where[n]}"
    base, h = head(path)
    a, b = h[n]["data_offsets"]
    with open(path, "rb") as f:
        f.seek(base + a)
        d = f.read(b - a)
    if len(d) != b - a:
        sys.exit(f"{path} is cut short")
    header[n] = {"dtype": h[n]["dtype"], "shape": h[n]["shape"], "data_offsets": [at, at + len(d)]}
    at += len(d)
    parts.append(d)
    print(n, h[n]["dtype"], h[n]["shape"], hashlib.sha256(d).hexdigest()[:16], "from", where[n])
j = json.dumps(header).encode()
j += b" " * (-len(j) % 8)
with open(f"{out}/{NAME}", "xb") as f:
    f.write(struct.pack("<Q", len(j)) + j)
    for d in parts:
        f.write(d)
pack["weight_map"].update({n: NAME for n in want})
if "total_size" in pack.get("metadata", {}):
    pack["metadata"]["total_size"] += at
with open(f"{out}/model.safetensors.index.json", "x") as f:
    json.dump(pack, f)
print("wrote", NAME, os.path.getsize(f"{out}/{NAME}"), "bytes and an index of", len(pack["weight_map"]), "names")
