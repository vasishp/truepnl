---
name: pstack-principles
description: >-
  Core engineering rigor principles from cursor/plugins pstack/skills:
  boundary discipline, prove it works, explain the number, and idempotent operations.
---

# Engineering rigor principles

## 1. Boundary discipline
Validate, narrow types, and handle errors strictly where data crosses a system boundary: Telegram MTProto/API payloads, Gemini structured JSON responses, market data feeds, and HTTP request bodies. Parse raw external data into validated domain types at the boundary. Keep core business logic and P&L math as pure deterministic functions over validated domain structs.

## 2. Prove it works
Verify claims and calculations against the real artifact rather than assumptions. Run Python verification scripts to test P&L, drawdown, and hash-chain formulas against adversarial trade sequences. Verify external statistics against primary reports and check publication dates, denominators, and geographies.

## 3. Explain the number
Before reporting or acting on any metric, return percentage, drawdown figure, latency target, or cost estimate, define the exact formula, denominator, capital allocation assumption, transaction cost floor, and edge-case treatment. Rule out survivorship bias and look-ahead bias.

## 4. Make operations idempotent
Design ingestion, parsing, and paper-trading state transitions so retries, duplicate polls, or container restarts converge to the exact same Firestore archive and trade ledger without double-counting trades or dropping edits.
