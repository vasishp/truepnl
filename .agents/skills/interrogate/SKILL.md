---
name: interrogate
description: >-
  Adversarial review skill to challenge designs, research claims, architectures, or code diffs.
  Find blind spots, broken assumptions, ToS/legal traps, and math flaws; only proven findings survive.
  Derived from cursor/plugins pstack/skills/interrogate.
---

# Interrogate

Attempt to break a design, research report, or implementation. A finding survives only when backed by concrete proof: a primary-source citation, an API specification limit, a regulatory clause, or an executable script output that demonstrates the failure mode.

## Review protocol

1. State the exact claim, interface, or design invariant under test.
2. Probe failure modes across boundaries:
   - External API limits, auth revocation, rate limits, and Terms of Service bans.
   - Adversarial user or admin behavior, including silent message edits, selective deletions, hindsight replies, prompt injection, and cherry-picked screenshots.
   - Edge cases in quantitative logic, including corporate actions, illiquid option strikes, missing stop-losses, ambiguous entry ranges, and compounding vs non-compounding returns.
   - Stale, misquoted, or fabricated citations and date anomalies.
3. For every surviving finding, report:
   - Title of the defect.
   - Concrete evidence, citation, or reproduction script output.
   - Required fix or invariant needed for sign-off.
4. Discard speculative stylistic nitpicks that do not break correctness, compliance, or clarity.
