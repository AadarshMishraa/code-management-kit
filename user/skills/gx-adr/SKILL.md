---
name: gx-adr
description: Record, find, link to a test and supersede architecture decisions (ADRs), and keep each module's CONTEXT.md true. Use when you make or are about to make a lasting choice (new dependency, provider, datastore, pattern, schema shape, module boundary), before reopening an old decision, when a hook says an ADR or CONTEXT.md needs updating, and when the user says decision, ADR, "why did we", or "we decided".
---

# ADRs: decisions the agent can find and a machine can enforce

An agent that cannot see a decision will make it again, differently. An ADR is one decision in one
file, indexed so it is found by topic, and linked to the test that fails if someone breaks it.
Tool: `python3 .claude/gx/bin/adrtool.py` (`new`, `find`, `accept`, `link`, `supersede`, `check`, `index`).

## 1. Look before you decide
`adrtool.py find <topic words> [--module <m>]` before any choice a future session might reopen, and
before adding a dependency, provider, queue, cache, table family or module. Read each active match.
- A matching accepted ADR is the answer. Follow it. If you think it is wrong, say so, then stop and
  ask; do not work around it.
- No match and the choice is lasting: record one (step 2).
Lasting means: hard to reverse, affects more than one module, adds a dependency or provider, changes
auth, tenancy, money or data shape, or sets a pattern others will copy.

## 2. Record it
`adrtool.py new "<decision in one line>" --modules a,b --tags x,y [--deps pkg] [--enforced-by path]`
Then fill the file. Keep it short (a page at most):
- **Decision**: what we chose, in one or two sentences.
- **Alternatives rejected**: each with the reason, so nobody re-proposes it.
- **Consequences**: what we gave up, what must now be true.
- **How the agent applies it**: one or two lines, the concrete do and don't. The router shows this line.
Set `modules` to names from `.claude/map/MAP.md`, `tags` to topic words someone would search for,
`dependencies` to every package or service the decision introduces (the dependency gate reads it).
`adrtool.py accept ADR-NNNN` when the owner agrees (HIGH/CRITICAL decisions need the owner's yes).
Use `--accept` on `new` only when the user already made the call in this session.

## 3. Link it to a test (the part that makes it stick)
Ask: what would a violation look like in code? Write that as a check, then `adrtool.py link ADR-NNNN <path>`.
| The decision says | Enforce it with |
|---|---|
| Module A must not call module B | a rule in `.claude/gx/arch.json` (`boundaries.modules`), test file not needed; link `.claude/gx/arch.json` |
| Every tenant table has RLS | a DB test that lists tables without policies and fails if any (see `gx-database-design`) |
| Money is integer minor units | a test that greps the money module for float math, or a unit test on rounding |
| No JWT in browser storage | a grep test over the frontend for the banned API |
| New dependencies need an ADR | already enforced by `archcheck.py deps`; link `.claude/gx/bin/archcheck.py` |
| A naming or layout convention | a lint rule or a small file-layout test |
If a machine genuinely cannot check it (a product judgement), leave `enforced-by: none` and say why in
Consequences. Do not link a test that does not test the rule: a green check that proves nothing is worse
than `none`.

## 4. Change a decision (never edit an accepted ADR)
Accepted ADRs are immutable; the hook denies edits to them and `adrtool.py check` fails on them.
1. `adrtool.py new "<the new decision>"` and fill it, saying what changed and why.
2. `adrtool.py supersede ADR-OLD ADR-NEW` and `adrtool.py accept ADR-NEW`.
3. Update the linked test and any `arch.json` rule in the same change.
4. `gx-feature-plan` lists every file the new decision touches; migrate them or file the debt.

## 5. Keep CONTEXT.md true
Each module that others depend on has `<module>/CONTEXT.md` from `.claude/gx/templates/context/CONTEXT.md`:
Purpose, Public API (exported names only), Invariants, May import, Do not, ADRs. At most 60 lines.
It holds what the code cannot say: the reasons, the rules, and the wrong moves agents make here.
Update it in the same change when a public function, an invariant or a pitfall changes. The Stop hook asks
once per module. `archcheck.py docs` warns when it lists an API the code does not export.

## 6. Checks
- [ ] `adrtool.py find` run for this topic, and the result cited in the plan (ADR ids)
- [ ] New lasting decision has an ADR with `modules`, `tags`, `dependencies`, and an "applies" line
- [ ] `enforced-by` points at a real test, or is `none` with a reason
- [ ] Nothing accepted was edited; changes went through `supersede`
- [ ] `adrtool.py check` and `archcheck.py fast` pass
- [ ] CONTEXT.md of every changed module is true, or you said why no change was needed
