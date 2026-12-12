# Contributing

## Where things live

| To change | Edit | Reaches users through |
|---|---|---|
| A skill | `user/skills/gx-<name>/SKILL.md` | `install.py user`, or `project --with-skills` |
| A role agent | `user/agents/gx-<name>.md` | same |
| The operating rules | `user/gx/GX-RULES.md` | same |
| A tool or hook | `project/.claude/gx/bin/` | `install.py project` |
| Hook wiring | `project/.claude/settings.gx.json` | `install.py project` |
| Templates | `project/.claude/gx/templates/` | `install.py project` (existing files are kept) |
| Text added to a repo's `CLAUDE.md` | `CLAUDE_BLOCK` / `ARCH_BLOCK` in `install.py` | `install.py project` (only if the marker is absent) |

Edit the files in this repo, not the installed copies under `~/.claude/`: the next install replaces them
(after making a `.bak-<timestamp>` copy).

## Rules for changes

- Tools are Python standard library only. Do not add dependencies.
- The installer must not overwrite a user's file without a backup, and must not delete anything.
- Hooks fail open: an error in a hook must never block a session.
- Keep skill and agent names prefixed with `gx-`.
- A new skill needs a `name` and a `description` that says when to use it, and a row in `GX-RULES.md` section 6 and in the README.
- Keep project names, personal data and secrets out of skills, templates and fixtures. This repo is public.

## Check your change

Try the installer against a throwaway home and repo, so your real `~/.claude` is untouched:

```bash
tmp=$(mktemp -d) && mkdir "$tmp/home" "$tmp/repo" && git -C "$tmp/repo" init -q
HOME="$tmp/home" python3 install.py user
HOME="$tmp/home" python3 install.py project "$tmp/repo" --with-skills
(cd "$tmp/repo" && python3 .claude/gx/bin/archcheck.py fast)
python3 project/.claude/gx/bin/evaltool.py selftest   # free, no model calls
```

After changing a skill, agent, hook or rule, also run the live evals. They call `claude -p` and spend tokens:

```bash
python3 project/.claude/gx/bin/evaltool.py run
```

If you fixed a mistake the agent repeated, add a trap for it in `project/.claude/gx/evals/traps/`.
