# The weights this build serves

None are stored here. `scripts/download.sh` takes the finished folder from
[our Hugging Face repository](https://huggingface.co/ProprietaryLegal/DGX-2X-AmPLIfy-DeepSeek-V4.1-Flash-1214-EXL3-2xDGX-Spark-TP2) (revision `e751ff56179ad611d26e9e248b50361c697474ca`) and compares every file
with [`sums/pack.sha256`](sums/pack.sha256). It was put together from three downloads, 204 GB together with the Engram tables' own 203 GB beside them:

| What | Where | Revision |
|---|---|---|
| The model, EXL3 2.8 bits a weight (routed experts 2.778 on average, each expert its own width; attention and shared experts 4 bits, 5 in three places) | [Plus-Ten/DeepSeek-V4.1-Flash-1214-EXL3-2.8bpw](https://huggingface.co/Plus-Ten/DeepSeek-V4.1-Flash-1214-EXL3-2.8bpw), MIT | `3953ff76ef9b44de9ec3006c05ede2810848dfc4` |
| Six small tensors of the Engram layers (629 MB), which that pack leaves out and the engine reads from the pack | files 1 and 14 of [Mia-AiLab/DeepSeek-V4.1-Flash-1214-EXL3-v3-2.9bpw](https://huggingface.co/Mia-AiLab/DeepSeek-V4.1-Flash-1214-EXL3-v3-2.9bpw), MIT | `d6b31baf100cc5952ca854a1111f7bbf0bf7545f` |
| The Engram tables | files 47 and 48 of [deepseek-ai/DeepSeek-V4.1-Flash-1214](https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash-1214), MIT; the recipe fetches and packs them | `1589ebaad349c28fa53ee02584ff0b48c1728522` |

Nothing is converted: the six tensors are copied byte for byte.

The same folder by hand, from the publishers:

```bash
D=~/models/hf/DeepSeek-V4.1-Flash-1214-EXL3-plusten-2.8bpw; M=~/mia-two-files; X=~/engram-extra; mkdir -p $X
hf download Plus-Ten/DeepSeek-V4.1-Flash-1214-EXL3-2.8bpw --revision 3953ff76ef9b44de9ec3006c05ede2810848dfc4 --local-dir $D \
  --include 'model*' --include config.json --include 'tokenizer*' --include chat_template.jinja --include LICENSE --include README.md --include SHA256SUMS
hf download Mia-AiLab/DeepSeek-V4.1-Flash-1214-EXL3-v3-2.9bpw --revision d6b31baf100cc5952ca854a1111f7bbf0bf7545f --local-dir $M \
  --include model.safetensors.index.json --include model-00001-of-00041.safetensors --include model-00014-of-00041.safetensors
(cd $D && grep -E '  (model|config.json|tokenizer|chat_template)' SHA256SUMS | sha256sum -c --quiet)   # before the index is replaced
python3 weights/engram_from_mia.py $M $D/model.safetensors.index.json $X && mv $X/* $D/
```

- The two files it writes have these SHA-256, the ones that served: `model-engram-from-mia.safetensors`
  `4eca8b88b6f11f27f9719fbf24f0f74e047c6532e0c0162fb13c30b04f9b6187`, `model.safetensors.index.json` `7e3986c4b0f072ae4d12d7d225f1db30f0a430c20177852679faa3d0a53df75e`.
  CHECKED: this script, run on the two packs, gives exactly these.
- Do not download the pack's `inference/` folder into `$D`: the recipe's picture reader would take that code instead of its own. Its `ablit/` folder (an uncensored variant) is not used.
- The second Spark needs the same folder, as a copy or over NFS; the engine reads it at the start only. `scripts/build.sh` makes the copy and stops at a shared folder.
- Engine patches 0257 and 0258 are for this pack. Without 0258 the greeting guard refuses it; without 0257 its 4-bit products are read in 16-bit arithmetic, which is slower.
