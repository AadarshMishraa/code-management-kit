# <module name>

Purpose: one sentence. What this module is for, and what it is not for.

Public API: names of the exported functions and types other modules may call, comma separated (for example `createInvoice, getInvoice`).

Invariants:
- Rules that must always hold in this module (money is integer paise, every query is tenant-scoped).

May import: the modules this one is allowed to depend on (must match .claude/gx/arch.json).

Do not:
- The wrong moves agents usually make here (add a second way to do X, call the database directly).

ADRs: ADR-0000
