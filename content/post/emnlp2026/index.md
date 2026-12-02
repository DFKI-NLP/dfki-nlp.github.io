---
# Documentation: https://wowchemy.com/docs/managing-content/

title: "9 papers by DFKI-SLT authors accepted to EMNLP 2026"
subtitle: ""
summary: ""
authors: []
tags: []
categories: []
date: 2026-08-25
lastmod: 2026-12-02
featured: false
draft: false

# Featured image
# To use, add an image named `featured.jpg/png` to your page's folder.
# Focal points: Smart, Center, TopLeft, Top, TopRight, Left, Right, BottomLeft, Bottom, BottomRight.
image:
  caption: ""
  focal_point: ""
  preview_only: false

# Projects (optional).
#   Associate this post with one or more of your projects.
#   Simply enter your project's folder or file name without extension.
#   E.g. `projects = ["internal-project"]` references `content/project/deep-learning/index.md`.
#   Otherwise, set `projects = []`.
projects: []
---


Nine papers from our group's [Speech and Language Technology lab](https://www.dfki.de/en/web/research/research-departments/speech-and-language-technology) have been accepted to the [2026 Conference on Empirical Methods in Natural Language Processing (EMNLP 2026)](https://2026.emnlp.org/), which takes place October 24–29 in Budapest, Hungary. Six of them come from researchers of the DFKI-NLP group: two Main conference papers, two Findings papers, and two papers at the co-located [BlackboxNLP](https://blackboxnlp.github.io/2026/) and WNUT workshops.

Some summaries have to fit an exact space, such as headlines and article previews. In "Training-Free Character-Length Control in Summarization with Diffusion Language Models", Castle et al. present DELTA, which steers off-the-shelf masked diffusion language models toward a target character length while decoding: it estimates the expected length at every denoising step and inserts or removes masked positions accordingly. Without any fine-tuning, DELTA cuts character-length errors by an order of magnitude while keeping summary quality competitive.

Yang et al. take stock of how the field evaluates text generation in "What Are We Measuring in NLG? A Meta-Analysis of Evaluation Trends 2020-2025". Extracting evaluation details from 14,171 papers of four major NLP conferences with a multi-LLM pipeline, they find that BLEU and ROUGE persist as primary metrics, and that LLM-as-a-judge, which appeared in more papers than human evaluation in 2025, is validated against human judgments in fewer than 8% of papers. The paper condenses these findings into a minimal evaluation checklist.

Both Findings papers deal with the trustworthiness of language models in practice. "DP-IPI: A Hybrid Differential Privacy Text Rewriting Mechanism for Indirect Personal Identifiers in Clinical Texts" by Baroud et al. targets the indirect identifiers in clinical texts that can reveal a patient's identity even after names have been removed, rewriting them with a hybrid mechanism based on differential privacy. In "Can Large Language Models Still Explain Themselves?", Wang et al. show that quantization comes at a cost for self-explanations: their quality and faithfulness drop moderately (by up to 4.4% and 3.9%), and users rate them as considerably less coherent and trustworthy (by up to 8.5%).

At BlackboxNLP, "The Sum Is Less Than Its Parts: Decomposing the Attention Write by Source Detects Contextual Hallucinations" by Castle et al. looks inside the model to catch hallucinations in retrieval-augmented generation. Splitting each attention head's output into the part that comes from the retrieved context and the part that comes from the model's own generated tokens yields both a training-free groundedness score and a hallucination detector that beats prior methods based on internal states.

At the 11th Workshop on Natural User-generated Text (WNUT), Trautner and Thomas present "NERQual: Evaluating the Robustness of Named Entity Recognition Models to Data Quality Issues". From a systematic review of 68 studies, they derive a taxonomy of orthographic, syntactic and semantic data quality problems and use it to stress-test six transformer-based NER models: syntactic perturbations hurt most, and training on perturbed data recovers more than half of the lost performance at little cost on clean text.

{{< cite page="/publication/yang-emnlp2026-nlgeval" view="4" >}}
{{< cite page="/publication/castle-emnlp2026-diffusion" view="4" >}}
{{< cite page="/publication/baroud-emnlp2026-dpipi" view="4" >}}
{{< cite page="/publication/wang-emnlp2026-can-llms" view="4" >}}
{{< cite page="/publication/castle-blackboxnlp2026-sum" view="4" >}}
{{< cite page="/publication/trautner-wnut2026-nerqual" view="4" >}}

Additional papers:

- [Janzen et al. "Gendered Prompting and LLM Code Review: How Gender Cues in the Prompt Shape Code Quality and Evaluation"](https://arxiv.org/abs/2603.24359)
- [Jakob et al. "Exploring Confirmation Bias: LLMs Perceive Democratic Claims as More Truthful Independently of their Content"]()
- [Ahmad et al. "Does Finetuning with Scientific Data Increase Hallucinations? A Multi-domain Factuality Evaluation of LLMs"](https://arxiv.org/abs/2606.21359v2)
