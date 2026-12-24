# Credits

This build is a small layer on other people's work.

- **[MiaAI-Lab](https://github.com/MiaAI-Lab)**: the two-Spark recipe, its patch series and the `EXL3-v3-2.9bpw` weights, which the recipe and our builds before this one serve;
  six small tensors of that pack are used here beside Plus-Ten's. The recipe's own
  [CREDITS.md](https://github.com/MiaAI-Lab/DeepSeek-V4.1-Flash-1214-2x-DGX-Sparks/blob/main/CREDITS.md) names everyone whose work is in it.
- **[Plus-Ten](https://huggingface.co/Plus-Ten)**: the weights this build serves, `DeepSeek-V4.1-Flash-1214-EXL3-2.8bpw` (MIT), every expert with a width of its own.
- **[Flare](https://github.com/local-inference-lab/hyperflare-blackwell-recipes)** (local-inference-lab): the idea of routing each Spark's own rows (0250). No code taken.
- **Ash Hart ([ashhart](https://github.com/ashhart))** and the contributors of [TensorFold](https://github.com/ashhart/TensorFold): the engine.
  Also the greeting guard of 0230 (`bff83f21cb`) and the shared context search of 0225 (`fec7a61cd7`).
- **ajbmachon**: the bounded debt of a reply that starts (0232), TensorFold `79e082b8ae`.
- **[sglang](https://github.com/sgl-project/sglang)**: the list of the 22 begin-of-text experts (#58929).
- **[Archmonger](https://github.com/Archmonger)**: the idea of scoring a prompt's end through writing windows (0246).
- **[hackenschere](https://github.com/hackenschere)**: pull requests #316 (a changed prompt resumes), #317 (one key selection for every length) and #318 (the context
  search kernel), carried here as the author wrote them. They bring the largest gains in our tables.
- **[npushkarev](https://github.com/npushkarev)**: the single-stream writing switches, the 8-bit expert kernels that now read our prompts, and the 8-bit Engram switch
  that our exact form follows in idea.
- **[jayleaton](https://github.com/jayleaton)**: the wide form of the gate/up kernel in 0211 follows patch 0103 in
  [deepseek-v41-tensorfold-spark](https://github.com/jayleaton/deepseek-v41-tensorfold-spark);
  the one-pass mixing kernel and the split of the mixing between two ranks in 0220 are its patches 0071 and 0072, changed by us; the attention kernels of 0221, 0243 and 0252 follow 0082, the norms 0131;
  the joined dense projections of 0251 are its kernels (0073, 0074, 0133 and later), and the attention output of 0256 follows 0130.
- **[BeastLlama / random-llama](https://github.com/random-llama)**: reading a prompt's pieces in groups that share the experts, and the order of a group's work (0218, 0219).
- **BadAd84**: the timing marks of 0204, from TensorFold `c59e5462e4`.
- **micachi**: more than one reader for the prepared weights, TensorFold `0ec2bbedf3`; 0212 does it past the page cache.
- **[koniaik](https://github.com/koniaik)**: found and fixed the fault of 0203 independently, pull request #319.
- **[turboderp](https://github.com/turboderp-org)**: ExLlamaV3, the EXL3 format and the `mul1` codebook.
- **[DeepSeek](https://huggingface.co/deepseek-ai)**: the model, its drafter and the Engram tables (MIT).

Written with Claude (Anthropic) as a coding agent; measured and tested on our own machines.
