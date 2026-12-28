---
name: statechart
description: >-
  Model backend protocol state machines and frontend UI screen flows as explicit, exhaustive
  Mermaid statecharts with invariant checks and shortest-failure-path analysis.
  Derived from cursor/plugins pstack/skills/statechart and UI state modeling.
---

# Statechart

Model stateful workflows, trade lifecycles, auth bridges, and user-facing screens as explicit state machines before writing implementation code.

## 1. Exhaustive state and transition definition
For every protocol FSM and UI screen flow:
- Enumerate all states explicitly. For user-facing screens, cover: `loading`, `empty`, `populated`, `stale_or_embargoed`, `disputed_or_partial`, `error`, and responsive mobile/desktop layout behavior.
- Define deterministic events/triggers that move between states and guards that block illegal transitions.
- Render transitions as a clean `stateDiagram-v2` or `flowchart` Mermaid diagram.

## 2. Invariant and failure-path check
- State invariants in plain operator language (for example: "An intraday trade never displays raw option strike details before `15:45 IST`").
- Trace failure transitions explicitly: network timeout, expired QR token, `420 FLOOD_WAIT`, missing expiry date, or empty channel history, ensuring every error state provides a deterministic user recovery action.
