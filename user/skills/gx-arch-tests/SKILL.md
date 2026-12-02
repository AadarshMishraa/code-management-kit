---
name: gx-arch-tests
description: Set up and maintain the machine-checked architecture rules of a project: module boundaries and layers in arch.json, per-module CONTEXT.md, the dependency baseline, ADR-linked tests, and the CI gate. Use on a new project after the module layout is known, when a module is added or split, when archcheck fails, and when someone wants a decision enforced rather than just written down.
---

# Architecture tests: decisions that fail the build

Written rules get ignored. These checks run in the Stop hook (fast set) and in CI (strict set), so a
violation is a red build, not a review comment. Tool: `python3 .claude/gx/bin/archcheck.py`.

| Command | Fails when |
|---|---|
| `boundaries` | a module imports one its rule forbids, reaches past a module's public entry, or a lower layer imports a higher one |
| `adr` | an ADR is malformed, links a missing test, or an accepted ADR was edited |
| `docs` | the ADR index is stale, a CONTEXT.md cites a missing ADR (size caps and stale API lists warn) |
| `deps` | a dependency appeared that no ADR mentions |
| `dupes` | warns on copy-pasted blocks and same-named exports (use before and after a feature) |
| `learnings` | tells you which LEARNINGS areas have 3+ entries and should become a rule |
`fast` = boundaries, adr, docs, deps. `all` = fast + dupes + learnings. CI runs `all --strict --base <PR base>`.

## 1. Set up the rules (once the layout exists)
1. Build the map and read the module names: `codemap.py build`, then `.claude/map/MAP.md`. Use those
   exact names (default: first two path segments, such as `src/billing`). Override with `modules` globs in
   `.claude/gx/config.json` if the default grouping is wrong.
2. Edit `.claude/gx/arch.json` (this is a decision: record it as an ADR and link `arch.json` as its test):
   ```json
   "boundaries": {
     "enforce_public_entry": true,
     "modules": {
       "src/billing": { "may_import": ["src/auth", "src/util"] },
       "src/users":   { "may_import": ["src/auth", "src/util"] },
       "src/auth":    { "may_import": [] },
       "src/util":    { "may_import": [] }
     },
     "layers": [ { "name": "feature", "modules": ["src/billing", "src/users"] },
                 { "name": "platform", "modules": ["src/auth", "src/util"] } ]
   }
   ```
   `layers` run top to bottom: a module may import its own layer or lower, never higher.
   Start from what the code does today (read `MAP.md` module graph), then tighten. A rule that fails on day
   one is a finding: fix the code or record why the rule allows it.
3. Run `archcheck.py boundaries`. Fix real violations; do not widen a rule just to go green. Widening is a
   decision: write the ADR first.
4. Add a `CONTEXT.md` to every module others import (template: `.claude/gx/templates/context/CONTEXT.md`).
   Fill Purpose, Public API, Invariants, May import (match `arch.json`), Do not, ADRs.
5. `archcheck.py deps --baseline` grandfathers the current dependencies. After that every new one needs an ADR
   (`--deps` field) and a refreshed baseline.
6. CI: `install.py project <repo> --with-ci` copies `.github/workflows/gx-arch.yml`, or copy
   `.claude/gx/templates/ci/gx-arch.yml` yourself. Make the check required on the main branch.

## 2. Turn an ADR into a test
For each accepted ADR ask what a violation looks like in code, and write the smallest check that fails on it
(see the table in `gx-adr`). Put project tests in the project's own test folder, for example
`tests/arch/adr-0002-money.test.js`, then `adrtool.py link ADR-0002 <path>`. Prove the check can fail: break the
rule on purpose, see red, revert.

## 3. When archcheck fails
Read the message; it names the rule and the files. Fix the code. Only if the rule itself is wrong:
new ADR that supersedes the old one, update `arch.json` and the linked test in the same change.
Never delete or loosen a check to get green, never edit an accepted ADR, never add `enforced-by` links to
tests that do not test the rule.

## 4. Limits
Boundaries come from the regex-based code map: dynamic imports, string-built paths and other repos are not
traced. `dupes` is a line-window heuristic, not a clone detector. Treat both as a net, not proof.

## Checks
- [ ] `arch.json` module names match `MAP.md` and the rules match an ADR
- [ ] Every module others import has a true CONTEXT.md
- [ ] Dependency baseline recorded; CI gate required
- [ ] Each accepted ADR is linked to a test that can fail, or is `none` with a reason
