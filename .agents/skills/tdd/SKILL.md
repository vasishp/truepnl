---
name: tdd
description: >-
  Write focused executable tests that fail before implementation or bug-fix code and pass after.
  Derived from cursor/plugins pstack/skills/tdd.
---

# Test-driven development

Make required behavior or broken edge cases executable in a fast local test before writing or changing production implementation code.

1. Write a deterministic unit, contract, or state-transition test targeting the exact domain invariant or interface contract.
2. Run the test first to confirm it fails for the expected reason rather than passing vacuously.
3. Implement the minimal production code inside your owned module boundary to make the test pass.
4. Prefer real domain objects, local emulators, and pure functions over brittle mocks. Mock only external network boundaries you cannot run locally.
