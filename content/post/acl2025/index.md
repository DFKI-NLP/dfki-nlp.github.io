---
# Documentation: https://wowchemy.com/docs/managing-content/

title: "Three papers by DFKI-NLP authors at ACL 2025"
subtitle: ""
summary: ""
authors: []
tags: []
categories: []
date: 2025-06-11T09:24:01+02:00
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


Three papers by researchers of the DFKI-NLP group have been accepted to the [63rd Annual Meeting of the Association for Computational Linguistics (ACL 2025)](https://2025.aclweb.org/): one in the Findings track and two at co-located workshops.

In the Findings paper "FitCF: A Framework for Automatic Feature Importance-guided Counterfactual Example Generation", Qianli Wang, Nils Feldhus and colleagues use feature attribution to guide LLMs in writing counterfactual examples. Their zero-shot approach ZeroCF builds on the words that attribution methods mark as important, and FitCF additionally checks that each counterfactual really flips the label before using it as a few-shot demonstration, outperforming two strong baselines. The better the attribution scores reflect the model's behaviour, the better the counterfactuals.

The two workshop papers bring NLP to education and healthcare. At the 3rd Workshop on Towards Knowledgeable Foundation Models (KnowFM), Palomino et al. present "EdTec-ItemGen: Enhancing Retrieval-Augmented Item Generation Through Key Point Extraction", a tool that helps exam designers in vocational education generate test items with LLMs. Instead of prompting with full curricular passages, it first extracts their key points, which raises the coverage of key information in the generated items by 8%.

At the 6th Workshop on Gender Bias in Natural Language Processing (GeBNLP), "One Size Fits None: Rethinking Fairness in Medical AI" by Roller et al. shows that medical prediction models that perform well overall can still fail specific patient groups. Across mortality, triage and graft failure prediction on three real-world clinical datasets, performance differs markedly by sex, age and ethnicity, which is why the authors argue for subgroup-level evaluation as a routine step before clinical deployment.

{{< cite page="/publication/wang-etal-2025-fitcf" view="4" >}}
{{< cite page="/publication/palomino-knowllm2025-edtec" view="4" >}}
{{< cite page="/publication/roller-gebnlp2025-one" view="4" >}}
