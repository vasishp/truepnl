---
name: principle-build-the-lever
description: >-
  Build deterministic scripts, validators, generators, or harnesses that execute or prove non-trivial work
  instead of checking by hand. Derived from cursor/plugins pstack/skills/principle-build-the-lever.
---

# Build the lever

When work is non-trivial, build a deterministic script, schema check, or verification tool that executes or proves the invariant instead of inspecting by hand.

1. Make the tool idempotent and fast to rerun from a single CLI command.
2. When fanning out across parallel workers, encode shared contracts, path ownership fences, and verification gates into a rerunnable script that reviewers and CI can execute directly.
3. Keep the script minimal and dependency-light rather than building an over-engineered framework.
