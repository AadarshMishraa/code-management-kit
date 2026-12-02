---
name: gx-reuse-check
description: Search for existing code before writing new code, and decide REUSE, EXTEND or NEW with a reason. Use before writing any new function, component, hook, endpoint, table, constant set, or dependency; when the router says "GX reuse gate"; and after a feature, to check you did not create a duplicate.
---

# Reuse check: search before you write

Duplicate functions, a second way to authenticate, three date formatters. This is the cheapest failure
to prevent and the most expensive to clean up. Spend two minutes here before every new unit.

## Before writing (every new function, component, endpoint, table, dependency)
1. **Name it three ways.** What would the existing version be called? Write 3 to 5 synonyms and the data
   it handles (`format`, `currency`, `money`, `amount`, `price`, `inr`).
2. **Search the map first, then the code.**
   `python3 .claude/gx/bin/codemap.py find <term>` for each synonym (files, exports, routes, tables, env).
   Then one targeted `grep -rniE "<term1>|<term2>"` over source folders for what the map cannot see.
3. **Check the places things hide.** `docs/adr/INDEX.md` (a decision may already cover it), the module's
   `CONTEXT.md` "Public API", shared folders (`util`, `lib`, `common`, `shared`), and installed
   dependencies (`package.json` and friends: the library you are about to add may already be there).
4. **Read the best candidate end to end.** A name match is not a behavior match.
5. **Decide, and write the decision in the plan or the report:**
   - **REUSE**: it does the job. Call it. Say where it lives.
   - **EXTEND**: it nearly does. Change it minimally and keep every existing caller working
     (`codemap.py impact <file>` lists callers). Prefer a new optional parameter over a copy.
   - **NEW**: nothing fits. Say what you searched, why the closest candidate does not fit, and where the
     new unit will live (inside the module that owns the concern, exported through its public entry).
6. **New dependency?** Same rule, plus an ADR (`gx-adr`). Standard library or an existing dependency first.

Format in the plan: `Reuse check: REUSE formatCurrency (src/util/format.js) | searched: format, currency, money, inr`.

## After writing
- `python3 .claude/gx/bin/archcheck.py dupes` and read what it says about your files. Two blocks of 12+
  near-identical lines, or one exported name in two files, means you or someone copied. Extract one shared
  function and call it from both.
- If you created something NEW, make sure it is reachable from the module's public entry and, when a
  module has a `CONTEXT.md`, that its "Public API" line lists it.

## Smells that mean you skipped this
A new `utils2`, `helpers`, `common` file. A function named like an existing one with `New`, `V2` or
`Alt`. A second client, wrapper or config object for something already wrapped. A new table that
mirrors another with one extra column.

## Checks
- [ ] Synonyms searched in the map and in the code
- [ ] REUSE / EXTEND / NEW stated with the evidence
- [ ] No new dependency without an ADR
- [ ] `archcheck.py dupes` shows nothing new from this change
