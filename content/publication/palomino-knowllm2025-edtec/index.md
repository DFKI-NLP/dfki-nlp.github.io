---
title: 'EdTec-ItemGen: Enhancing Retrieval-Augmented Item Generation Through Key Point Extraction'
authors:
- Alonso Palomino
- David Buschhüter
- Roland Roller
- Niels Pinkwart
- Benjamin Paassen
date: '2025-08-01'
publishDate: '2026-12-02T14:40:39Z'
publication_types:
- paper-conference
publication: Proceedings of the 3rd Workshop on Towards Knowledgeable Foundation Models (KnowFM)
publication_short: KNOWLLM 2025
abstract: A major bottleneck in exam construction involves designing test items (i.e., questions) that accurately reflect key content from domain-aligned curricular materials. For instance, during formative assessments in vocational education and training (VET), exam designers must generate updated test items that assess student learning progress while covering the full breadth of topics in the curriculum. Large language models (LLMs) can partially support this process, but effective use requires careful prompting and task-specific understanding. We propose a new key point extraction method for retrieval-augmented item generation that enhances the process of generating test items with LLMs. We exhaustively evaluated our method using a TREC-RAG approach, finding that prompting LLMs with key content rather than directly using full curricular text passages significantly improves item quality regarding key information coverage by 8%. To demonstrate these findings, we release EdTec-ItemGen, a retrieval-augmented item generation demo tool to support item generation in education.
summary: ''
tags: []
featured: false
doi: 10.18653/v1/2025.knowllm-1.2
url_pdf: https://aclanthology.org/2025.knowllm-1.2.pdf
url_code: ''
url_dataset: ''
url_slides: ''
url_poster: ''
url_video: ''
links:
- name: ACL Anthology
  url: https://aclanthology.org/2025.knowllm-1.2/
projects: []
image:
  caption: ''
  focal_point: ''
  preview_only: false
pubsync:
  status: published
  venue: knowllm-2025
  sources:
  - acl
  - scholar
  added: '2026-12-02'
  tldr: 'EdTec-ItemGen helps exam designers in vocational education generate test items with LLMs: instead of prompting with full curricular passages, it first extracts the key points with an optimisation-based method. Prompting with these key points covers 8% more of the key information, and the tool is released as a public demo.'
  tldr_source: manual
---
