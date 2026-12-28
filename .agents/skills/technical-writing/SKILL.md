---
name: technical-writing
description: >-
  Layered technical-writing standard combining Diataxis structure, Google developer style sentences,
  Simplified Technical English instructions, and Global English syntax.
  Derived from cursor/plugins pstack/skills/technical-writing.
---

# Technical writing

Write so a tired engineer understands on the first read. Cut every word that does no work. Use the short, everyday word: "use", not "utilize".

## 1. Structure (Diataxis)

Keep sections aligned to clear technical purpose:
- Reference: Accurate, complete descriptions of schemas, APIs, formulas, and system components.
- Explanation: Architectural reasoning, trade-offs, and constraints behind design choices.
- How-to: Concrete operational steps to build, verify, or deploy a specific workflow.

## 2. Sentences (Google developer style)

- Active voice, present tense: "Cloud Run scales to zero" instead of "Scaling to zero will be performed by Cloud Run."
- Direct address: Refer to the system by component name rather than "we" or "our" when describing software behavior.
- Limit sentence length: Keep one main idea per sentence. Split compound clauses joined by weak conjunctions.
- No throat-clearing: Delete "It is worth noting that", "Essentially", and "Please note that".

## 3. Instructions and formatting

- Start procedural steps with an imperative verb.
- Keep one consistent term per concept across all files. Do not alternate between "channel", "group", and "feed" when referring to the same Telegram entity.
- Use inline backticks for paths, environment variables, CLI commands, collection names, and field identifiers.

## 4. Global English syntax

- Avoid idioms, metaphors, and colloquialisms.
- Replace ambiguous leading pronouns ("This", "It") with the explicit noun ("This Firestore rule...").
- Hyphenate compound modifiers before nouns: "read-only session", "append-only archive", "user-selected channel".
