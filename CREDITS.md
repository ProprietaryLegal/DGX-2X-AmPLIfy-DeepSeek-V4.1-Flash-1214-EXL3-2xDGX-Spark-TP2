# Credits

This build is a small layer on other people's work.

- **[MiaAI-Lab](https://github.com/MiaAI-Lab)**: the two-Spark recipe, its patch series and the `EXL3-v3-2.9bpw` weights this build serves. The recipe's own
  [CREDITS.md](https://github.com/MiaAI-Lab/DeepSeek-V4.1-Flash-1214-2x-DGX-Sparks/blob/main/CREDITS.md) names everyone whose work is in it.
- **Ash Hart ([ashhart](https://github.com/ashhart))** and the contributors of [TensorFold](https://github.com/ashhart/TensorFold): the engine.
- **[hackenschere](https://github.com/hackenschere)**: pull requests #316 (a changed prompt resumes), #317 (one key selection for every length) and #318 (the context
  search kernel), carried here as the author wrote them. They bring the largest gains in our tables.
- **[npushkarev](https://github.com/npushkarev)**: the single-stream writing switches and the 8-bit expert kernels we tested, and the 8-bit Engram switch
  that our exact form follows in idea.
- **[jayleaton](https://github.com/jayleaton)**: the wide form of the gate/up kernel in 0211 follows patch 0103 in
  [deepseek-v41-tensorfold-spark](https://github.com/jayleaton/deepseek-v41-tensorfold-spark).
- **BadAd84**: the timing marks of 0204, from TensorFold `c59e5462e4`.
- **micachi**: more than one reader for the prepared weights, TensorFold `0ec2bbedf3`; 0212 does it past the page cache.
- **[koniaik](https://github.com/koniaik)**: found and fixed the fault of 0203 independently, pull request #319.
- **[turboderp](https://github.com/turboderp-org)**: ExLlamaV3, the EXL3 format and the `mul1` codebook.
- **[DeepSeek](https://huggingface.co/deepseek-ai)**: the model, its drafter and the Engram tables (MIT).

Written with Claude (Anthropic) as a coding agent; measured and tested on our own machines.
