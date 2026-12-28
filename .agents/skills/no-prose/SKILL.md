---
name: no-prose
description: >-
  Audit unstructured agent-facing prose, replace enforceable rules with executable code,
  types, schemas, lints, and tests, and cut dead restatements. Derived from cursor/plugins pstack/skills/no-prose.
---

# No prose

Replace prose instructions that can be enforced mechanically with types, schemas, linters, or automated verification scripts.

## 1. Classify every rule
Classify each rule or acceptance criterion into one of three buckets:
1. Restates existing code, types, or scripts -> delete the duplicate prose.
2. Mechanically enforceable -> encode as a strict type, schema validator, lint rule, or test command.
3. Irreducible engineering or UX judgment call -> keep concise and concrete.

## 2. Enforce mechanically
- Never rely on prose-only "done" criteria in task specifications. Every task must specify an exact runnable command (`pytest`, `tsc --noEmit`, `playwright test`, or verification script) that exits non-zero on violation.
- Verify that every newly added check actually fails when fed a broken input before trusting a green pass.
- Preserve operational, legal, and security guardrails until executable checks enforce them in code.
