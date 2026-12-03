---
title: 'DialogPII: A multilingual dataset of synthetic dialog transcripts to detect personal information'
authors:
- Roland Roller
- Vera Czehmann
- Derya Erman
- L. Flanagan
- Ibrahim Baroud
- Frédéric Blain
- Viviana Cotik
- Eletta Giusto
- Akhil Juneja
- Mariana Neves
- Maria Slowinska
- Christine Hovhannisyan
- Aaron Louis Eidt
- Lisa Raithel
- Sebastian Moller
- M. Poikela
date: '2026-06-01'
publishDate: '2026-12-02T14:40:46Z'
publication_types:
- article
publication: arXiv
publication_short: arXiv
abstract: Conversational data collected in domains such as healthcare or social sciences is a valuable resource for research and automated analysis. However, responsible data sharing requires the detection and removal of personally identifiable and sensitive information to protect individual privacy. To support the development and evaluation of automatic de-identification systems, we present DialogPII, a multilingual dataset of synthetic dialogs and speech-derived transcripts for personal information detection. DialogPII covers eight interaction scenarios (emergency calls, medical anamnesis interviews, therapy sessions, insurance communication, customer support, clinical interviews regarding an AI-supported dashboard, police reports, and group therapy discussions), 19 entity types, and 11 languages (English, Arabic, Finnish, French, German, Hindi, Italian, Polish, Portuguese, Spanish, and Turkish). Dialogs were generated semi-automatically using large language models, manually curated for plausibility and diversity, and localized to country- and city-specific contexts. All dialogs were additionally converted to speech via text-to-speech synthesis, transcribed with Whisper, and annotated through automatic projection and manual correction, yielding aligned written and speech-derived resources across all languages. We further release baseline multilingual named entity recognition models and provide technical validation through inter-annotator agreement analysis, translation quality evaluation, annotation projection assessment, and benchmark experiments with transformer-based sequence labeling models.
summary: ''
tags: []
featured: false
doi: ''
url_pdf: https://arxiv.org/pdf/2606.30312
url_code: ''
url_dataset: ''
url_slides: ''
url_poster: ''
url_video: ''
links:
- name: arXiv
  url: https://arxiv.org/abs/2606.30312
- name: URL
  url: https://www.semanticscholar.org/paper/dcb81655c48644cee15ddf387d9b9228588d5cd0
projects: [VERANDA]
image:
  caption: ''
  focal_point: ''
  preview_only: false
pubsync:
  status: published
  venue: arxiv-2026
  sources:
  - semanticscholar
  - scholar
  added: '2026-12-02'
  tldr: 'DialogPII is a multilingual resource for detecting personal information in conversations: synthetic dialogs from eight scenarios such as emergency calls, therapy sessions and police reports, in 11 languages and annotated with 19 entity types. Every dialog also exists as a speech-derived transcript (text-to-speech plus Whisper), and the dataset comes with baseline NER models for de-identification.'
  tldr_source: manual
---
