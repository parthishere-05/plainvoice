# Research notes: writing quality and AI-text detection

Last reviewed: 2026-12-27

## What the evidence says

AI-text detection is an empirical classification problem. A detector's output depends on its training data, threshold, model and version, writing domain, text length, language background, and the way human and AI contributions are mixed. Results from one benchmark should not be treated as a universal property of writing.

### Evidence that requires caution

- Liang et al. (2023), discussed by Stanford HAI, reported that tested detectors falsely classified 61.22% of TOEFL essays in their sample as AI-generated; 89 of 91 essays were flagged by at least one detector. This is a specific study and sample, not a current error rate for every detector. [Stanford HAI summary](https://hai.stanford.edu/news/ai-detectors-biased-against-non-native-english-writers)
- El Attar et al. (2026) examined linguistic features across models and domains and reported that many proposed signals were context-dependent. [arXiv:2606.04177](https://arxiv.org/abs/2606.04177)
- Sun, Liao, and Ma (2026) evaluated 13 detectors across authentic student work, theses, and code, arguing for process-oriented assessment rather than reliance on a detector score. [Computers & Education](https://www.sciencedirect.com/science/article/pii/S0360131526000540)

### Evidence showing stronger performance in specific settings

- Van Vlasselaer et al. (2026) compared GPTZero, Pangram, Copyleaks, and Turnitin on a 160-document corpus containing human, AI, hybrid, and humanised material. The authors caution against using detectors as the sole basis for high-stakes decisions. [International Journal for Educational Integrity](https://link.springer.com/article/10.1007/s40979-026-00226-w)
- Hadra et al. (2026) tested two detectors on 192 texts and reported weaker results on hybrid writing. [International Journal for Educational Integrity](https://link.springer.com/article/10.1007/s40979-026-00213-1)
- Jabarian and Imas (2025) evaluate commercial tools and an open-source model, emphasizing false-positive and false-negative trade-offs. [NBER Working Paper 34223](https://www.nber.org/papers/w34223)

These studies use different corpora, languages, genres, tools, and evaluation methods. Their numbers should not be averaged as if they measured the same experiment. They support caution and transparent reporting, not a claim that all detectors are useless or that any writing pattern proves AI authorship.

## What this means for Plainvoice

Plainvoice does not classify authorship. It asks whether broad self-descriptions have evidence, whether transitions carry meaning, whether paragraph structures repeat, whether numbers can be explained, and whether prose suits its reader and purpose.

The project intentionally avoids a "human score," detector likelihood, or target score. It also avoids instructions to insert errors, force uncommon words, or imitate a named author.

## Vendor documentation

Turnitin states that its AI writing model can misidentify human-written, AI-generated, and AI-paraphrased text, and that a report should not be the sole basis for adverse action. Its displayed percentage refers to qualifying text identified by the model, not the probability that the author used AI. [Turnitin: Using the AI Writing Report](https://guides.turnitin.com/hc/en-us/articles/22774058814093-Using-the-AI-Writing-Report)

## Update policy

Before changing these notes, check publication dates, corrections, methodology, sample size, and whether a source reports vendor claims or independent evaluation. Keep conflicting findings visible.
