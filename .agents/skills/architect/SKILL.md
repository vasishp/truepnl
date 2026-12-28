---
name: architect
description: >-
  Sketch types, signatures, and module boundaries before code or system lock-in.
  Compare at least two competing design shapes and pick single-owner state with minimal caller coupling.
  Derived from cursor/plugins pstack/skills/architect.
---

# Architect

Before writing code or finalizing an architecture, trace every system the design touches. Sketch two distinct shapes for it covering data types, API signatures, failure modes, and module boundaries.

Select the shape where:
1. Each piece of state has exactly one owner.
2. Each operation has one canonical path.
3. Callers know the minimum required about downstream internals.

Redesign from first principles instead of layering patches when workarounds repeat across boundaries. Document both candidate shapes, the concrete trade-offs, and the exact reason one shape wins.
