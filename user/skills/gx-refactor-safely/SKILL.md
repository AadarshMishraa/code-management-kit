---
name: gx-refactor-safely
description: Refactor, consolidate duplicates, or delete dead code without changing behavior, using characterization tests, small steps and proof that code is unused. Use for any refactor or cleanup, when archcheck dupes reports copies, when asked to "clean up", "simplify", "remove unused", or "delete this".
---

# Refactor and delete safely

This is the cleanup you would otherwise pay someone to do later. Do it small, proven and reversible.
A refactor changes structure, never behavior. If behavior must change, that is a feature: plan it.

## Before touching anything
1. **Scope in one sentence**, and the module(s) it lives in. Read each module's `CONTEXT.md` and
   `adrtool.py find <module>`: the cleanup must not break an invariant or an accepted decision.
2. **Blast radius**: `codemap.py impact <file>` for every file you will change or delete. Write down
   callers, routes and tables touched.
3. **Pin behavior first (characterization tests).** If the code has no tests, write tests that capture
   what it does today, including its odd behavior, and run them green on the untouched code. Use
   `gx-test-feature` angles for anything with money, auth, tenancy or concurrency. No safety net, no refactor:
   file the debt instead and say so.
4. Clean working tree or a branch for the work.

## Do it in small steps
- One behavior-preserving move per commit: extract, rename, move, inline, merge duplicates. Run the
  tests and `archcheck.py fast` after each. Red means revert the step, not "fix forward".
- **Merging duplicates:** keep the better implementation (the one with tests and the more callers), move
  callers to it, then delete the copy as its own commit. Differences between copies are behavior: decide
  each one on purpose and note it.
- Keep public signatures stable, or change all callers in the same commit (`impact` is the list).
- Do not mix in feature changes, dependency upgrades or formatting sweeps.

## Deleting dead code: prove it
Code is dead only when all of these hold; write the evidence in the commit message:
1. `codemap.py impact <file>` shows no dependents, or only other dead code.
2. `grep -rn "<name>"` across source, config, scripts, docs and tests finds no use. Check string-built
   references: route names, dynamic imports, feature flags, cron and queue handlers, SQL functions and triggers.
3. It is not a public contract: an exported API, a database column or function an old client calls, a
   webhook, or a migration already applied (never delete those; add a forward migration).
4. Tests and a build pass without it.
Delete in its own commit, titled `remove: <what> (unused: <evidence>)`. When unsure, mark `UNKNOWN` and ask.

## After
- `archcheck.py all` and compare `dupes` before and after: the count must not rise.
- Update `CONTEXT.md` (Public API) and, if you moved or removed a decision's subject, supersede the ADR
  (`gx-adr`). Regenerate the map.
- Report: what moved, what was deleted with evidence, tests run, anything left and why.

## Checks
- [ ] Behavior pinned by tests that passed before and after
- [ ] Each step is a separate commit and green
- [ ] Every deletion has written evidence; no public contract removed
- [ ] ADRs and CONTEXT.md still true; archcheck passes
