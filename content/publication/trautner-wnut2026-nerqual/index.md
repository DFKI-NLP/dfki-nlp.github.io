---
title: 'NERQual: Evaluating the Robustness of Named Entity Recognition Models to Data Quality Issues'
authors:
- Denis Trautner
- Philippe Thomas
date: '2026-10-01'
publishDate: '2026-12-02T14:40:32Z'
publication_types:
- paper-conference
publication: Proceedings of the 11th Workshop on Natural User-generated Text
publication_short: WNUT 2026
abstract: Transformer-based models for Named Entity Recognition (NER) achieve strong performance on clean benchmarks, yet their reliability in real-world settings remains insufficiently understood. In practical applications, NER systems are frequently exposed to degraded input originating from optical character recognition, automatic speech recognition, and user-generated text. We address this gap by deriving a taxonomy of data quality perturbations from a systematic literature review, consolidating fragmented prior work into a unified framework. Guided by this taxonomy, we conduct controlled experiments evaluating six widely used transformer architectures under varying perturbation types, intensities, and training configurations. Our results show that syntactic perturbations cause the most severe performance degradation across models, while architectural features such as character-level processing and disentangled attention confer specific robustness advantages. Furthermore, we demonstrate that targeted training with perturbed data can recover more than half of the lost performance with minimal impact on clean-data accuracy.
summary: ''
tags: []
featured: false
doi: 10.18653/2026.wnut-1.14
url_pdf: https://aclanthology.org/2026.wnut-1.14.pdf
url_code: ''
url_dataset: ''
url_slides: ''
url_poster: ''
url_video: ''
links:
- name: ACL Anthology
  url: https://aclanthology.org/2026.wnut-1.14/
projects: []
image:
  caption: ''
  focal_point: ''
  preview_only: false
pubsync:
  status: published
  venue: wnut-2026
  sources:
  - acl
  - semanticscholar
  - scholar
  added: '2026-12-02'
  tldr: NERQual derives a taxonomy of orthographic, syntactic and semantic data quality problems from a systematic review of 68 studies and uses it to stress-test six transformer-based NER models. Syntactic perturbations hurt most, and training on perturbed data recovers more than half of the lost performance at little cost on clean text; the perturbation framework is released as an open-source library.
  tldr_source: manual
---
