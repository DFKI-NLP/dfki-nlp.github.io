---
title: Scholarly argument recommendation
authors:
- Arne Björn Binder
date: '2026-01-01'
publishDate: '2026-12-02T14:41:02Z'
publication_types:
- thesis
publication: Technische Universität Berlin
publication_short: PhD thesis 2026
abstract: 'The volume and complexity of scientific publications make it difficult to see which concrete statements are relevant. Conventional scholarly search and recommendation largely return topical similarity rather than explicitly linked argumentative content. This thesis investigates whether fine-grained argumentation structures can provide a principled, verifiable basis for scholarly information retrieval and recommendation. Guided by the vision of an Argument Recommender System (ARS), I address four questions: whether and how argumentation structure signals relevance for scholarly information retrieval; how to accurately and efficiently identify argumentation graphs — Argumentative Discourse Units (ADUs) plus support/attack links — in scientific full text; how to retrieve semantically similar ADUs across documents; and how to integrate these building blocks into a user-facing prototype that returns stance-labelled, source-attributed statements. I cast Argumentation Structure Identification (ASI) as span detection followed by binary relation classification. I develop and optimise a resource-efficient pipeline and compare it with a joint generative pointer network across six datasets, including scientific full text. For cross-document matching, I introduce retrieval of similar contextualised spans and benchmark ten encoders in a zero-shot setting. I integrate the components into an interactive browser prototype and develop PyTorch-IE, an open-source framework for deep-learning-based information extraction, which I use for the prototype and the experiments. Argument links operationalise relevance beyond topical overlap at two scales: intra-paper support/attack links and cross-paper recontextualisation via semantically-same links. The two-stage ASI pipeline both achieves the best end-to-end results on the SciArg scientific full text corpus and sets a new state of the art in ADU recognition. The joint pointer model is slightly more efficient, but it lags in quality. For the retrieval of similar contextualised spans, domain-adapted late-fusion encoders perform best, though relevant ADUs still rarely appear in the top-10. Integrated into a prototype, these components deliver stance-labelled, source-attributed recommendations. In an in-document abstract main-text evaluation, the prototype achieves promising precision. Similar ADU retrieval remains the dominant bottleneck. Argumentation graphs can be extracted at scale and leveraged to deliver verifiable, stance-labelled recommendations, supporting evidence-based scholarly search, writing, and review. The ARS serves as a system-level proof-of-concept; remaining challenges — chiefly richer cross-document supervision, domain transfer, and user-centred evaluation — define clear next steps to further increase recall and trustworthiness.'
summary: ''
tags: []
featured: false
doi: 10.14279/DEPOSITONCE-25879
url_pdf: https://depositonce.tu-berlin.de/bitstreams/ddacf9e1-ba67-477c-8824-78be8f5753f9/download
url_code: ''
url_dataset: ''
url_slides: ''
url_poster: ''
url_video: ''
links:
- name: URL
  url: https://depositonce.tu-berlin.de/handle/11303/27045
projects: []
image:
  caption: ''
  focal_point: ''
  preview_only: false
pubsync:
  status: published
  venue: phdthesis-2026
  sources:
  - orcid
  - scholar
  added: '2026-12-02'
  tldr: Arne Binder's PhD thesis asks whether the argumentation structure of scientific papers, i.e. claims and the support and attack relations between them, can make scholarly search and recommendation more precise and verifiable. It develops argument mining models that set a new state of the art on scientific full text, methods for retrieving similar arguments across papers, the open-source framework PyTorch-IE, and a prototype that recommends stance-labelled, source-attributed statements.
  tldr_source: manual
---
