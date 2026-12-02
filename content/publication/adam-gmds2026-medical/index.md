---
title: Medical Concept Normalization of German Clinical Expressions to SNOMED CT
authors:
- Helena Adam
- Akhila Abdulnazar
- Roland Roller
- Stefan Schulz
- Markus Kreuzthaler
date: '2026-09-01'
publishDate: '2026-12-02T14:40:53Z'
publication_types:
- chapter
publication: 'German Medical Data Sciences 2026: BIG DATA, small data, Your Data; Transitions in the age of biomedical AI'
publication_short: GMDS 2026
abstract: INTRODUCTION Clinical narratives in electronic health records frequently contain clinical expressions describing medical conditions. Their free-text format limits interoperability and automated processing. Medical concept normalization (MCN) addresses this challenge by mapping textual expressions to standardized terminology concepts, such as those from SNOMED CT. However, clinical language is characterized by abbreviations, spelling variants, and short forms, which complicate automatic normalization. METHODS In this work, we investigate the MCN of short German clinical expressions to SNOMED CT by comparing a direct large language model (LLM)-based normalization approach using GPT-5.4 with a hybrid retrieval approach that combines a medBERT.de bi-encoder for embedding-based retrieval and retrieval-augmented generation (RAG) reranking using GPT-5 variants. RESULTS The LLM-only baseline achieves a Recall@1 of 0.235, Recall@3 of 0.297, and Recall@5 of 0.303. In contrast, the embedding-based bi-encoder retrieval approach achieves a Recall@1 of 0.681, a Recall@3 of 0.783, and a Recall@5 of 0.812. Incorporating RAG-based LLM reranking further improves Recall@1 to 0.771, while Recall@3 and Recall@5 reach 0.809 and 0.812, respectively. CONCLUSION The results demonstrate that combining domain-specific embedding-based retrieval with LLM-based reranking substantially improves MCN performance compared to a standalone LLM approach. This hybrid strategy supports robust semantic matching between German clinical expressions and standardized terminology concepts, facilitating structured representation and enabling more effective secondary use of clinical text.
summary: ''
tags: []
featured: false
doi: 10.3233/shti260995
url_pdf: https://doi.org/10.3233/shti260995
url_code: ''
url_dataset: ''
url_slides: ''
url_poster: ''
url_video: ''
links: []
projects: []
image:
  caption: ''
  focal_point: ''
  preview_only: false
pubsync:
  status: published
  venue: gmds-2026
  sources:
  - orcid
  - scholar
  added: '2026-12-02'
  tldr: Combining domain-specific embedding-based retrieval with LLM-based reranking substantially improves MCN performance compared to a standalone LLM approach, and supports robust semantic matching between German clinical expressions and standardized terminology concepts, facilitating structured representation and enabling more effective secondary use of clinical text.
  tldr_source: manual
---
