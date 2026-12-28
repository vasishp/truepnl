---
name: create-formal-verification-skill
description: >-
  Specify and test formal state-machine invariants, hash-chain tamper resistance, and accounting conservation laws
  with property-based or exhaustive model checks that provably fail on mutated code.
  Derived from cursor/plugins pstack/skills/create-formal-verification-skill.
---

# Create formal verification checks

Guard critical financial accounting, cryptographic hash chains, and regulatory embargo state machines with executable invariant checks:

1. **Conservation and accounting laws**: Prove zero-residual rupee conservation (`Claimed - Drag_Components == Realistic == Forgot + Hold_Delta`) and zero pre-join open-trade contamination across arbitrary join timestamps.
2. **Cryptographic chain invariants**: Prove any retroactive insert, edit, delete, or sequence reorder breaks SHA-256 chain verification or WORM Merkle root verification.
3. **Embargo safety invariant**: Prove no API response or Firestore rule evaluation leaks open option strikes prior to `embargo_until` (`15:45 IST`).
4. **Mutation proof**: Confirm every invariant check fails immediately when tested against a deliberately broken mutation before signing off.
