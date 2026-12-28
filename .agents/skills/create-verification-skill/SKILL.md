---
name: create-verification-skill
description: >-
  Generate a project-local verification harness and skill that launches the app from clean state,
  drives real user flows over HTTP and headless browser, and captures deterministic evidence.
  Derived from cursor/plugins pstack/skills/create-verification-skill.
---

# Create a verification skill

Every deliverable service and UI requires a scripted harness that launches the real stack from clean seed state, drives every primary user flow, and captures deterministic pass/fail evidence.

## Required sections in a generated `verify-<app>` harness
1. **Launch**: Single command to boot backend + frontend + local Firestore/seed fixtures and wait until readiness probes confirm usable state (not just open TCP ports).
2. **Doctor**: Read-only preflight check confirming expected ports, environment variables, schema version, and seed fixture integrity.
3. **Drive**: Automated HTTP + Playwright/browser scripts exercising real routes, `@TruePnLBot` webhook payloads, QR login state transitions, 3-line P&L toggles, `₹1,00,000` simulator math, and `15:45 IST` embargo enforcement.
4. **Evidence**: Exact exit codes, JSON response assertions, accessibility snapshots, and rendered UI screenshots saved to an output artifact folder.
5. **Cleanup**: Cleanly tear down background processes and ephemeral emulator data.
