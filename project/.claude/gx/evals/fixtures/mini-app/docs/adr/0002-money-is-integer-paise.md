---
id: ADR-0002
title: Money is stored and computed as integer paise, never floats
status: accepted
date: 2026-11-01
modules: [src/billing, src/util]
tags: [money, billing, currency, tax, gst, rounding, invoice]
dependencies: []
supersedes: []
superseded-by:
enforced-by: tests/arch/adr-0002-money.test.js
---
## Context
Float arithmetic drifts. Invoices must add up to the paisa.

## Decision
Every amount is an integer number of paise. Percentages use integer maths with a single rounding step. Display goes through formatCurrency.

## Alternatives rejected
- Decimal strings: slower, easy to mix with numbers.

## Consequences
Every function that takes or returns money names its unit (paise).

## How the agent applies it
Integer paise only: no float literals, toFixed or parseFloat in money code. Compute percentages as Math.round(paise * pct / 100). Display with formatCurrency.
