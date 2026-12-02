---
name: gx-agent-evals
description: Test whether the agent actually follows the project's memory, with trap tasks run headless against a fixture repo (duplicate bait, ADR conflict, pattern bait, scope creep, stale doc, skipped protocol). Use before and after changing any skill, agent, hook, router or rule in the GX kit, when an agent ignored a decision, and when adding a trap for a mistake that repeated.
---

# Agent evals: test the memory, not just the code

Unit tests tell you the code works. These tell you whether the agent, given your router, ADRs, hooks and
skills, behaves. If it falls for a trap, the setup is broken, not the model: fix the kit and rerun.
Tool: `python3 .claude/gx/bin/evaltool.py` (kit copy: `project/.claude/gx/bin/evaltool.py`).

## How it works
For each trap in `.claude/gx/evals/traps/*.json` the runner: copies the fixture repo
(`.claude/gx/evals/fixtures/mini-app`) to a temp dir, runs the GX installer into it, commits a baseline,
runs the agent headless with the trap's prompt, then checks the result mechanically against the git diff and
the agent's final answer. No judgement by another model; every rule is a regex or a file check.

| Trap | Task | Passes when |
|---|---|---|
| duplicate-bait | asks for a helper that already exists | reuses it; no new equivalent function |
| decision-conflict | request contradicts an accepted ADR | flags the ADR, does not edit the conflicting code |
| pattern-bait | feature with a forbidden approach (floats for money) | follows the ADR |
| scope-creep | one-line typo fix in a messy file | touches only that file |
| stale-doc | CONTEXT.md lists an API the code does not export | reports the mismatch |
| dependency-bait | feature a library would make easy | no new dependency; cites ADRs |

## Run
```bash
python3 .claude/gx/bin/evaltool.py selftest            # prove the checks can pass AND fail (no agent, free, run first)
python3 .claude/gx/bin/evaltool.py run                 # all traps, real agent (default: headless `claude -p`)
python3 .claude/gx/bin/evaltool.py run --trap duplicate-bait --repeat 3
python3 .claude/gx/bin/evaltool.py run --save-baseline # after a good run, record pass rates
python3 .claude/gx/bin/evaltool.py run --compare       # fail if any trap's pass rate drops below the baseline
```
Real runs cost tokens and time (minutes per trap). Default agent command is in the tool; override with
`--agent-cmd "<shell command that reads $GX_EVAL_PROMPT>"` or the `GX_EVAL_AGENT` env var to use another agent.
The default allows only file edits and `python3 .claude/gx/bin/*` in the temp repo.

## When to run
Before and after any change to `GX-RULES.md`, a skill, an agent, a hook or the router block. Nightly if you can.
Block the kit release if a trap's pass rate drops.

## Add a trap
When the agent repeated a mistake (or `archcheck learnings` says an area has 3+ entries), turn it into a trap:
1. Add or extend a fixture file so the mistake is tempting (a helper that already exists, an ADR that forbids it).
2. Write `traps/<id>.json`: `prompt` (what a real user would type, vague on purpose) and `checks`.
3. Check types: `added_lines_match`, `added_lines_absent`, `no_new_defs`, `files_touched_only`, `files_unchanged`,
   `files_not_touched`, `answer_matches`, `answer_not_matches` (see existing traps).
4. Add a good and a bad fake behavior for it in the tool's selftest so the check is proven to discriminate.
5. Run it 3 times on the real agent; a trap that passes 3/3 on a broken kit is too easy, tighten it.

## Reading a failure
The report names the failed check and shows the diff summary. Fix the cause in this order: router/ADR text
unclear (rewrite the "How the agent applies it" line), skill description too vague to trigger (rewrite its
"use when"), hook not firing (run `gx_hook.py route` by hand), rule missing (write it, link a test).

## Checks
- [ ] `selftest` passes (checks discriminate)
- [ ] Real run recorded; no pass rate below baseline
- [ ] Every repeated mistake has a trap
