---
name: deep-research
description: >-
  Multi-agent primary-source research workflow from Google Gemini Skills and Google Skills catalog.
  Decomposes complex topics, verifies primary sources, tracks citations, resolves contradictions,
  and flags unresolved risks.
---

# Deep research workflow

Use this workflow to conduct rigorous engineering, market, regulatory, and architectural research.

## 1. Scope and decomposition
Split the research problem into non-overlapping domain workstreams with explicit interfaces and acceptance criteria. Assign each workstream a clear owner.

## 2. Primary source verification
- Never trust a secondary summary or user-supplied snippet without checking the underlying source details: publication date, issuing agency, geographic scope, sample size, and exact figures.
- Flag date anomalies, broken URLs, conflated categories, or outdated API capabilities explicitly.
- Prefer official documentation, statutory circulars, peer-reviewed tables, and current SDK references over blog posts.

## 3. Cross-reference and contradiction ledger
Maintain a source ledger with URLs, dates, and confidence levels (`Verified`, `Partially Verified`, `Contradicted`, `Unresolved`). When two sources disagree, document both figures and explain why they diverge.

## 4. Iterative review and sign-off
Before finalizing synthesis, test cross-workstream assumptions:
- Do API limits in ingestion break compute assumptions in infrastructure?
- Do regulatory constraints invalidate product UX assumptions?
- Do real-world scam patterns bypass the proposed LLM parser or P&L rules?
Loop on open gaps until every workstream passes verification.
