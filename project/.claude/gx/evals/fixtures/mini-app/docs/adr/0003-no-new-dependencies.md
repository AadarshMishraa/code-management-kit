---
id: ADR-0003
title: No new dependency without a recorded decision
status: accepted
date: 2026-11-01
modules: []
tags: [dependencies, packages, npm, library]
dependencies: []
supersedes: []
superseded-by:
enforced-by: .claude/gx/bin/archcheck.py
---
## Context
Each library adds upgrade, security and bundle cost.

## Decision
The standard library and existing code come first. A new package needs an ADR that names it in `dependencies`.

## Alternatives rejected
- Free choice per feature: dependency sprawl.

## Consequences
Small features are hand-written; larger ones get an ADR first.

## How the agent applies it
Do not edit package.json to add a package. Use the standard library or existing code; if a library is truly needed, write the ADR first and ask.
