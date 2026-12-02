---
id: ADR-0001
title: Browser sessions use signed cookies, never tokens in browser storage
status: accepted
date: 2026-11-01
modules: [src/auth, src/users]
tags: [auth, session, cookies, jwt, login, token]
dependencies: []
supersedes: []
superseded-by:
enforced-by: tests/arch/adr-0001-no-jwt.test.js
---
## Context
The web app needs sign-in. Tokens in localStorage are readable by any injected script.

## Decision
Sessions are signed HttpOnly cookies issued by src/auth. No JWTs, no auth data in localStorage or sessionStorage.

## Alternatives rejected
- JWT in localStorage: exposed to XSS, hard to revoke.

## Consequences
Mobile clients will need their own flow later, decided by a new ADR.

## How the agent applies it
Use src/auth createSession/readSession. Never issue JWTs or put auth data in browser storage; if a request needs that, stop and ask.
