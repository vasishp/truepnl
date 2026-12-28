---
name: typescript-best-practices
description: >-
  Strict TypeScript modeling rules for .ts and .tsx files: discriminated unions, branded IDs,
  Zod boundary parsing, exhaustive switches, and zero unsafe casts.
  Derived from cursor/plugins pstack/skills/typescript-best-practices.
---

# TypeScript best practices

Apply strict type-system and boundary discipline whenever authoring `.ts` or `.tsx` files:

- **Discriminated unions**: Model state machines, API responses, and UI screen states with a literal discriminant (`status` or `kind`) so illegal combinations cannot be constructed. Avoid loose bags of optional fields.
- **Branded identifiers**: Brand string/number IDs (`ChannelId`, `EventId`, `SignalId`, `TradeId`) at the validation boundary so IDs cannot be mixed across arguments.
- **`unknown` over `any` and zero `as` casts**: Treat all network, Firestore, and webhook payloads as `unknown` and parse through runtime schemas (`zod`) at the boundary. Never silence compiler errors with `as` or non-null `!`.
- **Exhaustiveness**: Assert `const _exhaustive: never = state;` in `default` switch branches so adding a union member triggers a compile error at every unhandled call site.
- **`satisfies` over type widening**: Use `satisfies` on configuration tables and design tokens to validate structure while preserving literal types.
- **Structured diagnostics**: Use structured logging instead of raw `console.log` in shipped server or client code.
